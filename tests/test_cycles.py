"""The chemotherapy cycles report (reports/cycles.py), on the fictional example case and invented schedules."""
import pathlib

import pytest

from reports import case as case_mod

EXAMPLE = pathlib.Path(__file__).resolve().parent.parent / "examples" / "case"


@pytest.fixture
def cy(tmp_path, monkeypatch):
    monkeypatch.setenv("PCR_OUT", str(tmp_path))
    monkeypatch.delenv("PCR_NOTES", raising=False)
    case_mod.load(EXAMPLE)
    from reports import cycles
    monkeypatch.setattr(cycles, "C", case_mod.load())
    return cycles


def regimen(cy, **kw):
    r = {"drug": "Testdrug", "schedule": {"length": 28, "days": [1, 8, 15]}, "start": "2026-07-01"} | kw
    return cy.Regimen(r)


def test_cycles_follow_the_schedule_and_a_late_day_1(cy):
    reg = regimen(cy)   # today is 2026-10-01 in the example
    assert [c.start.isoformat() for c in reg.cycles] == ["2026-07-01", "2026-07-29", "2026-08-26", "2026-09-23"]
    assert reg.current().n == 4 and reg.latest_complete().n == 3
    late = regimen(cy, day1=["2026-08-05"])   # cycle 2 started a week late; later cycles follow it
    assert [c.start.isoformat() for c in late.cycles] == ["2026-07-01", "2026-08-05", "2026-09-02", "2026-09-30"]


def test_the_report_tracks_the_last_four_cycles(cy):
    reg = regimen(cy, start="2025-11-05")   # 12 cycles by 10/1/2026
    assert len(reg.cycles) == 12 and [c.n for c in reg.shown] == [9, 10, 11, 12] and reg.shown[-1] is reg.current()
    assert [c.n for c in regimen(cy, start="2025-11-05", show_cycles=2).shown] == [11, 12]
    assert "cycles 1–8" in cy.window_title(reg)
    assert "cycle 1 (11/5/2025) is not shown" in cy.window_title(regimen(cy, start="2025-11-05", show_cycles=11))
    assert cy.window_title(regimen(cy)).startswith("Every cycle since"), "four or fewer: all of them"


def test_a_cycle_can_start_early(cy):
    """2026-11-06: a dose day was skipped and the next cycle started a week early; the cut-short cycle ends the day
    before, and its dose days after that are dropped. A listed day 1 replaces the scheduled start it falls nearest."""
    reg = regimen(cy, start="2026-06-03", day1=["2026-08-19"])   # cycle 4 was due 8/26 and started 8/19
    assert [c.start.isoformat() for c in reg.cycles[:5]] == ["2026-06-03", "2026-07-01", "2026-07-29", "2026-08-19", "2026-09-16"]
    assert reg.cycles[2].last.isoformat() == "2026-08-18" and [d for d, *_ in reg.cycles[2].doses()] == [1, 8, 15]
    short = regimen(cy, start="2026-06-03", day1=["2026-08-16"])   # cycle 3 cut at day 19
    assert short.cycles[3].start.isoformat() == "2026-08-16" and short.cycles[2].last.isoformat() == "2026-08-15"
    cut = regimen(cy, start="2026-06-03", day1=["2026-08-12"])     # 8/12 is cycle 3's day 15: that dose is dropped
    assert cut.cycles[3].start.isoformat() == "2026-08-12" and [d for d, *_ in cut.cycles[2].doses()] == [1, 8]


def test_a_schedule_change_starts_a_new_cycle_on_its_date(cy):
    """A regimen can change schedule partway (here from days 1, 8, 15 of 28 to days 1 and 8 of 21): the change starts a
    cycle on its date, and each cycle keeps the schedule in force on its day 1. Invented dates; today is 2026-10-01."""
    reg = regimen(cy, start="2026-06-03", schedule_changes=[["2026-08-19", {"length": 21, "days": [1, 8]}]])
    assert [c.start.isoformat() for c in reg.cycles] == ["2026-06-03", "2026-07-01", "2026-07-29", "2026-08-19", "2026-09-09",
                                                         "2026-09-30"]
    assert reg.cycles[2].last.isoformat() == "2026-08-18" and [d for d, *_ in reg.cycles[2].doses()] == [1, 8, 15]
    assert [(c.length, c.days) for c in reg.cycles[3:]] == [(21, [1, 8])] * 3
    assert reg.length == 28 and reg.days == [1, 8, 15], "the shown cycles include a 28-day one: the charts span it"
    from reports import symptom_log
    assert [r[3] for r in symptom_log.rows(reg, reg.current())][:9] == ["day 1 dose"] + [""] * 6 + ["day 8 dose", ""]
    assert len(symptom_log.rows(reg, reg.current())) == 21


def test_today_line_stops_above_a_dose_note_it_would_cross(cy):
    """Today (day 11) three days after a day 8 dose: the dose note has no room to wrap before today's line and runs
    past it, so the line stops above the note's text instead of being drawn through it. Invented doses; today 10/1."""
    import re
    long_note = [["2026-06-03", "640 mg/m² (1,090 mg), reduced to 80% after cycle 1"]]
    given = [{"date": d} for d in ("2026-09-21", "2026-09-28")]
    reg = regimen(cy, start="2026-06-03", schedule_changes=[["2026-09-21", {"length": 21, "days": [1, 8]}]],
                  doses=long_note, infusions=given, infusion_records_from="2026-09-21")
    cur = reg.current()
    assert cur.start.isoformat() == "2026-09-21"
    svg = cy.dose_strip(reg, reg.latest_complete(), cur, [])
    line = re.search(r'<line [^>]*y1="(\d+)" y2="(\d+)" stroke="var\(--series-2\)"', svg)
    assert line and int(line.group(2)) - int(line.group(1)) < 20, "the today line is cut short above the note"
    later = regimen(cy, start="2026-06-03", schedule_changes=[["2026-09-17", {"length": 21, "days": [1, 8]}]],
                    doses=long_note)   # today is day 15: the day 8 note wraps before the line, which stays full height
    svg = cy.dose_strip(later, later.latest_complete(), later.current(), [])
    line = re.search(r'<line [^>]*y1="(\d+)" y2="(\d+)" stroke="var\(--series-2\)"', svg)
    assert line and int(line.group(2)) - int(line.group(1)) == 32


def test_dose_statuses(cy):
    unknown = regimen(cy)
    assert {s for c in unknown.cycles[:3] for _, _, s, _ in c.doses()} == {"not confirmed"}
    assert unknown.cycles[2].status() == "doses not confirmed"
    given = [{"date": d} for d in ("2026-08-26", "2026-09-02", "2026-09-23")]   # cycle 3 day 15 (9/9) has no record
    reg = regimen(cy, infusions=given, infusion_records_from="2026-08-26", not_given=[["2026-09-09", "platelets 60"]])
    c3 = reg.cycles[2]
    assert [(day, s) for day, _, s, _ in c3.doses()] == [(1, "given"), (8, "given"), (15, "not given")]
    assert c3.doses()[2][3] == "platelets 60" and c3.status() == "completed, 2 of 3 doses given"
    assert reg.cycles[0].doses()[0][2] == "not confirmed", "before the records start"
    # the cycle in progress (today 10/1): day 1 given, day 8 (9/30) passed with no record, day 15 expected
    assert [s for _, _, s, _ in reg.cycles[3].doses()] == ["given", "not given", "expected"]
    assert reg.cycles[3].status() == "in progress"


def test_lab_just_before_day_1_is_the_pre_dose_value(cy):
    reg = regimen(cy)
    series = {"2026-06-30": 5.0, "2026-07-08": 2.0, "2026-07-28": 4.0, "2026-07-29": 4.4}
    c1, c2 = reg.cycles[:2]
    assert [(d, v) for d, v, _ in cy.in_cycle(reg, c1, series)] == [(0, 5.0), (8, 2.0), (28, 4.0)]
    assert [(d, v) for d, v, _ in cy.in_cycle(reg, c2, series)] == [(1, 4.4)], "day 1 has its own draw: 7/28 stays in cycle 1"


def test_ctcae_grades(cy):
    assert [cy.grade("ANC", v) for v in (2.0, 1.4, 0.9, 0.4)] == [0, 2, 3, 4]
    assert [cy.grade("PLT", v) for v in (160, 120, 70, 40, 20)] == [0, 1, 2, 3, 4]
    assert cy.grade("HGB", 9.5) == 2 and cy.grade("RBC", 3.0) == 0
    assert [cy.grade("ALT", v) for v in (30, 60, 120, 400)] == [0, 1, 2, 3]


def test_discovery_finds_the_example_regimen(cy):
    out = cy.discover(log=lambda *a: None)
    assert len(out) == 1
    r = out[0]
    assert r["drug"] == "Sacituzumab govitecan" and r["start"] == "2025-10-06" and r["end"] == "@today"
    assert r["schedule"] == {"length": 21, "days": [1, 8]}
    assert [x["date"] for x in r["infusions"]][:2] == ["2026-08-03", "2026-08-10"] and r["infusion_records_from"] == "2026-08-03"
    (cy.C.dir / "cycles.suggested.yaml").unlink()


def test_discovery_patterns(cy):
    import re
    plan, hist = (re.compile(p, re.M) for p in cy.DISCOVERY)
    m = plan.search("Examplemab vedotin-abcd Q21D Cycle Length: 21 Number Cycles: 6 Start: C1D1 on 03/02/2026 Assoc Dx: x")
    assert m and cy._days(m.group("days")) == [1] and m.group("len") == "21"
    m = plan.search("Oralnib (1000 mg/m2) D1-14 Q21D Cycle Length: 21 Start: C1D1 on 01/05/2026")
    assert cy._days(m.group("days")) == list(range(1, 15))
    m = hist.search("===> Weeklytaxel [80 mg/m2; day 1, 8, 15] q28 days: initiated 2/3/2026...")
    assert m.group("drug") == "Weeklytaxel" and cy._days(m.group("days")) == [1, 8, 15]


def test_example_report_builds(cy, tmp_path, monkeypatch):
    monkeypatch.setattr(cy.common, "print_pdf", lambda src, pdf, disclaimer=None: pdf.write_bytes(b"%PDF"))
    cy.main()
    page = (tmp_path / ".work" / "cycles_sacituzumab_govitecan.html").read_text(encoding="utf-8")
    assert "Cycle 16, 8/24/2026" in page and page.index("Cycle summary") < page.index("Cycle 16, 8/24/2026") and "Infusion records start 8/3/2026" in page
    assert "held for ANC 0.9" in page and "family report" in page and "Cycle 18 day 1: 10/5/2026" in page


def test_symptom_log_sheet_round_trips_through_the_pipeline(cy, tmp_path, monkeypatch):
    """The family's log for the cycle in progress: dates and dose days from the schedule; a filled-in spreadsheet is read
    back by the pipeline's spreadsheet reader with its dates intact."""
    import openpyxl
    from pipeline.chrono import note_date
    from pipeline.extract import _xlsx_pages
    from reports import symptom_log
    monkeypatch.setattr(cy.common, "print_pdf", lambda src, pdf, disclaimer=None: pdf.write_bytes(b"%PDF"))
    reg = regimen(cy)                                   # cycle 4 from 9/23/2026 is in progress on 10/1
    files = symptom_log.build(reg, "testdrug")
    assert [f.suffix for f in files] == [".pdf", ".xlsx"] and "cycle4" in files[1].name
    html = (tmp_path / ".work" / "symptom_log_testdrug_cycle4.html").read_text(encoding="utf-8")
    assert "Wed 9/23" in html and "day 15 dose" in html and html.count("<tr") == 1 + 28
    wb = openpyxl.load_workbook(files[1])
    ws = wb.active
    ws.cell(row=8, column=5, value=100.6)               # day 4 (9/26): a temperature, as the family would type it
    wb.save(files[1])
    pages = _xlsx_pages(files[1])
    assert "2026-09-26 | Sat |  | 100.6" in pages[0] and "2026-09-23 | Wed | day 1 dose" in pages[0]
    d, basis = note_date(pages)
    assert str(d) == "2026-09-23", basis
    assert symptom_log.build(regimen(cy, end="2026-08-01"), "x") == [], "no sheet once a regimen has ended"


def test_family_log_sheets_are_read_from_the_notes(cy, tmp_path, monkeypatch):
    """2026-10-25: the family keeps the log spreadsheet with the records; the report reads the published sheet on every
    build, so entries need no case edits and survive the sheet's document id changing when it's edited."""
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "2026-09-23_spreadsheet_ab12cd34ef.md").write_text(
        "Sheet: Cycle 4\nSymptom log: Testdrug, cycle 4 (9/23/2026 – 10/20/2026)\nCall the care team as told.\n"
        "Day | Date | Weekday | Dose: given, held or late? | Temp (°F) | Chills | Fatigue (0–3) | Mouth sores | Other symptoms, notes\n"
        "1 | 2026-09-23 | Wed | day 1 dose\n"
        "2 | 2026-09-24 | Thu |  | 100.6 | Yes | 2 | No | called the clinic\n"
        "3 | 2026-09-25 | Fri |  |  | No | Mild (1)\n"
        "8 | 2026-09-30 | Wed | held: platelets low\n", encoding="utf-8")
    monkeypatch.setattr(cy.C, "notes", notes)
    reg = regimen(cy)
    log = cy.family_log(reg)
    assert log["2026-09-24"] == {"Temp (°F)": "100.6", "Chills": "Yes", "Fatigue (0–3)": "2", "Other symptoms, notes": "called the clinic"}
    assert log["2026-09-25"] == {"Fatigue (0–3)": "Mild (1)"} and log["2026-09-30"] == {"Dose: given, held or late?": "held: platelets low"}
    assert "2026-09-23" not in log, "the printed dose day alone is not an entry"
    assert cy.family_log(regimen(cy, drug="Otherdrug")) == {}, "only the regimen's own sheets"
    # one summary per cycle: the days logged, the highest temperature and any fever, yes-symptoms, score ranges, notes
    (date, text), = cy.log_summaries(reg, log)
    assert date == "2026-09-24" and text.startswith("Cycle 4, days 2–3 and 8 logged:")
    assert "highest temperature 100.6 °F (day 2); fever ≥100.4 °F on day 2" in text and "chills (day 2)" in text
    assert "fatigue 1–2/3 (highest day 2)" in text and "dose day 8: held: platelets low" in text and "called the clinic (day 2)" in text


def test_chemistry_grades_and_row_patterns(cy):
    """Creatinine and bilirubin grade by multiples of the upper limit, albumin by its low cut-offs; urine creatinine and
    ionized calcium are not read as the blood values."""
    import re
    assert cy.grade("CREAT", 1.0) == 0 and cy.grade("CREAT", 1.5) == 1 and cy.grade("CREAT", 2.0) == 2 and cy.grade("CREAT", 4.0) == 3
    assert cy.grade("BILI", 1.4) == 1 and cy.grade("BILI", 2.0) == 2 and cy.grade("BILI", 4.0) == 3
    assert cy.grade("ALB", 3.6) == 0 and cy.grade("ALB", 3.4) == 1 and cy.grade("ALB", 2.9) == 2 and cy.grade("ALB", 1.9) == 3
    assert cy.grade("CALC", 11.0) == 0 and cy.out_of_range("CALC", 11.0) and cy.out_of_range("MCV", 101)
    m = lambda k, row: re.match(cy.TESTS[k][5] + r"[^\d]*?" + cy.TESTS[k][6], row)
    assert m("CREAT", "Creatinine, mg/dL mg/dL ( 0.5 - 0.9 mg/dL )") and not m("CREAT", "Creatinine, urine mg/dL")
    assert m("CALC", "Calcium mg/dL") and not m("CALC", "Calcium, ionized mg/dL")
    assert m("BILI", "Bilirubin, total mg/dL") and m("BILI", "T. Bili mg/dL") and not m("BILI", "Bilirubin, direct mg/dL")
    lo, hi = cy.scale("MCV", 80, 100, [93.0, 97.9])
    assert 70 < lo < 80 and hi > 100   # a narrow-band test is charted around its range, not from 0
    assert cy.scale("PLT", 150, 400, [160])[0] == 0


def test_example_summary_names_high_bilirubin_only(cy, tmp_path, monkeypatch):
    monkeypatch.setattr(cy.common, "print_pdf", lambda src, pdf, disclaimer=None: pdf.write_bytes(b"%PDF"))
    cy.main()
    page = (tmp_path / ".work" / "cycles_sacituzumab_govitecan.html").read_text(encoding="utf-8")
    assert "bilirubin peak 1.5 d8" in page and "creatinine peak" not in page
    assert "Red-cell size (MCV)" in page and "Albumin (nutrition)" in page


def test_summary_names_a_dose_changed_partway_through_a_cycle(cy):
    """The cycle summary gives the level at day 1 and any new level a later given dose of the cycle had."""
    reg = regimen(cy, start="2026-08-03", schedule={"length": 21, "days": [1, 8]}, day1=[], not_given=[],
                  doses=[["2026-08-03", "640 mg"], ["2026-08-31", "512 mg"]],
                  infusions=[{"date": d} for d in ("2026-08-03", "2026-08-10", "2026-08-24", "2026-08-31")])
    page = cy.summary_table(reg, cy.lab_data(), [])
    assert page.count("640 mg; from day 8: 512 mg") == 1   # cycle 2 only


def test_treatment_chart_is_zoomed_to_the_regimen(cy):
    from reports import timeline
    ongoing, ended = regimen(cy, start="2026-08-01"), regimen(cy, start="2025-11-05", end="2026-02-10")
    cfg, _ = timeline.treatment_window(ongoing.start, ongoing.end)   # today is 2026-10-01 in the example
    assert cfg["ranges"][cfg["defaultRange"]] == ["2026-07-18", "2026-10-15"], "an ongoing treatment runs to today"
    cfg, legend = timeline.treatment_window(ended.start, ended.end)
    a, b = cfg["ranges"][cfg["defaultRange"]]
    assert (a, b) == ("2025-10-22", "2026-02-24"), "a finished one stays at its own dates"
    assert cfg["bars"] and all(str(x["start"]) <= b and str(x["end"]) >= a for x in cfg["bars"])
    assert all(a <= str(m["date"]) <= b for m in cfg["markers"])
    assert {x["id"] for x in cfg["lanes"]} == {x["lane"] for x in cfg["bars"] + cfg["markers"]}, "no empty rows"
    assert {x[1] for x in legend if x[0] == "sw"} <= {cfg["cls"][x["cls"]] for x in cfg["bars"]}
    assert not any(x[0] == "held" for x in legend), "the example's only hold ended before this window"
    page = cy.treatment_chart(ended)
    assert "Recent Treatment Timeline, 11/5/2025 – 2/10/2026" in page and "Timeline.mount(" in page


def test_no_treatment_chart_without_an_oncology_chart(cy, monkeypatch):
    from reports import timeline
    monkeypatch.setattr(timeline, "C", lambda: {"charts": {}})
    assert cy.treatment_chart(regimen(cy)) == ""


def test_dose_changes_are_marked_from_the_first_dose_given(cy):
    assert cy.dose_amount("640 mg/m² (1,090 mg), reduced") == (1090.0, "mg") and cy.dose_amount("7.5 mg/kg") == (7.5, "mg/kg")
    assert cy.dose_amount("reduced") == (None, "")
    levels = [["2026-07-01", "800 mg/m² (1,360 mg)"], ["2026-07-08", "640 mg/m² (1,090 mg)"], ["2026-09-23", "500 mg"]]
    reg = regimen(cy, doses=levels, infusions=[{"date": "2026-07-01"}, {"date": "2026-07-15"}, {"date": "2026-07-29"}])
    assert [(d.isoformat(), n) for d, _, n, _ in reg.dose_steps()] == [("2026-07-01", 1360), ("2026-07-15", 1090)], \
        "the 7/8 dose was skipped, and the last level never given"
    assert [d.isoformat() for d, *_ in regimen(cy, doses=levels).dose_steps()] == ["2026-07-01", "2026-07-08", "2026-09-23"], "no records"


def test_dose_changes_show_on_the_treatment_chart(cy):
    reg = regimen(cy, drug="Sacituzumab govitecan", start="2025-10-06", doses=[["2025-10-06", "10 mg/kg"], ["2025-11-24", "7.5 mg/kg, from cycle 3"]])
    page = cy.treatment_chart(reg)
    assert '"date": "2025-11-24", "label": "7.5 mg/kg", "arrow": "\\u2193"' in page and "dose change" in page
    assert "dose change" not in cy.treatment_chart(regimen(cy, drug="Sacituzumab govitecan", start="2025-10-06", doses=[["2025-10-06", "10 mg/kg"]]))


def test_detail_chart_labels_every_value_without_overlap(cy):
    """2026-12-29: with two series in one chart, a label could cover the other series' label, and the cycle in progress's
    values sat on top of the lines."""
    import re
    reg = regimen(cy)
    c, cur = reg.cycles[2], reg.cycles[3]   # from 8/26 and 9/23
    data = {"ALT": {"2026-08-26": 30, "2026-09-02": 61, "2026-09-23": 41}, "AST": {"2026-08-26": 33, "2026-09-02": 77, "2026-09-23": 47}}
    svg = cy.panel(reg, c, cur, ["ALT", "AST"], data)
    boxes = [(float(x), float(y), 5.8 * len(txt), txt) for x, y, txt in
             re.findall(r'<text x="([\d.]+)" y="([\d.]+)" font-size="9.5" font-weight="600"[^>]*>([^<]*)</text>', svg)]
    assert sorted(b[3].split()[0] for b in boxes) == ["30", "33", "61", "77"]
    for i, (x, y, w, _) in enumerate(boxes):
        assert not any(x < bx + bw and bx < x + w and abs(y - by) < 10 for bx, by, bw, _ in boxes[:i])
    at = {b[3].split()[0]: b[1] for b in boxes}
    assert at["77"] < at["61"] and at["33"] < at["30"], "the upper line's label is the upper one"
    assert "C4 day 1: ALT 41, AST 47" in svg


def test_range_note_names_the_tests_held_to_the_labs_own_range(cy, monkeypatch):
    monkeypatch.setitem(cy.C, "cycles_tests", {})
    assert "typical adult values;" in cy.range_note()
    monkeypatch.setitem(cy.C, "cycles_tests", {"PLT": [None, None, 130], "ALT": [None, None, None, 40], "HGB": ["Hemoglobin"]})
    own, rest = cy.range_note().split(" or typical adult values ")
    assert "(platelets, ALT)" in own and "hemoglobin" in rest and "platelets" not in rest
