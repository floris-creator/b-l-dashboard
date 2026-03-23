"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings."""

    app_name: str = Field(default="Event Outreach Intelligence Platform", alias="APP_NAME")
    app_mode: str = Field(default="demo", alias="APP_MODE")
    app_env: str = Field(default="local", alias="APP_ENV")
    app_debug: bool = Field(default=True, alias="APP_DEBUG")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    database_url: str = Field(default="sqlite:///./data/event_outreach.db", alias="DATABASE_URL")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    export_dir: Path = Field(default=Path("./data/exports"), alias="EXPORT_DIR")
    discovery_lookahead_days: int = Field(default=270, alias="DISCOVERY_LOOKAHEAD_DAYS")
    default_lead_batch_size: int = Field(default=25, alias="DEFAULT_LEAD_BATCH_SIZE")
    outreach_lead_weeks: int = Field(default=6, alias="OUTREACH_LEAD_WEEKS")
    outreach_window_min_weeks: int = Field(default=4, alias="OUTREACH_WINDOW_MIN_WEEKS")
    outreach_window_max_weeks: int = Field(default=8, alias="OUTREACH_WINDOW_MAX_WEEKS")
    event_refresh_days: int = Field(default=7, alias="EVENT_REFRESH_DAYS")
    contact_refresh_days: int = Field(default=14, alias="CONTACT_REFRESH_DAYS")
    export_interval_days: int = Field(default=7, alias="EXPORT_INTERVAL_DAYS")
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-5-mini", alias="OPENAI_MODEL")
    enable_live_llm: bool = Field(default=False, alias="ENABLE_LIVE_LLM")
    google_maps_enabled: bool = Field(default=False, alias="GOOGLE_MAPS_ENABLED")
    google_maps_api_key: Optional[str] = Field(default=None, alias="GOOGLE_MAPS_API_KEY")
    bl_base_location: str = Field(default="Amersfoort, Nederland", alias="BL_BASE_LOCATION")
    bl_base_latitude: Optional[float] = Field(default=None, alias="BL_BASE_LATITUDE")
    bl_base_longitude: Optional[float] = Field(default=None, alias="BL_BASE_LONGITUDE")
    google_places_search_radius_meters: int = Field(default=50000, alias="GOOGLE_PLACES_SEARCH_RADIUS_METERS")
    google_places_max_results_per_query: int = Field(default=20, alias="GOOGLE_PLACES_MAX_RESULTS_PER_QUERY")
    gmail_enabled: bool = Field(default=False, alias="GMAIL_ENABLED")
    gmail_auto_send: bool = Field(default=False, alias="GMAIL_AUTO_SEND")
    gmail_track_replies: bool = Field(default=False, alias="GMAIL_TRACK_REPLIES")
    gmail_address: Optional[str] = Field(default=None, alias="GMAIL_ADDRESS")
    gmail_app_password: Optional[str] = Field(default=None, alias="GMAIL_APP_PASSWORD")
    gmail_from_name: str = Field(default="B&L Productions", alias="GMAIL_FROM_NAME")
    gmail_daily_cap: int = Field(default=20, alias="GMAIL_DAILY_CAP")
    gmail_smtp_host: str = Field(default="smtp.gmail.com", alias="GMAIL_SMTP_HOST")
    gmail_smtp_port: int = Field(default=465, alias="GMAIL_SMTP_PORT")
    gmail_imap_host: str = Field(default="imap.gmail.com", alias="GMAIL_IMAP_HOST")
    gmail_imap_port: int = Field(default=993, alias="GMAIL_IMAP_PORT")
    gmail_test_connections: bool = Field(default=False, alias="GMAIL_TEST_CONNECTIONS")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True,
        extra="ignore",
    )

    @property
    def outreach_window_min(self) -> int:
        """Backward-compatible alias for the minimum outreach window."""
        return self.outreach_window_min_weeks

    @property
    def outreach_window_max(self) -> int:
        """Backward-compatible alias for the maximum outreach window."""
        return self.outreach_window_max_weeks


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings object."""
    return Settings()
