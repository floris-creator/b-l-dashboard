"""ORM model for qualified leads derived from events."""

from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin


class Lead(CreatedAtMixin, Base):
    """Represents the outreach readiness of a specific event."""

    __tablename__ = "leads"
    __table_args__ = (UniqueConstraint("event_id", name="uq_leads_event_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    priority: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    lead_temperature: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    days_until_event: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    weeks_until_event: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    recommended_outreach_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_in_outreach_window: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reasoning_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    event: Mapped["Event"] = relationship(back_populates="lead")
