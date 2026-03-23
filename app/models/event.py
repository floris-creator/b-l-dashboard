"""ORM model for discovered events."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class Event(TimestampMixin, Base):
    """Represents an event that may become an outreach opportunity."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 6), nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 6), nullable=True)
    distance_km: Mapped[Optional[float]] = mapped_column(Numeric(10, 1), nullable=True)
    proximity_label: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    organizer_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    organizer_website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    estimated_attendance: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ticket_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    has_sponsors: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_previous_video: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    marketing_signal: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    estimated_budget_tier: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    workflow_status: Mapped[str] = mapped_column(String(50), default="Nieuw", nullable=False, index=True)

    lead: Mapped[Optional["Lead"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        uselist=False,
    )
    contact_candidates: Mapped[list["ContactCandidate"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
    outreach_drafts: Mapped[list["OutreachDraft"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )
