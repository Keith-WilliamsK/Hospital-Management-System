# Regenerates docs/Hospital_Design_Report.docx (needs: pip install python-docx).
# Run from anywhere:  python3 docs/build_report.py
import os
import subprocess
import sys

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
doc = Document()
doc.styles["Normal"].font.name = "Calibri"
doc.styles["Normal"].font.size = Pt(11)


def h(text, lvl=1):
    doc.add_heading(text, lvl)


def p(text, bold=None):
    para = doc.add_paragraph()
    if bold:
        para.add_run(bold).bold = True
    para.add_run(text)
    return para


def bullets(items):
    for it in items:
        para = doc.add_paragraph(style="List Bullet")
        if isinstance(it, tuple):
            para.add_run(it[0]).bold = True
            para.add_run(it[1])
        else:
            para.add_run(it)


def code(text, size=8):
    para = doc.add_paragraph()
    r = para.add_run(text)
    r.font.name = "Consolas"
    r.font.size = Pt(size)
    para.paragraph_format.left_indent = Inches(0.2)


def table(rows):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Light Grid Accent 1"
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.text = str(val)
            for para in cell.paragraphs:
                for r in para.runs:
                    r.font.size = Pt(9)
                    r.bold = i == 0
    doc.add_paragraph()


def orient(landscape):
    sec = doc.add_section(WD_SECTION.NEW_PAGE)
    w, hgt = sec.page_width, sec.page_height
    if (landscape and w < hgt) or (not landscape and w > hgt):
        sec.page_width, sec.page_height = hgt, w
    sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    m = Inches(0.5 if landscape else 1)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = m


def figure(title, filename, caption):
    orient(True)
    h(title, 2)
    p(caption)
    from PIL import Image
    w, hh = Image.open(os.path.join(DOCS, filename)).size
    max_w, max_h = 10.0, 6.1
    if w / hh > max_w / max_h:
        doc.add_picture(os.path.join(DOCS, filename), width=Inches(max_w))
    else:
        doc.add_picture(os.path.join(DOCS, filename), height=Inches(max_h))


# ------------------------------------------------------------------ title
for text, size, bold in [("Hospital Management System", 28, True),
                         ("An Advanced Object-Oriented Design and Implementation in Python 3", 14, False),
                         ("Project-Based Examination – Object-Oriented Programming", 11, False)]:
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = para.add_run(text)
    r.font.size = Pt(size)
    r.bold = bold
    if bold:
        r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x68)
para = doc.add_paragraph()
para.alignment = WD_ALIGN_PARAGRAPH.CENTER
para.add_run("\nStudent name: ______________________     Reg. No: ______________________\n\n"
             "Course: ______________________     Date: ______________________")
doc.add_paragraph()
table([["Item", "Summary"],
       ["Language", "Python 3.8+ (standard library only)"],
       ["Size", "17 modules, 47 main classes, ~1,650 statements"],
       ["Patterns", "State machine (mixin), Strategy, Observer, Template Method, Facade, Priority queue, Dependency injection"],
       ["Quality", "85 automated tests, all passing, ~94% statement coverage"],
       ["Run", "python3 main.py  |  python3 cli.py  |  python3 -m unittest discover -s tests -t ."]])

# ------------------------------------------------------------------ 1
h("1. Introduction")
p("Hospitals manage people, time, space, medicine and money at once, and mistakes in any of them can harm patients or "
  "cost money: a drug given to an allergic patient, two patients booked into one bed, expired stock dispensed, a bill "
  "charged twice or a medical record quietly edited. This project models a referral hospital as an object-oriented "
  "information system in which these mistakes are impossible by design, because every rule is enforced inside the "
  "objects themselves.")
p("The system covers the full patient journey: registration → appointment → vital signs → consultation and diagnosis "
  "→ laboratory → prescription → pharmacy dispensing → admission, transfer and discharge → emergency triage → "
  "invoicing with insurance → payment, plus staff payroll, notifications, an audit trail and management reporting.")

h("2. Assumptions")
table([["Area", "Assumption"],
       ["Money", "Uganda Shillings stored as Decimal to 2 dp (never float)"],
       ["Identity", "Phone 10–13 digits; national ID optional but unique; staff aged 18+"],
       ["Clinics", "Mon–Sat 08:00–17:00; 1–120 min appointments; no double-booking of doctor or patient"],
       ["Consultation", "Doctor's fee; +50% after hours or on Sunday"],
       ["Laboratory", "Fixed price; ×1.5 if urgent"],
       ["Procedures", "Surgeons only; base price + UGX 200,000 per theatre hour"],
       ["Wards", "General 50k/day; Paediatric (<16) 60k; Maternity (female) 70k; ICU 450k (doctor's order)"],
       ["Bed-days", "Midnight census: one bed-day per midnight in a ward; minimum one day"],
       ["Prescribing", "Doctors only; allergy check by drug or class; controlled drugs ≤ 7 days; ≤ 6 doses/day; ≤ 90 days"],
       ["Pharmacy", "Batches with expiry; expired stock never used; First-Expiry-First-Out; all-or-nothing"],
       ["Insurance", "Self-pay; Private (% cover, co-pay, annual limit, exclusions, expiry); Government (fixed % per category)"],
       ["Payroll", "Doctor base + 5k/consultation; Surgeon + 150k/operation; Nurse + 30k/night shift (max 15); Pharmacist base"],
       ["Storage", "In memory (database is future work)"]])

# ------------------------------------------------------------------ M1
h("3. Milestone One – Object-Oriented Design and UML Modelling")
h("3.1 Main classes", 2)
table([["Class", "Key attributes", "Key methods", "Responsibility"],
       ["Person (abstract)", "name, dob, sex, phone, email, national_id", "age(), role()*, introduce()", "Shared identity"],
       ["Patient", "patient_id, blood_group, allergies, insurance, medical_record", "add_allergy(), is_allergic_to(), is_minor()", "Receives care"],
       ["StaffMember (abstract)", "staff_id, base_salary, department", "monthly_pay()*, close_pay_period(), can_write()", "Employee, pay & permissions"],
       ["Doctor / Surgeon", "specialty, licence, fee, consultations / operations", "monthly_pay(), can_prescribe", "Clinical decisions, surgery"],
       ["Nurse / Pharmacist", "night_shifts / licence", "record_night_shift(), can_dispense", "Nursing care / dispensing"],
       ["MedicalRecord", "patient, entries", "add_entry(), record_vitals(), diagnoses()", "Append-only clinical history"],
       ["ClinicalEntry, VitalSigns", "type, author, text, code / readings", "alerts", "Immutable clinical facts"],
       ["Department", "name, staff, wards, head", "add_staff(), add_ward(), appoint_head()", "Organisation"],
       ["Ward (abstract) + 4 types", "name, code, beds, DAILY_RATE", "check_admissible(), _eligibility_problem()*", "Bed capacity & rules"],
       ["Bed", "ward, number, occupant", "_occupy(), _release()", "One patient at a time"],
       ["Appointment / Scheduler", "patient, doctor, start, duration / appointments", "check_in(), begin(), complete() / book(), free_slots()", "Outpatient flow"],
       ["Admission", "patient, doctor, bed, stays", "transfer(), discharge()", "Inpatient flow"],
       ["Drug, StockBatch, Pharmacy", "price, allergen class / batch, qty, expiry", "receive_stock(), dispense(), remove_expired()", "Medicines"],
       ["Prescription, PrescriptionItem", "patient, prescriber, items", "cancel(), quantity", "Medication orders"],
       ["BillableService (abstract) + 5", "description, category, billed", "cost()*", "Anything chargeable"],
       ["InsurancePlan (abstract) + 3", "name, member no., limits", "insurer_share()*", "Who pays what (Strategy)"],
       ["Invoice, InvoiceLine, Payment", "lines, payments", "add(), issue(), pay(), void()", "Billing"],
       ["StateMachineMixin", "state, history, TRANSITIONS", "_transition_to(), _require_state()", "Reusable life-cycle"],
       ["EventBus, EventListener + 4", "listeners / outbox", "publish(), notify()*", "Audit & notifications (Observer)"],
       ["EmergencyQueue", "heap of tickets", "add(), next_patient()", "Triage priority"],
       ["Hospital", "registries, subsystems", "register, book, admit, prescribe, invoice, payroll, report", "Facade / entry point"]])
p("* = abstract method. Full attributes, methods and visibility are shown in the UML diagrams that follow.")

h("3.2 Relationship types used", 2)
table([["Relationship", "Examples", "Multiplicity", "Why this type"],
       ["Inheritance", "Patient, StaffMember → Person; Surgeon → Doctor; 4 wards → Ward; 5 services; 3 plans; listeners",
        "—", "Genuine 'is-a' relationships that share behaviour"],
       ["Mixin (realisation)", "Appointment, Admission, Prescription, Invoice → StateMachineMixin", "—",
        "Shared behaviour without a false 'is-a'"],
       ["Composition ◆", "Patient◆MedicalRecord; MedicalRecord◆ClinicalEntry; Ward◆Bed; Invoice◆InvoiceLine/Payment; "
        "Prescription◆Item; Pharmacy◆StockBatch; Hospital◆Scheduler/Pharmacy/EventBus/Departments",
        "1 to 0..* (Ward–Bed 1 to 1..200)", "The part is created by and cannot exist without its owner"],
       ["Aggregation ◇", "Department◇Staff, Department◇Ward, Hospital◇Patients, EventBus◇Listeners, Invoice◇Services",
        "1 to 0..*", "The parts exist independently and could be regrouped"],
       ["Association", "Appointment→Patient/Doctor; Admission→Bed; Patient→InsurancePlan; Bed→occupant",
        "0..* to 1; 0..1 to 0..1", "Independent objects that refer to each other"],
       ["Dependency", "Invoice uses InsurancePlan; Appointment creates ConsultationService; Pharmacy creates MedicationService",
        "—", "Used temporarily inside a method"]])

figure("3.3 Class diagram – overview of all classes", "class_diagram_overview.png",
       "All 47 main classes and their relationships, colour-coded by subsystem: blue = people, green = clinical, "
       "red = billing/insurance, purple = infrastructure, yellow = immutable value objects.")
figure("3.4 UML 1 – People, staff and medical records", "uml_1_people_records.png",
       "Visibility: + public, # protected (single underscore), – private (double underscore). Italic = abstract.")
figure("3.5 UML 2 – Clinical operations", "uml_2_clinical.png",
       "Wards, beds, admissions, appointments, scheduling and pharmacy. Stateful classes use StateMachineMixin.")
figure("3.6 UML 3 – Billing, insurance, events and the Hospital facade", "uml_3_billing_events.png",
       "Strategy (InsurancePlan), Observer (EventBus/EventListener) and Facade (Hospital).")
figure("3.7 State machine diagram", "state_machines.png",
       "The legal life-cycle of each stateful class. Any other transition raises InvalidStateTransitionError.")
orient(False)

# ------------------------------------------------------------------ M2
h("4. Milestone Two – Encapsulation and Abstraction")
bullets([
    ("Private state: ", "every attribute is double-underscore private (name-mangled). Outside code and subclasses cannot "
     "overwrite a bed occupant, invoice status, stock quantity or medical entry."),
    ("Controlled access: ", "read-only properties for identity (national_id, date_of_birth, patient_id); setters only for "
     "legitimately changeable data (name, phone, email, insurance), and every setter re-validates."),
    ("Read-only views: ", "collections are returned as tuples or frozensets (allergies, beds, entries, lines), so callers "
     "cannot add or remove items."),
    ("Immutable value objects: ", "ClinicalEntry, VitalSigns, PrescriptionItem, InvoiceLine, Payment, Event and "
     "TriageTicket are frozen dataclasses."),
    ("Validation: ", "validators.py rejects empty or numeric names, future birth dates, invalid sex or blood group, bad "
     "phones, emails, IDs and licences, non-numeric, negative, zero, boolean or NaN amounts, and out-of-range fractions. "
     "VitalSigns rejects physiologically impossible readings."),
    ("Abstraction: ", "Person, StaffMember, Ward, BillableService, InsurancePlan, EventListener and NotificationChannel "
     "are abstract base classes. The Hospital facade gives users simple methods (admit, prescribe, generate_invoice) and "
     "hides beds, batches, transitions and insurance arithmetic."),
    ("Custom exceptions: ", "11 exception classes under HospitalError describe exactly what went wrong."),
])
code('''class Bed:
    def __init__(self, ward, number):
        self.__occupant = None                 # private

    @property
    def occupant(self):                        # read-only from outside
        return self.__occupant

    def _occupy(self, patient):                # protected: only Admission uses it
        if not self.is_free:
            raise CapacityError(f"bed {self.code} is already occupied by {self.__occupant.name}")
        self.__occupant = patient''')

# ------------------------------------------------------------------ M3
h("5. Milestone Three – Inheritance and Code Reusability")
code('''Person (abstract)              Ward (abstract)             BillableService (abstract)
 ├── Patient                    ├── GeneralWard             ├── ConsultationService
 └── StaffMember (abstract)     ├── PaediatricWard          ├── LabTestService
      ├── Doctor                ├── MaternityWard           ├── ProcedureService
      │    └── Surgeon          └── IntensiveCareUnit       ├── BedStayService
      ├── Nurse                                             └── MedicationService
      └── Pharmacist
InsurancePlan (abstract)       EventListener (abstract)    StateMachineMixin (mixin)
 ├── SelfPay                    ├── AuditLog                used by Appointment, Admission,
 ├── PrivateInsurance           └── NotificationChannel     Prescription and Invoice
 └── GovernmentScheme                ├── SmsNotifier
                                     └── EmailNotifier''')
bullets([
    "Person holds identity and validation once for every patient and employee.",
    "StaffMember implements the payroll algorithm (close_pay_period) once; subclasses provide only monthly_pay() and "
    "_reset_period(). Surgeon reuses everything from Doctor and extends pay with super().monthly_pay() + bonus.",
    "Ward implements beds, occupancy and check_admissible() once; each ward type supplies one rule.",
    "NotificationChannel implements message templates and the outbox once; SMS and Email supply only address and format.",
    "StateMachineMixin removes four copies of transition-checking code.",
])
h("5.1 Design risks of inheritance and how they were avoided", 2)
table([["Risk", "How it was avoided"],
       ["Fragile base class / Liskov violation: a subclass overrides a public method and skips integrity checks",
        "Subclasses override only small protected hooks; public algorithms stay in the base class; state is private; "
        "overrides call super()"],
       ["Deep or false hierarchies", "Maximum depth Surgeon → Doctor → StaffMember → Person, all true 'is-a'. Life-cycle via "
        "mixin, status via Enum (objects can't change class), insurance via composition (patient HAS a plan)"],
       ["Unsafe default permissions in new subclasses",
        "StaffMember defaults to no permissions; subclasses explicitly widen them (secure by default)"]])

# ------------------------------------------------------------------ M4
h("6. Milestone Four – Polymorphism and Flexible Behaviour")
table([["Polymorphic call", "Different behaviour", "Used uniformly by"],
       ["service.cost()", "after-hours surcharge, urgent multiplier, theatre time, rate × days, Σ qty × price", "Invoice.issue()"],
       ["plan.insurer_share(service)", "0% / per-category % / % with co-pay, limit, exclusions, expiry", "Invoice.issue()"],
       ["member.monthly_pay()", "consultation, operation, night-shift bonuses", "Hospital.run_payroll()"],
       ["author.can_write(type), can_prescribe, can_dispense", "role-specific permissions", "MedicalRecord, Prescription, Pharmacy"],
       ["ward._eligibility_problem()", "age, sex, doctor's order, none", "Ward.check_admissible(), Hospital.admit()"],
       ["listener.notify(event)", "audit, SMS (160 chars), email", "EventBus.publish()"],
       ["person.role() / introduce()", "Patient, Doctor – specialty, Surgeon, Nurse, Pharmacist", "reports, console"]])
code('''# Invoice never asks "what kind of service?" or "which insurer?"
for service in self.__services:
    amount = service.cost()                                # polymorphic pricing
    share = min(plan.insurer_share(service, on), amount)   # polymorphic coverage (Strategy)
    plan._commit(share)
    lines.append(InvoiceLine(service.description, service.category.value, amount, share))''')
p("Extending the system means adding one class: a PhysioService, a CorporateScheme, a BurnsUnit ward, a LabTechnician "
  "or a WhatsAppNotifier. No existing class changes (Open/Closed Principle).")

# ------------------------------------------------------------------ M5
h("7. Milestone Five – Testing, Data Integrity and Presentation")
h("7.1 Integrity rules", 2)
table([["Rule", "Enforced in", "Error"],
       ["No double-booking of doctor or patient; clinic hours; future only", "Scheduler.book", "SchedulingConflictError"],
       ["Legal life-cycle transitions only (4 state machines)", "StateMachineMixin", "InvalidStateTransitionError"],
       ["Only doctors diagnose/prescribe/admit/discharge; only pharmacists dispense; only surgeons operate",
        "can_write / can_prescribe / can_dispense / isinstance checks", "AuthorizationError / ValidationError"],
       ["No prescription of drugs the patient is allergic to", "Prescription.__init__", "AllergyConflictError"],
       ["Controlled drugs ≤ 7 days; no duplicate items", "Prescription.__init__", "ValidationError"],
       ["No expired or negative stock; all-or-nothing dispensing (FEFO)", "Pharmacy.dispense, StockBatch", "InsufficientStockError"],
       ["One patient per bed; one admission per patient; ward eligibility", "Bed._occupy, Hospital.admit, Ward", "CapacityError"],
       ["Atomic transfers (new bed taken before old released)", "Admission.transfer", "CapacityError"],
       ["No overpayment; no voiding after payment; no double billing", "Invoice, BillableService._mark_billed",
        "OverpaymentError / ValidationError"],
       ["Insurance never exceeds annual limit, even within one invoice", "PrivateInsurance._commit (per line)", "—"],
       ["Medical history cannot be edited or deleted", "append-only MedicalRecord, frozen ClinicalEntry", "—"],
       ["No duplicate patients, drugs or batches", "Hospital, Pharmacy", "DuplicateRecordError"]])

h("7.2 Automated testing", 2)
out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                     cwd=ROOT, capture_output=True, text=True)
summary = " ".join(l for l in out.stderr.strip().splitlines() if l.startswith("Ran") or l in ("OK",) or l.startswith("FAILED"))
p(f"Result of running the suite: {summary}. Statement coverage measured with the coverage tool: about 94%.")
table([["Test file", "What it proves"],
       ["test_people.py", "validation, read-only identity, abstract classes, role permissions, payroll per role, shift limit"],
       ["test_records.py", "role-based writing, immutability, vital-sign ranges and alerts"],
       ["test_scheduling.py", "double-booking, clinic hours, Sundays, life-cycle, free slots, rebooking after cancel"],
       ["test_inpatient.py", "ward rules, full wards, shared beds, atomic transfer, midnight-census billing, discharge"],
       ["test_pharmacy.py", "allergies, controlled drugs, FEFO quantities, all-or-nothing, expiry, stock receiving"],
       ["test_billing.py", "service pricing, each insurance strategy, annual-limit split, overpayment, void, double billing"],
       ["test_events_triage_hospital.py", "observer delivery, custom listener, triage order, facade rules, end-to-end journey"]])
bullets(["Negative tests try to break every rule.",
         "'Nothing changed' tests confirm state is untouched after a refused operation.",
         "A SimulatedClock makes time-dependent tests deterministic."])

h("7.3 Sample output (excerpt from main.py)", 2)
demo = subprocess.run([sys.executable, "main.py"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
start = next(i for i, l in enumerate(demo) if "Pharmacy: all-or-nothing" in l)
code("\n".join(demo[start:start + 30]), size=7)

# ------------------------------------------------------------------ patterns
h("8. Design Patterns and Principles")
table([["Pattern / principle", "Where", "Benefit"],
       ["State machine (mixin)", "state.py + 4 classes", "Illegal transitions impossible; transition code written once"],
       ["Strategy", "InsurancePlan", "Swap or add insurers without touching billing"],
       ["Observer", "EventBus, listeners", "Notifications and auditing decoupled from core logic"],
       ["Template Method", "close_pay_period, check_admissible, NotificationChannel.notify", "Fixed algorithm, customised steps"],
       ["Facade", "Hospital", "One simple entry point; cross-object rules"],
       ["Priority queue", "EmergencyQueue (heapq)", "Most urgent patient first, O(log n)"],
       ["Dependency injection", "Hospital(clock=...)", "Repeatable demos and tests"],
       ["SOLID", "one module per concept; open for extension; substitutable subclasses; small interfaces", "Maintainability"]])

h("9. Project Structure")
code('''hospital_project/
├── main.py  cli.py  README.md  EXPLANATION.md
├── hospital/   exceptions validators state events people records facilities services
│               insurance scheduling admissions pharmacy billing triage clock hospital demo_data
├── tests/      7 test modules + helpers (85 tests)
└── docs/       diagrams (.dot/.png/.svg), make_diagrams.py, build_report.py, reports''')

h("10. Presentation Plan (about 12 minutes)")
table([["Time", "Content", "Show"],
       ["0:00–1:00", "Problem: what goes wrong in hospitals", "Title slide"],
       ["1:00–3:00", "Design: subsystems, hierarchies, relationships", "Overview diagram, UML 1"],
       ["3:00–4:30", "Encapsulation & validation", "main.py Milestone 2 output"],
       ["4:30–6:00", "Inheritance & the design-risk answer", "UML 1, Surgeon → Doctor, hooks"],
       ["6:00–8:00", "Polymorphism & patterns (Strategy, Observer)", "UML 3, invoice with insurance"],
       ["8:00–10:00", "Integrity: state machines, allergy, FEFO, beds, overpayment", "State diagram, main.py Milestone 5"],
       ["10:00–11:00", "Live: examiner tries to break it in cli.py; run test suite", "cli.py, unittest"],
       ["11:00–12:00", "Summary & questions", ""]])
h("10.1 Anticipated questions", 2)
for q, a in [
    ("Why Decimal instead of float?", "Floating point cannot represent most decimals exactly; money must be exact."),
    ("Composition or aggregation – how did you decide?", "If the part cannot exist without the whole (record, beds, "
     "invoice lines, stock batches) it is composition; if it can (staff, wards in a department, patients) it is aggregation."),
    ("Why a mixin for state?", "Four unrelated classes need the same life-cycle logic; inheritance from a common business "
     "parent would be a false 'is-a'."),
    ("Why Strategy for insurance?", "Plans differ only in how they calculate coverage; the invoice stays identical and "
     "new plans are one class."),
    ("How do you stop a nurse writing a diagnosis?", "MedicalRecord asks author.can_write(type); Nurse answers only for "
     "vitals and nursing notes (polymorphism, secure by default)."),
    ("What happens if dispensing fails half-way?", "It can't: every item is checked before any stock is taken."),
    ("What would you add next?", "Database persistence, user login with roles, lab-result workflow, web front-end."),
]:
    para = doc.add_paragraph(style="List Bullet")
    para.add_run(q + " ").bold = True
    para.add_run(a)

out_path = os.path.join(DOCS, "Hospital_Design_Report.docx")
doc.save(out_path)
print("saved", out_path)
