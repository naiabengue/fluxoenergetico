"""Valores que não podem estar no repositório público: vêm de segredos (decisão do proprietário, 23/12/2026)."""
from pathlib import Path

import pytest
import yaml

from fluxo import cli
from fluxo.config import load_config, require_exclusions

ROOT = Path(__file__).resolve().parents[1]


def test_values_come_from_the_environment(project, monkeypatch):
    monkeypatch.setenv("EXCLUDED_KEYWORDS", " Um ; Dois Termos;\nTrês;")
    monkeypatch.setenv("REVIEW_EMAIL_CC", "a@x.pt, b@x.pt")
    ed = load_config(project).editorial
    assert ed["excluded_keywords"] == ["Um", "Dois Termos", "Três"]
    assert ed["policy"]["review_email_cc"] == ["a@x.pt", "b@x.pt"]


def test_the_public_file_carries_neither():
    ed = yaml.safe_load((ROOT / "config" / "editorial.yaml").read_text(encoding="utf-8"))
    assert ed["excluded_keywords"] == [] and ed["policy"]["review_email_cc"] == []


@pytest.mark.parametrize("argv", [["daily"], ["notify-suggestions", "--out", "x.json"],
                                  ["choose", "--day", "2026-12-23", "--n", "1"]])
def test_news_commands_stop_without_the_exclusion_list(project, monkeypatch, argv):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("EXCLUDED_KEYWORDS", "")
    with pytest.raises(SystemExit, match="EXCLUDED_KEYWORDS"):
        cli.main([*argv, "--root", str(project)])


def test_the_guard_accepts_a_configured_list(project, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    require_exclusions(load_config(project))


def test_every_workflow_that_needs_a_secret_receives_it():
    wf = ROOT / ".github" / "workflows"
    for path in wf.glob("*.yml"):
        for job in yaml.safe_load(path.read_text(encoding="utf-8")).get("jobs", {}).values():
            for step in job.get("steps", []):
                run, env = step.get("run", ""), step.get("env", {})
                if any(f"fluxo {c} " in run for c in ("daily", "notify-suggestions", "choose")):
                    assert "EXCLUDED_KEYWORDS" in env, f"{path.name}: {step.get('name')}"
                if "fluxo send-email" in run:
                    assert "REVIEW_EMAIL_CC" in env, f"{path.name}: {step.get('name')}"
