"""Shared abstractions for workflow agents."""

from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel, Field

from app.core.logging import get_logger
from app.schemas.pipeline_state import PipelineState


class AgentOutput(BaseModel):
    """Structured output returned by every workflow agent."""

    agent_name: str
    status: str = "completed"
    state: PipelineState
    metadata: dict[str, object] = Field(default_factory=dict)


class BaseAgent(ABC):
    """Base class for stateful workflow agents."""

    name: str

    def __init__(self) -> None:
        self.logger = get_logger(self.__class__.__name__)

    @abstractmethod
    def run(self, state: PipelineState) -> AgentOutput:
        """Process and return updated pipeline state."""
