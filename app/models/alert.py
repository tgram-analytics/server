"""SQLAlchemy ORM model for the alerts table."""

import json
import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AlertCondition(StrEnum):
    every = "every"
    every_n = "every_n"
    threshold = "threshold"


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        sa.UUID(as_uuid=True),
        sa.ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_name: Mapped[str] = mapped_column(sa.Text, nullable=False)
    condition: Mapped[AlertCondition] = mapped_column(
        sa.Enum(AlertCondition, name="alert_condition"),
        nullable=False,
    )
    # Required for every_n and threshold conditions; NULL for 'every'.
    threshold_n: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    # Running count since last trigger — used by every_n.
    counter: Mapped[int] = mapped_column(
        sa.Integer,
        nullable=False,
        server_default=sa.text("0"),
    )
    # Optional property filter: when ``filter_property`` is set, only events
    # whose ``properties[filter_property]`` equals ``filter_value`` count
    # toward this alert (``filter_negate`` flips it to "does not equal").
    filter_property: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    filter_value: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    filter_negate: Mapped[bool] = mapped_column(
        sa.Boolean,
        nullable=False,
        default=False,
        server_default=sa.false(),
    )
    is_active: Mapped[bool] = mapped_column(
        sa.Boolean,
        nullable=False,
        server_default=sa.text("true"),
    )
    muted_until: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        nullable=False,
    )


def _prop_as_text(value: Any) -> str:
    """Render a property value as text, the same way Postgres ``->>`` does."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def alert_filter_matches(alert: Alert, properties: dict[str, Any] | None) -> bool:
    """Return True if *properties* pass the alert's property filter.

    An alert with no ``filter_property`` matches every event. Otherwise the
    event matches when ``properties[filter_property]`` (compared as text)
    equals ``filter_value``; ``filter_negate`` inverts that, so an event that
    lacks the property matches a negated filter.
    """
    if not alert.filter_property:
        return True
    props = properties or {}
    present = alert.filter_property in props and props[alert.filter_property] is not None
    equal = present and _prop_as_text(props[alert.filter_property]) == (alert.filter_value or "")
    return not equal if alert.filter_negate else equal


def format_alert_filter(alert: Alert) -> str:
    """Human-readable ``key=value`` / ``key!=value``, or ``""`` when unfiltered."""
    if not alert.filter_property:
        return ""
    op = "!=" if alert.filter_negate else "="
    return f"{alert.filter_property}{op}{alert.filter_value or ''}"


MAX_FILTER_KEY_LEN = 100
MAX_FILTER_VALUE_LEN = 200


def parse_property_filter(spec: str) -> tuple[str, str, bool]:
    """Parse ``key=value`` or ``key!=value`` into ``(key, value, negate)``.

    Splits on the first ``=``; a ``!`` right before it means "not equal".
    The key is stripped, the value is kept as given. Raises ``ValueError``
    on an empty or too-long key, a too-long value, or a spec with no ``=``.
    """
    key, sep, value = spec.partition("=")
    negate = key.endswith("!")
    if negate:
        key = key[:-1]
    key = key.strip()
    if not sep or not key:
        raise ValueError("property_filter must look like 'key=value' or 'key!=value'")
    if len(key) > MAX_FILTER_KEY_LEN or len(value) > MAX_FILTER_VALUE_LEN:
        raise ValueError(
            f"property_filter key must be <= {MAX_FILTER_KEY_LEN} chars "
            f"and value <= {MAX_FILTER_VALUE_LEN} chars"
        )
    return key, value, negate
