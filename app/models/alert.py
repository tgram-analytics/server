"""SQLAlchemy ORM model for the alerts table."""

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
    """Render a property value the way a filter compares it (as text)."""
    if isinstance(value, bool):
        return "true" if value else "false"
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


def parse_property_filter(spec: str) -> tuple[str, str, bool]:
    """Parse ``key=value`` or ``key!=value`` into ``(key, value, negate)``.

    Raises ``ValueError`` on an empty key or a spec with no ``=``.
    """
    negate = "!=" in spec
    key, sep, value = spec.partition("!=" if negate else "=")
    key = key.strip()
    value = value.strip()
    if not sep or not key:
        raise ValueError("property_filter must look like 'key=value' or 'key!=value'")
    return key, value, negate
