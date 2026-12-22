"""The source audit (reports/audit.py), on the fictional example case and invented notes."""
import pathlib

import pytest

from reports import case as case_mod

EXAMPLE = pathlib.Path(__file__).resolve().parent.parent / "examples" / "case"


@pytest.fixture
def audit(tmp_path, monkeypatch):
    monkeypatch.setenv("PCR_OUT", str(tmp_path))
    monkeypatch.delenv("PCR_NOTES", raising=False)
    case_mod.load(EXAMPLE)
    from reports import audit as a
    monkeypatch.setattr(a, "C", case_mod.load())
    monkeypatch.setattr(a, "SOURCES", tmp_path / "citations.yaml")
    monkeypatch.setattr(a, "SUGGESTED", tmp_path / "citations.suggested.yaml")
    return a


def note(a, did, text, d="2024-03-05"):
    days, months = a.doc_dates(text)
    return {"id": did, "text": text, "norm": a.norm(text), "days": days, "months": months, "date": d, "type": "oncology", "clinic": ""}


def test_dates_in_notes_and_claims(audit):
    days, months = audit.doc_dates("Seen 3/23/24; CT 2024-03-25; follow-up March 5, 2024; plan 11/2024")
    assert {(2024, 3, 23), (2024, 3, 25), (2024, 3, 5)} <= days and (2024, 11) in months
    assert audit.claim_dates("ICU 6/25–6/28/2025, then ~1/2024") == [(2025, 6, 25), (2025, 6, 28), (2024, 1, None)]


def test_statuses(audit):
    docs = {"n1": note(audit, "n1", "Started capecitabine 1000 mg/m2 twice daily on 8/7/2022 per Dr. Okafor.")}
    c = audit.claim("t/1", "Treatments", "Capecitabine", "Capecitabine 1000 mg/m² twice daily (Dr. Okafor)", [("2022-08-07", False)])
    ok = audit.audit_claim(c, {"src": [{"doc": "n1", "quote": "Started capecitabine 1000 mg/m2"}]}, docs, None)
    assert ok["status"] == "grounded" and not ok["missing"]
    c2 = dict(c, text="Capecitabine 1500 mg twice daily (Dr. Okafor)")
    part = audit.audit_claim(c2, {"src": [{"doc": "n1", "quote": "Started capecitabine"}]}, docs, None)
    assert part["status"] == "partial" and part["missing"] == ["1500 mg"]
    acc = audit.audit_claim(c2, {"src": [{"doc": "n1"}], "accept": {"1500 mg": "dose on the pharmacy label"}}, docs, None)
    assert acc["status"] == "grounded" and acc["accepted"]
    bad = audit.audit_claim(c, {"src": [{"doc": "n1", "quote": "Started letrozole"}]}, docs, None)
    assert bad["status"] == "broken"
    assert audit.audit_claim(c, {"src": [{"doc": "zz"}]}, docs, None)["status"] == "broken"
    assert audit.audit_claim(c, None, docs, None)["status"] == "unsourced"
    assert audit.audit_claim(c, {"src": [{"family": "the family, 10/2026"}]}, docs, None)["status"] == "family"


def test_quote_ignores_line_breaks(audit):
    assert audit.norm_find("Plan:\n  continue   gemcitabine", "Plan: continue gemcitabine") == 0


def test_brand_and_generic_names_match(audit):
    docs = {"n1": note(audit, "n1", "Abraxane (nab-paclitaxel) 100 mg/m2 started 3/15/2024")}
    c = audit.claim("t/2", "Treatments", "nab-Paclitaxel", "nab-Paclitaxel (Abraxane)", [("2024-03-15", False)])
    assert audit.audit_claim(c, {"src": [{"doc": "n1"}]}, docs, None)["status"] == "grounded"


def test_example_claims_and_suggestions(audit):
    keys = {c["key"] for c in audit.all_claims()}
    assert {"event/2025-02-11/hosp", "imaging/2023-05-22", "treatments/4/Sacituzumab govitecan", "emergency/lab/CA 27-29"} <= keys
    audit.suggest(log=lambda *a: None)
    import yaml
    s = yaml.safe_load(audit.SUGGESTED.read_text(encoding="utf-8"))
    src = s["emergency/lab/CA 27-29"]["src"][0]
    assert src["doc"] == "ex00000001" and "9/15/2026" in src["quote"]
    out = audit.run(semantic=False, log=lambda *a: None)
    assert sum(r["status"] == "unsourced" for r in out["claims"]) == len(out["claims"])


def test_not_in_the_records_is_checked_by_search(audit):
    docs = {"n1": note(audit, "n1", "Inpatient Code Status: Full Code"), "n2": note(audit, "n2", "No allergies.")}
    c = audit.claim("q/1", "Open questions", "Code status", "Not documented anywhere in the records.")
    wrong = audit.audit_claim(c, {"src": [{"absent": "code status|advance directive"}]}, docs, None)
    assert wrong["status"] == "broken" and "1 notes match" in wrong["problems"][0]
    right = audit.audit_claim(c, {"src": [{"absent": "living will"}]}, docs, None)
    assert right["status"] == "grounded" and right["searches"][0]["hits"] == []


def test_units_written_with_a_space(audit):
    docs = {"n1": note(audit, "n1", "Prednisolone AC | Ophthalmic Drops 1 % 2gtts 1x daily")}
    c = audit.claim("m/1", "Medications", "Prednisolone", "prednisolone acetate 1% eye drops")
    assert audit.audit_claim(c, {"src": [{"doc": "n1"}]}, docs, None)["status"] == "grounded"


def test_a_whole_dose_written_with_a_decimal(audit):
    docs = {"n1": note(audit, "n1", "03/02/2026 | testdrug Injection | intravenously | 640.0 mg")}
    ok = audit.audit_claim(audit.claim("t/1", "Treatments", "Testdrug", "Testdrug 640 mg"), {"src": [{"doc": "n1"}]}, docs, None)
    assert ok["status"] == "grounded"
    part = audit.audit_claim(audit.claim("t/1", "Treatments", "Testdrug", "Testdrug 650 mg"), {"src": [{"doc": "n1"}]}, docs, None)
    assert part["missing"] == ["650 mg"]


def test_angle_brackets_in_notes_are_kept(audit):
    """Regression (2026-10-21): note text was HTML-stripped, deleting everything between a lab range's "<" and a later ">"."""
    text = "Glucose 98 (Normal is <=99)\nIMPLANT: tibial tray, size 5, uncemented\nCreatinine >0.5"
    docs = {"n1": note(audit, "n1", text)}
    docs["n1"]["norm"] = audit.norm(text, markup=False)
    c = audit.claim("i/1", "Implants", "Tray", "Tibial tray, size 5, uncemented")
    assert audit.audit_claim(c, {"src": [{"doc": "n1", "quote": "tibial tray, size 5"}]}, docs, None)["status"] == "grounded"


def test_local_model_trouble_is_named_and_retried(audit, monkeypatch):
    """2026-11-08: during an Ollama update every failure read "not reachable". Errors are now named (status code and
    Ollama's own message, never content), and transient ones are retried before the check is switched off."""
    import io
    import urllib.error
    sem = audit.Semantic()
    monkeypatch.setattr(sem, "RETRY_WAITS", (0, 0))
    monkeypatch.setattr(audit.time, "sleep", lambda s: None)
    replies = []

    def fake_urlopen(req, timeout=None):
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return io.BytesIO(r)
    monkeypatch.setattr(audit.urllib.request, "urlopen", fake_urlopen)
    err = lambda code, msg: urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(('{"error": "%s"}' % msg).encode()))
    replies[:] = [err(503, "loading model"), b'{"message": {"content": "{}"}}']
    assert sem._ask({}) == "{}", "a 503 while the model loads is retried"
    replies[:] = [err(400, "unknown option")]
    assert sem._ask({}) is None and sem.problem == "Ollama answered HTTP 400: unknown option", "a bad request isn't retried"
    replies[:] = [urllib.error.URLError(ConnectionRefusedError("refused"))] * 3
    assert sem._ask({}) is None and sem.problem.startswith("Ollama not reachable at http://localhost:11434")


def test_number_dense_evidence_fits_the_model_context(audit):
    """Regression (2026-11-15): the local model's tokenizer splits numbers into digits, so a lab table or marker
    spreadsheet within the character budget overflowed the 8,192-token context; Ollama cut the prompt and the answer
    came back unreadable. The evidence is now sized in estimated tokens, with room for the answer; prose is unchanged."""
    rows = "\n".join(f"2025-{m:02}-{d:02} | {40 + m + d / 10:.1f} | 0.5 | 32.4" for m in range(1, 13) for d in range(1, 29))
    docs = {f"n{i}": note(audit, f"n{i}", f"MARKER HISTORY\n{rows}") for i in range(4)}
    c = audit.claim("x/1", "Open questions", "Marker", "The marker rose from 41.1 on 1/1/2025 to 64.8 on 12/28/2025.")
    srcs = [{"doc": f"n{i}", "quote": "2025-01-01 | 41.1"} for i in range(4)]
    ev = audit.evidence(c, docs, srcs, audit.atoms(c))
    prompt = audit.SEM_PROMPT.format(claim=c["text"], evidence=ev)
    assert audit.est_tokens(prompt) <= audit.CTX - audit.ANSWER
    assert len(ev) < audit.TOTAL_BUDGET
    prose = {"p": note(audit, "p", "The patient was seen in clinic today and is doing well. " * 20)}
    c2 = audit.claim("x/2", "Narrative", "Visit", "She was seen in clinic and is doing well.")
    assert audit.evidence(c2, prose, [{"doc": "p", "quote": "doing well"}], audit.atoms(c2)) == \
        audit._evidence(c2, prose, [{"doc": "p", "quote": "doing well"}], audit.atoms(c2), (), audit.NOTE_BUDGET, audit.TOTAL_BUDGET)


def test_evidence_keeps_the_quoted_passages_first(audit):
    """Regression (2026-11-29): windows were taken in the note's order and then cut to the budget, so matches near the
    top (a running history, a spreadsheet's newest rows) crowded out the quoted passage further down, and the model
    judged a statement without it. Quoted passages now come first, and a note cited twice is shown once."""
    rows = "\n".join(f"20{y:02}-{m:02}-15 | {20 + (y * 7 + m) % 30}.5 | 0.5 | 32.4" for y in range(25, 15, -1) for m in range(12, 0, -1))
    history = "Running history: anastrozole 2011, exemestane 2013, everolimus 2014, marker 2013 rising. " * 60
    docs = {"s": note(audit, "s", f"Date | Marker\n{rows}"),
            "h": note(audit, "h", f"{history}\nPlan: Zelbrovant 500 mg twice daily initiated 3/14/2017 for progression.")}
    c = audit.claim("x/3", "Narrative", "M9", "Zelbrovant 500 mg twice daily from 3/14/2017; marker 2017 rows rose from 27.5 to 30.5.")
    srcs = [{"doc": "h", "quote": "Zelbrovant 500 mg twice daily initiated 3/14/2017"},
            {"doc": "s", "quote": "2017-08-15 | 27.5"}, {"doc": "s", "quote": "2017-11-15 | 30.5"}]
    for s in srcs:
        assert audit.norm_find(docs[s["doc"]]["text"], s["quote"]) is not None
    ev = audit.evidence(c, docs, srcs, audit.atoms(c))
    for s in srcs:
        assert audit.norm_find(ev, s["quote"]) is not None, s["quote"]
    assert ev.count("[note s,") == 1


def test_a_larger_context_grows_the_evidence_budgets(audit, monkeypatch):
    """2026-11-29: the audit's context window is a setting (`[llm] audit_num_ctx`); the evidence budgets grow with it,
    and a prompt still fits the window."""
    for name in ("CTX", "NOTE_BUDGET", "TOTAL_BUDGET"):
        monkeypatch.setattr(audit, name, getattr(audit, name))
    audit.set_context(4096)
    assert (audit.CTX, audit.NOTE_BUDGET, audit.TOTAL_BUDGET) == (8192, 4500, 13000), "never below the default"
    audit.set_context(16384)
    assert audit.CTX == 16384 and audit.TOTAL_BUDGET > 2 * 13000 and audit.NOTE_BUDGET > 2 * 4500
    rows = "\n".join(f"2025-{m:02}-{d:02} | {40 + m + d / 10:.1f} | 0.5 | 32.4" for m in range(1, 13) for d in range(1, 29))
    docs = {f"n{i}": note(audit, f"n{i}", f"MARKER HISTORY\n{rows}") for i in range(4)}
    c = audit.claim("x/4", "Open questions", "Marker", "The marker rose from 41.1 on 1/1/2025 to 64.8 on 12/28/2025.")
    ev = audit.evidence(c, docs, [{"doc": f"n{i}", "quote": "2025-01-01 | 41.1"} for i in range(4)], audit.atoms(c))
    assert audit.est_tokens(audit.SEM_PROMPT.format(claim=c["text"], evidence=ev)) <= audit.CTX - audit.ANSWER


def test_the_models_fact_list_is_capped_and_deduplicated(audit):
    """Regression (2026-11-29): the model sometimes repeated one fact until its answer was cut off, so the JSON could
    not be read. The answer schema now caps the list (about two facts per clause), a fact listed twice counts once, and
    an answer cached as unreadable under the older schema is asked again."""
    short = audit.max_facts("PET: normal.")
    long = audit.max_facts("Stem 12 mm (left knee), 50 mm extension, 28 mm head, 32 mm liner (Acme, catalog not recorded). Revised 6/2019")
    assert 8 <= short < long <= 20
    assert audit.schema("PET: normal.")["properties"]["facts"]["maxItems"] == short
    assert "maxItems" not in audit.SEM_SCHEMA["properties"]["facts"]
    v = audit.verdict({"facts": [{"fact": "50 mm extension", "supported": True}] + [{"fact": "Revised 6/2019.", "supported": False}] * 9})
    assert (v["verdict"], v["facts"], v["supported"]) == ("partial", 2, 1)


def test_unreadable_answers_from_an_older_schema_are_asked_again(audit, monkeypatch):
    import json
    sem = audit.Semantic()
    c = audit.claim("x/5", "Implants", "Stem", "Stem 12 mm.")
    asked = []
    monkeypatch.setattr(sem, "_ask", lambda body: asked.append(body) or '{"facts": [{"fact": "Stem 12 mm", "supported": true, "evidence": "12 mm"}]}')
    import hashlib
    key = hashlib.sha256(f"{sem.model}|{audit.SEM_PROMPT.format(claim=c['text'], evidence='ev')}".encode()).hexdigest()[:24]
    (sem.cache / f"{key}.json").write_text(json.dumps({"unreadable": True}), encoding="utf-8")
    assert sem.check(c, "ev")["verdict"] == "supported" and len(asked) == 1
    assert asked[0]["format"]["properties"]["facts"]["maxItems"] == audit.max_facts(c["text"])
    (sem.cache / f"{key}.json").write_text(json.dumps({"unreadable": True, "schema": audit.SCHEMA_V}), encoding="utf-8")
    assert sem.check(c, "ev")["verdict"] == "unreadable" and len(asked) == 1, "unreadable under the current schema: not re-asked"


def test_evidence_is_the_same_on_every_run():
    """Regression (2026-11-29): the evidence's search words came from sets, whose order changes with each run's hash
    seed, so a long note's passages (and the prompt, and the cache key) changed between runs: ~20 fresh checks per run
    and verdicts that drifted. The words are now sorted fully (and the drug and test names, TERMS: checked on the real
    case, identical prompts under four hash seeds)."""
    import os
    import subprocess
    import sys
    code = """
import pathlib, sys
from reports import case as cm
cm.load(pathlib.Path('examples/case'))
from reports import audit as a
ws = ['wor' + x + y + 'k' for x in 'bcdfghjklm' for y in 'aeiou'] + ['gemcitabine', 'capecitabine', 'fulvestrant', 'palbociclib', 'letrozole', 'exemestane']
text = 'Filler sentence. ' + ''.join(w + ' ' + 'Seen in clinic today. ' * 30 for w in ws)
d = a.doc_dates(text)
docs = {'n': {'id': 'n', 'text': text, 'norm': a.norm(text), 'days': d[0], 'months': d[1], 'date': '', 'type': '', 'clinic': ''}}
c = a.claim('x', 'N', 'L', ' '.join(ws[::2]))
sys.stdout.write(a._evidence(c, docs, [{'doc': 'n', 'quote': 'Filler sentence'}], a.atoms(c), (), 3000, 3000))
"""
    root = pathlib.Path(__file__).resolve().parent.parent
    outs = {subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": seed, "PCR_OUT": str(root / "examples")}).stdout
            for seed in ("1", "2", "3", "4")}
    assert len(outs) == 1 and next(iter(outs))
