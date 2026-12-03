"""Ligações entre workflows, Apps Script e código (03/12/2026)."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"


def _wf(name):
    text = (WF / name).read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    return text, data, data.get(True) or data.get("on")        # «on:» lido pelo YAML como True


def test_escolher_run_name_matches_apps_script():
    text, data, on = _wf("escolher.yml")
    assert "escolher {0} #{1}" in data["run-name"]
    gs = (ROOT / "apps-script" / "relogio.gs").read_text(encoding="utf-8")
    assert "'escolher ' + d + ' #' + n" in gs and "escolher.yml" in gs
    assert set(on["workflow_dispatch"]["inputs"]) == {"dia", "n", "token", "reserva"}


def test_no_shared_pipeline_concurrency_for_choices_and_instagram():
    for name in ("escolher.yml", "instagram.yml", "aprovar.yml"):
        _, data, _ = _wf(name)
        assert (data.get("concurrency") or {}).get("group") != "pipeline", name


def test_email_saves_headlines_before_sending():
    text, data, _ = _wf("email-revisao.yml")
    steps = data["jobs"]["avisar"]["steps"]
    runs = [s.get("run", "") for s in steps]
    i_prep = next(i for i, r in enumerate(runs) if "notify-suggestions --out" in r)
    i_save = next(i for i, r in enumerate(runs) if "data/sugestoes" in r)
    i_send = next(i for i, r in enumerate(runs) if "send-email" in r)
    assert i_prep < i_save < i_send


def test_approval_and_choice_call_instagram_with_the_slugs():
    _, apr, _ = _wf("aprovar.yml")
    job = apr["jobs"]["publicar"]
    assert job["uses"] == "./.github/workflows/instagram.yml" and job["secrets"] == "inherit"
    assert job["with"] == {"slugs": "${{ needs.decidir.outputs.slugs }}", "publicar_site": True}
    _, esc, _ = _wf("escolher.yml")
    assert esc["jobs"]["publicar"]["with"]["slugs"] == "${{ needs.redigir.outputs.slug }}"
    assert esc["jobs"]["publicar"]["if"] == "needs.redigir.outputs.result == 'publicar'"
    _, ig, on = _wf("instagram.yml")
    assert "slugs" in on["workflow_call"]["inputs"] and "publicar_site" in on["workflow_call"]["inputs"]
    prep = "\n".join(s.get("run", "") for s in ig["jobs"]["preparar"]["steps"])
    assert prep.index("article-image") < prep.index('instagram --slug')      # imagem do tema antes do carrossel
