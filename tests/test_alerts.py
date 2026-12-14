"""Alert feature tests — CRUD service, bot handlers, conversation flow, notifications.

Tests follow the same patterns as test_phase6.py: fake Update / Message /
CallbackQuery objects with MagicMock/AsyncMock, handlers called directly.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telegram import Message

from app.models.alert import AlertCondition

# ── helpers ───────────────────────────────────────────────────────────────────

ADMIN_ID = 111


def _make_update(chat_id: int = ADMIN_ID, text: str = "/start", args: list[str] | None = None):
    """Build a minimal fake message Update."""
    update = MagicMock()
    update.effective_chat.id = chat_id
    update.effective_user.id = chat_id
    update.message.reply_text = AsyncMock()
    update.message.text = text
    update.message.chat_id = chat_id
    update.callback_query = None
    ctx = MagicMock()
    ctx.args = args or []
    return update, ctx


def _make_callback(chat_id: int = ADMIN_ID, data: str = "alert_add:some-uuid"):
    """Build a minimal fake CallbackQuery Update."""
    update = MagicMock()
    update.effective_user.id = chat_id
    update.effective_chat.id = chat_id
    update.callback_query.data = data
    update.callback_query.message = MagicMock(spec=Message)
    update.callback_query.message.chat_id = chat_id
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    ctx = MagicMock()
    return update, ctx


# ── Alert CRUD service tests ───────────────────────────────────────────────────


async def test_create_alert_with_every_condition(db_session, session_factory, singleton_user):
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="test-alerts.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="signup",
            condition=AlertCondition.every,
        )
        await session.commit()

        assert alert.event_name == "signup"
        assert alert.condition == AlertCondition.every
        assert alert.threshold_n is None
        assert alert.is_active is True


async def test_create_alert_with_every_n_condition(db_session, session_factory, singleton_user):
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="test-every-n.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="purchase",
            condition=AlertCondition.every_n,
            threshold_n=50,
        )
        await session.commit()

        assert alert.event_name == "purchase"
        assert alert.condition == AlertCondition.every_n
        assert alert.threshold_n == 50


async def test_create_alert_with_threshold_condition(db_session, session_factory, singleton_user):
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="test-threshold.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="error",
            condition=AlertCondition.threshold,
            threshold_n=100,
        )
        await session.commit()

        assert alert.event_name == "error"
        assert alert.condition == AlertCondition.threshold
        assert alert.threshold_n == 100


async def test_list_alerts_returns_project_alerts(db_session, session_factory, singleton_user):
    from app.services.alerts import create_alert, list_alerts
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="list-test.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        await create_alert(
            session, project_id=project.id, event_name="event1", condition=AlertCondition.every
        )
        await create_alert(
            session, project_id=project.id, event_name="event2", condition=AlertCondition.every
        )
        await session.commit()

        alerts = await list_alerts(session, project.id)
        assert len(alerts) == 2
        event_names = {a.event_name for a in alerts}
        assert event_names == {"event1", "event2"}


async def test_delete_alert(db_session, session_factory, singleton_user):
    from app.services.alerts import create_alert, delete_alert, list_alerts
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="delete-test.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session, project_id=project.id, event_name="to_delete", condition=AlertCondition.every
        )
        await session.commit()

        deleted = await delete_alert(session, alert.id, project.id)
        await session.commit()

        assert deleted is True
        alerts = await list_alerts(session, project.id)
        assert len(alerts) == 0


async def test_delete_alert_not_found(db_session, session_factory, singleton_user):
    from app.services.alerts import delete_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="delete-nf.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        deleted = await delete_alert(session, uuid.uuid4(), project.id)
        assert deleted is False


async def test_toggle_alert(db_session, session_factory, singleton_user):
    from app.services.alerts import create_alert, toggle_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="toggle-test.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session, project_id=project.id, event_name="toggle_me", condition=AlertCondition.every
        )
        await session.commit()
        assert alert.is_active is True

        toggled = await toggle_alert(session, alert.id, project.id)
        await session.commit()
        assert toggled is not None
        assert toggled.is_active is False

        toggled_back = await toggle_alert(session, alert.id, project.id)
        await session.commit()
        assert toggled_back.is_active is True


async def test_update_alert_every_to_every_n_sets_threshold_and_resets_counter(
    db_session, session_factory, singleton_user
):
    from app.services.alerts import create_alert, get_alert, update_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="update-every-to-every-n.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()

        alert.counter = 3
        await session.flush()
        await session.commit()

        updated = await update_alert(
            session,
            alert.id,
            project.id,
            condition=AlertCondition.every_n,
            threshold_n=5,
        )
        await session.commit()
        assert updated is not None
        assert updated.condition == AlertCondition.every_n
        assert updated.threshold_n == 5
        assert updated.counter == 0

    async with session_factory() as session:
        reread = await get_alert(session, alert.id, project.id)
        assert reread is not None
        assert reread.condition == AlertCondition.every_n
        assert reread.threshold_n == 5
        assert reread.counter == 0


async def test_update_alert_to_every_clears_threshold(db_session, session_factory, singleton_user):
    from app.services.alerts import create_alert, get_alert, update_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="update-to-every.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="purchase",
            condition=AlertCondition.every_n,
            threshold_n=10,
        )
        await session.commit()

        updated = await update_alert(
            session,
            alert.id,
            project.id,
            condition=AlertCondition.every,
            threshold_n=10,
        )
        await session.commit()
        assert updated is not None
        assert updated.condition == AlertCondition.every
        assert updated.threshold_n is None

    async with session_factory() as session:
        reread = await get_alert(session, alert.id, project.id)
        assert reread is not None
        assert reread.condition == AlertCondition.every
        assert reread.threshold_n is None


async def test_update_alert_returns_none_for_wrong_project(
    db_session, session_factory, singleton_user
):
    from app.services.alerts import create_alert, get_alert, update_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project_a, _ = await create_project(
            session,
            name="update-wrong-project-a.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        project_b, _ = await create_project(
            session,
            name="update-wrong-project-b.com",
            admin_chat_id=ADMIN_ID + 1,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session,
            project_id=project_a.id,
            event_name="signup",
            condition=AlertCondition.every,
        )
        await session.commit()

        result = await update_alert(
            session,
            alert.id,
            project_b.id,
            condition=AlertCondition.every_n,
            threshold_n=5,
        )
        await session.commit()
        assert result is None

    async with session_factory() as session:
        reread = await get_alert(session, alert.id, project_a.id)
        assert reread is not None
        assert reread.condition == AlertCondition.every
        assert reread.threshold_n is None


async def test_update_alert_requires_threshold_for_every_n(
    db_session, session_factory, singleton_user
):
    from app.services.alerts import create_alert, update_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="update-requires-threshold.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()

        alert = await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()

        with pytest.raises(ValueError):
            await update_alert(
                session,
                alert.id,
                project.id,
                condition=AlertCondition.every_n,
                threshold_n=None,
            )

        with pytest.raises(ValueError):
            await update_alert(
                session,
                alert.id,
                project.id,
                condition=AlertCondition.every_n,
                threshold_n=0,
            )


# ── Bot callback handlers ──────────────────────────────────────────────────────


async def test_alerts_menu_shows_alerts_list(session_factory, singleton_user):
    from app.bot.handlers.alerts import show_alerts_menu
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="alerts-menu.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)

    query = MagicMock()
    query.edit_message_text = AsyncMock()

    # show_alerts_menu now takes ``owner_user_id: uuid.UUID`` (Phase 3.3)
    # and reads ``get_session_factory`` from the module-level cache wired
    # by the ``singleton_user`` fixture, so no patching is required.
    await show_alerts_menu(query, pid, singleton_user.id)

    query.edit_message_text.assert_called_once()
    text = query.edit_message_text.call_args[0][0]
    assert "Alerts" in text
    keyboard = query.edit_message_text.call_args[1].get("reply_markup")
    assert keyboard is not None
    flat_labels = [btn.text for row in keyboard.inline_keyboard for btn in row]
    assert any("signup" in label for label in flat_labels)
    assert any("Add alert" in label for label in flat_labels)


async def test_alert_add_starts_conversation(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="add-conv.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_add:{pid}")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "event name" in text.lower()


async def test_start_add_alert_rejects_foreign_project(session_factory, singleton_user):
    """A non-owner cannot begin creating an alert on another tenant's project."""
    from sqlalchemy import text
    from telegram import Message

    from app.bot.handlers.alerts import _start_add_alert
    from app.bot.states import BotStateService
    from app.models.user import User
    from app.services.projects import create_project

    async with session_factory() as session:
        victim = User(telegram_user_id=999_444)
        session.add(victim)
        await session.flush()
        project, _ = await create_project(
            session, name="victim3.com", admin_chat_id=999_444, owner_user_id=victim.id
        )
        await session.commit()
        victim_pid = str(project.id)
        victim_id = victim.id

    # Use a chat id no other test touches so the "no state saved" assertion
    # isolates THIS handler's behaviour (ADMIN_ID=111 is polluted by other
    # tests that seed add-alert state and never clear it).
    foreign_chat_id = 222

    query = MagicMock()
    query.message = MagicMock(spec=Message)
    query.message.chat_id = foreign_chat_id
    query.edit_message_text = AsyncMock()

    await _start_add_alert(query, victim_pid, singleton_user.id)

    query.edit_message_text.assert_called_once()
    assert "not found" in query.edit_message_text.call_args[0][0].lower()
    async with session_factory() as session:
        assert await BotStateService(session).get(foreign_chat_id) is None
        await session.execute(
            text("DELETE FROM projects WHERE owner_user_id = :o"), {"o": str(victim_id)}
        )
        await session.execute(text("DELETE FROM users WHERE id = :i"), {"i": str(victim_id)})
        await session.commit()


async def test_alert_delete_removes_alert(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import create_alert, list_alerts
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="del-alert.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="to_del", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_d:{aid}")
    await alert_callback(update, ctx)

    async with session_factory() as session:
        alerts = await list_alerts(session, uuid.UUID(pid))
        assert len(alerts) == 0


async def test_alert_toggle_changes_active_status(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="toggle-alert.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="toggle_ev", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)
        assert alert.is_active is True

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_t:{aid}")
    await alert_callback(update, ctx)

    async with session_factory() as session:
        alert_after = await get_alert(session, uuid.UUID(aid), uuid.UUID(pid))
        assert alert_after.is_active is False


async def test_alert_meta_short_details_use_popup(singleton_user):
    from app.bot.event_meta_cache import store
    from app.bot.handlers.alerts import alert_callback

    token = store("plan: free")
    update, ctx = _make_callback(data=f"alert_meta:{token}")
    update.callback_query.message.reply_text = AsyncMock()
    await alert_callback(update, ctx)
    update.callback_query.answer.assert_awaited_once_with(text="plan: free", show_alert=True)
    update.callback_query.message.reply_text.assert_not_awaited()


async def test_alert_meta_long_details_use_reply_message(singleton_user):
    from app.bot.event_meta_cache import store
    from app.bot.handlers.alerts import alert_callback

    long_text = "\n".join(f"key{i}: {'v' * 20}" for i in range(20))
    token = store(long_text)
    update, ctx = _make_callback(data=f"alert_meta:{token}")
    update.callback_query.message.reply_text = AsyncMock()
    await alert_callback(update, ctx)
    update.callback_query.message.reply_text.assert_awaited_once_with(long_text)
    update.callback_query.answer.assert_awaited_once_with()


async def test_non_admin_alert_callback_ignored(singleton_user):
    """Unknown callers must NOT have their alert callback dispatched.

    Phase 3.3: authorization is owned by ``@requires_user``. When the
    decorator's resolver returns ``None`` (singleton cache unset — the
    caller could not be authorized), the callback short-circuits before
    any ``edit_message_text`` call is made. ``alert_callback``
    previously consulted ``get_settings().admin_chat_id`` directly; that
    branch is gone so we no longer patch it.
    """
    from app.bot import auth as auth_mod
    from app.bot.handlers.alerts import alert_callback

    update, ctx = _make_callback(chat_id=999_888, data="alert_add:some-uuid")

    saved = auth_mod._singleton_user_id
    auth_mod._singleton_user_id = None
    try:
        await alert_callback(update, ctx)
    finally:
        auth_mod._singleton_user_id = saved

    update.callback_query.edit_message_text.assert_not_called()


async def test_add_alert_lists_project_events_as_buttons(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.events import insert_event
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="event-picker.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        for i in range(2):
            await insert_event(
                session,
                project_id=project.id,
                event_name="signup",
                session_id=f"s-signup-{i}",
                properties={},
            )
        await insert_event(
            session,
            project_id=project.id,
            event_name="purchase",
            session_id="s-purchase",
            properties={},
        )
        await session.commit()

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_add:{pid}")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "Tap the event" in text
    assert "type a custom event name" in text

    keyboard = update.callback_query.edit_message_text.call_args[1].get("reply_markup")
    assert keyboard is not None
    rows = keyboard.inline_keyboard
    buttons = [(btn.text, btn.callback_data) for row in rows for btn in row]
    assert ("signup  (2)", "alert_ev:signup") in buttons
    assert ("purchase  (1)", "alert_ev:purchase") in buttons
    assert buttons.index(("signup  (2)", "alert_ev:signup")) < buttons.index(
        ("purchase  (1)", "alert_ev:purchase")
    )
    assert len(rows[-1]) == 1
    assert rows[-1][0].text == "« Back"
    assert rows[-1][0].callback_data == f"back:alerts:{pid}"

    async with session_factory() as session:
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is not None
        assert state.flow == "add_alert"
        assert state.step == "event_name"


async def test_add_alert_without_events_asks_to_type(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="no-events.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_add:{pid}")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "type the event name" in text

    keyboard = update.callback_query.edit_message_text.call_args[1].get("reply_markup")
    assert keyboard is not None
    rows = keyboard.inline_keyboard
    assert len(rows) == 1
    assert rows[0][0].text == "« Back"
    assert rows[0][0].callback_data == f"back:alerts:{pid}"


async def test_add_alert_skips_event_names_too_long_for_callback_data(
    session_factory, singleton_user
):
    from app.bot.handlers.alerts import alert_callback
    from app.services.events import insert_event
    from app.services.projects import create_project

    long_name = "x" * 70

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="long-event.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        await insert_event(
            session,
            project_id=project.id,
            event_name=long_name,
            session_id="s-long",
            properties={},
        )
        await insert_event(
            session,
            project_id=project.id,
            event_name="normal",
            session_id="s-normal",
            properties={},
        )
        await session.commit()

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_add:{pid}")
    await alert_callback(update, ctx)

    keyboard = update.callback_query.edit_message_text.call_args[1].get("reply_markup")
    assert keyboard is not None
    buttons = [(btn.text, btn.callback_data) for row in keyboard.inline_keyboard for btn in row]
    assert not any(long_name in text for text, _ in buttons)
    assert any(cb == "alert_ev:normal" for _, cb in buttons)


async def test_tapping_event_button_moves_to_condition_step(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="tap-event.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="add_alert",
            step="event_name",
            payload={"project_id": pid, "owner_user_id": str(singleton_user.id)},
        )
        await session.commit()

    update, ctx = _make_callback(chat_id=ADMIN_ID, data="alert_ev:signup")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "signup" in text

    keyboard = update.callback_query.edit_message_text.call_args[1].get("reply_markup")
    assert keyboard is not None
    buttons = [(btn.text, btn.callback_data) for row in keyboard.inline_keyboard for btn in row]
    assert ("Every", "alert_cond:every") in buttons
    assert ("Every N", "alert_cond:every_n") in buttons
    assert ("Threshold", "alert_cond:threshold") in buttons

    async with session_factory() as session:
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is not None
        assert state.step == "condition"
        assert state.payload["event_name"] == "signup"
        assert state.payload["project_id"] == pid


async def test_tapping_event_button_without_state_shows_error(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService

    fresh_chat_id = 444_555
    update, ctx = _make_callback(chat_id=fresh_chat_id, data="alert_ev:signup")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "No active alert creation" in text

    async with session_factory() as session:
        state = await BotStateService(session).get(fresh_chat_id)
        assert state is None


async def test_tapping_event_button_with_blank_name_is_rejected(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="tap-event-blank.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="add_alert",
            step="event_name",
            payload={"project_id": pid, "owner_user_id": str(singleton_user.id)},
        )
        await session.commit()

    update, ctx = _make_callback(chat_id=ADMIN_ID, data="alert_ev:   ")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "Invalid event name" in text

    async with session_factory() as session:
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is not None
        assert state.step == "event_name"
        assert "event_name" not in (state.payload or {})


async def test_back_from_add_alert_clears_state(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="back-clear.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="add_alert",
            step="event_name",
            payload={"project_id": pid, "owner_user_id": str(singleton_user.id)},
        )
        await session.commit()

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"back:alerts:{pid}")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "Alerts" in text

    async with session_factory() as session:
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is None


# ── Edit alert flow ─────────────────────────────────────────────────────────────


async def test_alerts_menu_labels_open_the_editor(session_factory, singleton_user):
    from app.bot.handlers.alerts import show_alerts_menu
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="edit-menu.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

    query = MagicMock()
    query.edit_message_text = AsyncMock()

    await show_alerts_menu(query, pid, singleton_user.id)

    text = query.edit_message_text.call_args[0][0]
    assert "Tap an alert to edit" in text
    keyboard = query.edit_message_text.call_args[1].get("reply_markup")
    buttons = [(btn.text, btn.callback_data) for row in keyboard.inline_keyboard for btn in row]
    label_btn = next(cb for text, cb in buttons if "signup" in text)
    assert label_btn == f"alert_edit:{aid}"


async def test_edit_alert_shows_current_condition_and_choices(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="edit-show.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="purchase",
            condition=AlertCondition.every_n,
            threshold_n=5,
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_edit:{aid}")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "purchase" in text
    assert "every <b>5</b>" in text

    keyboard = update.callback_query.edit_message_text.call_args[1].get("reply_markup")
    buttons = [(btn.text, btn.callback_data) for row in keyboard.inline_keyboard for btn in row]
    assert ("Every", f"alert_ec:{aid}:every") in buttons
    assert ("Every N", f"alert_ec:{aid}:every_n") in buttons
    assert ("Threshold", f"alert_ec:{aid}:threshold") in buttons
    assert ("« Back", f"back:alerts:{pid}") in buttons

    async with session_factory() as session:
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is not None
        assert state.flow == "edit_alert"
        assert state.step == "condition"
        assert state.payload["alert_id"] == aid


async def test_edit_alert_rejects_foreign_alert(session_factory, singleton_user):
    from sqlalchemy import text as sqltext

    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.models.user import User
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        victim = User(telegram_user_id=999_555)
        session.add(victim)
        await session.flush()
        project, _ = await create_project(
            session, name="victim-edit.com", admin_chat_id=999_555, owner_user_id=victim.id
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()
        aid = str(alert.id)
        victim_id = victim.id

    # Use a chat id no other test touches — ADMIN_ID=111 is polluted by other
    # tests in this file that seed edit-alert state and never clear it, which
    # would make the "no state saved" assertion below meaningless.
    foreign_chat_id = 333

    try:
        update, ctx = _make_callback(chat_id=foreign_chat_id, data=f"alert_edit:{aid}")
        await alert_callback(update, ctx)

        text = update.callback_query.edit_message_text.call_args[0][0]
        assert "not found" in text.lower()

        async with session_factory() as session:
            state = await BotStateService(session).get(foreign_chat_id)
            assert state is None
            reread = await get_alert(session, uuid.UUID(aid))
            assert reread is not None
            assert reread.condition == AlertCondition.every
    finally:
        async with session_factory() as session:
            await session.execute(sqltext("DELETE FROM alerts WHERE id = :i"), {"i": aid})
            await session.execute(
                sqltext("DELETE FROM projects WHERE owner_user_id = :o"), {"o": str(victim_id)}
            )
            await session.execute(sqltext("DELETE FROM users WHERE id = :i"), {"i": str(victim_id)})
            await session.commit()


async def test_edit_condition_every_updates_immediately(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="edit-to-every.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="click",
            condition=AlertCondition.every_n,
            threshold_n=5,
        )
        alert.counter = 2
        await session.flush()
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_ec:{aid}:every")
    await alert_callback(update, ctx)

    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "Alert updated" in text
    keyboard = update.callback_query.edit_message_text.call_args[1].get("reply_markup")
    buttons = [(btn.text, btn.callback_data) for row in keyboard.inline_keyboard for btn in row]
    assert ("« Back to alerts", f"back:alerts:{pid}") in buttons

    async with session_factory() as session:
        reread = await get_alert(session, uuid.UUID(aid), uuid.UUID(pid))
        assert reread.condition == AlertCondition.every
        assert reread.threshold_n is None
        assert reread.counter == 0
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is None


async def test_edit_condition_callback_without_condition_is_rejected(
    session_factory, singleton_user
):
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="edit-no-condition.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="click",
            condition=AlertCondition.every_n,
            threshold_n=5,
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_ec:{aid}")
    await alert_callback(update, ctx)

    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "Invalid condition" in text

    async with session_factory() as session:
        reread = await get_alert(session, uuid.UUID(aid), uuid.UUID(pid))
        assert reread.condition == AlertCondition.every_n
        assert reread.threshold_n == 5


async def test_edit_condition_every_n_prompts_for_number(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="edit-to-every-n.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_ec:{aid}:every_n")
    await alert_callback(update, ctx)

    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "number N" in text

    async with session_factory() as session:
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is not None
        assert state.flow == "edit_alert"
        assert state.step == "threshold_n"
        assert state.payload["condition"] == "every_n"
        assert state.payload["alert_id"] == aid

        reread = await get_alert(session, uuid.UUID(aid), uuid.UUID(pid))
        assert reread.condition == AlertCondition.every


async def test_edit_threshold_text_updates_alert(session_factory, singleton_user):
    from app.bot.handlers.alerts import handle_text_message
    from app.bot.states import BotStateService
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="edit-text.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="purchase", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="edit_alert",
            step="threshold_n",
            payload={
                "alert_id": aid,
                "project_id": pid,
                "owner_user_id": str(singleton_user.id),
                "condition": "threshold",
            },
        )
        await session.commit()

    update, ctx = _make_update(chat_id=ADMIN_ID, text="25")
    await handle_text_message(update, ctx)

    update.message.reply_text.assert_called_once()
    text = update.message.reply_text.call_args[0][0]
    assert "Alert updated" in text
    assert "25" in text

    async with session_factory() as session:
        reread = await get_alert(session, uuid.UUID(aid), uuid.UUID(pid))
        assert reread.condition == AlertCondition.threshold
        assert reread.threshold_n == 25
        assert reread.counter == 0
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is None


async def test_edit_threshold_text_rejects_invalid_number(session_factory, singleton_user):
    from app.bot.handlers.alerts import handle_text_message
    from app.bot.states import BotStateService
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="edit-text-invalid.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="purchase", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="edit_alert",
            step="threshold_n",
            payload={
                "alert_id": aid,
                "project_id": pid,
                "owner_user_id": str(singleton_user.id),
                "condition": "threshold",
            },
        )
        await session.commit()

    update, ctx = _make_update(chat_id=ADMIN_ID, text="abc")
    await handle_text_message(update, ctx)

    text = update.message.reply_text.call_args[0][0]
    assert "positive integer" in text.lower()

    async with session_factory() as session:
        reread = await get_alert(session, uuid.UUID(aid), uuid.UUID(pid))
        assert reread.condition == AlertCondition.every
        state = await BotStateService(session).get(ADMIN_ID)
        assert state is not None
        assert state.step == "threshold_n"


async def test_edit_threshold_text_rejects_foreign_alert(session_factory, singleton_user):
    from sqlalchemy import text as sqltext

    from app.bot.handlers.alerts import handle_text_message
    from app.bot.states import BotStateService
    from app.models.user import User
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        victim = User(telegram_user_id=999_666)
        session.add(victim)
        await session.flush()
        project, _ = await create_project(
            session, name="victim-edit-text.com", admin_chat_id=999_666, owner_user_id=victim.id
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()
        pid = str(project.id)
        aid = str(alert.id)
        victim_id = victim.id

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="edit_alert",
            step="threshold_n",
            payload={
                "alert_id": aid,
                "project_id": pid,
                "owner_user_id": str(singleton_user.id),
                "condition": "threshold",
            },
        )
        await session.commit()

    try:
        update, ctx = _make_update(chat_id=ADMIN_ID, text="25")
        await handle_text_message(update, ctx)

        text = update.message.reply_text.call_args[0][0]
        assert "not found" in text.lower()

        async with session_factory() as session:
            reread = await get_alert(session, uuid.UUID(aid), uuid.UUID(pid))
            assert reread.condition == AlertCondition.every
            state = await BotStateService(session).get(ADMIN_ID)
            assert state is None
    finally:
        async with session_factory() as session:
            await session.execute(sqltext("DELETE FROM alerts WHERE id = :i"), {"i": aid})
            await session.execute(
                sqltext("DELETE FROM projects WHERE owner_user_id = :o"), {"o": str(victim_id)}
            )
            await session.execute(sqltext("DELETE FROM users WHERE id = :i"), {"i": str(victim_id)})
            await session.commit()


# ── Text message handler (conversation flow) ───────────────────────────────────


async def test_text_handler_captures_event_name(session_factory, singleton_user):
    from app.bot.handlers.alerts import handle_text_message
    from app.bot.states import BotStateService
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="text-ev.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        svc = BotStateService(session)
        await svc.save(ADMIN_ID, flow="add_alert", step="event_name", payload={"project_id": pid})
        await session.commit()

    update, ctx = _make_update(chat_id=ADMIN_ID, text="signup")
    await handle_text_message(update, ctx)

    update.message.reply_text.assert_called_once()
    text = update.message.reply_text.call_args[0][0]
    assert "signup" in text
    keyboard = update.message.reply_text.call_args[1].get("reply_markup")
    assert keyboard is not None
    flat_labels = [btn.text for row in keyboard.inline_keyboard for btn in row]
    assert "Every" in flat_labels
    assert "Every N" in flat_labels
    assert "Threshold" in flat_labels


async def test_text_handler_captures_threshold_and_creates_alert(session_factory, singleton_user):
    from app.bot.handlers.alerts import handle_text_message
    from app.bot.states import BotStateService
    from app.services.alerts import list_alerts
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="text-thr.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="add_alert",
            step="threshold_n",
            payload={"project_id": pid, "event_name": "purchase", "condition": "every_n"},
        )
        await session.commit()

    update, ctx = _make_update(chat_id=ADMIN_ID, text="50")
    await handle_text_message(update, ctx)

    update.message.reply_text.assert_called_once()
    text = update.message.reply_text.call_args[0][0]
    assert "Alert created" in text
    assert "purchase" in text
    assert "50" in text

    async with session_factory() as session:
        alerts = await list_alerts(session, uuid.UUID(pid))
        assert len(alerts) == 1
        assert alerts[0].event_name == "purchase"
        assert alerts[0].condition == AlertCondition.every_n
        assert alerts[0].threshold_n == 50


async def test_text_handler_rejects_invalid_threshold(session_factory, singleton_user):
    from app.bot.handlers.alerts import handle_text_message
    from app.bot.states import BotStateService
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="text-inv.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="add_alert",
            step="threshold_n",
            payload={"project_id": pid, "event_name": "error", "condition": "threshold"},
        )
        await session.commit()

    update, ctx = _make_update(chat_id=ADMIN_ID, text="not-a-number")
    await handle_text_message(update, ctx)

    update.message.reply_text.assert_called_once()
    text = update.message.reply_text.call_args[0][0]
    assert "positive integer" in text.lower()


async def test_condition_every_creates_alert_immediately(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.bot.states import BotStateService
    from app.services.alerts import list_alerts
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="cond-every.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = str(project.id)

        svc = BotStateService(session)
        await svc.save(
            ADMIN_ID,
            flow="add_alert",
            step="condition",
            payload={"project_id": pid, "event_name": "click"},
        )
        await session.commit()

    update, ctx = _make_callback(chat_id=ADMIN_ID, data="alert_cond:every")
    await alert_callback(update, ctx)

    update.callback_query.edit_message_text.assert_called_once()
    text = update.callback_query.edit_message_text.call_args[0][0]
    assert "Alert created" in text
    assert "every" in text.lower()

    async with session_factory() as session:
        alerts = await list_alerts(session, uuid.UUID(pid))
        assert len(alerts) == 1
        assert alerts[0].condition == AlertCondition.every


# ── Alert notification tests ───────────────────────────────────────────────────


async def test_alert_notification_sent_on_fire(db_session, session_factory, singleton_user):
    """When an alert fires, a Telegram message should be sent."""
    from app.api.ingestion import _run_alert_evaluation
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="notify-test.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await create_alert(
            session,
            project_id=project.id,
            event_name="notify_event",
            condition=AlertCondition.every,
        )
        await session.commit()
        pid = project.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        await _run_alert_evaluation(pid, "notify_event")

    mock_bot.send_message.assert_called_once()
    call_kwargs = mock_bot.send_message.call_args[1]
    assert call_kwargs["chat_id"] == ADMIN_ID
    assert "notify_event" in call_kwargs["text"]
    assert "notify-test.com" in call_kwargs["text"]


async def test_alert_notification_uses_message_template(
    db_session, session_factory, singleton_user
):
    """A template picks the shown properties; the rest go behind the details button."""
    from app.api.ingestion import _run_alert_evaluation
    from app.bot.event_meta_cache import get as get_meta
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="template-test.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await create_alert(
            session,
            project_id=project.id,
            event_name="album_published",
            condition=AlertCondition.every,
            message_template="photographer: {photographer}\n\nspot: {spot}\nmissing: {nope}",
        )
        await session.commit()
        pid = project.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        await _run_alert_evaluation(
            pid,
            "album_published",
            {"photographer": "ann", "spot": "<Reef>", "country": "PT", "plan": "free"},
        )

    mock_bot.send_message.assert_called_once()
    kwargs = mock_bot.send_message.call_args[1]
    assert kwargs["text"].endswith("\nphotographer: ann\n\nspot: &lt;Reef&gt;")
    assert "country" not in kwargs["text"]
    rows = kwargs["reply_markup"].inline_keyboard
    details = rows[0][0]
    assert details.text == "🔍 Show technical details (2)"
    hidden = get_meta(details.callback_data.split(":", 1)[1])
    assert hidden == "country: PT\nplan: free"


async def test_alert_notification_message_varies_by_condition(
    db_session, session_factory, singleton_user
):
    """Different conditions produce different notification messages."""
    from app.api.ingestion import _run_alert_evaluation
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="msg-vary.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await create_alert(
            session,
            project_id=project.id,
            event_name="ev_every_n",
            condition=AlertCondition.every_n,
            threshold_n=10,
        )
        await session.commit()
        pid = project.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        for _ in range(10):
            await _run_alert_evaluation(pid, "ev_every_n")

    assert mock_bot.send_message.call_count == 1
    text = mock_bot.send_message.call_args[1]["text"]
    assert "10" in text
    assert "times" in text


async def test_alert_notification_includes_more_charts_button(
    db_session, session_factory, singleton_user
):
    """The notification keyboard exposes a '📊 More charts' button → alert_pie:{id}."""
    from app.api.ingestion import _run_alert_evaluation
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="charts-btn.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="abandon_reason",
            condition=AlertCondition.every,
        )
        await session.commit()
        pid = project.id
        aid = str(alert.id)

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        await _run_alert_evaluation(pid, "abandon_reason", {"reason": "price"})

    mock_bot.send_message.assert_called_once()
    keyboard = mock_bot.send_message.call_args[1]["reply_markup"]
    buttons = {btn.text: btn.callback_data for row in keyboard.inline_keyboard for btn in row}
    # The event carries a custom property, so the callback also embeds a
    # token resolving to the property keys to prioritize.
    charts_cb = buttons.get("📊 More charts")
    assert charts_cb is not None and charts_cb.startswith(f"alert_pie:{aid}:")
    # Existing buttons are still present.
    assert f"alert_sil:{aid}" in buttons.values()
    assert f"alert_dis:{aid}" in buttons.values()


async def test_alert_pie_callback_sends_line_and_pie_charts(session_factory, singleton_user):
    """alert_pie:{id} replies with a media group: 7d line chart + one pie per property."""
    from datetime import UTC, datetime, timedelta

    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import create_alert
    from app.services.events import insert_event
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="pie-notify.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="abandon_reason",
            condition=AlertCondition.every,
        )
        seed = [{"reason": "price"}, {"reason": "price"}, {"reason": "ux"}]
        for i, props in enumerate(seed):
            await insert_event(
                session,
                project_id=project.id,
                event_name="abandon_reason",
                session_id=f"s{i}",
                properties=props,
                timestamp=datetime.now(UTC) - timedelta(hours=i + 1),
            )
        await session.commit()
        aid = str(alert.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_pie:{aid}")
    update.callback_query.message.reply_photo = AsyncMock()
    update.callback_query.message.reply_media_group = AsyncMock()

    with (
        patch(
            "app.bot.handlers.alerts.generate_line_chart",
            new=AsyncMock(return_value=b"LINE_PNG"),
        ),
        patch(
            "app.bot.handlers.alerts.generate_pie_chart",
            new=AsyncMock(return_value=b"PIE_PNG"),
        ),
    ):
        await alert_callback(update, ctx)

    # Line chart + one pie (single property) → one two-item media group.
    msg = update.callback_query.message
    assert msg.reply_media_group.call_count == 1
    assert msg.reply_photo.call_count == 0
    media = msg.reply_media_group.call_args[1].get("media")
    assert media is not None and len(media) == 2
    captions = " | ".join(m.caption or "" for m in media)
    assert "last 7 days" in captions
    assert "reason" in captions
    assert "3 events" in captions
    # The notification message itself is left untouched.
    update.callback_query.edit_message_text.assert_not_called()


async def test_alert_pie_prioritizes_triggering_event_properties(session_factory, singleton_user):
    """The pie chart for the notification's own property leads the album.

    Full flow: the notification embeds a token with the triggering event's
    property keys ("reason"); tapping the button must send the reason pie
    first, then the line chart, then pies for other historical properties
    ("plan"). Meta keys ($timezone) never get a priority pie.
    """
    from datetime import UTC, datetime, timedelta

    from app.api.ingestion import _run_alert_evaluation
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import create_alert
    from app.services.events import insert_event
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="pie-priority.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await create_alert(
            session,
            project_id=project.id,
            event_name="abandon_reason",
            condition=AlertCondition.every,
        )
        # "plan" sorts before "reason" alphabetically, so a leading reason
        # pie proves the priority ordering (not list_property_keys order).
        seed = [
            {"reason": "price", "plan": "pro"},
            {"reason": "ux", "plan": "free"},
        ]
        for i, props in enumerate(seed):
            await insert_event(
                session,
                project_id=project.id,
                event_name="abandon_reason",
                session_id=f"s{i}",
                properties=props,
                timestamp=datetime.now(UTC) - timedelta(hours=i + 1),
            )
        await session.commit()
        pid = project.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        await _run_alert_evaluation(
            pid, "abandon_reason", {"$timezone": "Europe/Chisinau", "reason": "price"}
        )

    keyboard = mock_bot.send_message.call_args[1]["reply_markup"]
    charts_cb = next(
        btn.callback_data
        for row in keyboard.inline_keyboard
        for btn in row
        if btn.text == "📊 More charts"
    )

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=charts_cb)
    update.callback_query.message.reply_photo = AsyncMock()
    update.callback_query.message.reply_media_group = AsyncMock()

    with (
        patch(
            "app.bot.handlers.alerts.generate_line_chart",
            new=AsyncMock(return_value=b"LINE_PNG"),
        ),
        patch(
            "app.bot.handlers.alerts.generate_pie_chart",
            new=AsyncMock(return_value=b"PIE_PNG"),
        ),
    ):
        await alert_callback(update, ctx)

    msg = update.callback_query.message
    assert msg.reply_media_group.call_count == 1
    media = msg.reply_media_group.call_args[1].get("media")
    captions = [m.caption or "" for m in media]
    assert len(captions) == 3, f"expected reason pie + line + plan pie; got {captions}"
    assert "reason" in captions[0], f"reason pie must lead the album: {captions}"
    assert "last 7 days" in captions[1]
    assert "plan" in captions[2]


async def test_alert_pie_callback_no_data_shows_popup(session_factory, singleton_user):
    """alert_pie with no event data answers with a popup instead of sending charts."""
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="pie-empty.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="ghost_event",
            condition=AlertCondition.every,
        )
        await session.commit()
        aid = str(alert.id)

    update, ctx = _make_callback(chat_id=ADMIN_ID, data=f"alert_pie:{aid}")
    update.callback_query.message.reply_photo = AsyncMock()
    update.callback_query.message.reply_media_group = AsyncMock()

    await alert_callback(update, ctx)

    msg = update.callback_query.message
    msg.reply_photo.assert_not_called()
    msg.reply_media_group.assert_not_called()
    popup_calls = [
        c for c in update.callback_query.answer.call_args_list if c.kwargs.get("show_alert")
    ]
    assert popup_calls, "expected a show_alert popup when no chart data exists"
    assert "ghost_event" in (popup_calls[0].args[0] if popup_calls[0].args else "")


async def test_no_notification_when_no_alerts_fire(db_session, session_factory, singleton_user):
    """No notification sent if no alerts match or fire."""
    from app.api.ingestion import _run_alert_evaluation
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session,
            name="no-fire.com",
            admin_chat_id=ADMIN_ID,
            owner_user_id=singleton_user.id,
        )
        await session.commit()
        pid = project.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        await _run_alert_evaluation(pid, "some_event")

    mock_bot.send_message.assert_not_called()


# ── Alert delivery history ────────────────────────────────────────────────────


async def test_alert_delivery_model_roundtrip(singleton_user, db_session):
    """AlertDelivery rows persist a snapshot of the alert that fired."""
    from app.models.alert_delivery import AlertDelivery
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    project, _ = await create_project(
        db_session,
        name="delivery-model.com",
        admin_chat_id=ADMIN_ID,
        owner_user_id=singleton_user.id,
    )
    alert = await create_alert(
        db_session,
        project_id=project.id,
        event_name="signup",
        condition=AlertCondition.every_n,
        threshold_n=10,
    )
    row = AlertDelivery(
        alert_id=alert.id,
        project_id=project.id,
        event_name=alert.event_name,
        condition=alert.condition,
        threshold_n=alert.threshold_n,
        delivered=True,
    )
    db_session.add(row)
    await db_session.flush()
    await db_session.refresh(row)

    assert row.id is not None
    assert row.fired_at is not None
    assert row.error is None
    assert row.condition == AlertCondition.every_n
    assert row.threshold_n == 10

    # History survives alert deletion: FK is ON DELETE SET NULL.
    await db_session.delete(alert)
    await db_session.flush()
    await db_session.refresh(row)
    assert row.alert_id is None


async def _seed_project_and_alert(session, owner_id, *, name, event_name="buy"):
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    project, _ = await create_project(
        session, name=name, admin_chat_id=ADMIN_ID, owner_user_id=owner_id
    )
    alert = await create_alert(
        session, project_id=project.id, event_name=event_name, condition=AlertCondition.every
    )
    return project, alert


async def test_record_delivery_snapshots_alert(singleton_user, db_session):
    from app.services.alerts import record_delivery

    project, alert = await _seed_project_and_alert(
        db_session, singleton_user.id, name="rec-deliv.com"
    )
    row = await record_delivery(db_session, alert=alert, delivered=False, error="TimedOut")

    assert row.alert_id == alert.id
    assert row.project_id == project.id
    assert row.event_name == "buy"
    assert row.condition == AlertCondition.every
    assert row.threshold_n is None
    assert row.delivered is False
    assert row.error == "TimedOut"
    assert row.fired_at is not None


async def test_list_deliveries_filters_and_orders(singleton_user, db_session):
    from datetime import UTC, datetime, timedelta

    from app.services.alerts import create_alert, list_deliveries, record_delivery

    project, alert_buy = await _seed_project_and_alert(
        db_session, singleton_user.id, name="list-deliv.com"
    )
    alert_signup = await create_alert(
        db_session, project_id=project.id, event_name="signup", condition=AlertCondition.every
    )
    other_project, other_alert = await _seed_project_and_alert(
        db_session, singleton_user.id, name="other-deliv.com"
    )

    first = await record_delivery(db_session, alert=alert_buy, delivered=True)
    second = await record_delivery(db_session, alert=alert_signup, delivered=True)
    third = await record_delivery(db_session, alert=alert_buy, delivered=True)
    await record_delivery(db_session, alert=other_alert, delivered=True)
    # Force distinct, ordered timestamps regardless of DB clock resolution.
    base = datetime.now(UTC)
    first.fired_at = base - timedelta(minutes=3)
    second.fired_at = base - timedelta(minutes=2)
    third.fired_at = base - timedelta(minutes=1)
    await db_session.flush()

    since = base - timedelta(days=7)
    rows = await list_deliveries(db_session, project.id, since=since, limit=50)
    assert [r.id for r in rows] == [third.id, second.id, first.id]

    rows = await list_deliveries(db_session, project.id, since=since, limit=50, event_name="buy")
    assert [r.id for r in rows] == [third.id, first.id]

    rows = await list_deliveries(db_session, project.id, since=since, limit=2)
    assert [r.id for r in rows] == [third.id, second.id]

    rows = await list_deliveries(
        db_session, project.id, since=base - timedelta(seconds=90), limit=50
    )
    assert [r.id for r in rows] == [third.id]


async def test_set_alert_active_sets_and_does_not_flip(singleton_user, db_session):
    from app.services.alerts import set_alert_active

    project, alert = await _seed_project_and_alert(
        db_session, singleton_user.id, name="set-active.com"
    )
    assert alert.is_active is True

    updated = await set_alert_active(db_session, alert.id, project.id, is_active=False)
    assert updated is not None and updated.is_active is False

    # Calling again with the same value keeps it (no toggle).
    updated = await set_alert_active(db_session, alert.id, project.id, is_active=False)
    assert updated is not None and updated.is_active is False

    updated = await set_alert_active(db_session, alert.id, project.id, is_active=True)
    assert updated is not None and updated.is_active is True

    # Wrong project → None (no cross-project mutation).
    assert await set_alert_active(db_session, alert.id, uuid.uuid4(), is_active=False) is None


async def test_notification_success_records_delivery(db_session, session_factory, singleton_user):
    from sqlalchemy import select

    from app.api.ingestion import _run_alert_evaluation
    from app.models.alert_delivery import AlertDelivery

    async with session_factory() as session:
        project, alert = await _seed_project_and_alert(
            session, singleton_user.id, name="deliv-ok.com", event_name="ok_event"
        )
        await session.commit()
        pid, aid = project.id, alert.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        await _run_alert_evaluation(pid, "ok_event")

    async with session_factory() as session:
        rows = (
            (await session.execute(select(AlertDelivery).where(AlertDelivery.project_id == pid)))
            .scalars()
            .all()
        )
    assert len(rows) == 1
    assert rows[0].alert_id == aid
    assert rows[0].delivered is True
    assert rows[0].error is None
    assert rows[0].event_name == "ok_event"


async def test_notification_failure_records_undelivered(
    db_session, session_factory, singleton_user
):
    from sqlalchemy import select

    from app.api.ingestion import _run_alert_evaluation
    from app.models.alert_delivery import AlertDelivery

    async with session_factory() as session:
        project, _ = await _seed_project_and_alert(
            session, singleton_user.id, name="deliv-fail.com", event_name="fail_event"
        )
        await session.commit()
        pid = project.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock(side_effect=RuntimeError("telegram down"))
    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        await _run_alert_evaluation(pid, "fail_event")

    async with session_factory() as session:
        rows = (
            (await session.execute(select(AlertDelivery).where(AlertDelivery.project_id == pid)))
            .scalars()
            .all()
        )
    assert len(rows) == 1
    assert rows[0].delivered is False
    assert rows[0].error == "RuntimeError"


async def test_delivery_record_failure_does_not_stop_other_alerts(
    db_session, session_factory, singleton_user
):
    """A failing history INSERT is logged and the remaining alerts still notify."""
    from sqlalchemy import select

    from app.api.ingestion import _run_alert_evaluation
    from app.models.alert import Alert
    from app.models.alert_delivery import AlertDelivery
    from app.services.alerts import create_alert

    async with session_factory() as session:
        project, _ = await _seed_project_and_alert(
            session, singleton_user.id, name="deliv-guard.com", event_name="guard_event"
        )
        # Second alert on the same event so the loop has two iterations.
        await create_alert(
            session,
            project_id=project.id,
            event_name="guard_event",
            condition=AlertCondition.every,
        )
        await session.commit()
        pid = project.id

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
        patch(
            "app.services.alerts.record_delivery",
            AsyncMock(side_effect=RuntimeError("history table unavailable")),
        ),
    ):
        await _run_alert_evaluation(pid, "guard_event")

    assert mock_bot.send_message.await_count == 2
    async with session_factory() as session:
        rows = (
            (await session.execute(select(AlertDelivery).where(AlertDelivery.project_id == pid)))
            .scalars()
            .all()
        )
        alerts = (
            (await session.execute(select(Alert).where(Alert.project_id == pid))).scalars().all()
        )
    assert rows == []
    assert len(alerts) == 2


# ── "Change frequency" button on notifications ────────────────────────────────


async def _notify_and_get_keyboard(session_factory, singleton_user, *, name, condition, n=None):
    """Fire one notification for a fresh alert; return (alert_id, keyboard)."""
    from app.api.ingestion import _run_alert_evaluation
    from app.services.alerts import create_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        project, _ = await create_project(
            session, name=name, admin_chat_id=ADMIN_ID, owner_user_id=singleton_user.id
        )
        alert = await create_alert(
            session,
            project_id=project.id,
            event_name="upload",
            condition=condition,
            threshold_n=n,
        )
        await session.commit()
        pid, aid = project.id, str(alert.id)

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()
    with (
        patch("app.api.ingestion.get_session_factory", return_value=session_factory),
        patch("app.bot.setup.get_bot", return_value=mock_bot),
    ):
        # N+1 events: enough for every_n (fires at N) and threshold (fires above N).
        for _ in range((n or 0) + 1):
            await _run_alert_evaluation(pid, "upload", {"size_mb": 2})

    mock_bot.send_message.assert_called_once()
    return aid, mock_bot.send_message.call_args[1]["reply_markup"]


def _tap(data: str, keyboard):
    """A callback Update whose message carries *keyboard* (as Telegram would)."""
    update, ctx = _make_callback(chat_id=ADMIN_ID, data=data)
    q = update.callback_query
    q.message.reply_markup = keyboard
    q.message.reply_text = AsyncMock()
    q.edit_message_reply_markup = AsyncMock()
    return update, ctx


def _callbacks(keyboard) -> list[str]:
    return [b.callback_data for row in keyboard.inline_keyboard for b in row]


async def test_frequency_picker_presets_and_apply(session_factory, singleton_user):
    """Every 10 → picker offers 25/50/100 + every event; tapping 50 saves it."""
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import get_alert

    aid, kb = await _notify_and_get_keyboard(
        session_factory,
        singleton_user,
        name="freq-apply.com",
        condition=AlertCondition.every_n,
        n=10,
    )
    assert f"alert_fq:{aid}" in _callbacks(kb)

    update, ctx = _tap(f"alert_fq:{aid}", kb)
    await alert_callback(update, ctx)
    picker = update.callback_query.edit_message_reply_markup.call_args[1]["reply_markup"]
    cbs = _callbacks(picker)
    for code in ("n25", "n50", "n100", "e"):
        assert f"alert_fqs:{aid}:{code}" in cbs
    assert f"alert_fq:{aid}" not in cbs
    # The other notification buttons survive the swap.
    assert f"alert_sil:{aid}" in cbs and f"alert_dis:{aid}" in cbs
    assert any(c.startswith(f"alert_pie:{aid}") for c in cbs)
    assert all(len(c.encode()) <= 64 for c in cbs)
    update.callback_query.edit_message_text.assert_not_called()

    update, ctx = _tap(f"alert_fqs:{aid}:n50", picker)
    await alert_callback(update, ctx)
    collapsed = update.callback_query.edit_message_reply_markup.call_args[1]["reply_markup"]
    assert _callbacks(collapsed) == _callbacks(kb)
    reply = update.callback_query.message.reply_text.call_args[0][0]
    assert "50" in reply

    async with session_factory() as session:
        alert = await get_alert(session, uuid.UUID(aid))
        assert alert.condition == AlertCondition.every_n
        assert alert.threshold_n == 50
        assert alert.counter == 0


async def test_frequency_back_restores_keyboard(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback

    aid, kb = await _notify_and_get_keyboard(
        session_factory, singleton_user, name="freq-back.com", condition=AlertCondition.every
    )
    update, ctx = _tap(f"alert_fq:{aid}", kb)
    await alert_callback(update, ctx)
    picker = update.callback_query.edit_message_reply_markup.call_args[1]["reply_markup"]
    # Already "every": no "Every event" preset, but less-frequent ones exist.
    assert f"alert_fqs:{aid}:e" not in _callbacks(picker)
    assert f"alert_fqs:{aid}:n5" in _callbacks(picker)

    update, ctx = _tap(f"alert_fqb:{aid}", picker)
    await alert_callback(update, ctx)
    restored = update.callback_query.edit_message_reply_markup.call_args[1]["reply_markup"]
    assert _callbacks(restored) == _callbacks(kb)


async def test_frequency_threshold_presets(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import get_alert, update_alert

    # Threshold alerts count stored events, which the helper does not insert:
    # fire as every_n, then switch the alert to threshold before tapping.
    aid, kb = await _notify_and_get_keyboard(
        session_factory,
        singleton_user,
        name="freq-thr.com",
        condition=AlertCondition.every_n,
        n=2,
    )
    async with session_factory() as session:
        alert = await get_alert(session, uuid.UUID(aid))
        await update_alert(
            session, alert.id, alert.project_id, condition=AlertCondition.threshold, threshold_n=2
        )
        await session.commit()
    update, ctx = _tap(f"alert_fq:{aid}", kb)
    await alert_callback(update, ctx)
    picker = update.callback_query.edit_message_reply_markup.call_args[1]["reply_markup"]
    assert f"alert_fqs:{aid}:t5" in _callbacks(picker)

    update, ctx = _tap(f"alert_fqs:{aid}:t5", picker)
    await alert_callback(update, ctx)
    async with session_factory() as session:
        alert = await get_alert(session, uuid.UUID(aid))
        assert alert.condition == AlertCondition.threshold
        assert alert.threshold_n == 5


async def test_frequency_custom_sends_editor_as_new_message(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback

    aid, kb = await _notify_and_get_keyboard(
        session_factory, singleton_user, name="freq-custom.com", condition=AlertCondition.every
    )
    update, ctx = _tap(f"alert_fqc:{aid}", kb)
    await alert_callback(update, ctx)
    update.callback_query.edit_message_text.assert_not_called()
    text = update.callback_query.message.reply_text.call_args[0][0]
    assert "Edit Alert" in text
    markup = update.callback_query.message.reply_text.call_args[1]["reply_markup"]
    assert f"alert_ec:{aid}:every_n" in _callbacks(markup)


async def test_frequency_rejects_bad_code(session_factory, singleton_user):
    from app.bot.handlers.alerts import alert_callback
    from app.services.alerts import get_alert

    aid, kb = await _notify_and_get_keyboard(
        session_factory, singleton_user, name="freq-bad.com", condition=AlertCondition.every
    )
    for code in ("n0", "nabc", "x5", "n99999999", ""):
        update, ctx = _tap(f"alert_fqs:{aid}:{code}", kb)
        await alert_callback(update, ctx)
        update.callback_query.edit_message_reply_markup.assert_not_called()

    async with session_factory() as session:
        alert = await get_alert(session, uuid.UUID(aid))
        assert alert.condition == AlertCondition.every


async def test_frequency_rejects_foreign_alert(session_factory, singleton_user):
    from sqlalchemy import text as sqltext

    from app.bot.handlers.alerts import alert_callback
    from app.models.user import User
    from app.services.alerts import create_alert, get_alert
    from app.services.projects import create_project

    async with session_factory() as session:
        victim = User(telegram_user_id=999_556)
        session.add(victim)
        await session.flush()
        project, _ = await create_project(
            session, name="victim-freq.com", admin_chat_id=999_556, owner_user_id=victim.id
        )
        alert = await create_alert(
            session, project_id=project.id, event_name="signup", condition=AlertCondition.every
        )
        await session.commit()
        aid = str(alert.id)
        victim_id = victim.id

    try:
        for data in (f"alert_fq:{aid}", f"alert_fqs:{aid}:n50", f"alert_fqc:{aid}"):
            update, ctx = _tap(data, None)
            await alert_callback(update, ctx)
            update.callback_query.edit_message_reply_markup.assert_not_called()
            reply = update.callback_query.message.reply_text.call_args[0][0]
            assert "not found" in reply.lower()

        async with session_factory() as session:
            reread = await get_alert(session, uuid.UUID(aid))
            assert reread.condition == AlertCondition.every
    finally:
        async with session_factory() as session:
            await session.execute(sqltext("DELETE FROM alerts WHERE id = :i"), {"i": aid})
            await session.execute(
                sqltext("DELETE FROM projects WHERE owner_user_id = :o"), {"o": str(victim_id)}
            )
            await session.execute(sqltext("DELETE FROM users WHERE id = :i"), {"i": str(victim_id)})
            await session.commit()
