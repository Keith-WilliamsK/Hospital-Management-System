// Builds docs/Hospital_Management_System_Slides.pptx (editable PowerPoint, 20 slides with speaker notes).
// Needs Node.js and pptxgenjs:   npm install pptxgenjs     then   node tools/build_slides.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const DOCS = path.join(ROOT, "docs");
const NOTES = JSON.parse(fs.readFileSync(path.join(__dirname, "slide_notes.json"), "utf8")).notes;

// ---------------------------------------------------------------- look
const COL = {
  dark: "0F2A3A", light: "F6F8F5", light2: "E6EEEB", ink: "0F2A3A", muted: "4A5D66",
  teal: "1E7A70", coral: "F08A5D", coralText: "B0532C", line: "CFDCD8", card: "FFFFFF",
  darkCard: "173B4F", darkLine: "2C5568", onDark: "F6F8F5", onDarkMuted: "B9CFCB", codeBg: "0F2A3A",
  codeText: "F6F8F5", codeComment: "8FD3C8",
};
const THEME = {
  name: "Hospital Management System",
  headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: COL.dark, lt1: "FFFFFF", dk2: COL.teal, lt2: COL.light2, accent1: COL.teal, accent2: COL.coral,
            accent3: COL.muted, accent4: COL.line, accent5: COL.darkCard, accent6: COL.coralText,
            hlink: COL.teal, folHlink: COL.muted },
};
const MONO = "Courier New";
const W = 13.333, X0 = 0.6, CW = 12.133, TOP = 1.75;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Hospital Management System";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };

// ---------------------------------------------------------------- layouts
function contentLayout(name, bg, titleColor, eyebrowColor, footColor) {
  pres.defineSlideMaster({
    title: name,
    background: { color: bg },
    objects: [
      { placeholder: { options: { name: "eyebrow", type: "body", x: X0, y: 0.38, w: CW, h: 0.35, fontSize: 12,
          bold: true, color: eyebrowColor, charSpacing: 2, margin: 0, valign: "middle" }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: X0, y: 0.75, w: CW, h: 0.8, fontSize: 32,
          bold: true, color: titleColor, margin: 0, valign: "top", align: "left" }, text: "" } },
      { text: { text: "Hospital Management System · Group [__]", options: { x: X0, y: 6.95, w: 8, h: 0.3,
          fontSize: 11, color: footColor, margin: 0 } } },
    ],
    slideNumber: { x: W - 1.4, y: 6.95, w: 0.8, h: 0.3, fontSize: 11, color: footColor, align: "right" },
  });
}
contentLayout("CONTENT_LIGHT", COL.light, COL.ink, COL.teal, COL.muted);
contentLayout("CONTENT_TINT", COL.light2, COL.ink, COL.teal, COL.muted);
contentLayout("CONTENT_DARK", COL.dark, COL.onDark, COL.onDarkMuted, COL.onDarkMuted);
contentLayout("CLOSING", COL.teal, COL.onDark, "E3F1EE", "E3F1EE");
pres.defineSlideMaster({ title: "COVER", background: { color: COL.dark }, objects: [],
  slideNumber: { x: W - 1.4, y: 6.95, w: 0.8, h: 0.3, fontSize: 11, color: COL.onDarkMuted, align: "right" } });

// ---------------------------------------------------------------- helpers
let current = null;
function slide(id, layout, section, eyebrow, title) {
  if (section) pres.addSection({ title: section });
  const s = pres.addSlide({ masterName: layout, sectionTitle: lastSection(section) });
  if (eyebrow) s.addText(eyebrow.toUpperCase(), { placeholder: "eyebrow" });
  if (title) s.addText(title, { placeholder: "title" });
  if (NOTES[id]) s.addNotes(NOTES[id]);
  current = s;
  return s;
}
let _section = null;
function lastSection(sec) { if (sec) _section = sec; return _section; }

function card(s, x, y, w, h, { tag, title, body, hot = false, dark = false, tagColor, titleSize = 18 } = {}) {
  const runs = [];
  const push = (text, opt) => { if (runs.length) runs[runs.length - 1].options.breakLine = true; runs.push({ text, options: opt }); };
  if (tag) push(tag.toUpperCase(), { fontSize: 11, bold: true, charSpacing: 1,
                                    color: tagColor || (hot ? COL.coralText : (dark ? COL.coral : COL.teal)), paraSpaceAfter: 4 });
  if (title) push(title, { fontSize: titleSize, bold: true, color: dark ? COL.onDark : COL.ink, paraSpaceAfter: 4 });
  if (body) push(body, { fontSize: 14, color: dark ? COL.onDarkMuted : COL.muted });
  s.addText(runs, { x, y, w, h, shape: pres.ShapeType.rect, isTextBox: true, valign: "top",
    fill: { color: dark ? COL.darkCard : COL.card }, line: { color: hot ? COL.coral : (dark ? COL.darkLine : COL.line), width: hot ? 1.5 : 1 },
    margin: [10, 14, 10, 14] });
}

function grid(s, items, cols, y, h, gap = 0.3, opts = {}) {
  const w = (CW - gap * (cols - 1)) / cols;
  items.forEach((it, i) => card(s, X0 + (i % cols) * (w + gap), y + Math.floor(i / cols) * (h + gap), w, h, { ...opts, ...it }));
}

function code(s, lines, x, y, w, h, size = 13) {
  const runs = lines.map((ln, i) => {
    const [src, comment] = ln.split("#");
    const parts = [{ text: src.replace(/ /g, " "), options: { color: COL.codeText } }];
    if (comment !== undefined) parts.push({ text: "#" + comment, options: { color: COL.codeComment } });
    parts[parts.length - 1].options.breakLine = i < lines.length - 1;
    return parts;
  }).flat();
  s.addText(runs, { x, y, w, h, shape: pres.ShapeType.rect, fill: { color: COL.codeBg }, line: { color: COL.codeBg },
    fontFace: MONO, fontSize: size, valign: "top", margin: [12, 16, 12, 16], isTextBox: true });
}

function lead(s, text, y, color = COL.muted, size = 16) {
  s.addText(text, { x: X0, y, w: CW, h: 0.6, fontSize: size, color, margin: 0, isTextBox: true, valign: "top" });
}

function table(s, rows, y, colW, { size = 14, dark = false } = {}) {
  const head = { bold: true, color: COL.onDark, fill: { color: dark ? COL.teal : COL.dark } };
  const body = { color: dark ? COL.onDark : COL.ink, fill: { color: dark ? COL.darkCard : COL.card } };
  const data = rows.map((r, i) => r.map(t => ({ text: t, options: i === 0 ? head : body })));
  s.addTable(data, { x: X0, y, w: CW, colW, fontSize: size, fontFace: "Calibri", valign: "middle",
    border: { type: "solid", pt: 0.75, color: dark ? COL.darkLine : COL.line }, margin: [4, 8, 4, 8] });
}

function picture(s, file, x, y, maxW, maxH, alt) {
  const p = path.join(DOCS, file);
  const { w: pw, h: ph } = pngSize(p);
  let w = maxW, h = maxW * ph / pw;
  if (h > maxH) { h = maxH; w = maxH * pw / ph; }
  s.addShape(pres.ShapeType.rect, { x, y, w: maxW, h: maxH, fill: { color: "FFFFFF" }, line: { color: COL.line, width: 1 } });
  s.addImage({ path: p, x: x + (maxW - w) / 2, y: y + (maxH - h) / 2, w, h, altText: alt });
}
function pngSize(p) {
  const b = fs.readFileSync(p);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}

// ---------------------------------------------------------------- 1 cover
let s = slide("cover", "COVER", "Introduction · Member 1");
s.addText("OBJECT-ORIENTED PROGRAMMING · PROJECT-BASED EXAMINATION · GROUP [__]", { x: X0, y: 0.6, w: CW, h: 0.35,
  fontSize: 12, bold: true, charSpacing: 2, color: COL.onDarkMuted, margin: 0, isTextBox: true });
s.addText("Hospital Management System", { x: X0, y: 1.5, w: CW, h: 1.2, fontSize: 54, bold: true, color: COL.onDark,
  margin: 0, isTextBox: true });
s.addText("An object-oriented design and implementation in Python 3: patients, staff, records, wards, pharmacy, triage and insured billing.",
  { x: X0, y: 2.75, w: 10.5, h: 0.8, fontSize: 18, color: COL.onDarkMuted, margin: 0, isTextBox: true });
[["52", "main classes in 18 modules"], ["7", "design patterns"], ["117", "automated tests, all passing"],
 ["95%", "of code exercised by tests"]].forEach(([num, label], i) => {
  const w = (CW - 0.9) / 4;
  s.addText([{ text: num, options: { fontSize: 40, bold: true, color: COL.coral, breakLine: true } },
             { text: label, options: { fontSize: 14, color: COL.onDarkMuted } }],
    { x: X0 + i * (w + 0.3), y: 4.0, w, h: 1.5, shape: pres.ShapeType.rect, fill: { color: COL.darkCard },
      line: { color: COL.darkLine }, valign: "top", margin: [12, 16, 12, 16], isTextBox: true });
});
s.addText("Presented by [Member 1] · [Member 2] · [Member 3] · [Member 4] · [Member 5] · [Member 6]",
  { x: X0, y: 6.4, w: 11, h: 0.35, fontSize: 13, color: COL.onDarkMuted, margin: 0, isTextBox: true });

// ---------------------------------------------------------------- 2 team
s = slide("team", "CONTENT_LIGHT", null, "Introduction · Member 1", "Six members, one milestone each");
table(s, [["Member", "Name · Reg. No.", "Presents", "Slides"],
  ["1", "[Name · Reg. No.]", "Problem, patient journey, architecture", "1–5"],
  ["2", "[Name · Reg. No.]", "Milestone 1 · Design & UML", "6–8"],
  ["3", "[Name · Reg. No.]", "Milestone 2 · Encapsulation, validation, logins", "9–11"],
  ["4", "[Name · Reg. No.]", "Milestone 3 · Inheritance & reuse", "12–13"],
  ["5", "[Name · Reg. No.]", "Milestone 4 · Polymorphism & patterns", "14–16"],
  ["6", "[Name · Reg. No.]", "Milestone 5 · Integrity, testing, live demo", "17–20"]], TOP, [1.3, 3.4, 5.4, 2.033], { size: 15 });

// ---------------------------------------------------------------- 3 problem
s = slide("problem", "CONTENT_TINT", null, "The problem · Member 1", "In a hospital, small data errors hurt people");
grid(s, [
  { tag: "Patient safety", title: "Wrong drug", body: "A penicillin-allergic patient is prescribed amoxicillin. Expired stock is handed out." },
  { tag: "Capacity", title: "Double-booked", body: "Two patients assigned one bed. A doctor booked twice for the same slot." },
  { tag: "Money", title: "Wrong bill", body: "A service charged twice, insurance cover exceeded, a patient overpays." },
  { tag: "Records", title: "History edited", body: "A diagnosis quietly changed, or written by someone not allowed to." },
  { tag: "Process", title: "Steps skipped", body: "Medicine dispensed twice; a patient discharged who was never admitted." },
  { tag: "Our goal", title: "Impossible by design", body: "Every rule lives inside the objects, so no screen or user can bypass it.", hot: true },
], 3, TOP, 2.2);

// ---------------------------------------------------------------- 4 journey
s = slide("journey", "CONTENT_LIGHT", null, "Scope · Member 1", "The system follows the whole patient journey");
{
  const steps = ["Registration", "Appointment", "Vital signs", "Consultation & diagnosis", "Lab tests", "Prescription",
    "Pharmacy dispensing", "Admission", "Ward transfer", "Discharge", "Emergency triage", "Invoice with insurance", "Payment"];
  let x = X0, y = TOP;
  steps.forEach(t => {
    const w = 0.5 + t.length * 0.115;
    if (x + w > X0 + CW) { x = X0; y += 0.62; }
    const on = t === "Emergency triage";
    s.addText(t, { x, y, w, h: 0.48, shape: pres.ShapeType.roundRect, rectRadius: 0.24, align: "center", valign: "middle",
      fontSize: 14, bold: true, color: COL.ink, fill: { color: on ? COL.coral : COL.card },
      line: { color: on ? COL.coral : COL.line }, margin: 0, isTextBox: true });
    x += w + 0.18;
  });
}
grid(s, [
  { title: "Behind the scenes", body: "Staff payroll, SMS and email notifications, an audit log of every event, management reports." },
  { title: "Key assumptions", body: "Money in UGX as exact Decimal. Clinics Mon–Sat 08:00–17:00. Bed-days by midnight census." },
  { title: "Built with", body: "Python 3.8+, standard library only. A simulated clock makes every demo run identical." },
], 3, 4.05, 2.0);

// ---------------------------------------------------------------- 5 architecture
s = slide("architecture", "CONTENT_TINT", null, "Architecture · Member 1", "One facade, eight subsystems, 18 modules");
grid(s, [
  { title: "People", body: "people.py · records.py" },
  { title: "Clinical", body: "facilities.py · scheduling.py · admissions.py" },
  { title: "Pharmacy", body: "pharmacy.py" },
  { title: "Billing", body: "services.py · insurance.py · billing.py" },
  { title: "Emergency", body: "triage.py" },
  { title: "Events & logins", body: "events.py · accounts.py" },
  { title: "Foundations", body: "exceptions · validators · state · clock" },
  { title: "Hospital facade", body: "hospital.py: the one entry point", hot: true },
], 4, TOP, 1.55);
lead(s, "The model never prints or reads input. main.py and cli.py only display; every rule lives in the hospital package.", 5.45);

// ---------------------------------------------------------------- 6 class diagram
s = slide("m1-overview", "CONTENT_LIGHT", "Milestone 1 · Member 2", "Milestone 1 · Design & UML · Member 2", "Class diagram: all 52 classes");
picture(s, "class_diagram_overview_wide.png", X0, TOP, CW, 4.1,
  "Class diagram of all 52 classes in six panels: people and records; wards, admissions and appointments; pharmacy; billing and insurance; links between the groups; system classes");
lead(s, "Classes grouped by area, one panel each; the “links” panel shows how the areas connect.", 6.0);

// ---------------------------------------------------------------- 7 relationships
s = slide("m1-relations", "CONTENT_TINT", null, "Milestone 1 · Design & UML · Member 2", "Every relationship type, chosen for a reason");
table(s, [["Type", "Example", "Multiplicity", "Why this type"],
  ["Inheritance", "Surgeon → Doctor → StaffMember → Person", "—", "A true “is-a”"],
  ["Composition", "Patient ◆ MedicalRecord · Ward ◆ Bed", "1 → 1..200", "The part can’t exist alone"],
  ["Aggregation", "Department ◇ Staff · Hospital ◇ Patients", "1 → 0..*", "The part exists independently"],
  ["Association", "Appointment → Patient, Doctor", "0..* → 1", "Independent objects that refer to each other"],
  ["Dependency", "Invoice uses InsurancePlan", "—", "Used only inside a method"],
  ["Mixin", "Invoice, Admission → StateMachineMixin", "—", "Shared behaviour, no false “is-a”"]], TOP, [2.1, 4.6, 1.8, 3.633]);

// ---------------------------------------------------------------- 8 UML 1
s = slide("m1-uml", "CONTENT_LIGHT", null, "Milestone 1 · Design & UML · Member 2", "Detailed UML: attributes, methods, visibility");
picture(s, "uml_1_people_records.png", X0, TOP, 4.7, 4.95,
  "UML class diagram of people, staff hierarchy and medical records with attributes, methods, visibility and multiplicities");
[["Reading the notation", "+ public · # protected · − private. Italic = abstract class or method."],
 ["Three detailed views", "UML 1 people & records (shown) · UML 2 clinical operations · UML 3 billing, insurance & events."],
 ["Plus a state diagram", "The legal life-cycle of appointments, admissions, prescriptions and invoices."]]
  .forEach(([t, b], i) => card(s, 5.6, TOP + i * 1.75, 7.133, 1.5, { title: t, body: b }));

// ---------------------------------------------------------------- 9 encapsulation
s = slide("m2-encap", "CONTENT_TINT", "Milestone 2 · Member 3", "Milestone 2 · Encapsulation & abstraction · Member 3",
  "State is private; change goes through checks");
code(s, ["class Bed:", "    def __init__(self, ward, number):", "        self.__occupant = None   # private", "",
  "    @property", "    def occupant(self):       # read-only", "        return self.__occupant", "",
  "    def _occupy(self, patient): # protected", "        if not self.is_free:", "            raise CapacityError(...)",
  "        self.__occupant = patient"], X0, TOP, 6.9, 4.95, 14);
[["Private + properties", "Every attribute is __private. Identity is read-only; contact details have validating setters."],
 ["Read-only views", "Lists come back as tuples or frozensets: nobody can remove an allergy."],
 ["Abstraction", "7 abstract classes; callers just say hospital.admit(...)."]]
  .forEach(([t, b], i) => card(s, 7.8, TOP + i * 1.75, 4.933, 1.5, { title: t, body: b }));

// ---------------------------------------------------------------- 10 validation
s = slide("m2-validation", "CONTENT_LIGHT", null, "Milestone 2 · Encapsulation & abstraction · Member 3", "Invalid data never gets in");
table(s, [["Input we tried", "What the system answered"],
  ["Name “Mary 2”", "ValidationError: name cannot contain digits"],
  ["Birth date in 2099", "ValidationError: date of birth cannot be in the future"],
  ["Blood group “Z+”", "ValidationError: must be one of A+ … O−"],
  ["Temperature 60 °C", "ValidationError: temperature must be between 30 and 45"],
  ["Doctor licence “12345”", "ValidationError: must look like UMDPC-12345"],
  ["Payment of −5 or “ten”", "InvalidAmountError: must be a positive number"],
  ["Same national ID twice", "DuplicateRecordError: already registered"]], TOP, [4.4, 7.733]);
lead(s, "One validators module, 12 custom exception types, all checked before anything is stored.", 5.9);

// ---------------------------------------------------------------- 11 logins
s = slide("m2-logins", "CONTENT_TINT", null, "Milestone 2 · Staff logins · Member 3", "Staff log in; each role sees only its own actions");
table(s, [["Role", "After logging in, they can…"],
  ["Administrator", "register staff and create their logins, reset passwords, deactivate accounts, payroll, reports"],
  ["Receptionist", "register patients, assign the earliest free doctor, check in appointments, payments"],
  ["Doctor / Surgeon", "see my appointments, consult, prescribe, admit and discharge (surgeon: operations)"],
  ["Nurse", "sign up for night shifts, record vital signs, write nursing notes"],
  ["Pharmacist", "see waiting prescriptions, dispense, manage stock"]], TOP, [2.4, 4.733], { size: 13 });
[["Passwords never stored", "Only a salted hash, in a private attribute. verify() is the only way to check one."],
 ["3 wrong tries = locked", "Only the administrator can reset and unlock an account."],
 ["Enforced in the model", "Every action calls session.require(permission) first, not just a hidden menu."]]
  .forEach(([t, b], i) => card(s, 7.9, TOP + i * 1.45, 4.833, 1.3, { title: t, body: b, titleSize: 17 }));
lead(s, "Patients don’t log in. The administrator has overall power over staff and logins, but no clinical powers.", 6.3, undefined, 15);

// ---------------------------------------------------------------- 11 hierarchies
s = slide("m3-hierarchies", "CONTENT_TINT", "Milestone 3 · Member 4", "Milestone 3 · Inheritance & reuse · Member 4",
  "Six hierarchies from the real domain");
[["People", ["Person (abstract)", "├ Patient", "└ StaffMember (abstract)", "  ├ Doctor", "  │ └ Surgeon", "  ├ Nurse", "  └ Pharmacist"]],
 ["Wards", ["Ward (abstract)", "├ GeneralWard", "├ PaediatricWard", "├ MaternityWard", "└ IntensiveCareUnit"]],
 ["Billable services", ["BillableService (abstract)", "├ Consultation", "├ LabTest", "├ Procedure", "├ BedStay", "└ Medication"]]]
  .forEach(([tag, tree], i) => {
    const w = (CW - 0.6) / 3, x = X0 + i * (w + 0.3);
    s.addShape(pres.ShapeType.rect, { x, y: TOP, w, h: 3.55, fill: { color: COL.card }, line: { color: COL.line } });
    s.addText(tag.toUpperCase(), { x: x + 0.2, y: TOP + 0.15, w: w - 0.4, h: 0.3, fontSize: 11, bold: true, charSpacing: 1,
      color: COL.teal, margin: 0, isTextBox: true });
    code(s, tree, x + 0.2, TOP + 0.55, w - 0.4, 2.8, 13);
  });
lead(s, "Also: InsurancePlan → 3 strategies · EventListener → AuditLog, SMS, Email · StateMachineMixin reused by 4 classes. " +
  "Each base class writes shared logic once; subclasses add only what differs.", 5.5);

// ---------------------------------------------------------------- 12 risks
s = slide("m3-risks", "CONTENT_LIGHT", null, "Milestone 3 · Inheritance & reuse · Member 4", "Inheritance risks, and how we avoided them");
grid(s, [
  { tag: "Risk 1 · Fragile base class", body: "A subclass overrides a public method and skips a safety check.\nAvoided: subclasses override only small protected hooks; state stays private.", hot: true },
  { tag: "Risk 2 · False “is-a”", body: "Deep or forced hierarchies that don’t match reality.\nAvoided: max depth 3; a mixin for life-cycles; insurance by composition." },
  { tag: "Risk 3 · Unsafe defaults", body: "A new staff type accidentally gets permissions.\nAvoided: StaffMember grants nothing; each role widens explicitly." },
], 3, TOP, 2.45);
code(s, ["class Surgeon(Doctor):", "    def monthly_pay(self):  # extend, never replace",
  "        return super().monthly_pay() + self.PER_OPERATION_BONUS * self.__operations"], X0, 4.55, CW, 1.25, 14);

// ---------------------------------------------------------------- 13 polymorphism
s = slide("m4-poly", "CONTENT_TINT", "Milestone 4 · Member 5", "Milestone 4 · Polymorphism · Member 5", "One call, many behaviours");
table(s, [["The same call", "Behaves differently for", "Called uniformly by"],
  ["service.cost()", "after-hours fee, urgent lab, theatre time, bed-days, drugs", "Invoice"],
  ["plan.insurer_share()", "self-pay, private cover with limit, government scheme", "Invoice"],
  ["member.monthly_pay()", "doctor, surgeon, nurse, pharmacist", "Payroll"],
  ["author.can_write(type)", "doctor: all · nurse: vitals & notes · others: none", "Medical record"],
  ["ward.check_admissible()", "age, sex, doctor’s order, no rule", "Admissions"],
  ["listener.notify(event)", "audit log, SMS, email", "Event bus"]], TOP, [3.2, 6.133, 2.8]);
code(s, ["for service in services:  amount = service.cost()   # never asks “what kind of service?”"], X0, 5.75, CW, 0.6, 14);

// ---------------------------------------------------------------- 14 patterns
s = slide("m4-patterns", "CONTENT_LIGHT", null, "Milestone 4 · Design patterns · Member 5", "Seven patterns, each solving a real problem");
grid(s, [
  { tag: "Strategy", title: "Insurance plans", body: "Swap or add insurers; billing code never changes." },
  { tag: "Observer", title: "Event bus", body: "Audit log, SMS and email react to events independently." },
  { tag: "State machine", title: "Life-cycles", body: "One mixin guards appointments, admissions, prescriptions, invoices." },
  { tag: "Template method", title: "Fixed steps", body: "Payroll, ward checks and notifications fix the order; subclasses fill steps." },
  { tag: "Facade", title: "Hospital", body: "One entry point that also enforces cross-object rules." },
  { tag: "Priority queue · Injection", title: "Triage & clock", body: "Most urgent patient first; an injectable clock makes tests repeatable." },
], 3, TOP, 2.2);

// ---------------------------------------------------------------- 15 extensibility
s = slide("m4-extend", "CONTENT_DARK", null, "Milestone 4 · Flexibility · Member 5", "New feature? Write one class. Change nothing else");
table(s, [["To add…", "Write", "Untouched"],
  ["Physiotherapy charges", "PhysioService(BillableService)", "Invoice, insurance"],
  ["A corporate scheme", "CorporateScheme(InsurancePlan)", "Invoice, patients"],
  ["A burns unit", "BurnsUnit(Ward)", "Admissions, billing"],
  ["A lab technician", "LabTechnician(StaffMember)", "Payroll, records"],
  ["WhatsApp alerts", "WhatsAppNotifier(NotificationChannel)", "Every module"]], TOP, [3.6, 5.033, 3.5], { size: 15, dark: true });
lead(s, "This is the Open/Closed Principle: open for extension, closed for modification.", 5.5, COL.onDarkMuted);

// ---------------------------------------------------------------- 16 integrity
s = slide("m5-integrity", "CONTENT_TINT", "Milestone 5 · Member 6", "Milestone 5 · Data integrity · Member 6", "Rules that cannot be broken");
grid(s, [
  { title: "No overpayment", body: "Payment above balance due is refused, even by UGX 0.01." },
  { title: "No negative stock", body: "Expired batches never used; oldest expiry dispensed first." },
  { title: "No illegal steps", body: "4 state machines: no dispensing twice, no discharge twice." },
  { title: "Allergy check", body: "By drug name or class, at prescribing time.", hot: true },
  { title: "No double booking", body: "Doctor or patient; clinic hours; future only." },
  { title: "One bed, one patient", body: "Plus ward rules: age, sex, ICU by doctor’s order." },
  { title: "All or nothing", body: "Dispensing and transfers change everything or nothing." },
  { title: "History is permanent", body: "Medical records are append-only and immutable." },
], 4, TOP, 2.2, 0.3, { titleSize: 17 });

// ---------------------------------------------------------------- 17 states
s = slide("m5-states", "CONTENT_LIGHT", null, "Milestone 5 · No illegal transitions · Member 6", "Four life-cycles, one guard");
picture(s, "state_machines.png", X0, TOP, 6.6, 4.95,
  "State diagram for Invoice, Prescription, Admission and Appointment showing every allowed transition");
[["Declared as data", "Each class lists its legal moves in one TRANSITIONS table."],
 ["Anything else fails", "“Cannot move from Dispensed to Dispensed” — InvalidStateTransitionError."],
 ["Full history", "Every change is timestamped in a read-only state_history."]]
  .forEach(([t, b], i) => card(s, 7.5, TOP + i * 1.75, 5.233, 1.5, { title: t, body: b }));

// ---------------------------------------------------------------- 18 testing
s = slide("m5-tests", "CONTENT_TINT", null, "Milestone 5 · Testing · Member 6", "Tested by trying to break every rule");
[["117", "automated unit and end-to-end tests"], ["0", "failures: the full suite passes in seconds"],
 ["95%", "of all code lines executed by the tests"]].forEach(([n, l], i) => {
  const w = (CW - 0.6) / 3;
  s.addText([{ text: n, options: { fontSize: 44, bold: true, color: COL.teal, breakLine: true } },
             { text: l, options: { fontSize: 14, color: COL.muted } }],
    { x: X0 + i * (w + 0.3), y: TOP, w, h: 1.75, shape: pres.ShapeType.rect, fill: { color: COL.light },
      line: { color: COL.line }, valign: "top", margin: [10, 14, 10, 14], isTextBox: true });
});
grid(s, [
  { title: "Negative tests", body: "Every rule is attacked: overpay, double-book, prescribe to an allergic patient." },
  { title: "“Nothing changed”", body: "After a refused action, stock, beds and balances are exactly as before." },
  { title: "End-to-end", body: "One test walks a patient from booking to paid invoice." },
], 3, 3.85, 1.9);

// ---------------------------------------------------------------- 19 demo
s = slide("demo", "CONTENT_DARK", null, "Live demo · Member 6", "Try to break it");
[["1 · Run the tests", ["python -m unittest", "  discover -s tests -t ."], "Ran 117 tests … OK"],
 ["2 · Scripted demo", ["python main.py"], "One section per milestone, every blocked action shown."],
 ["3 · Your turn", ["python cli.py"], "Log in as any role and try to break it: overpay, double-book, wrong password."]].forEach(([tag, cmd, txt], i) => {
  const w = (CW - 0.6) / 3, x = X0 + i * (w + 0.3);
  s.addShape(pres.ShapeType.rect, { x, y: TOP, w, h: 3.0, fill: { color: COL.darkCard }, line: { color: COL.darkLine } });
  s.addText(tag.toUpperCase(), { x: x + 0.2, y: TOP + 0.15, w: w - 0.4, h: 0.3, fontSize: 11, bold: true, charSpacing: 1,
    color: COL.coral, margin: 0, isTextBox: true });
  code(s, cmd, x + 0.2, TOP + 0.55, w - 0.4, 1.0, 14);
  s.addText(txt, { x: x + 0.2, y: TOP + 1.75, w: w - 0.4, h: 1.0, fontSize: 14, color: COL.onDarkMuted, margin: 0,
    valign: "top", isTextBox: true });
});
lead(s, "The console has no validation of its own. Every refusal you see comes from the objects.", 5.1, COL.onDarkMuted);

// ---------------------------------------------------------------- 20 close
s = slide("close", "CLOSING", "Summary", "Summary · All members", null);
s.addText("Mistakes made impossible by design.", { x: X0, y: 1.6, w: CW, h: 1.6, fontSize: 48, bold: true, color: COL.onDark,
  margin: 0, isTextBox: true, valign: "top" });
s.addText("Clear UML · private state with validation · six meaningful hierarchies · polymorphism through seven patterns · integrity proven by 117 tests.",
  { x: X0, y: 3.3, w: 11.5, h: 0.9, fontSize: 18, color: "E3F1EE", margin: 0, isTextBox: true, valign: "top" });
s.addText("Questions?", { x: X0, y: 5.3, w: 5, h: 0.9, fontSize: 36, bold: true, color: COL.onDark, margin: 0, isTextBox: true });
s.addText("Next steps: database storage · two-factor login · lab-result workflow · web front-end",
  { x: 4.6, y: 5.6, w: 8.133, h: 0.6, fontSize: 14, color: "E3F1EE", align: "right", margin: 0, isTextBox: true });

// ---------------------------------------------------------------- write
const out = path.join(DOCS, "Hospital_Management_System_Slides.pptx");
pres.writeFile({ fileName: out }).then(async () => {
  try {
    const { applyTheme } = require(process.env.APPLY_THEME || "./apply_theme.js");
    await applyTheme(out, THEME);
  } catch (e) { /* theme colours are optional: every colour above is set explicitly */ }
  console.log("saved", out);
});
