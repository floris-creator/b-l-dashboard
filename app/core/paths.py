"""Project path helpers that keep scripts robust across working directories."""

from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEMO_SOURCES_DIR = DATA_DIR / "demo_sources"
EXPORTS_DIR = DATA_DIR / "exports"
HANDOVER_DIR = EXPORTS_DIR / "handover"
DEMO_EVENTS_PATH = DATA_DIR / "demo_events.json"
REVIEW_QUEUE_PATH = DATA_DIR / "review_queue.json"
FEEDBACK_QUEUE_PATH = DATA_DIR / "feedback_queue.json"
DISCOVERY_REPORT_PATH = EXPORTS_DIR / "discovery_source_report_live.json"
LLM_FALLBACK_LOG_PATH = EXPORTS_DIR / "live_llm_fallback_log.jsonl"
