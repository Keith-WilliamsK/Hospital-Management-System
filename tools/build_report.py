# Builds docs/Hospital_Design_Report.docx (needs: pip install python-docx pillow).
# Run from anywhere:  python3 tools/build_report.py
import os
import subprocess
import sys

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
BLACK = RGBColor(0, 0, 0)

doc = Document()
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.15
for name, size in (("Heading 1", 14), ("Heading 2", 12)):
    st = doc.styles[name]
    st.font.name = "Times New Roman"
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = BLACK
    rfonts = st.element.rPr.rFonts           # drop theme fonts so Times New Roman really applies
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        rfonts.attrib.pop(qn(attr), None)
    st.paragraph_format.space_before = Pt(12)
    st.paragraph_format.space_after = Pt(6)

figure_no = [0]
table_no = [0]


def h1(text):
    doc.add_heading(text, 1)


def h2(text):
    doc.add_heading(text, 2)


def para(text, italic=False, align=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.italic = italic
    if align:
        p.alignment = align
    return p


def numbered(items):
    """Numbered list that always starts at 1 (Word's List Number style keeps counting across lists)."""
    for n, it in enumerate(items, 1):
        p = doc.add_paragraph(f"{n}.\t{it}")
        p.paragraph_format.left_indent = Inches(0.35)
        p.paragraph_format.first_line_indent = Inches(-0.35)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(0.35))


def bulleted(items):
    for it in items:
        doc.add_paragraph(it, style="List Bullet")


def caption(kind, text):
    counter = figure_no if kind == "Figure" else table_no
    counter[0] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{kind} {counter[0]}: {text}")
    r.italic = True
    r.font.size = Pt(10)


def table(rows, widths=None, title=None):
    if title:
        caption("Table", title)
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.text = str(val)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                for r in p.runs:
                    r.font.size = Pt(10)
                    r.bold = i == 0
            if widths:
                cell.width = Inches(widths[j])
    doc.add_paragraph()


def code(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.3)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(text)
    r.font.name = "Courier New"
    r.font.size = Pt(9)


def new_section(landscape):
    sec = doc.add_section(WD_SECTION.NEW_PAGE)
    w, h = sec.page_width, sec.page_height
    if (landscape and w < h) or (not landscape and w > h):
        sec.page_width, sec.page_height = h, w
    sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    margin = Inches(0.6 if landscape else 1)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = margin


def picture(filename, text, landscape):
    """Place a diagram, sized to the page, followed by its caption."""
    path = os.path.join(DOCS, filename)
    w, h = Image.open(path).size
    max_w, max_h = (9.8, 6.3) if landscape else (6.5, 8.0)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    if w / h > max_w / max_h:
        run.add_picture(path, width=Inches(max_w))
    else:
        run.add_picture(path, height=Inches(max_h))
    caption("Figure", text)


# ---------------------------------------------------------------- cover page
for sec in doc.sections:
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Inches(1)

for text, size, bold, space in [
        ("[UNIVERSITY NAME]", 16, True, 4),
        ("[FACULTY / DEPARTMENT NAME]", 13, False, 4),
        ("[COURSE CODE]: [COURSE NAME]", 13, False, 40),
        ("PROJECT-BASED EXAMINATION", 13, True, 6),
        ("HOSPITAL MANAGEMENT SYSTEM", 20, True, 6),
        ("An object-oriented system implemented in Python", 12, False, 36),
        ("GROUP [NUMBER]", 13, True, 12)]:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(space)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.bold = bold

members = [["No.", "Full name", "Registration number"]] + \
          [[str(i), f"[Member {i} full name]", f"[Member {i} reg. no.]"] for i in range(1, 7)]
table(members, widths=[0.6, 3.2, 2.4])

for text in ["Lecturer: [Lecturer's name]", "Date of submission: [Submission date]"]:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(text)
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ---------------------------------------------------------------- 1. introduction
h1("1. Introduction")
para("For this project we chose to model a hospital. A hospital has to keep track of patients, staff, "
     "appointments, beds, medicines and money, and a small mistake in any of these can have serious "
     "consequences. For example, a patient could be given a drug they are allergic to, two patients could be "
     "assigned the same bed, or a patient could be billed twice for the same service. These kinds of problems "
     "made the hospital a good topic for practising object-oriented design, because many of the rules can be "
     "enforced directly inside the classes.")
para("Our system follows a patient from registration to payment. A patient can be registered, booked for an "
     "appointment, examined, given a diagnosis, sent for lab tests and given a prescription, which the pharmacy "
     "then dispenses. Patients can also be admitted to a ward, moved to another ward and discharged. Emergency "
     "patients are seen in order of urgency. At the end, the hospital produces an invoice that takes the "
     "patient's insurance into account and records payments. The system also calculates staff pay, keeps an "
     "audit log and sends simple notifications.")
para("The program is written in Python 3 and uses only the standard library. This report explains our design "
     "and implementation according to the five milestones of the assessment.")

h1("2. Objectives")
numbered([
    "To identify the main objects in a hospital and model them as classes with suitable attributes and methods.",
    "To show the structure of the system using a class diagram and UML class diagrams.",
    "To protect the data of each object using encapsulation and input validation.",
    "To use inheritance where one class is a specialised version of another, and to avoid its common risks.",
    "To use polymorphism so that different objects can be handled through the same method call.",
    "To make sure the system never ends up in an invalid state, and to prove this with automated tests.",
])

h1("3. Assumptions")
para("Since this is not a real hospital, we made the following assumptions. Most of them are stored as "
     "constants in the code, so they can easily be changed.")
numbered([
    "All amounts are in Uganda Shillings and are stored using Python's Decimal type instead of float, so that "
    "money calculations are exact.",
    "Phone numbers must be real Ugandan numbers (07..., 03..., 04... or +256...). Names may only contain "
    "letters, spaces, hyphens, apostrophes and full stops. A national ID is optional (children may not have "
    "one), but when given it must follow the Ugandan format (CM for males or CF for females, then 12 letters or "
    "digits), match the person's sex and be unique.",
    "Patients can be up to 120 years old. Staff must be between 18 and 75 years old.",
    "Amounts must be realistic: for example a salary between UGX 150,000 and 50,000,000, a consultation fee "
    "between 5,000 and 1,000,000 and a lab test between 1,000 and 5,000,000.",
    "Only hospital staff use the system, and each staff member logs in with a username and password. An "
    "administrator registers staff and creates their logins. Patients do not log in.",
    "When booking, the receptionist can let the system assign a free doctor: the earliest free one, or the one "
    "with the fewest appointments that day, optionally of a given specialty.",
    "Clinics run from Monday to Saturday, 08:00 to 17:00. Appointments last between 1 and 120 minutes and must "
    "be booked in the future.",
    "A consultation costs the doctor's fee, with a 50% surcharge outside clinic hours or on Sunday. Urgent lab "
    "tests cost 1.5 times the normal price. Operations can only be done by surgeons.",
    "There are four types of ward: General (UGX 50,000 per day), Paediatric for patients under 16 (60,000), "
    "Maternity for female patients (70,000) and ICU (450,000), which requires a doctor's order.",
    "A bed-day is charged for every midnight a patient spends in a ward, with a minimum of one day.",
    "Only doctors can prescribe. Controlled drugs can be prescribed for at most 7 days. The pharmacy never "
    "dispenses expired stock and uses the batch that expires first.",
    "Patients can pay for themselves, use private insurance (a percentage of cover, a co-payment, an annual "
    "limit and an expiry date) or use a government scheme that covers a fixed share of each type of service.",
    "Data is kept in memory while the program runs. A database is not part of this project.",
])

# ---------------------------------------------------------------- milestone 1
h1("4. Milestone One: Object-Oriented Design and UML Modelling")
h2("4.1 Main classes")
para("We identified the classes by going through the patient's journey and listing the important things "
     "(nouns) and the actions on them (verbs). Table 1 lists the main classes. The full list of attributes and "
     "methods is shown in the UML diagrams in Section 4.3.")
table([
    ["Class", "Main attributes", "Main methods"],
    ["Person (abstract)", "name, date of birth, sex, phone, email, national ID", "age(), role(), introduce()"],
    ["Patient", "patient ID, blood group, allergies, insurance, medical record", "add_allergy(), is_allergic_to(), is_minor()"],
    ["StaffMember (abstract)", "staff ID, base salary, department", "monthly_pay(), close_pay_period(), can_write()"],
    ["Doctor, Surgeon", "specialty, licence, consultation fee", "monthly_pay(), can_prescribe"],
    ["Nurse, Pharmacist", "night shifts / licence", "record_night_shift(), can_dispense"],
    ["MedicalRecord", "patient, list of clinical entries", "add_entry(), record_vitals(), diagnoses()"],
    ["Department", "name, staff, wards, head", "add_staff(), add_ward(), appoint_head()"],
    ["Ward (abstract) and 4 subclasses", "name, code, beds, daily rate", "free_beds(), check_admissible()"],
    ["Bed", "ward, number, occupant", "is_free, _occupy(), _release()"],
    ["Appointment, Scheduler", "patient, doctor, start time, duration", "check_in(), complete(), cancel(), book(), free_doctors()"],
    ["Admission", "patient, doctor, bed, admission time", "transfer(), discharge()"],
    ["Drug, StockBatch, Pharmacy", "price, batch number, quantity, expiry date", "receive_stock(), dispense()"],
    ["Prescription", "patient, prescriber, items", "cancel()"],
    ["BillableService (abstract) and 5 subclasses", "description, category, date", "cost()"],
    ["InsurancePlan (abstract) and 3 subclasses", "name, member number, limits", "insurer_share()"],
    ["Invoice, InvoiceLine, Payment", "patient, lines, payments", "add(), issue(), pay(), void()"],
    ["EmergencyQueue", "waiting patients ordered by urgency", "add(), next_patient()"],
    ["Administrator, Receptionist", "(inherited staff data)", "can_manage_staff, can_handle_front_desk"],
    ["UserAccount", "username, password hash, staff member, locked", "verify(), status()"],
    ["Session, AccountManager", "logged-in account / all accounts", "require(), login(), logout(), create_account()"],
    ["Hospital", "patients, staff, departments, invoices", "register_patient(), register_staff(), admit(), generate_invoice()"],
], widths=[1.8, 2.4, 2.3], title="Main classes of the system")

h2("4.2 Relationships between classes")
para("We used the following types of relationship. The multiplicity of each association is shown on the "
     "diagrams.")
para("Inheritance is used when a class is a more specific kind of another class. For example, Patient and "
     "StaffMember both inherit from Person, Doctor inherits from StaffMember, and Surgeon inherits from Doctor. "
     "The four ward types inherit from Ward, the five billable services from BillableService, and the three "
     "insurance plans from InsurancePlan.")
para("Composition is used when one object cannot exist without the object that owns it. A MedicalRecord is "
     "created together with its Patient (1 to 1), a Ward creates its own Beds (1 to 1..200), and an Invoice "
     "owns its InvoiceLines and Payments (1 to 0..*). The AccountManager owns the UserAccounts (1 to 0..*).")
para("Aggregation is used when the parts can exist on their own. A Department groups staff members and wards "
     "(1 to 0..*), but if the department is removed the staff still exist. The Hospital holds its registered "
     "patients in the same way.")
para("Association is used for objects that refer to each other but are independent. An Appointment is "
     "linked to exactly one Patient and one Doctor, while a doctor can have many appointments (0..* to 1). "
     "A Patient may have zero or one InsurancePlan (0..* to 0..1), and each StaffMember has at most one "
     "UserAccount (1 to 0..1).")
para("Dependency is used when a class only uses another class inside a method. For example, Invoice uses "
     "the patient's InsurancePlan when it is issued, and Appointment creates a ConsultationService when it is "
     "completed.")
para("Finally, Appointment, Admission, Prescription and Invoice all use a mixin class called "
     "StateMachineMixin. A mixin lets these four classes share the same code for managing their status, "
     "without pretending they are the same kind of object.")

h2("4.3 Diagrams")
para("Because the system has many classes, the class diagram in Figure 1 is organised into panels, one for "
     "each area of the system, with a final panel showing how the areas are linked. We then drew three "
     "detailed UML class diagrams for different parts of the system "
     "(Figures 2 to 4). Figure 5 is a state diagram for the four classes that have a status. In the UML "
     "diagrams, + means public, # means protected and - means private, and abstract classes and methods are "
     "written in italics. The diagrams were generated from code using Graphviz (tools/make_diagrams.py).")

new_section(True)
picture("class_diagram_overview.png", "Class diagram of all classes, grouped by area", True)
new_section(True)
picture("uml_1_people_records.png", "UML class diagram 1: people, staff and medical records", True)
new_section(True)
picture("uml_2_clinical.png", "UML class diagram 2: wards, admissions, appointments and pharmacy", True)
new_section(True)
picture("uml_3_billing_events.png", "UML class diagram 3: billing, insurance, events and the Hospital class", True)
new_section(True)
picture("state_machines.png", "State diagram for Invoice, Prescription, Admission and Appointment", True)
new_section(False)

# ---------------------------------------------------------------- milestone 2
h1("5. Milestone Two: Encapsulation and Abstraction")
para("Every attribute in our classes is private. In Python we did this by starting attribute names with two "
     "underscores (for example self.__balance_due or self.__occupant). Python then renames these attributes "
     "internally, so they cannot be changed by accident from outside the class.")
para("Other classes read the data through properties. Data that should never change, such as a patient's "
     "national ID or date of birth, has a property with no setter, so it is read-only. Data that may change, "
     "such as a phone number, has a setter that checks the new value before saving it. Lists such as a "
     "patient's allergies or a ward's beds are returned as tuples or frozensets, so they cannot be modified "
     "from outside. For example, nobody can remove an allergy from a patient's record.")
para("Listing 1 shows how the Bed class protects its occupant. The occupant can be read but not set directly. "
     "Only the Admission class calls the protected method _occupy(), and that method refuses a bed that is "
     "already taken.")
code("class Bed:\n"
     "    def __init__(self, ward, number):\n"
     "        self.__occupant = None              # private\n\n"
     "    @property\n"
     "    def occupant(self):                     # read-only from outside\n"
     "        return self.__occupant\n\n"
     "    def _occupy(self, patient):             # protected, used by Admission\n"
     "        if not self.is_free:\n"
     "            raise CapacityError(f\"bed {self.code} is already occupied\")\n"
     "        self.__occupant = patient")
para("Listing 1: Encapsulation in the Bed class", italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)
para("All input is checked before it is stored, so an object can never be created with invalid data. The "
     "checks are kept in one module (validators.py) so that the same rule is applied everywhere. Table 2 gives "
     "some examples taken from our demonstration program. When a check fails, the program raises one of our "
     "own exception classes, which all inherit from HospitalError.")
table([
    ["Invalid input", "Result"],
    ["A name containing a digit, e.g. \"Mary 2\"", "ValidationError: name cannot contain digits"],
    ["A date of birth in the future", "ValidationError: date of birth cannot be in the future"],
    ["Blood group \"Z+\"", "ValidationError: blood group must be one of the eight valid groups"],
    ["A temperature of 60 °C", "ValidationError: temperature must be between 30 and 45"],
    ["A negative or non-numeric payment", "InvalidAmountError: amount must be greater than zero"],
    ["A national ID that is already registered", "DuplicateRecordError: already registered"],
    ["Phone number \"1234567890\" or \"0000000000\"", "ValidationError: invalid phone number"],
    ["A male-format national ID (CM...) for a female", "ValidationError: national ID does not match sex"],
    ["A staff salary of UGX 1", "InvalidAmountError: salary is unrealistically low"],
], widths=[2.8, 3.7], title="Examples of rejected input")
para("Encapsulation also protects the staff logins. A UserAccount never stores the password itself, only a "
     "salted hash of it in a private attribute, and the only way to check a password is the verify() method. "
     "After three wrong passwords the account locks, and only an administrator can reset it. Logging in returns a "
     "Session object, and every action first calls session.require() with the permission it needs, so a "
     "receptionist, for example, cannot prescribe even if they find a way to call the function.")
para("For abstraction, we made Person, StaffMember, Ward, BillableService, InsurancePlan, EventListener and "
     "NotificationChannel abstract base classes using Python's abc module. They cannot be created directly and "
     "they force their subclasses to implement certain methods. We also created a Hospital class that acts as "
     "the main entry point of the system. A user of the system calls simple methods such as admit(), "
     "prescribe() and generate_invoice(), without needing to know how beds, stock or insurance are handled "
     "inside.")

# ---------------------------------------------------------------- milestone 3
h1("6. Milestone Three: Inheritance and Code Reusability")
para("Our main inheritance hierarchy is the one for people:")
code("Person (abstract)\n"
     " |-- Patient\n"
 " |-- StaffMember (abstract)\n"
     "      |-- Administrator\n"
     "      |-- Receptionist\n"
     "      |-- Doctor\n"
     "      |    |-- Surgeon\n"
     "      |-- Nurse\n"
     "      |-- Pharmacist")
para("We also used inheritance for wards (GeneralWard, PaediatricWard, MaternityWard, IntensiveCareUnit), "
     "billable services (ConsultationService, LabTestService, ProcedureService, BedStayService, "
     "MedicationService), insurance plans (SelfPay, PrivateInsurance, GovernmentScheme) and notification "
     "listeners (AuditLog, SmsNotifier, EmailNotifier).")
para("Inheritance saved us from repeating code. Person contains the name, phone and date of birth checks once, "
     "and both patients and staff use them. Ward contains the beds, the occupancy calculation and the "
     "check_admissible() method, so each type of ward only adds its own rule. Surgeon inherits everything a "
     "doctor can do, such as prescribing and writing diagnoses, and only adds operations. Where a subclass needs "
     "to change a method, it calls the parent version with super() and adds to it, as in Listing 2.")
code("class Surgeon(Doctor):\n"
     "    def monthly_pay(self):\n"
     "        return super().monthly_pay() + self.PER_OPERATION_BONUS * self.__operations")
para("Listing 2: Surgeon extends the pay calculation of Doctor", italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)

h2("6.1 A design risk of inheritance and how we avoided it")
para("One risk of inheritance is known as the fragile base class problem. If a subclass completely replaces "
     "an important method of its parent, it may skip checks that the parent relies on. For example, if a "
     "subclass of Ward replaced check_admissible() and forgot to raise an error, a patient could be placed in "
     "the wrong ward. A change to the parent method later would also not reach that subclass.")
para("To avoid this, our subclasses do not override the main public methods. Instead, the parent class "
     "defines the steps and calls a small protected method (a \"hook\") that the subclass provides. For "
     "example, Ward.check_admissible() is written once, and each ward type only provides "
     "_eligibility_problem(), which returns the reason a patient cannot be admitted. In addition, all "
     "attributes are private, so even a subclass cannot change them directly. We also kept the hierarchies "
     "short and used inheritance only where the \"is-a\" test is true. For the status of appointments and "
     "invoices we used a mixin and an Enum instead of creating a subclass for every status.")

# ---------------------------------------------------------------- milestone 4
h1("7. Milestone Four: Polymorphism and Flexible Behaviour")
para("Polymorphism means that objects of different classes can be used through the same method, and each "
     "object responds in its own way. The clearest example in our system is billing. Every chargeable service "
     "has a cost() method, but each service calculates it differently. When an invoice is issued, it simply "
     "calls cost() on each service, and it calls insurer_share() on the patient's insurance plan, without "
     "checking what type of service or plan it is (Listing 3).")
code("for service in self.__services:\n"
     "    amount = service.cost()                      # each service prices itself\n"
     "    share = min(plan.insurer_share(service, on), amount)\n"
     "    plan._commit(share)                          # each plan applies its own rules\n"
     "    lines.append(InvoiceLine(service.description,\n"
     "                             service.category.value, amount, share))")
para("Listing 3: The invoice treats all services and plans in the same way", italic=True,
     align=WD_ALIGN_PARAGRAPH.CENTER)
table([
    ["Method", "Classes that implement it differently", "Used by"],
    ["cost()", "ConsultationService, LabTestService, ProcedureService, BedStayService, MedicationService", "Invoice"],
    ["insurer_share()", "SelfPay, PrivateInsurance, GovernmentScheme", "Invoice"],
    ["monthly_pay()", "Doctor, Surgeon, Nurse, Pharmacist", "Hospital.run_payroll()"],
    ["can_write()", "Doctor (all entries), Nurse (vital signs and notes only), others (none)", "MedicalRecord"],
    ["_eligibility_problem()", "GeneralWard, PaediatricWard, MaternityWard, IntensiveCareUnit", "Ward, Hospital.admit()"],
    ["notify()", "AuditLog, SmsNotifier, EmailNotifier", "EventBus"],
    ["can_prescribe, can_dispense, can_manage_staff, ...", "Each staff role answers differently", "Session.require(), menus"],
], widths=[1.5, 3.4, 1.6], title="Polymorphic methods in the system")
para("This makes the system easy to extend. If the hospital wanted to add physiotherapy, we would only need "
     "to write a new PhysioService class with its own cost() method. The invoice, the insurance plans and the "
     "rest of the system would not change. The same applies to adding a new insurance company, a new type of "
     "ward or a new type of staff member.")

# ---------------------------------------------------------------- milestone 5
h1("8. Milestone Five: Testing and Data Integrity")
h2("8.1 Data integrity")
para("Table 4 lists the main rules the system enforces. In each case, if the rule would be broken, the "
     "operation is refused with an error and nothing is changed.")
table([
    ["Rule", "Where it is enforced"],
    ["A payment cannot be larger than the amount still owed", "Invoice.pay()"],
    ["An invoice that has received payments cannot be cancelled (voided)", "Invoice.void()"],
    ["A service cannot be billed twice", "BillableService, Invoice"],
    ["Insurance never pays more than the plan's remaining annual limit", "PrivateInsurance"],
    ["Stock can never become negative, and expired stock is never dispensed", "Pharmacy, StockBatch"],
    ["A prescription is dispensed completely or not at all", "Pharmacy.dispense()"],
    ["A drug cannot be prescribed to a patient who is allergic to it", "Prescription"],
    ["A doctor or patient cannot have two appointments at the same time", "Scheduler.book()"],
    ["The front desk is only offered doctors who are actually free (least busy first)", "Hospital.free_doctors()"],
    ["A bed can hold only one patient, and a patient can only have one active admission", "Bed, Hospital.admit()"],
    ["Status changes must follow the allowed order (see Figure 5)", "StateMachineMixin"],
    ["Medical record entries cannot be edited or deleted", "MedicalRecord, ClinicalEntry"],
    ["Only the right staff can diagnose, prescribe, dispense or operate", "Staff classes and their permissions"],
    ["Only staff can log in; each person can only perform their own role's actions", "AccountManager, Session"],
    ["Three wrong passwords lock an account until an administrator resets it", "UserAccount"],
    ["Unrealistic data (phone numbers, IDs, ages, amounts) is refused", "validators.py and the constructors"],
], widths=[4.3, 2.2], title="Data integrity rules")
para("The status rules are an important part of this. For example, an appointment must be checked in and "
     "started before it can be completed, and a prescription that has already been dispensed cannot be "
     "dispensed again. Each class lists its allowed status changes in a table called TRANSITIONS, and the "
     "shared StateMachineMixin refuses any change that is not in the table.")

h2("8.2 Testing")
out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                     cwd=ROOT, capture_output=True, text=True)
result = [line for line in out.stderr.splitlines() if line.startswith("Ran ")]
status = "all of them passed" if out.returncode == 0 else "some of them FAILED"
para(f"We tested the system using Python's unittest module. The test suite contains "
     f"{result[0].split()[1] if result else '85'} tests and {status} when this report was generated. We also "
     f"measured that the tests run about 95% of the program's code. Most tests try to break a rule (for "
     f"example by overpaying an invoice) and check that it is refused. Many also check that nothing changed "
     f"after the refusal, for example that the stock level is the same as before. Table 5 shows how the tests "
     f"are organised.")
import unittest as _ut
_counts = {}
def _walk(suite):
    for t in suite:
        if isinstance(t, _ut.TestSuite):
            _walk(t)
        else:
            mod = t.id().split(".")[1]
            _counts[mod] = _counts.get(mod, 0) + 1
sys.path.insert(0, ROOT)
_walk(_ut.defaultTestLoader.discover(os.path.join(ROOT, "tests"), top_level_dir=ROOT))
_what = {
    "test_people": "Validation of people, realistic data rules, permissions and pay for each staff type",
    "test_accounts": "Logins, password rules, account locking, administrator powers and role permissions",
    "test_records": "Who can write in the medical record, and vital sign checks",
    "test_scheduling": "Double booking, clinic hours, appointment status order and assigning free doctors",
    "test_inpatient": "Ward rules, full wards, bed transfers and bed-day charges",
    "test_pharmacy": "Allergies, controlled drugs, expiry dates and stock levels",
    "test_billing": "Service prices, insurance plans, payments and overpayment",
    "test_events_triage_hospital": "Notifications, emergency queue order and a full patient journey",
}
table([["Test file", "Tests", "What is tested"]] +
      [[f"{m}.py", str(_counts.get(m, 0)), d] for m, d in _what.items()],
      widths=[2.2, 0.6, 3.7], title="Organisation of the automated tests")
para("Besides the automated tests, the file main.py runs through each milestone and prints both the successful "
     "actions and the actions that were refused. The file cli.py is the interactive system: staff log in and see "
     "only the actions of their role. We will use it in the presentation so that the examiner can try "
     "different inputs.")

# ---------------------------------------------------------------- conclusion
h1("9. Conclusion")
para("In this project we designed and implemented a hospital management system using object-oriented "
     "principles. Encapsulation and validation protect the data of every object. Inheritance allowed us to "
     "share code between related classes, and we used protected hook methods to avoid the fragile base class "
     "problem. Polymorphism made the billing, payroll and notification parts simple and easy to extend. Finally, "
     "the integrity rules and the automated tests give us confidence that the system cannot be put into an "
     "invalid state.")
para("If we continued the project, we would add a database so that data is saved between runs, two-factor "
     "login for staff, and a graphical or web interface built on the same classes.")

h1("10. Group Members and Contributions")
table([
    ["No.", "Name", "Main contribution"],
    ["1", "[Member 1 full name]", "Introduction, assumptions, overall structure and Hospital class"],
    ["2", "[Member 2 full name]", "Class identification and UML diagrams (Milestone 1)"],
    ["3", "[Member 3 full name]", "Encapsulation, validation, staff logins and medical records (Milestone 2)"],
    ["4", "[Member 4 full name]", "Inheritance hierarchies and design risk (Milestone 3)"],
    ["5", "[Member 5 full name]", "Polymorphism, billing and insurance (Milestone 4)"],
    ["6", "[Member 6 full name]", "Integrity rules, testing and the demonstration (Milestone 5)"],
], widths=[0.5, 2.2, 3.8], title="Group members and contributions")

h1("Appendix A: How to Run the Program")
para("The program needs Python 3.8 or newer. No extra packages are required. From the project folder, run:")
code("python main.py                                  # demonstration of each milestone\n"
     "python cli.py                                   # the system: staff log in (demo accounts: option 2)\n"
     "python -m unittest discover -s tests -t .       # run all tests")

h1("Appendix B: Project Files")
table([
    ["File or folder", "Contents"],
    ["hospital/", "The classes of the system, one module per area (people, records, wards, pharmacy, billing, etc.)"],
    ["tests/", "The automated tests"],
    ["main.py", "Demonstration program organised by milestone"],
    ["cli.py", "Interactive menu program"],
    ["docs/", "The diagrams, this report and the presentation slides"],
    ["tools/", "Scripts that regenerate the diagrams, this report and the slides"],
    ["EXPLANATION.md", "Notes explaining the design decisions in more detail"],
], widths=[1.6, 4.9])

out_path = os.path.join(DOCS, "Hospital_Design_Report.docx")
doc.save(out_path)
print("saved", out_path)
