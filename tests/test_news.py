"""Treatment news: repeats are refused, updates are allowed, the page prints every link. All content is invented."""
import copy

import pytest

from reports import news

ISSUE = {"date": "2030-01-06", "summary": ["One thing."], "sections": [{"title": "New", "items": [
    {"id": "drug-a", "title": "Drug A <new>", "status": "approved", "what": "It was approved.", "why": "May fit.",
     "refs": [{"title": "Approval & label", "source": "Agency", "date": "1/2/2030", "kind": "fda", "url": "https://www.example.org/a/?utm_source=x&id=7"}]}]}]}


def later(**changes):
    i = copy.deepcopy(ISSUE)
    i["date"] = "2030-01-13"
    i["sections"][0]["items"][0].update(changes)
    return i


@pytest.fixture
def log():
    return news.record(ISSUE, {"items": {}, "references": {}})


def test_same_page_has_one_key():
    a, b = ({"url": u} for u in ("https://www.example.org/A/?utm_source=x&id=7#top", "http://example.org/a?id=7"))
    assert news.ref_key(a) == news.ref_key(b) != news.ref_key({"url": "https://example.org/a?id=8"})
    assert news.ref_key({"id": "D-1", "url": "https://example.org/a"}) != news.ref_key({"id": "D-2", "url": "https://example.org/a"})


def test_repeats_are_refused(log):
    assert any("already reported" in p for p in news.problems(later(), log))
    assert any("reference already used" in p for p in news.problems(later(id="drug-b"), log))


def test_update_may_reuse_its_own_reference_only(log):
    assert news.problems(later(update="Survival improved."), log) == []
    assert any("not been reported" in p for p in news.problems(later(id="drug-b", update="x"), log))


def test_rebuilding_an_issue_is_not_a_repeat(log):
    assert news.problems(ISSUE, log) == []
    assert news.record(ISSUE, log) == log


def test_update_keeps_the_history_and_first_use(log):
    new = news.record(later(update="Survival improved."), log)
    assert [h["issue"] for h in new["items"]["drug-a"]["history"]] == ["2030-01-06", "2030-01-13"]
    assert {v["issue"] for v in new["references"].values()} == {"2030-01-06"}


def test_missing_fields_and_bad_links_are_named():
    bad = copy.deepcopy(ISSUE)
    it = bad["sections"][0]["items"][0]
    it.update(why="", status="maybe")
    it["refs"][0]["url"] = "example"
    text = " ".join(news.problems(bad, {"items": {}, "references": {}}))
    assert "why missing" in text and "unknown status" in text and "not a web link" in text


def test_page_links_every_reference_and_escapes():
    page = news.render(later(update="Survival improved."))
    assert page.count('href="https://www.example.org/a/?utm_source=x&amp;id=7"') == 2   # the mark in the text and the list
    assert "Drug A &lt;new&gt;" in page and "What changed:" in page and "January 13, 2030" in page


def test_recall_service_answers_none_with_404(monkeypatch):
    def none(url):
        raise news.urllib.error.HTTPError(url, 404, "none", {}, None)
    monkeypatch.setattr(news, "get", none)
    assert list(news.scan_recalls(["drug a"], news.date(2030, 1, 1))) == []


def test_example_issues_are_valid_in_order():
    """The fictional issues pass the same checks as real ones, and the later one updates the earlier."""
    import yaml
    from reports import case
    log, files = {"items": {}, "references": {}}, sorted((case.ROOT / "examples/news/issues").glob("*.yaml"))
    assert len(files) >= 2
    for f in files:
        issue = yaml.safe_load(f.read_text(encoding="utf-8"))
        assert news.problems(issue, log) == []
        log = news.record(issue, log)
    assert any(len(v["history"]) > 1 for v in log["items"].values())
