"""Patient introduction: a one-page narrative for a new doctor (Letter portrait). The prose comes from the case file
(``introduction:``), one paragraph per section; the side column adds the latest values and the care team from the
emergency summary's sources, and the detailed reports available (one short line each). A short lead-in before a piece's
first colon is set in bold; ``paragraphs: true`` gives each piece of a section its own paragraph. No identity block: name, date of birth and
contacts are left out by design. An editable Word copy with the same content is written alongside (introduction_docx.js)."""
import html
import json
import re
import shutil
import subprocess

from . import common

e = html.escape

CSS = common.CSS + """
@page { size: Letter; margin: 10mm 11mm 10mm; }
body, .viz-root { background: #fff; } .viz-root { padding: 0; font-size: 8.8pt; line-height: 1.34; } .wrap { max-width: none; }
.top { border-bottom: 2.5px solid var(--text-primary); padding-bottom: 1mm; margin-bottom: 2.5mm; }
h1 { font-size: 15pt; margin: 0; } .sub { font-size: 8.2pt; color: var(--text-secondary); margin: .6mm 0 0; }
.cols { display: grid; grid-template-columns: 1fr 60mm; gap: 5.5mm; }
h2 { font-size: 10pt; margin: 2.6mm 0 .8mm; border-bottom: 1px solid var(--grid); padding-bottom: .5mm; }
.cols > div > h2:first-child { margin-top: 0; }
p { margin: 0 0 1.4mm; }
.side { font-size: 8pt; line-height: 1.3; } .side h2 { font-size: 9pt; }
.side table { width: 100%; font-size: 7.8pt; } .side td { padding: .5mm 1mm; vertical-align: top; } .side td.d { color: var(--text-secondary); white-space: nowrap; }
.side .role { color: var(--text-secondary); font-size: 7.4pt; }
.reports { background: #f4f3ef; border-radius: 5px; padding: 1.6mm 2.4mm .6mm; margin-top: 2.6mm; line-height: 1.22; }
.reports h2 { border: 0; margin: 0 0 1mm; }
.reports div { margin: 0 0 1.1mm; } .reports b { display: block; font-size: 7.8pt; } .reports span { font-size: 7.4pt; color: var(--text-secondary); }
.foot { font-size: 7.4pt; color: var(--text-muted); margin-top: 2mm; }
"""


def latest_rows(case):
    """The emergency summary's latest values (blood counts, tumour marker, weight), when ``latest_values: true``."""
    if not case.get("introduction", {}).get("latest_values"):
        return []
    from . import emergency
    return emergency.lab_rows()


def lead(text):
    """A piece of text, with a short lead-in before its first colon ("Eyes:", "4/2016:") in bold."""
    m = re.match(r"([^:.]{1,28}):\s", text)
    return f"<b>{e(m.group(1))}:</b> {e(text[m.end():])}" if m else e(text)


def html_doc(case, rows=None):
    I = case.get("introduction", {})
    rows = latest_rows(case) if rows is None else rows
    sections = ""
    for s in I.get("sections", []):
        pieces = [lead(t) for t in s["text"]]
        sections += f"<h2>{e(s['heading'])}</h2>" + ("".join(f"<p>{t}</p>" for t in pieces) if s.get("paragraphs") else f"<p>{' '.join(pieces)}</p>")
    side = ""
    if rows:
        side += ("<h2>Latest values</h2><table><tbody>"
                 + "".join(f'<tr><td>{e(a)}</td><td><b>{e(b)}</b></td><td class="d">{e(c)}</td></tr>' for a, b, c in rows) + "</tbody></table>")
    team = case.get("emergency", {}).get("team", []) if I.get("team") else []
    if team:
        side += ("<h2>Care team</h2><table><tbody>"
                 + "".join(f'<tr><td><span class="role">{e(r)}</span><br><b>{e(n)}</b>{", " + e(p) if p else ""}</td></tr>' for r, n, p in team)
                 + "</tbody></table>")
    if I.get("reports"):   # one short line each: the side column is narrow
        side += (f'<div class="reports"><h2>{e(I.get("reports_title", "Detailed reports available"))}</h2>'
                 + "".join(f"<div><b>{e(t)}</b><span>{e(what)}</span></div>" for t, what in I["reports"]) + "</div>")
    title = I.get("title", "Patient introduction")
    sub = e(I.get("sub", "").format(built=common.fmt(case.built), records_through=case.records_through))
    body = (f'<div class="top"><h1>{e(title)}</h1>' + (f'<p class="sub">{sub}</p>' if sub else "") + "</div>"
            f'<div class="cols"><div>{sections}' + (f'<p class="foot">{e(I["foot"])}</p>' if I.get("foot") else "")
            + f'</div><div class="side">{side}</div></div>')
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{e(title)}</title><style>{CSS}</style></head>'
            f'<body><div class="viz-root"><div class="wrap">{body}</div></div></body></html>')


def split_lead(text):
    """(lead-in, rest) for the Word version; the lead-in is "" when there is none."""
    m = re.match(r"([^:.]{1,28}):\s", text)
    return [m.group(1) + ":", text[m.end():]] if m else ["", text]


def docx_data(case, rows, out):
    """Everything the Word version needs, as plain JSON (introduction_docx.js lays it out)."""
    I = case.get("introduction", {})
    return {
        "title": I.get("title", "Patient introduction"),
        "sub": I.get("sub", "").format(built=common.fmt(case.built), records_through=case.records_through),
        "sections": [{"heading": s["heading"], "paragraphs": bool(s.get("paragraphs")), "pieces": [split_lead(t) for t in s["text"]]}
                     for s in I.get("sections", [])],
        "foot": I.get("foot", ""),
        "labs": rows,
        "team": case.get("emergency", {}).get("team", []) if I.get("team") else [],
        "reports_title": I.get("reports_title", "Detailed reports available"),
        "reports": I.get("reports", []),
        "disclaimer": case.disclaimer_full,
        "creator": case.get("emergency", {}).get("creator", "Family"),
        "out": str(out),
    }


def write_docx(case, rows):
    """Editable Word version (introduction_docx.js with the docx package); same content as the PDF."""
    out = common.out_dir() / f"patient_introduction_{case.built}.docx"
    src = common.work_dir() / "introduction.json"
    src.write_text(json.dumps(docx_data(case, rows, out), ensure_ascii=False), encoding="utf-8")
    if not shutil.which("node") or not (common.HERE / "node_modules" / "docx").exists():
        print("skipped patient_introduction .docx (needs Node.js and `npm install` in reports/)")
        return None
    subprocess.run(["node", str(common.HERE / "introduction_docx.js"), str(src)], check=True, cwd=common.HERE)
    print("built:", out.name)
    return out


def main():
    C = common.case()
    rows = latest_rows(C)
    pdf = common.write_and_print("introduction", html_doc(C, rows), f"patient_introduction_{C.built}.pdf")
    print("built:", pdf.name, pdf.stat().st_size, "bytes")
    write_docx(C, rows)
    return pdf


if __name__ == "__main__":
    main()
