"""Treatment news: a short, printable digest of published results, approvals and safety notices, with clickable references.

    python -m reports.news scan [--days N]     what the official services published since the last issue (titles only)
    python -m reports.news known               everything already reported, with its status when last reported
    python -m reports.news check ISSUE.yaml    validate an issue: fields, links, repeats
    python -m reports.news build ISSUE.yaml    check it, print the PDF, then record its references

Lives in <analysis>/research_news/: topics.yaml (what to look for), issues/<date>.yaml (the content of each issue),
references.json (the log that prevents repeats) and the PDFs. The engine holds no patient facts. Only the generic terms in
topics.yaml are ever sent to a website; see docs/treatment-news.md."""
import argparse
import html
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

import yaml

from . import common

e = html.escape
MAX_PAGES = 2
STATUSES = {"approved": "FDA approved", "near": "Near approval", "results": "Trial results", "negative": "Did not work",
            "safety": "Safety notice", "guidance": "Guidance", "explainer": "Explainer"}
KINDS = {"fda", "trial", "journal", "conference", "news", "video", "audio", "recall", "guideline"}
AGENT = {"User-Agent": "Mozilla/5.0 (research digest)"}


def folder():
    d = common.out_dir() / "research_news"
    (d / "issues").mkdir(parents=True, exist_ok=True)
    return d


# ---- the log of what has been reported ------------------------------------------------------------------------------

def load_log(d):
    p = d / "references.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"items": {}, "references": {}}


def save_log(d, log):
    tmp = d / "references.json.tmp"
    tmp.write_text(json.dumps(log, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(d / "references.json")


def ref_key(ref):
    """One key per source, however its link is written. A source without its own page (a recall) is known by its id."""
    if ref.get("id"):
        return "id:" + str(ref["id"]).strip().lower()
    u = urllib.parse.urlsplit(str(ref.get("url", "")).strip())
    host = re.sub(r"^(www|m)\.", "", u.netloc.lower())
    query = [(k, v) for k, v in urllib.parse.parse_qsl(u.query) if not re.match(r"utm_|fbclid|gclid|ref$|source$", k, re.I)]
    return host + urllib.parse.unquote(u.path).rstrip("/").lower() + ("?" + urllib.parse.urlencode(sorted(query)) if query else "")


def without_issue(log, issue_date):
    """The log as it stood without one issue, so that an issue can be corrected and rebuilt."""
    items = {}
    for k, v in log["items"].items():
        history = [h for h in v["history"] if h["issue"] != issue_date]
        if history:
            items[k] = {"history": history}
    return {"items": items, "references": {k: v for k, v in log["references"].items() if v["issue"] != issue_date}}


def items_of(issue):
    return [it for s in issue.get("sections") or [] for it in s.get("items") or []]


def problems(issue, log):
    """Why an issue can't be printed: missing fields, unusable links, or something already reported without an update."""
    out = []
    day = str(issue.get("date", ""))
    try:
        date.fromisoformat(day)
    except ValueError:
        return [f"date: needs YYYY-MM-DD, got {day!r}"]
    if not issue.get("summary"):
        out.append("summary: missing")
    log, seen_ids, seen_refs = without_issue(log, day), set(), {}
    for it in items_of(issue):
        iid = it.get("id") or "(no id)"
        out += [f"{iid}: {f} missing" for f in ("id", "title", "status", "what", "why", "refs") if not it.get(f)]
        if it.get("status") and it["status"] not in STATUSES:
            out.append(f"{iid}: unknown status {it['status']!r} (use {', '.join(STATUSES)})")
        if iid in seen_ids:
            out.append(f"{iid}: used twice in this issue")
        seen_ids.add(iid)
        before = log["items"].get(iid)
        if before and not it.get("update"):
            out.append(f"{iid}: already reported {before['history'][-1]['issue']}; drop it, or say what changed in `update:`")
        if it.get("update") and not before:
            out.append(f"{iid}: marked as an update, but it has not been reported before")
        for r in it.get("refs") or []:
            k = ref_key(r)
            out += [f"{iid}: reference {f} missing" for f in ("title", "source", "url", "date", "kind") if not r.get(f)]
            if not re.match(r"https?://[^/\s]+\.[^/\s]+", str(r.get("url", ""))):
                out.append(f"{iid}: not a web link: {r.get('url')!r}")
            if r.get("kind") and r["kind"] not in KINDS:
                out.append(f"{iid}: unknown reference kind {r['kind']!r} (use {', '.join(sorted(KINDS))})")
            old = log["references"].get(k)
            if old and not (it.get("update") and old["item"] == iid):
                out.append(f"{iid}: reference already used {old['issue']} ({old['item']}): {k}")
            if k in seen_refs:
                out.append(f"{iid}: same reference as {seen_refs[k]}: {k}")
            seen_refs[k] = iid
    return out


def record(issue, log):
    day = str(issue["date"])
    log = without_issue(log, day)
    for it in items_of(issue):
        entry = log["items"].setdefault(it["id"], {"history": []})
        entry["history"].append({"issue": day, "title": it["title"], "status": it["status"], "state": it.get("update") or it["what"],
                                 "watch": it.get("watch", "")})
        entry["history"].sort(key=lambda h: h["issue"])
        for r in it["refs"]:
            log["references"].setdefault(ref_key(r), {"issue": day, "item": it["id"], "title": r["title"], "url": r["url"]})
    return log


def check_link(url):
    """'' if the page answers, else why not. Sites that refuse automated readers still count as present."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=25):
            return ""
    except urllib.error.HTTPError as err:
        return f"HTTP {err.code}" if err.code in (404, 410) else ""
    except Exception as err:
        return type(err).__name__


# ---- the printed page -----------------------------------------------------------------------------------------------

CSS = """
@page { size: Letter; margin: 11mm 13mm 11mm; }
* { box-sizing: border-box; }
body { margin: 0; font: 9.3pt/1.36 'Segoe UI', system-ui, sans-serif; color: #1d1d1b; }
a { color: #1a5490; text-decoration: none; }
h1 { font-size: 17pt; margin: 0; line-height: 1.15; } .sub { color: #5c5c58; font-size: 8.6pt; margin: .6mm 0 2.4mm; }
.lead { background: #f1f5f9; border-left: 1mm solid #1a5490; padding: 2mm 3mm; margin: 0 0 2.6mm; break-inside: avoid; }
.lead b.t { display: block; margin-bottom: .6mm; } .lead ul { margin: 0; padding-left: 4.2mm; } .lead li { margin: .4mm 0; }
h2 { font-size: 11pt; margin: 3mm 0 1.2mm; padding-bottom: .5mm; border-bottom: .3mm solid #c9c9c4; break-after: avoid; }
.item { break-inside: avoid; margin: 0 0 2.1mm; } .item p { margin: .3mm 0; }
.item .t { font-weight: 700; font-size: 9.7pt; } .why { color: #33332f; } .why b { color: #1a5490; }
.tag { display: inline-block; font-size: 7pt; font-weight: 700; padding: .1mm 1.5mm; border-radius: 1mm; border: .25mm solid; margin-right: 1.3mm; vertical-align: .25mm; }
.approved { color: #1c6b3a; } .near { color: #1a5490; } .results { color: #5a4390; } .negative { color: #6b6b66; } .safety { color: #a3330f; }
.guidance, .explainer { color: #7a5600; } .upd { color: #fff; background: #1a5490; border-color: #1a5490; }
sup { line-height: 0; } sup a { font-size: 7pt; font-weight: 600; } .refs { font-size: 7.9pt; line-height: 1.3; columns: 2; column-gap: 6mm; margin: 0; padding: 0; list-style: none; }
.refs li { break-inside: avoid; margin: 0 0 .9mm; padding-left: 5mm; text-indent: -5mm; } .refs .n { display: inline-block; width: 5mm; text-indent: 0; color: #5c5c58; }
.refs .s { color: #5c5c58; } .ask { margin: 0; padding-left: 4.5mm; } .ask li { margin: .4mm 0; } .foot { font-size: 7.6pt; color: #5c5c58; margin: 2mm 0 0; }
"""
KIND_LABEL = {"video": "video", "audio": "podcast"}


def render(issue):
    refs, parts = [], []

    def cite(rs):
        marks = []
        for r in rs:
            refs.append(r)
            marks.append(f'<a href="{e(r["url"], quote=True)}">[{len(refs)}]</a>')
        return "<sup>" + "".join(marks) + "</sup>"

    for s in issue.get("sections") or []:
        if not s.get("items"):
            continue
        parts.append(f"<h2>{e(s['title'])}</h2>")
        for it in s["items"]:
            upd = '<span class="tag upd">UPDATE</span>' if it.get("update") else ""
            change = f"<p><b>What changed:</b> {e(it['update'])}</p>" if it.get("update") else ""
            parts.append(f'<div class="item"><div class="t">{upd}<span class="tag {it["status"]}">{e(STATUSES[it["status"]])}</span>{e(it["title"])}</div>'
                         f'{change}<p>{e(it["what"])}{cite(it["refs"])}</p><p class="why"><b>For her:</b> {e(it["why"])}</p></div>')
    asks = issue.get("questions") or []
    d = date.fromisoformat(str(issue["date"]))
    title = f"Treatment news, {d:%B} {d.day}, {d.year}"
    lead = "".join(f"<li>{e(x)}</li>" for x in issue["summary"])
    ref_list = "".join(f'<li><span class="n">{i}.</span><a href="{e(r["url"], quote=True)}">{e(r["title"])}</a> '
                       f'<span class="s">{e(r["source"])}, {e(str(r["date"]))}{" (" + KIND_LABEL[r["kind"]] + ")" if r["kind"] in KIND_LABEL else ""}</span></li>'
                       for i, r in enumerate(refs, 1))
    body = (f'<h1>{e(title)}</h1><p class="sub">{e(issue.get("subtitle", "Published results, approvals and safety notices relevant to her care"))}</p>'
            f'<div class="lead"><b class="t">In short</b><ul>{lead}</ul></div>' + "".join(parts)
            + (f'<h2>Worth asking</h2><ul class="ask">{"".join(f"<li>{e(q)}</li>" for q in asks)}</ul>' if asks else "")
            + (f'<h2>References</h2><ul class="refs">{ref_list}</ul>' if refs else "")
            + (f'<p class="foot">{e(issue["note"])}</p>' if issue.get("note") else ""))
    return f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{e(title)}</title><style>{CSS}</style></head><body>{body}</body></html>'


DISCLAIMER = ("Compiled by the family with AI tools from public sources. Informational use only; not medical advice. May contain errors or "
              "omissions: check the linked source, and discuss with the care team before acting on anything here.")


def pdf_facts(pdf):
    """(pages, number of clickable web links)"""
    import pypdfium2
    import pypdfium2.raw as raw
    import ctypes
    doc = pypdfium2.PdfDocument(pdf)
    links = 0
    for page in doc:
        pos, link = ctypes.c_int(0), raw.FPDF_LINK()
        while raw.FPDFLink_Enumerate(page, pos, link):
            links += 1
    n = len(doc)
    doc.close()
    return n, links


def build(path, check_links=True):
    d = folder()
    issue = yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))
    log = load_log(d)
    bad = problems(issue, log)
    if check_links and not bad:
        bad = [f"{it['id']}: link not reachable ({why}): {r['url']}" for it in items_of(issue) for r in it["refs"] if (why := check_link(r["url"]))]
    if bad:
        print("NOT BUILT:", *bad, sep="\n  - ")
        return 1
    day = str(issue["date"])
    src = common.work_dir() / f"treatment_news_{day}.html"
    src.write_text(render(issue), encoding="utf-8")
    draft = common.work_dir() / f"treatment_news_{day}.pdf"
    common.print_pdf(src, draft, DISCLAIMER)
    pages, links = pdf_facts(draft)
    if pages > MAX_PAGES:
        print(f"NOT BUILT: {pages} pages; shorten it to {MAX_PAGES} (fewer or shorter items). Draft: {draft}")
        return 1
    pdf = d / f"treatment_news_{day}.pdf"
    draft.replace(pdf)
    save_log(d, record(issue, log))
    print(f"built: {pdf} ({pages} pages, {len(items_of(issue))} items, {links} links)")
    return 0


# ---- what the official services have published ------------------------------------------------------------------------

def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            if err.code not in (429, 500, 502, 503) or i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


def scan_approvals(words, since):
    base = "https://www.fda.gov"
    page = get(base + "/drugs/resources-information-approved-drugs/oncology-cancerhematologic-malignancies-approval-notifications")
    for row in re.findall(r"(?is)<tr.*?</tr>", page):
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", row))).strip()
        m, link = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})\s*$", text), re.search(r'href="([^"]+)"', row)
        if m and link and date(int(m[3]), int(m[1]), int(m[2])) >= since and re.search("|".join(map(re.escape, words)), text, re.I):
            yield f"{m[0].strip()} {text[:170]}", urllib.parse.urljoin(base, link[1])


def scan_recalls(products, since):
    for p in products:
        q = f'product_description:"{p}" AND report_date:[{since:%Y%m%d} TO {date.today():%Y%m%d}]'
        try:
            found = json.loads(get("https://api.fda.gov/drug/enforcement.json?limit=25&search=" + urllib.parse.quote(q)))["results"]
        except urllib.error.HTTPError as err:
            if err.code == 404:   # the service's way of saying "none"
                continue
            raise
        for x in found:
            yield (f"{x['recall_number']} {x['report_date']} {x['classification']} {x['recalling_firm']}: {x['product_description'][:130]} | "
                   f"{x['reason_for_recall'][:90]}"), {"id": x["recall_number"]}


def scan_trials(ids):
    for i in range(0, len(ids), 50):
        url = ("https://clinicaltrials.gov/api/v2/studies?pageSize=50&fields=NCTId,BriefTitle,OverallStatus,LastUpdatePostDate,ResultsFirstPostDate"
               "&filter.ids=" + ",".join(ids[i:i + 50]))
        for s in json.loads(get(url)).get("studies", []):
            p = s["protocolSection"]
            st = p["statusModule"]
            yield p["identificationModule"]["nctId"], {"title": p["identificationModule"]["briefTitle"], "status": st["overallStatus"],
                                                       "updated": st.get("lastUpdatePostDateStruct", {}).get("date", ""),
                                                       "results": st.get("resultsFirstPostDateStruct", {}).get("date", "")}


def scan_pubmed(query, since):
    api = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    found = json.loads(get(api + "esearch.fcgi?db=pubmed&retmode=json&retmax=12&datetype=edat"
                           f"&mindate={since:%Y/%m/%d}&maxdate={date.today():%Y/%m/%d}&term=" + urllib.parse.quote(query)))["esearchresult"]["idlist"]
    time.sleep(.6)   # the service allows three requests a second
    if not found:
        return
    d = json.loads(get(api + "esummary.fcgi?db=pubmed&retmode=json&id=" + ",".join(found)))["result"]
    time.sleep(.6)
    for k in found:
        yield f"{d[k].get('pubdate', '')} {d[k].get('source', '')}: {d[k].get('title', '')[:190]}", f"https://pubmed.ncbi.nlm.nih.gov/{k}/"


def scan(days=None):
    d = folder()
    topics = yaml.safe_load((d / "topics.yaml").read_text(encoding="utf-8"))
    log, services = load_log(d), topics.get("services") or {}
    issues = sorted(v["issue"] for v in log["references"].values())
    last = date.fromisoformat(issues[-1]) if issues else date.today() - timedelta(days=90)
    since = date.today() - timedelta(days=days) if days else last - timedelta(days=7)   # overlap: services post late
    print(f"since {since}")
    failed = []

    def show(title, rows):
        print(f"\n## {title}")
        n = 0
        try:
            for text, ref in rows:
                ref = {"url": ref} if isinstance(ref, str) else ref
                if ref_key(ref) not in log["references"]:
                    print(f"- {text}\n  {ref.get('url', '')}".rstrip())
                    n += 1
        except Exception as err:
            failed.append(title)
            print(f"  NOT CHECKED ({type(err).__name__})")
        else:
            print("" if n else "  nothing new")

    show("FDA cancer approvals", scan_approvals(services.get("approval_words") or ["breast"], since))
    show("FDA recalls", scan_recalls(services.get("recall_products") or [], since))
    for name, q in (services.get("pubmed") or {}).items():
        show(f"PubMed: {name}", scan_pubmed(q, since))
    print("\n## Followed trials (changed since last scan)")
    state = d / "trials.json"
    old = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    try:
        new = dict(scan_trials(list(services.get("trials") or [])))
        for k, v in new.items():
            was = old.get(k)
            if was is None or (was["status"], was["results"]) != (v["status"], v["results"]):
                print(f"- {k} {v['title'][:110]}: {was['status'] + ' -> ' if was else ''}{v['status']}; results posted: {v['results'] or 'no'}\n  https://clinicaltrials.gov/study/{k}")
        state.write_text(json.dumps({**old, **new}, indent=1), encoding="utf-8")
    except Exception as err:
        failed.append("trials")
        print(f"  NOT CHECKED ({type(err).__name__})")
    if failed:
        print("\nNOT CHECKED:", ", ".join(failed))
    return 0


def known():
    log = load_log(folder())
    for iid, v in sorted(log["items"].items(), key=lambda kv: kv[1]["history"][-1]["issue"], reverse=True):
        h = v["history"][-1]
        print(f"{iid} [{h['issue']}, {h['status']}] {h['title']}\n    last reported: {h['state']}" + (f"\n    watch for: {h['watch']}" if h["watch"] else ""))
    print(f"{len(log['items'])} items, {len(log['references'])} references")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m reports.news", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan").add_argument("--days", type=int)
    sub.add_parser("known")
    for c in ("check", "build"):
        sub.add_parser(c).add_argument("issue")
    for p in sub.choices.values():
        p.add_argument("--out", help="output directory (default: analysis/, or $PCR_OUT); the news folder is created in it")
    a = ap.parse_args(argv)
    if a.out:
        os.environ["PCR_OUT"] = str(pathlib.Path(a.out).resolve())
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "scan":
        return scan(a.days)
    if a.cmd == "known":
        return known()
    if a.cmd == "build":
        return build(a.issue)
    bad = problems(yaml.safe_load(pathlib.Path(a.issue).read_text(encoding="utf-8")), load_log(folder()))
    print("ok" if not bad else "\n".join(f"- {b}" for b in bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
