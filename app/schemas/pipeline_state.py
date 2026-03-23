"""State model for the controlled multi-agent workflow."""

from pydantic import BaseModel, Field


class PipelineState(BaseModel):
    """Represents the evolving state of the event outreach workflow."""

    company_context: dict = Field(default_factory=dict)
    niche_context: dict = Field(default_factory=dict)
    timing_strategy: dict = Field(default_factory=dict)
    raw_leads: list = Field(default_factory=list)
    raw_events: list = Field(default_factory=list)
    discovered_entities: list = Field(default_factory=list)
    normalized_events: list = Field(default_factory=list)
    researched_entities: list = Field(default_factory=list)
    qualified_events: list = Field(default_factory=list)
    leads: list = Field(default_factory=list)
    contact_candidates: list = Field(default_factory=list)
    selected_contacts: list = Field(default_factory=list)
    outreach_drafts: list = Field(default_factory=list)
    validation_reports: list = Field(default_factory=list)
    exports: list = Field(default_factory=list)
    sending_logs: list = Field(default_factory=list)
    reply_logs: list = Field(default_factory=list)
    learning_signals: list = Field(default_factory=list)
    current_lead_index: int = 0
    current_agent: str = "supervisor"
    next_agent: str = "event_discovery"
    retry_counts: dict = Field(default_factory=dict)
    max_retries: int = 1
    workflow_status: str = "pending"
