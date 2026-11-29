"""Alert property filters: only matching events count toward an alert."""

import uuid

import pytest

from app.models.alert import (
    Alert,
    AlertCondition,
    alert_filter_matches,
    format_alert_filter,
    parse_property_filter,
)


def _alert(prop: str | None = None, value: str | None = None, negate: bool = False) -> Alert:
    return Alert(
        project_id=uuid.uuid4(),
        event_name="sale",
        condition=AlertCondition.every,
        filter_property=prop,
        filter_value=value,
        filter_negate=negate,
    )


# ── pure helpers ──────────────────────────────────────────────────────────


def test_no_filter_matches_everything():
    a = _alert()
    assert alert_filter_matches(a, {"seller": "x"})
    assert alert_filter_matches(a, None)


def test_eq_filter():
    a = _alert("seller", "big")
    assert alert_filter_matches(a, {"seller": "big"})
    assert not alert_filter_matches(a, {"seller": "small"})
    assert not alert_filter_matches(a, {})
    assert not alert_filter_matches(a, None)


def test_neq_filter_matches_missing_key():
    a = _alert("seller", "big", negate=True)
    assert not alert_filter_matches(a, {"seller": "big"})
    assert alert_filter_matches(a, {"seller": "small"})
    assert alert_filter_matches(a, {})
    assert alert_filter_matches(a, {"seller": None})


def test_values_compare_as_text():
    assert alert_filter_matches(_alert("n", "5"), {"n": 5})
    assert alert_filter_matches(_alert("ok", "true"), {"ok": True})
    assert alert_filter_matches(_alert("d", '{"a": 1}'), {"d": {"a": 1}})


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("seller=big", ("seller", "big", False)),
        ("seller!=big", ("seller", "big", True)),
        (" seller =big", ("seller", "big", False)),
        ("note=wow!=great", ("note", "wow!=great", False)),
        ("note!=a=b", ("note", "a=b", True)),
        ("seller=", ("seller", "", False)),
        ("url=https://a.b/?x=1", ("url", "https://a.b/?x=1", False)),
    ],
)
def test_parse_property_filter(spec, expected):
    assert parse_property_filter(spec) == expected


@pytest.mark.parametrize(
    "spec", ["seller", "=big", "!=big", "", "k" * 101 + "=v", "k=" + "v" * 201]
)
def test_parse_property_filter_rejects(spec):
    with pytest.raises(ValueError):
        parse_property_filter(spec)


def test_format_alert_filter():
    assert format_alert_filter(_alert()) == ""
    assert format_alert_filter(_alert("seller", "big")) == "seller=big"
    assert format_alert_filter(_alert("seller", "big", negate=True)) == "seller!=big"


# ── DB integration: evaluate_alerts ───────────────────────────────────────


async def _project(db_session) -> uuid.UUID:
    from app.models.user import User
    from app.services.projects import create_project

    user = User(telegram_user_id=uuid.uuid4().int % 10**9)
    db_session.add(user)
    await db_session.flush()
    project, _ = await create_project(
        db_session,
        name=f"flt-{uuid.uuid4().hex[:6]}.com",
        admin_chat_id=123456789,
        owner_user_id=user.id,
    )
    return project.id


async def test_split_every_and_every_n_by_property(db_session):
    """Catch-all 'every' skips the big seller; the big seller pings every 3rd sale."""
    from app.services.events import evaluate_alerts

    pid = await _project(db_session)
    rest = Alert(
        project_id=pid,
        event_name="sale",
        condition=AlertCondition.every,
        filter_property="seller",
        filter_value="big",
        filter_negate=True,
    )
    big = Alert(
        project_id=pid,
        event_name="sale",
        condition=AlertCondition.every_n,
        threshold_n=3,
        filter_property="seller",
        filter_value="big",
    )
    db_session.add_all([rest, big])
    await db_session.flush()

    fired = await evaluate_alerts(
        db_session, project_id=pid, event_name="sale", properties={"seller": "small"}
    )
    assert [a.id for a in fired] == [rest.id]

    for _ in range(2):
        fired = await evaluate_alerts(
            db_session, project_id=pid, event_name="sale", properties={"seller": "big"}
        )
        assert fired == []
    fired = await evaluate_alerts(
        db_session, project_id=pid, event_name="sale", properties={"seller": "big"}
    )
    assert [a.id for a in fired] == [big.id]
    assert big.counter == 0


async def test_threshold_counts_only_matching_events(db_session):
    from app.services.events import evaluate_alerts, insert_event

    pid = await _project(db_session)
    alert = Alert(
        project_id=pid,
        event_name="sale",
        condition=AlertCondition.threshold,
        threshold_n=2,
        filter_property="seller",
        filter_value="big",
    )
    db_session.add(alert)
    await db_session.flush()

    for seller in ("big", "small", "small"):
        await insert_event(
            db_session,
            project_id=pid,
            event_name="sale",
            session_id=str(uuid.uuid4()),
            properties={"seller": seller},
        )
    fired = await evaluate_alerts(
        db_session, project_id=pid, event_name="sale", properties={"seller": "big"}
    )
    assert fired == []  # only 1 matching event today

    await insert_event(
        db_session,
        project_id=pid,
        event_name="sale",
        session_id=str(uuid.uuid4()),
        properties={"seller": "big"},
    )
    fired = await evaluate_alerts(
        db_session, project_id=pid, event_name="sale", properties={"seller": "big"}
    )
    assert [a.id for a in fired] == [alert.id]
