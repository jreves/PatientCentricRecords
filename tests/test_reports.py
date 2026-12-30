"""The report engine on the fictional example case (examples/case). HTML only, so no browser is needed."""
import pathlib

import pytest

from reports import case as case_mod

EXAMPLE = pathlib.Path(__file__).resolve().parent.parent / "examples" / "case"


@pytest.fixture
def example(tmp_path, monkeypatch):
    monkeypatch.setenv("PCR_OUT", str(tmp_path))
    monkeypatch.delenv("PCR_NOTES", raising=False)
    return case_mod.load(EXAMPLE)


def test_example_reads_only_its_own_notes(example):
    assert example.notes == EXAMPLE / "notes"
    from reports import labs
    data, used = labs.parse()
    assert used == 11 and data["WBC"]["2026-09-14"] == 5.2 and data["ANC"]["2025-11-17"] == 0.8
    chem, _ = labs.parse({"ALT": [r"ALT/SGPT", r"U/L"], "RBC": r"RBC\b"})   # rows with their own unit, and the default unit
    assert chem["ALT"]["2026-08-10"] == 41 and chem["RBC"]["2026-08-31"] == 3.7


def test_lab_values_from_ccda_result_rows(example, tmp_path, monkeypatch):
    """2026-10-24: visit summaries (C-CDA) list results one per row, with the date; they fill dates the visit-note lab
    tables don't have. The unit is checked, so a urine WBC isn't read as a blood count."""
    from reports import labs
    (tmp_path / "n").mkdir()
    (tmp_path / "n" / "2026-03-02_outpatient-visit_ab12cd34ef.md").write_text(
        "RESULTS\nGroup | Component | Quantity | Performed\n"
        "CBC w/auto diff | WBC 10^3/uL ( 4.8 - 10.8 10^3/uL ) | 3.9 | 2026-03-02\n"
        "CBC w/auto diff | Neu # (ANC) 10^3/?l ( 1.5 - 6.5 10^3/?l ) | 1.2 | 2026-03-02\n"
        "CMP | ALT/SGPT U/L ( 14.0 - 59.0 U/L ) | 61 | 2026-03-02\n"
        "Urinalysis | WBC /HPF ( 0 - 5 /HPF ) | 12 | 2026-03-02\n", encoding="utf-8")
    monkeypatch.setattr(labs, "notes", lambda: tmp_path / "n")
    d, used = labs.parse({"WBC": r"WBC\b", "ANC": r"Neu # \(ANC\)", "ALT": [r"ALT/SGPT", r"U/L"]})
    assert used == 1 and d == {"WBC": {"2026-03-02": 3.9}, "ANC": {"2026-03-02": 1.2}, "ALT": {"2026-03-02": 61.0}}


# an invented whole-record CCD export as the pipeline renders it: a results table and an administration table
CCD_EXPORT = (
    "## Page 13\n\nDiagnostic Results\nDate | Type | Test | Units | Lower Limit | Upper Limit | Result | Flag | Comments\n"
    "02/03/2025 | CBC w/auto diff with reflex | WBC | x10^3/uL | 4.8 | 10.8 | 2.4 | Low | | FINAL\n"
    "02/03/2025 | CBC w/auto diff with reflex | Neu # (ANC) | 10^3/\ufffdl | 1.5 | 6.5 | 0.9 | Low | | FINAL\n"
    "02/03/2025 | Urinalysis | WBC | /HPF | 0 | 5 | 12 | High | | FINAL\n"
    "02/03/2025 | CA 15-3 panel | CA 15-3 | U/mL | | | 41 | High | Assay note | FINAL\n"
    "02/03/2025 | CBC w/auto diff with reflex | WBC morph | | | | Normal | | | FINAL\n\n"
    "## Page 15\n\nMedications Administered\nDate | Name | Route | Dose | Frequency | Instructions\n"
    "02/03/2025 | ondansetron | intravenously | 8.0 mg | once | before chemo\n"
    "02/03/2025 | eribulin 1 MG Injection | intravenously | 1.9 mg | once | over 5 min\n"
    "02/10/2025 | eribulin 1 MG Injection | intravenously | 1.9 mg | once | over 5 min\n\n"
    "## Page 16\n\nMedications\nDate | Name | Route | Dose | Frequency | Instructions | Start Date\n"
    "02/17/2025 | eribulin 1 MG Injection | intravenously | 1.9 mg | once | order only | 02/17/2025\n")


def test_a_lab_row_with_skipped_cells_is_placed_only_when_certain():
    """A count with no result on one date prints fewer values than dates; other notes' results can settle which is which."""
    from reports.labs import place_short_row
    dates = ["2025-03-20", "2025-03-13", "2025-03-06", "2025-02-27"]
    known = {"2025-03-13": 1.1, "2025-03-06": 4.4}
    assert place_short_row(dates, [2.6, 1.1, 4.4], known) == {"2025-03-20": 2.6, "2025-03-13": 1.1}, "4.4 could also be the last date's"
    assert place_short_row(dates, [2.6, 1.1, 4.4], {**known, "2025-02-27": 3.3}) == {"2025-03-20": 2.6, "2025-03-13": 1.1, "2025-03-06": 4.4}
    assert place_short_row(dates, [2.6, 4.4], {"2025-03-06": 4.4}) == {}, "both values have two possible places"
    assert place_short_row(dates, [2.6, 1.1, 4.4], {}) == {}, "nothing to anchor it"
    assert place_short_row(dates, [2.6, 1.1, 4.4], {"2025-03-13": 1.1, "2025-03-06": 9.9, "2025-02-27": 9.9}) == {}, "contradicts a known result"


def test_lab_values_from_a_ccd_results_table(example, tmp_path, monkeypatch):
    """2026-12-21: a whole-record CCD export lists results as "date | panel | test | unit | low | high | result"; read
    like the other one-value-per-row layouts, the unit still checked. Invented values."""
    from reports import labs
    (tmp_path / "n").mkdir()
    (tmp_path / "n" / "2025-02-20_encounter-summary_ab12cd34ef.md").write_text(CCD_EXPORT, encoding="utf-8")
    monkeypatch.setattr(labs, "notes", lambda: tmp_path / "n")
    d, used = labs.parse({"WBC": r"WBC\b", "ANC": r"Neu # \(ANC\)", "CA": [r"CA 15-3", r"U/mL"]})
    assert used == 1 and d == {"WBC": {"2025-02-03": 2.4}, "ANC": {"2025-02-03": 0.9}, "CA": {"2025-02-03": 41.0}}
    assert labs.results(r"CA 15-3", "U/mL") == {"2025-02-03": [(41.0, "CA 15-3 panel", ["ab12cd34ef"])]}


def test_administered_rows_only_from_the_administration_table(example):
    """2026-12-21: a CCD's Medications Administered table is a record of doses given; its Medications table (orders)
    is not. Each row's first four cells are its quote."""
    from reports import cycles
    rows = cycles.administered_rows(CCD_EXPORT)
    assert [(d, n.split()[0], dose) for d, n, dose, _ in rows] == [
        ("2025-02-03", "ondansetron", "8.0 mg"), ("2025-02-03", "eribulin", "1.9 mg"), ("2025-02-10", "eribulin", "1.9 mg")]
    assert rows[2][3] == "02/10/2025 | eribulin 1 MG Injection | intravenously | 1.9 mg" and rows[2][3] in CCD_EXPORT


def test_yaml_dates_and_today_resolved(example):
    assert example["tumor_marker"]["values"][0][0] == "2021-03-10"
    current = example["therapy_groups"]["systemic"][-1]
    assert current["end"] == example.today == "2026-10-01"


def test_example_timeline_page(example, tmp_path):
    from reports import timeline
    cfgs = timeline.charts()
    cancer = cfgs["cancer"]
    assert len(cancer["bars"]) == 10 and len(cancer["line"]["points"]) == 15
    # every hospital event and imaging study becomes a marker, plus the side effects
    assert len(cancer["markers"]) == 4 + 1 + 9 + 3
    timeline.build_pages(cfgs)
    page = (tmp_path / "cancer_timeline.html").read_text(encoding="utf-8")
    assert "Sacituzumab govitecan" in page and "Patient identifiers removed" in page


def test_treatments_table_is_chronological(example):
    """2026-12-18: the Treatments table listed group by group, so early radiation came after the last chemotherapy.
    Rows from every group are now ordered by start date."""
    from reports import timeline
    c = timeline.C()
    starts = sorted(b["start"] for g in c["table_groups"] for b in c["therapy_groups"][g])
    rows = timeline.table_rows("therapies")
    assert [timeline.fmt(s) for s in starts] == [r[0].lstrip("~").split(" – ")[0].lstrip("~") for r in rows]
    assert starts[0] < "2016" and rows[1][0].lstrip("~").startswith("12/7/2015")   # radiation, between the first two systemic lines


def test_manual_differential_anc(tmp_path, monkeypatch):
    """2026-11-15: a manual differential labels neutrophils "ANC (M)", not "Neu # (ANC)"; both are read. A row
    such as "LY# (M)" is not."""
    from reports import labs
    (tmp_path / "n").mkdir()
    (tmp_path / "n" / "2026-04-06_outpatient-visit_cd34ef56ab.md").write_text(
        "RESULTS\nGroup | Component | Quantity | Performed\n"
        "Manual differential | LY# (M) 10^3/uL ( 1.2 - 3.4 10^3/uL ) | 0.9 | 2026-04-06\n"
        "Manual differential | ANC (M) 10^3/uL ( 1.5 - 6.5 10^3/uL ) | 1.1 | 2026-04-06\n", encoding="utf-8")
    monkeypatch.setattr(labs, "notes", lambda: tmp_path / "n")
    d, _ = labs.parse({"ANC": labs.DEFAULT_TESTS["ANC"]})
    assert d == {"ANC": {"2026-04-06": 1.1}}


def test_results_keep_two_methods_on_one_day(tmp_path, monkeypatch):
    """2026-11-15: a lab running an old and a new marker test side by side reports two values a day: under two panel
    names in a visit summary, and as "a; b" in a visit-note table. ``labs.results`` keeps both, so a series can be
    checked against the records."""
    from reports import labs
    (tmp_path / "n").mkdir()
    (tmp_path / "n" / "2026-04-06_outpatient-visit_cd34ef56ab.md").write_text(
        "RESULTS\nGroup | Component | Quantity | Performed\n"
        "Marker panel | CA 15-3 U/mL | 31.5 | 2026-04-06\n"
        "Marker Rebaseline | CA 15-3 U/mL ( 0.5 - 32.4 U/mL ) | 22.1 | 2026-04-06\n", encoding="utf-8")
    (tmp_path / "n" / "2026-04-06_oncology-follow-up_ef56ab12cd.md").write_text(
        "Tumor Markers\nLabResults 04/06/2026 03/16/2026\nCA 15-3 U/mL 22.1; 31.5 (H) 24.0\n", encoding="utf-8")
    monkeypatch.setattr(labs, "notes", lambda: tmp_path / "n")
    r = labs.results(r"CA 15-3", r"U/mL")
    assert r["2026-03-16"] == [(24.0, "visit-note table", ["ef56ab12cd"])]
    assert r["2026-04-06"] == [(22.1, "Marker Rebaseline", ["cd34ef56ab", "ef56ab12cd"]), (31.5, "Marker panel", ["cd34ef56ab", "ef56ab12cd"])]


def test_reported_weight_single_value_and_range(example):
    """2026-12-03: a telemedicine note's own weight ("weight today is approximately 128 lb") is read like a range; a usual or
    past weight earlier in the sentence, or a bare "stable at approximately ..." is not."""
    from reports import vitals
    m = lambda t: (lambda r: r and r.groups())(vitals.REPORTED.search(t))
    assert m("Reported weight today is approximately 151-153 lb.")[:2] == ("151", "153")
    assert m("Appetite is fair; weight today is approximately 128 lb. Bowels regular.")[2] == "128"
    assert m("Before treatment she weighed about 170 lbs; current weight is around 152 lbs.")[2] == "152"
    assert m("Her weight has held steady at approximately 139 lb.") is None
    assert vitals.rep_text(151, 153) == "151–153 lb" and vitals.rep_text(128, 128) == "about 128 lb"


def test_cycle_dose_notes_wrap_before_the_next_mark():
    """2026-12-03: a long not-given note ran into the "today" line; it now wraps to the room before the next mark."""
    from reports import cycles
    text = "not given: held for low counts at the day-15 check; the infusion record for that visit lists no gemcitabine"
    lines = cycles.detail_lines(text, 200)
    assert 1 < len(lines) <= 2 and all(len(l) * cycles.CHAR_W <= 200 for l in lines)
    cut = cycles.detail_lines(text * 3, 120)
    assert len(cut) == 2 and cut[-1].endswith("…")


def test_chart_ranges_roll_with_the_build_date(example):
    """2026-12-03: "present" windows had fixed ends that new visits ran past. "@today+14" rolls with dates.today, and an
    end later than today plus end_margin_days is trimmed to it."""
    from reports import case as case_mod, timeline
    assert case_mod._resolve(["@today", "@today+14", "@today-3", "2030-01-01"], "2026-10-01") == \
        ["2026-10-01", "2026-10-15", "2026-09-28", "2030-01-01"]
    spec = {"ranges": {"all": ["2015-01-01", "2026-10-15"], "year": ["2026-01-01", "2026-12-31"], "past": ["2019-01-01", "2020-06-30"]}}
    assert timeline.ranges(spec) == {"all": ["2015-01-01", "2026-10-15"], "year": ["2026-01-01", "2026-10-15"],
                                     "past": ["2019-01-01", "2020-06-30"]}
    assert timeline.ranges(dict(spec, end_margin_days=30))["year"] == ["2026-01-01", "2026-10-31"]
    assert example["charts"]["cancer"]["ranges"]["all"][1] == "2026-10-15"


def test_emergency_marker_row_is_the_latest_value(example):
    """The emergency summary's tumour-marker row comes from the marker series when the case asks for it, so it can't go
    stale the way a retyped row did. Invented values (the example's series)."""
    from reports import emergency
    assert emergency.marker_row(example) == [], "off unless the case sets marker_row"
    example["emergency"] = dict(example["emergency"], marker_row=True)
    (d, v), (pd, pv) = example.marker[-1], example.marker[-2]
    row = emergency.marker_row(example)
    assert row[0][0] == "CA 27-29 (tumour marker)" and row[0][1].startswith(f"{v:g} U/mL (") and f"{pv:g} on " in row[0][1]
    example.marker.append(("2027-01-20", 51.0))   # a new year: the value before it keeps its year
    assert example.marker[-2] == ("2026-09-15", 47.0)
    assert emergency.marker_row(example)[0] == ["CA 27-29 (tumour marker)", "51 U/mL (47 on 9/15/2026)", "1/20/2027"]


def test_emergency_vitals_row_is_the_latest_measured_weight(example, tmp_path):
    """The weight row comes from the newest vitals line (not a weight the patient reported), with the latest recorded
    height, when the case asks for it. Invented notes."""
    from reports import emergency
    assert emergency.vitals_row(example) == [], "off unless the case sets vitals_row"
    example["emergency"] = dict(example["emergency"], vitals_row=True)
    assert emergency.vitals_row(example) == [["Weight", "144 lb", "9/28/2026"]], "the example's newest vitals line; no height"
    n = tmp_path / "n"
    n.mkdir()
    (n / "2026-03-02_oncology-follow-up_aa11bb22cc.md").write_text("Vitals:\nHeight: 64 in; Weight: 131 lb\n", encoding="utf-8")
    (n / "2026-03-20_telemedicine_dd33ee44ff.md").write_text("Her weight today is approximately 128 lb.\n", encoding="utf-8")
    (n / "2026-04-09_outpatient-visit_ab12cd34ef.md").write_text("Weight: 129.5 lb, Pain Scale: 0\n", encoding="utf-8")
    example.notes = n
    assert emergency.vitals_row(example) == [["Weight / height", "129.5 lb / 64 in", "4/9/2026"]]
    table = "Vital Signs\nDate | Type | Value\n03/02/2026 | Weight | 131.00\n03/02/2026 | BMI | 22.50\n03/02/2026 | Height | 64.00\n"
    (n / "2026-05-01_encounter-summary_ef56ab12cd.md").write_text(table, encoding="utf-8")
    assert emergency.vitals_row(example)[0][2] == "4/9/2026", "an export's older rows are not dated by the export"
    (n / "2026-05-02_encounter-summary_cd34ef56ab.md").write_text(table.replace("03/02", "04/20"), encoding="utf-8")
    assert emergency.vitals_row(example) == [["Weight / height", "131 lb / 64 in", "4/20/2026"]]
    (n / "2026-04-20_palliative-care-follow-up_ab34ef56cd.md").write_text("Telemedicine visit from her home.\n", encoding="utf-8")
    assert emergency.vitals_row(example)[0][2] == "4/9/2026", "nobody weighed her on a video call"


def test_a_carried_forward_karnofsky_score_is_not_this_visits():
    """2026-12-24: notes are pre-filled with the last recorded score and its date; only a changed number is the visit's own."""
    from reports.vitals import KPS_ROW, performance
    recorded = {"2024-02-10": 90}
    assert KPS_ROW.findall("02/10/2024 | Karnofsky performance status | 90") == [("02", "10", "2024", "90")]
    assert performance("Karnofsky 90% (Date: 02/10/2024)", "2025-03-02", recorded) is None
    assert performance("Karnofsky 90% (Date: 02/10/2024)", "2024-02-10", recorded) == (90, 90)
    assert performance("Karnofsky 70-80% (Date: 02/10/2024)", "2025-03-02", recorded) == (70, 80)
    assert performance("Karnofsky 80% (Date: 02/10/2024)", "2025-03-02", recorded) == (80, 80)
    assert performance("Karnofsky: 80%", "2025-03-02", recorded) == (80, 80)


def test_vitals_table_of_a_visit_record():
    """2026-12-24: C-CDA visit records list vitals one per row, without units; the BMI must confirm pounds and inches."""
    from reports.vitals import table_vitals
    rows = lambda d, **kv: "".join(f"{d} | {k.replace('_', ' ')} | {v}\n" for k, v in kv.items())
    t = (rows("03/02/2026", Weight="131.00", Height="64.00", BMI="22.50", Pain_Scale="3.00") + rows("04/09/2026", Weight="129.50", BMI="22.20")
         + rows("05/04/2026", Weight="59.00", Height="163.00", BMI="22.20") + rows("06/01/2026", Weight="130.00")
         + "06/01/2026 | WEIGHT CHECK | 130.00\n")
    v = table_vitals("Vital Signs\nDate | Type | Value\n" + t.replace("05/04/2026 | Height | 163.00\n", ""))
    assert v["weight"] == {"2026-03-02": 131.0, "2026-04-09": 129.5}, "kilograms, or no BMI to check against: left out"
    assert v["pain"] == {"2026-03-02": 3} and v["height"]["2026-04-09"] == 64.0



def test_introduction_page(example):
    """The one-page introduction: the case's prose with bold lead-ins, the latest values and care team, and the list
    of reports; no identity block. Invented values."""
    from reports import introduction
    page = introduction.html_doc(example, rows=[["White blood cells", "4.1 ×10³/µL", "9/14/2026"]])
    assert "<b>2015:</b> left lumpectomy" in page and "<p><b>Allergies:</b> sulfa (rash).</p>" in page
    assert "since 2023. She is on her fourth" in page, "pieces of a section run on as one paragraph"
    assert "4.1 ×10³/µL" in page and "Dr. Owen Tremblay</b>, Example Cancer Center" in page
    assert "<b>Disease course overview</b><span>Disease sites" in page
    assert "prepared 10/1/2026 from her records through 10/1/2026" in page and "Date of birth" not in page
    assert introduction.lead("The 3/2/2026 dose was held for low counts: ANC 0.9.").startswith("The 3/2/2026"), "a lead-in is short"


def test_introduction_word_version(example, tmp_path):
    """The editable Word copy gets the same content as the PDF: lead-ins split out, the side column, the full
    disclaimer. Builds the .docx too when Node and the docx package are installed. Invented values."""
    import shutil, subprocess, json, zipfile
    from reports import common, introduction
    rows = [["White blood cells", "4.1 ×10³/µL", "9/14/2026"]]
    data = introduction.docx_data(example, rows, tmp_path / "intro.docx")
    pieces = [p for s in data["sections"] for p in s["pieces"]]
    assert ["2015:", pieces[[p[0] for p in pieces].index("2015:")][1]] in pieces and ["Allergies:", "sulfa (rash)."] in pieces
    assert data["labs"] == rows and data["team"] and data["reports"] and data["disclaimer"] == example.disclaimer_full
    assert "prepared 10/1/2026" in data["sub"] and "Date of birth" not in json.dumps(data)
    if not shutil.which("node") or not (common.HERE / "node_modules" / "docx").exists():
        return
    src = tmp_path / "intro.json"
    src.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["node", str(common.HERE / "introduction_docx.js"), str(src)], check=True, cwd=common.HERE)
    xml = zipfile.ZipFile(tmp_path / "intro.docx").read("word/document.xml").decode("utf-8")
    assert "sulfa (rash)." in xml and "Disease course overview" in xml and "4.1 ×10³/µL" in xml


def test_introduction_text_is_audited(example):
    from reports import audit
    keys = {c["key"] for c in audit.introduction_claims()}
    assert "introduction/2015-left-lumpectomy-and-sentinel-node-biopsy-2" in keys and len(keys) == 13


def test_blood_count_labels_do_not_overlap(example, monkeypatch):
    """A lowest value drawn shortly before the latest one keeps its label clear of the latest value's."""
    import re
    from reports import blood_counts as bc
    monkeypatch.setattr(bc, "BC", {"start": "2025-01-01", "end": "2026-03-20"})
    days = ["2025-02-01", "2025-09-01", "2026-02-10", "2026-03-01"]
    data = {"WBC": dict(zip(days, [6, 5, 2.0, 2.1])), "ANC": dict(zip(days, [3, 4, 0.7, 0.8])),
            "HGB": dict(zip(days, [13, 12, 9.8, 11.2])), "PLT": dict(zip(days, [250, 90, 200, 140]))}
    svg = bc.chart(data)
    labels = re.findall(r'<text x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)" font-size="10" font-weight="600"[^>]*>([^<]+)<', svg)
    assert len(labels) == 8
    boxes = []
    for x, y, anchor, text in labels:
        x, y, w = float(x), float(y), 6 * len(text)
        boxes.append((x - w if anchor == "end" else x, y - 8, x if anchor == "end" else x + w, y + 2))
    assert all(b[2] <= 1320 for b in boxes)
    for i, a in enumerate(boxes):
        assert not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for b in boxes[:i])


def test_blood_counts_use_the_labs_own_ranges(example):
    """2026-12-30: a lab whose platelet range starts at 130 had 142 marked low in one report's typical range. The case's
    cycles_tests ranges apply to the blood counts report too; a null keeps the default."""
    from reports import blood_counts as bc
    panels = [["PLT", "Platelets", "u", 150, 400, []], ["HGB", "Hemoglobin", "u", 12.0, 15.5, []]]
    assert bc.lab_ranges(panels, {"PLT": [None, None, 130]}) == [("PLT", "Platelets", "u", 130, 400, []), ("HGB", "Hemoglobin", "u", 12.0, 15.5, [])]
    assert bc.lab_ranges(panels, {}) == [tuple(p) for p in panels]
