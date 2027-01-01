# Changelog

## Unreleased

- **Documentation:** a getting-started guide (Windows, macOS, Linux), a routine for new records, a guide to the source
  audit, an architecture overview with a diagram, troubleshooting and FAQ, CONTRIBUTING and SECURITY.
- **Weekly treatment news** (`python -m reports.news`): an optional two-page PDF of published trial results, approvals and
  recalls that bear on the patient's treatment, with clickable references. `scan` checks FDA approvals and recalls, PubMed and
  followed trials using only the generic terms in `topics.yaml`; `build` refuses an item or reference already reported unless
  it is marked as an update, dead links and a third page. `docs/treatment-news.md` has the weekly procedure and how to
  schedule it with Claude; `examples/news` has two issues for the fictional patient, citing real studies.
- **Chemotherapy cycles report** (`cycles`): the latest completed cycle by day of cycle (blood counts, red cells, liver
  tests, the tumour marker, CTCAE grades), the cycle in progress beside it, every cycle as a day-by-day calendar of
  doses given, not given, not confirmed or expected, the same tests overlaid cycle over cycle, and a summary table
  with side effects and a family symptom log. A scheduled dose counts as given only when an infusion record lists it.
  `python -m reports cycles --discover` proposes regimens and infusion records from the notes. The example case
  shows it with a held dose and a late cycle. It tracks the last four cycles (`show_cycles`).
- **Cycles report, overview first:** page 1 is now every tracked cycle day by day with the cycle summary; the latest
  completed cycle's detail follows. It now charts creatinine, total bilirubin (CTCAE grades by multiples of the upper
  limit), albumin, calcium and red-cell size (MCV), the last three on a scale around their normal range. A value
  outside the normal range is marked even where CTCAE has no grade. The summary names creatinine or bilirubin only in
  a cycle where it was high. `cycles_tests` sets the patient's lab's own ranges. Each detail chart labels the cycle in
  progress's latest value on its own line under the title ("C3 day 1: 41"), so a lone new result isn't just a faint dot.
  With two tests in one chart, the upper line is labelled above and the lower below, so neither hides the other.
- **The lab's own normal ranges:** the blood counts report uses the ranges set in `cycles_tests` too, so both reports mark
  the same values, and the cycles report says which tests use the lab's range and which a typical adult one.
- **Cycles that start early:** a listed day 1 can start a cycle early (after a skipped dose); the cycle before ends
  the day before, and its later dose days are dropped.
- **Family symptom log:** each cycles build writes a one-row-per-day log sheet for the cycle in progress, with dates
  and dose days filled in, as a page to print and a spreadsheet. Kept with the records, the filled-in sheet is read on
  every build and each cycle's log is summarized by fixed rules into the report's side effects, marked "Family log"
  (days logged, highest temperature and any fever, symptoms and scores with their days).
- **Lab values from C-CDA visit summaries:** result rows (one value and date per row) are read alongside visit-note
  lab tables, with the unit checked. The blood-count chart draws only values inside its time window.
- **Tumour-marker cross-check:** the source audit checks the marker series (e.g. a family spreadsheet) against the lab
  results in the notes, date by date: confirmed, differs, not found, or before the notes' results begin. Days with two
  different results, as when a lab runs an old and a new test side by side, are listed with the one the series uses.
  `tumor_marker.changes` shades such a test change on the timeline's marker line, explained on hover.
- **Source audit and Ollama restarts:** local-model trouble is named (connection refused, timeout, or Ollama's HTTP
  status and message) and transient failures are retried before the check is switched off.
- **Source audit context:** `[llm] audit_num_ctx` sets the local model's context window for the audit (default 8192).
  The evidence budgets grow with it; 16384 fits a 14B model in 16 GB of video memory.
- **Source audit, readable and repeatable answers:** the local model's answer is capped (about two facts per clause,
  at most 20, each fact and quote of limited length), so a model that repeats a fact or lists facts from the excerpts
  no longer runs past its answer limit into unreadable JSON; a fact listed twice counts once, and answers cached as
  unreadable are asked again. The evidence passages are now chosen in a fixed order, so a rerun builds the same
  prompts, hits the cache, and gives the same verdicts (before, about 20 statements were re-checked on every run).
- **Rolling chart ranges:** a case value can be `@today+N` or `@today-N` (days from the build date), so a "present"
  window written as `[from, "@today+14"]` moves forward with every build. A range end later than today plus
  `end_margin_days` (default 14) is trimmed to it, so a full-year window stops near today. Before, a fixed end could
  leave the newest visits off the chart.
- **Cycles: schedule changes:** a regimen can change schedule partway (`schedule_changes: [[from, {length, days}]]`,
  e.g. days 1, 8 and 15 every 28 days to days 1 and 8 every 21). The change starts a cycle on its date, each cycle
  keeps its own schedule, and the symptom log sheet marks that cycle's own dose days.
- **Cycles: today's line:** when today falls a few days after a dose, the dose note runs past today's line; the line
  now stops above the note instead of being drawn through its text.
- **Timeline: Treatments table in date order:** the table listed therapies group by group (systemic, bone, radiation,
  infection), so early radiation came after the last systemic line. All rows are now sorted by start date.
- **Emergency summary, always-current values:** `emergency.marker_row: true` adds the tumour marker's latest value
  (with the one before it) from the case's marker series, and `emergency.vitals_row: true` the latest measured weight
  (a vitals line, not a weight the patient reported) with the latest recorded height. Both are read on every build, so
  "Latest values" needs no hand-typed rows that go stale.
- **Patient introduction** (`introduction`): a one-page narrative for a doctor new to the patient's care (history,
  current treatment and plan, surgery and hospital stays, other health issues), with the emergency summary's latest
  values and care team and a short list of the detailed reports beside it. No name or date of birth by design. Each
  piece of the text is a source-audit statement. The example case and the README gallery show it.
- **Patient introduction, editable:** an editable Word copy (`.docx`) is written beside the PDF, with the same content
  and layout (needs Node.js and `npm install` in `reports/`, like the emergency summary's Word file).
- **Subfolders:** each source folder is read recursively (a portal download often unpacks into a subfolder).
- **Leak check:** `pipeline verify` no longer mistakes the pipeline's own all-digit document ids for record numbers.
- **Gathering records:** a guide to which portal records are worth downloading, and how detailed.
- **Image files:** PNG, JPEG and TIFF (one page per frame) are read with OCR in sources with `ocr = true`, so a report
  that exists only as a screenshot can be used. Screenshots are enlarged before recognition. "XR"/"XRAY" reports are
  typed as imaging.
- **Example case:** now covers every report, with generated fictional notes (lab tables, vital signs, medication
  lists, running history) and citations. The README shows screenshots from it.
- **Implants:** a case can list implanted devices (component, specification, manufacturer, catalog number, status),
  shown with the new `implants` table kind. De-identification keeps what a surgeon needs: GS1 device identifiers and
  catalog numbers (they name the product, not the patient's device), including unlabelled repeats in an implant log.
  Serial and lot numbers are still redacted; "Lot no." is now an ID label.
- **Fixes:**
  - Neutrophils from a manual differential (labelled "ANC (M)") are read alongside the automated count, in the blood
    counts and cycles reports.
  - "female" and "male" are medical terms, so a stray registry entry can't redact them as a name.
  - The source audit no longer strips "<...>" from note text, which had deleted text between a lab range's "<" and a
    later ">".
  - A document made only of scanned pages no longer breaks a run; the log names its source.
  - On scanned pages, a short name part spelled like a grammar word no longer hides that word throughout. Only a fixed
    list of fully lowercase words is spared; capitalized and misread forms are still redacted. Rerun to restore them.
  - Unreadable model answers are cached, so audits don't re-ask.
  - The source audit sizes the evidence it shows the local model in estimated tokens, with room for the answer.
    Number-dense notes (lab tables, a marker spreadsheet) had overflowed the model's context within the character
    budget, so prompts were cut and some answers came back unreadable. A statement citing many notes now shows a
    passage from each, rather than only the first few.
  - The source audit shows the local model each cited quote first, then the claim's other details while they fit.
    Matches near the top of a long note (a running history, a spreadsheet's newest rows) had crowded out the quoted
    passage, so some statements were judged without it. A note cited more than once is shown once.
  - The vitals subtitle no longer says "rose to a peak" when the first weight is the peak.
  - Vitals: a weight the patient reports as one value at a telemedicine visit ("weight today is approximately …",
    "current weight is around …") is charted like a reported range; a usual weight is not. Weight labels that crowd
    the recent end of the chart are stacked below the data with leader lines.
  - Cycles report: a long dose note wraps before the next dose or the "today" line instead of running into it, and the
    "today" label stays on the page at the end of a cycle.
  - Cycles report: a dose note no longer fails when today falls a day after the dose; it runs past today's line.
- **Over-redaction fix, labels after a name:** a page header that ran the patient's name into the next label ("... Note
  Date:") made "Note" a surname, which was then redacted in every document. Rerun the pipeline if ordinary words are
  missing from your notes.
- **Vitals from C-CDA visit records:** the weight chart and the emergency summary also read the Vital Signs table
  (weight, height, pain) and dated Karnofsky scores. A weight counts only when the BMI confirms pounds and inches; table
  weights on telemedicine days and Karnofsky scores merely carried forward into a note are left out.
- **Lab rows with skipped cells:** a visit-note lab row with fewer values than dates is used when results in other notes
  leave only one possible date for a value; anything ambiguous is still skipped.
- **Whole-record C-CDA exports:** the lab results table and the Medications Administered table of a full patient export
  are read. Lab values join the blood counts and the tumour-marker check; `cycles --discover` takes dose dates from the
  record of medications given, not from orders.
- **Test names joined to the patient's name:** when a detected name holds known medical terms beside the patient's own
  name ("<test name> <patient name>"), only the terms at its edges are released; everything else stays redacted. Near-match
  search on scanned pages, and the leak check, no longer look for name parts that are listed medical terms.
- **`pipeline audit --entity ID`** describes one redacted entity word by word as flags, never the words.
- **`pipeline doctor`** summarizes zip files in the source folders: counts, sizes and standard formats, never names.
- **Cycles: dose changes within a cycle:** the cycle summary shows a new dose level that starts partway through a cycle,
  with its day, not only the level at day 1.
- **Source audit: whole doses with a decimal:** "640.0 mg", as C-CDA exports write it, now matches a claim's "640 mg".
- **Blood counts chart:** the latest value of each panel is labelled in a right margin, clear of the lowest value's label,
  and the dose rows are further apart.

- **Privacy fix, doubled text:** some PDFs draw bold text twice, and it extracted with every character doubled
  ("DDOOBB"), so a name, date of birth or ID printed that way was not redacted, and the leak check missed it. Such pages are
  now read once, and the leak check fails on known identifiers in doubled form and warns on any doubled text.
  **Rerun the pipeline** (0.8.9); PDFs are read again, which takes a few minutes.
- **Cycles report, treatment timeline:** page 2 is the case's treatment chart zoomed to the regimen, from two weeks before
  its first dose to today (or its end), with a key. A new regimen gets its own report and window.
  The regimen's bar shows each dose, and every dose change is marked with a line down to the tumour marker's chart, dated by
  the first dose given at the new level.
- **Timeline charts:** the newest events' numbers are no longer cut off at the right edge, and windows of a few months get
  day ticks.
- **Pathology report:** a result can be `inc`, not detected but not ruled out (e.g. too little tumour DNA in the sample).

## 0.9.0 (continued, before the first push)

- **Source audit** (`python -m reports audit`, run after every build): every statement in a case cites a published
  note and a verbatim quote, a family report, or a records-wide search for "not in the records". The local checks
  confirm the quote and every date, dose, drug and clinician. The local model then reads each statement fact by
  fact. A case can mark notes as authoritative for what they cover, and record hand-review notes. The appendix PDF
  lists every statement with its sources, worklist first.
- **De-identification:** specimen accession numbers in lab-order logs and implant device IDs are now redacted.
- **Word files:** headers and footers are read, and an "Updated <date>" line dates a document.
- **Privacy hook:** a bare folder name in prose no longer trips it.

## 0.9.0 (first public release)

- **De-identification pipeline** (`python -m pipeline`): runs locally. It reads PDF (text and scanned, with
  Tesseract OCR), Word, Excel, plain text and C-CDA XML records. Detection combines rules, the user's identifier
  list and a local model through Ollama, with corpus-wide propagation of every name and ID. A leak check gates
  publishing. Output is chronological de-identified notes with dates, note types and the patient's age.
- **`pipeline doctor`**: checks Python, RAM and GPU memory (NVIDIA, AMD, Apple Silicon, CPU) and Ollama, picks the
  best installed tested model or suggests one (it never downloads), and checks the optional tools. `--bench`
  scores a model on a synthetic note.
- **Report engine** (`python -m reports build`): treatment timelines (interactive and PDF), a treatments table,
  pathology and genomics, blood counts, vitals, a medication timeline, a disease overview, open questions, and an
  emergency summary (PDF and Word). Everything is driven by a per-patient case file.
- **Privacy guardrails for Claude Code**: permission deny rules and a hook that refuses shell access to the raw and
  private folders.
- A fictional example case, and regression tests on invented records only.
