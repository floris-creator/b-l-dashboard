"""Integration tests for the local demo-mode pipeline."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.core.config import get_settings
from scripts import run_pipeline


def test_demo_pipeline_exports_weekly_leads_csv(
    capsys,
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Run the demo pipeline and verify the required CSV export is created."""
    monkeypatch.setenv("APP_MODE", "demo")
    monkeypatch.setenv("EXPORT_DIR", str(tmp_path))
    get_settings.cache_clear()

    try:
        run_pipeline.main()
    finally:
        get_settings.cache_clear()

    captured = capsys.readouterr()
    assert "Research Agent uitvoeren" in captured.out
    assert "Event Discovery Agent uitvoeren" in captured.out
    assert "Event Qualification Agent uitvoeren" in captured.out
    assert "Contact Intelligence Agent uitvoeren" in captured.out
    assert "Outreach Strategy Agent uitvoeren" in captured.out
    assert "Outreach Copy Agent uitvoeren" in captured.out
    assert "QA Agent uitvoeren" in captured.out
    assert "Export voltooid" in captured.out

    csv_path = tmp_path / "weekly_leads.csv"
    assert csv_path.exists()

    dataframe = pd.read_csv(csv_path)
    assert len(dataframe.index) >= 5
    assert "Naam" in dataframe.columns
    assert "Lead type" in dataframe.columns
    assert "Niche" in dataframe.columns
    assert "Prioriteit" in dataframe.columns
    assert "Service fit" in dataframe.columns
    assert "Draft email subject" in dataframe.columns
