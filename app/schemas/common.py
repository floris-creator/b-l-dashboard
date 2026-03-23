"""Common schema primitives."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Shared base for schemas created from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class TimestampReadMixin(ORMModel):
    """Shared timestamp fields returned from the database."""

    created_at: datetime
    updated_at: datetime


class CreatedAtReadMixin(ORMModel):
    """Shared created-at field returned from the database."""

    created_at: datetime
