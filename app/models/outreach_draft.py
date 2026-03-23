"""ORM model for generated outreach drafts."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin


class OutreachDraft(CreatedAtMixin, Base):
    """Stores a generated outreach message for a channel and contact."""

    __tablename__ = "outreach_drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("contact_candidates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    channel: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    subject: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    personalization_points: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    workflow_status: Mapped[str] = mapped_column(String(50), default="Niet verstuurd", nullable=False, index=True)

    event: Mapped["Event"] = relationship(back_populates="outreach_drafts")
    contact: Mapped[Optional["ContactCandidate"]] = relationship(back_populates="outreach_drafts")
