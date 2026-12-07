// Editable Word version of the patient introduction. Content comes from the JSON written by introduction.py (from the
// case file's ``introduction:`` section): the narrative on the left, latest values, care team and the reports list on the right.
// Usage: node introduction_docx.js introduction.json     (needs `npm install` in reports/, which installs the docx package)
const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle, AlignmentType,
  Footer, PageNumber, TableLayoutType, VerticalAlign,
} = require("docx");

const data = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const FONT = "Calibri";
const MARGIN = 640;                    // ~0.44", close to the PDF's 11 mm
const W = 12240 - 2 * MARGIN;          // Letter width minus margins, in DXA
const SIDE = 3500, GAP = 280, MAIN = W - SIDE;
const GRID = "BFBFBF", FILL = "F4F3EF", INK = "1F2937", MUTED = "6B7280";
const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const noBorders = { top: none, bottom: none, left: none, right: none };

const run = (text, o = {}) => new TextRun({ text, font: FONT, size: o.size || 18, bold: o.bold, color: o.color || INK });
const para = (children, o = {}) => new Paragraph({ children: Array.isArray(children) ? children : [children],
  spacing: { before: o.before || 0, after: o.after ?? 70, line: o.line || 250 }, alignment: o.align, keepNext: o.keepNext });
const heading = (text, o = {}) => new Paragraph({ children: [run(text, { size: o.size || 20, bold: true })],
  spacing: { before: o.before ?? 120, after: 40 }, keepNext: true,
  border: o.rule === false ? undefined : { bottom: { style: BorderStyle.SINGLE, size: 4, color: GRID, space: 1 } } });
const lead = ([l, rest], size) => (l ? [run(l + " ", { bold: true, size }), run(rest, { size })] : [run(rest, { size })]);

// --- left column: the narrative ----------------------------------------------------------------------------------------
const main = [];
data.sections.forEach((s, i) => {
  main.push(heading(s.heading, { before: i === 0 ? 0 : 120 }));
  if (s.paragraphs) s.pieces.forEach((p) => main.push(para(lead(p))));
  else main.push(para(s.pieces.flatMap((p, j) => (j ? [run(" "), ...lead(p)] : lead(p)))));
});
if (data.foot) main.push(para(run(data.foot, { size: 15, color: MUTED }), { before: 60 }));

// --- right column: latest values, care team, reports ------------------------------------------------------------------
const cellBorders = { top: none, bottom: { style: BorderStyle.SINGLE, size: 2, color: "E5E5E5" }, left: none, right: none };
const small = (children, width, o = {}) => new TableCell({ width: { size: width, type: WidthType.DXA }, borders: cellBorders,
  verticalAlign: VerticalAlign.TOP, margins: { top: 15, bottom: 15, left: 40, right: 40 },
  children: [new Paragraph({ children, spacing: { after: 0, line: 230 }, alignment: o.align })] });
const sideTable = (widths, rows) => new Table({ width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA },
  columnWidths: widths, layout: TableLayoutType.FIXED, borders: { ...noBorders, insideHorizontal: none, insideVertical: none },
  rows: rows.map((cells) => new TableRow({ cantSplit: true, children: cells.map((c, j) => small(c, widths[j])) })) });

const side = [];
if (data.labs.length) {
  side.push(heading("Latest values", { before: 0, size: 18 }));
  side.push(sideTable([1250, 1350, SIDE - 2600 - 60], data.labs.map(([a, b, c]) => [
    [run(a, { size: 15 })], [run(b, { size: 15, bold: true })], [run(c, { size: 14, color: MUTED })]])));
}
if (data.team.length) {
  side.push(heading("Care team", { before: 140, size: 18 }));
  side.push(sideTable([SIDE - 60], data.team.map(([r, n, p]) => [[
    run(r, { size: 14, color: MUTED }), new TextRun({ break: 1 }), run(n, { size: 15, bold: true }), ...(p ? [run(", " + p, { size: 15 })] : [])]])));
}
if (data.reports.length) {
  const box = [heading(data.reports_title, { before: 0, size: 18, rule: false }),
    ...data.reports.map(([t, what]) => new Paragraph({ spacing: { after: 50, line: 220 },
      children: [run(t, { size: 15, bold: true }), new TextRun({ break: 1 }), run(what, { size: 14, color: MUTED })] }))];
  side.push(para(run(""), { after: 80 }));
  side.push(new Table({ width: { size: SIDE - 60, type: WidthType.DXA }, columnWidths: [SIDE - 60], layout: TableLayoutType.FIXED,
    borders: { ...noBorders, insideHorizontal: none, insideVertical: none },
    rows: [new TableRow({ children: [new TableCell({ width: { size: SIDE - 60, type: WidthType.DXA }, borders: noBorders,
      shading: { type: ShadingType.CLEAR, fill: FILL, color: "auto" }, margins: { top: 80, bottom: 40, left: 120, right: 120 }, children: box })] })] }));
}
if (!side.length) side.push(para(run("")));

// --- page --------------------------------------------------------------------------------------------------------------
const body = [];
body.push(para(run(data.title, { size: 30, bold: true }), { after: 10 }));
body.push(new Paragraph({ children: [run(data.sub || "", { size: 16, color: MUTED })], spacing: { after: 120 },
  border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: INK, space: 3 } } }));
body.push(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [MAIN, SIDE], layout: TableLayoutType.FIXED,
  borders: { ...noBorders, insideHorizontal: none, insideVertical: none },
  rows: [new TableRow({ children: [
    new TableCell({ width: { size: MAIN, type: WidthType.DXA }, borders: noBorders, margins: { left: 0, right: GAP }, children: main }),
    new TableCell({ width: { size: SIDE, type: WidthType.DXA }, borders: noBorders, margins: { left: 0, right: 0 }, children: side }),
  ] })] }));

const footer = new Footer({ children: [
  new Paragraph({ children: [run(data.disclaimer, { size: 13, color: MUTED })], spacing: { after: 0 } }),
  new Paragraph({ alignment: AlignmentType.RIGHT, children: [
    run(data.title + " · page ", { size: 13, color: MUTED }),
    new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 13, color: MUTED }),
    run(" of ", { size: 13, color: MUTED }),
    new TextRun({ children: [PageNumber.TOTAL_PAGES], font: FONT, size: 13, color: MUTED })] }),
] });

const doc = new Document({
  creator: data.creator || "Family", title: data.title, description: "A one-page introduction for a new doctor",
  styles: { default: { document: { run: { font: FONT, size: 18 } } } },
  sections: [{ properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 560, bottom: 640, left: MARGIN, right: MARGIN, footer: 300 } } },
    footers: { default: footer }, children: body }],
});
Packer.toBuffer(doc).then((buf) => fs.writeFileSync(data.out, buf));
