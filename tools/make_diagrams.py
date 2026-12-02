"""Generates every diagram in docs/ from one specification (needs Graphviz `dot`).

Run:  python3 tools/make_diagrams.py
Keeping diagrams as code means they are version-controlled and easy to update.
"""
import os
import subprocess
from html import escape

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")  # output folder
# One neutral style for every class so all diagrams look the same.
HEAD, BODY = "#E3E8EE", "#FFFFFF"

# name: (group, stereotype, attributes, methods)  - '*' prefix = abstract (italic)
C = {
 "Person": ("people", "abstract", ["- __name : str", "- __dob : date", "- __sex : str", "- __phone : str",
            "- __email : str", "- __national_id : str {readOnly}"],
            ["+ age(on) : int", "+ *role() : str", "+ introduce() : str"]),
 "Patient": ("people", "", ["- __patient_id : str", "- __blood_group : str", "- __allergies : set[str]",
             "- __insurance : InsurancePlan", "- __record : MedicalRecord"],
             ["+ add_allergy(substance)", "+ is_allergic_to(drug) : bool", "+ is_minor() : bool",
              "+ allergies : frozenset «readOnly»", "+ role() : str"]),
 "StaffMember": ("people", "abstract", ["- __staff_id : str", "- __base_salary : Decimal",
                 "- __department : Department"],
                 ["+ can_prescribe : bool", "+ can_dispense : bool", "+ can_write(entry_type) : bool",
                  "+ can_operate, can_manage_staff : bool", "+ can_handle_front_desk : bool",
                  "+ can_work_night_shifts : bool", "+ *monthly_pay() : Decimal", "# _reset_period()",
                  "+ close_pay_period() : Decimal"]),
 "Doctor": ("people", "", ["- __specialty : str", "- __license : str", "- __fee : Decimal",
            "- __consultations : int"],
            ["+ can_prescribe = True", "+ can_write() = all", "+ monthly_pay()", "# _record_consultation()"]),
 "Surgeon": ("people", "", ["- __operations : int"], ["+ monthly_pay() «extends»", "# _record_operation()"]),
 "Nurse": ("people", "", ["- __night_shifts : int", "- __shift_dates : set[date]", "MAX_NIGHT_SHIFTS = 15"],
           ["+ record_night_shift(on)", "+ can_work_night_shifts = True", "+ can_write() = vitals/notes",
            "+ monthly_pay()"]),
 "Pharmacist": ("people", "", ["- __license : str"], ["+ can_dispense = True", "+ monthly_pay()"]),
 "Administrator": ("people", "", [], ["+ can_manage_staff = True", "+ can_handle_front_desk = True", "+ monthly_pay()"]),
 "Receptionist": ("people", "", [], ["+ can_handle_front_desk = True", "+ monthly_pay()"]),
 "UserAccount": ("infra", "", ["- __username : str", "- __salt, __hash : bytes", "- __staff : StaffMember",
                 "- __active, __locked : bool", "- __failed : int", "MAX_FAILED_ATTEMPTS = 3"],
                 ["+ verify(password) : bool", "+ status() : str", "# _register_failure()", "# _set_password(new)"]),
 "Session": ("infra", "", ["- __account : UserAccount", "- __started_at : datetime", "- __open : bool"],
             ["+ staff : StaffMember", "+ require(permission, action)", "# _close()"]),
 "AccountManager": ("infra", "", ["- __accounts : dict[str, UserAccount]"],
                    ["+ create_first_administrator(admin, user, pw)", "+ create_account(session, staff, user, pw)",
                     "+ login(user, pw) : Session", "+ logout(session)", "+ reset_password(session, user, pw)",
                     "+ set_active(session, user, active)"]),
 "MedicalRecord": ("clinical", "append-only", ["- __patient : Patient", "- __entries : list[ClinicalEntry]"],
                   ["+ add_entry(author, type, text, code)", "+ record_vitals(author, vitals)",
                    "+ diagnoses() : tuple", "+ summary() : str"]),
 "ClinicalEntry": ("value", "immutable", ["+ entry_type : EntryType", "+ author_id : str", "+ text : str",
                   "+ code : str", "+ timestamp : datetime"], []),
 "VitalSigns": ("value", "immutable", ["+ temperature_c", "+ pulse_bpm", "+ systolic / diastolic", "+ spo2_pct"],
                ["+ alerts : tuple"]),
 "Department": ("clinical", "", ["- __name : str", "- __staff : list", "- __wards : list", "- __head : Doctor"],
                ["+ add_staff(member)", "+ add_ward(ward)", "+ appoint_head(doctor)"]),
 "Ward": ("clinical", "abstract", ["- __name, __code : str", "- __beds : tuple[Bed]", "DAILY_RATE : Decimal"],
          ["+ free_beds() : list", "+ occupancy() : float", "+ check_admissible(patient, by)",
           "# *_eligibility_problem(patient, by)"]),
 "GeneralWard": ("clinical", "", ["DAILY_RATE = 50,000"], ["# _eligibility_problem() → None"]),
 "PaediatricWard": ("clinical", "", ["DAILY_RATE = 60,000"], ["# _eligibility_problem() → age < 16"]),
 "MaternityWard": ("clinical", "", ["DAILY_RATE = 70,000"], ["# _eligibility_problem() → female"]),
 "IntensiveCareUnit": ("clinical", "", ["DAILY_RATE = 450,000"], ["# _eligibility_problem() → doctor order"]),
 "Bed": ("clinical", "", ["- __ward : Ward", "- __number : int", "- __occupant : Patient"],
         ["+ code : str", "+ is_free : bool", "# _occupy(patient)", "# _release()"]),
 "Appointment": ("clinical", "stateful", ["- __patient, __doctor", "- __start : datetime", "- __duration : int",
                 "- __reason : str"],
                 ["+ check_in()", "+ begin()", "+ complete(notes, diagnosis) : ConsultationService",
                  "+ cancel(reason)", "+ mark_no_show()", "+ overlaps(start, end) : bool"]),
 "Scheduler": ("clinical", "", ["- __appointments : list", "OPENING 08:00 / CLOSING 17:00"],
               ["+ book(patient, doctor, start, mins, reason, now)", "+ free_slots(doctor, day) : list"]),
 "Admission": ("clinical", "stateful", ["- __patient, __doctor", "- __bed : Bed", "- __stays : list",
               "- __admitted_at : datetime"],
               ["+ transfer(new_bed, doctor)", "+ discharge(doctor, summary) : list[BedStayService]",
                "- _nights(start, end) : int"]),
 "Pharmacy": ("clinical", "", ["- __catalogue : dict[str, Drug]", "- __batches : dict[str, list]"],
              ["+ add_drug(drug)", "+ receive_stock(drug, batch, qty, expiry)", "+ available(drug) : int",
               "+ dispense(rx, pharmacist) : MedicationService", "+ remove_expired()", "+ low_stock()"]),
 "Drug": ("clinical", "", ["- __code, __name : str", "- __unit_price : Decimal", "- __allergen_class : str",
          "- __controlled : bool"], []),
 "StockBatch": ("clinical", "", ["- __batch_no : str", "- __quantity : int", "- __expiry : date"],
                ["+ is_expired(on) : bool", "# _take(qty)"]),
 "Prescription": ("clinical", "stateful", ["- __patient : Patient", "- __prescriber : Doctor",
                  "- __items : tuple[PrescriptionItem]", "MAX_CONTROLLED_DAYS = 7"],
                  ["+ cancel()", "# _mark_dispensed(pharmacist)"]),
 "PrescriptionItem": ("value", "immutable", ["+ drug : Drug", "+ dose : str", "+ times_per_day : int",
                      "+ days : int"], ["+ quantity : int"]),
 "BillableService": ("billing", "abstract", ["- __description : str", "- __performed_at : datetime",
                     "- __billed : bool", "CATEGORY : ServiceCategory"],
                     ["+ *cost() : Decimal", "# _mark_billed()"]),
 "ConsultationService": ("billing", "", ["- __fee : Decimal"], ["+ cost() «+50% after hours»"]),
 "LabTestService": ("billing", "", ["- __price", "- __urgent : bool"], ["+ cost() «x1.5 if urgent»"]),
 "ProcedureService": ("billing", "", ["- __base", "- __hours : int"], ["+ cost() «base + theatre»"]),
 "BedStayService": ("billing", "", ["- __rate", "- __days : int"], ["+ cost() «rate × days»"]),
 "MedicationService": ("billing", "", ["- __lines : tuple"], ["+ cost() «Σ qty × price»"]),
 "InsurancePlan": ("billing", "abstract · strategy", ["- __name : str", "- __member_number : str"],
                   ["+ *insurer_share(service, on) : Decimal", "# _commit(amount)"]),
 "SelfPay": ("billing", "", [], ["+ insurer_share() → 0"]),
 "PrivateInsurance": ("billing", "", ["- __coverage : Decimal", "- __limit, __used : Decimal",
                      "- __valid_until : date", "- __excluded : frozenset", "- __copay : Decimal"],
                      ["+ insurer_share() «% up to limit»", "+ remaining_limit : Decimal", "# _commit(amount)"]),
 "GovernmentScheme": ("billing", "", ["COVER : dict[category, fraction]"], ["+ insurer_share() «by category»"]),
 "Invoice": ("billing", "stateful", ["- __patient : Patient", "- __services : list", "- __lines : tuple[InvoiceLine]",
             "- __payments : list[Payment]"],
             ["+ add(service)", "+ issue(on)", "+ pay(amount, method, ref) : Payment", "+ void(reason)",
              "+ total / insurer_total / patient_total", "+ balance_due : Decimal"]),
 "InvoiceLine": ("value", "immutable", ["+ description", "+ amount : Decimal", "+ insurer_share : Decimal"],
                 ["+ patient_share : Decimal"]),
 "Payment": ("value", "immutable", ["+ amount : Decimal", "+ method : PaymentMethod", "+ reference : str"], []),
 "StateMachineMixin": ("infra", "mixin", ["- __state : Enum", "- __history : list", "TRANSITIONS : dict"],
                       ["+ state", "+ state_history : tuple", "+ can_transition_to(s) : bool",
                        "# _transition_to(s)", "# _require_state(states...)"]),
 "EventBus": ("infra", "observer subject", ["- __listeners : list[EventListener]"],
              ["+ subscribe(listener)", "+ publish(name, **payload) : Event"]),
 "EventListener": ("infra", "abstract", ["INTERESTED_IN : set"], ["+ handles(event) : bool", "+ *notify(event)"]),
 "AuditLog": ("infra", "", ["- __entries : list[Event]"], ["+ notify(event)", "+ lines() : list"]),
 "NotificationChannel": ("infra", "abstract", ["- __outbox : list", "MESSAGES : dict"],
                         ["+ notify(event)", "# *_address_of(patient)", "# *_format(address, text)"]),
 "SmsNotifier": ("infra", "", ["MAX_LENGTH = 160"], ["# _address_of() → phone", "# _format()"]),
 "EmailNotifier": ("infra", "", [], ["# _address_of() → email", "# _format()"]),
 "EmergencyQueue": ("infra", "priority queue", ["- __heap : list[TriageTicket]", "- __waiting : set"],
                    ["+ add(patient, level, complaint)", "+ next_patient() : TriageTicket", "+ peek()"]),
 "Hospital": ("infra", "facade", ["- __patients : dict", "- __staff : dict", "- __departments : dict",
              "- __admissions, __invoices : list", "- __unbilled : dict", "+ scheduler, pharmacy, emergency, events"],
              ["+ register_patient(p)", "+ hire(staff, dept)", "+ book_appointment(...)", "+ admit / transfer / discharge",
               "+ prescribe / dispense", "+ charge(patient, service)", "+ generate_invoice(patient)",
               "+ record_payment(...)", "+ run_payroll()", "+ report()"]),
}


def node(name, detailed=True):
    group, stereo, attrs, methods = C[name]
    head, body = HEAD, BODY
    abstract = "abstract" in stereo
    title = f"<i>{escape(name)}</i>" if abstract else escape(name)
    st = f"<i>«{escape(stereo)}»</i><br/>" if stereo else ""
    if not detailed:
        return (f'"{name}" [shape=box, style="filled", fillcolor="{head}", margin="0.2,0.1", '
                f'label=<{st}<b>{title}</b>>];')
    def fmt(lines):
        out = []
        for l in lines:
            txt = escape(l)
            if "*" in l:
                txt = "<i>" + escape(l.replace("*", "")) + "</i>"
            out.append(txt)
        return "<br/>".join(out) or " "
    rows = (f'<tr><td bgcolor="{head}">{st}<b>{title}</b></td></tr>'
            f'<tr><td align="left" balign="left">{fmt(attrs)}</td></tr>')
    if methods:
        rows += f'<tr><td align="left" balign="left">{fmt(methods)}</td></tr>'
    return (f'"{name}" [shape=plain, label=<<table border="1" cellborder="0" cellspacing="0" '
            f'cellpadding="3" bgcolor="{body}">{rows}</table>>];')


INH = "inherit"
def edge(a, b, kind, label="", t="", h=""):
    styles = {
        INH: 'arrowhead=onormal, arrowsize=1.2',
        "assoc": 'arrowhead=vee, arrowsize=0.8',
        "agg": 'dir=back, arrowtail=odiamond, arrowhead=none, arrowsize=1.2',
        "comp": 'dir=back, arrowtail=diamond, arrowhead=none, arrowsize=1.2',
        "dep": 'arrowhead=vee, style=dashed, arrowsize=0.8',
        "realize": 'arrowhead=onormal, style=dashed, arrowsize=1.2',
    }
    extra = "".join(f', {k}="{v}"' for k, v in (("xlabel", f" {label} " if label else ""),
                                                ("taillabel", t), ("headlabel", h)) if v)
    return f'"{a}" -> "{b}" [{styles[kind]}{extra}];'


INHERITANCE = [("Patient", "Person"), ("StaffMember", "Person"), ("Doctor", "StaffMember"),
               ("Administrator", "StaffMember"), ("Receptionist", "StaffMember"),
               ("Surgeon", "Doctor"), ("Nurse", "StaffMember"), ("Pharmacist", "StaffMember"),
               ("GeneralWard", "Ward"), ("PaediatricWard", "Ward"), ("MaternityWard", "Ward"),
               ("IntensiveCareUnit", "Ward"),
               ("ConsultationService", "BillableService"), ("LabTestService", "BillableService"),
               ("ProcedureService", "BillableService"), ("BedStayService", "BillableService"),
               ("MedicationService", "BillableService"),
               ("SelfPay", "InsurancePlan"), ("PrivateInsurance", "InsurancePlan"),
               ("GovernmentScheme", "InsurancePlan"),
               ("AuditLog", "EventListener"), ("NotificationChannel", "EventListener"),
               ("SmsNotifier", "NotificationChannel"), ("EmailNotifier", "NotificationChannel")]
MIXIN = [("Appointment", "StateMachineMixin"), ("Admission", "StateMachineMixin"),
         ("Prescription", "StateMachineMixin"), ("Invoice", "StateMachineMixin")]
REL = [
 ("Patient", "MedicalRecord", "comp", "has", "1", "1"),
 ("MedicalRecord", "ClinicalEntry", "comp", "contains", "1", "0..*"),
 ("MedicalRecord", "VitalSigns", "dep", "records", "", ""),
 ("Patient", "InsurancePlan", "assoc", "insured by", "0..*", "0..1"),
 ("Department", "StaffMember", "agg", "employs", "0..1", "0..*"),
 ("Department", "Ward", "agg", "runs", "1", "0..*"),
 ("Department", "Doctor", "assoc", "head", "0..1", "0..1"),
 ("Ward", "Bed", "comp", "contains", "1", "1..200"),
 ("Bed", "Patient", "assoc", "occupant", "0..1", "0..1"),
 ("Scheduler", "Appointment", "agg", "books", "1", "0..*"),
 ("Appointment", "Patient", "assoc", "for", "0..*", "1"),
 ("Appointment", "Doctor", "assoc", "with", "0..*", "1"),
 ("Admission", "Patient", "assoc", "of", "0..*", "1"),
 ("Admission", "Bed", "assoc", "in", "0..*", "1"),
 ("Admission", "Doctor", "assoc", "ordered by", "0..*", "1"),
 ("Pharmacy", "Drug", "agg", "catalogue", "1", "0..*"),
 ("Pharmacy", "StockBatch", "comp", "holds", "1", "0..*"),
 ("StockBatch", "Drug", "assoc", "of", "0..*", "1"),
 ("Prescription", "PrescriptionItem", "comp", "items", "1", "1..*"),
 ("PrescriptionItem", "Drug", "assoc", "", "0..*", "1"),
 ("Prescription", "Patient", "assoc", "for", "0..*", "1"),
 ("Prescription", "Doctor", "assoc", "prescribed by", "0..*", "1"),
 ("Invoice", "InvoiceLine", "comp", "lines", "1", "0..*"),
 ("Invoice", "Payment", "comp", "payments", "1", "0..*"),
 ("Invoice", "BillableService", "agg", "bills", "0..1", "1..*"),
 ("Invoice", "Patient", "assoc", "billed to", "0..*", "1"),
 ("Invoice", "InsurancePlan", "dep", "uses strategy", "", ""),
 ("EventBus", "EventListener", "agg", "notifies", "1", "0..*"),
 ("AccountManager", "UserAccount", "comp", "holds", "1", "0..*"),
 ("UserAccount", "StaffMember", "assoc", "login of", "0..1", "1"),
 ("Session", "UserAccount", "assoc", "for", "0..*", "1"),
 ("AccountManager", "Session", "dep", "creates", "", ""),
 ("Hospital", "AccountManager", "comp", "", "1", "1"),
 ("Hospital", "Patient", "agg", "registers", "1", "0..*"),
 ("Hospital", "StaffMember", "agg", "employs", "1", "0..*"),
 ("Hospital", "Department", "comp", "", "1", "1..*"),
 ("Hospital", "Scheduler", "comp", "", "1", "1"),
 ("Hospital", "Pharmacy", "comp", "", "1", "1"),
 ("Hospital", "EmergencyQueue", "comp", "", "1", "1"),
 ("Hospital", "EventBus", "comp", "", "1", "1"),
 ("Hospital", "Admission", "agg", "", "1", "0..*"),
 ("Hospital", "Invoice", "agg", "", "1", "0..*"),
 ("EmergencyQueue", "Patient", "assoc", "triages", "0..1", "0..*"),
 ("ProcedureService", "Surgeon", "dep", "performed by", "", ""),
 ("Appointment", "ConsultationService", "dep", "creates", "", ""),
 ("Admission", "BedStayService", "dep", "creates", "", ""),
 ("Pharmacy", "MedicationService", "dep", "creates", "", ""),
]

LEGEND = ('legend [shape=plain, label=<<table border="0" cellborder="1" cellspacing="0" cellpadding="4">'
          '<tr><td colspan="2" bgcolor="#eeeeee"><b>Legend</b></td></tr>'
          '<tr><td>── ▷</td><td align="left">inheritance (is-a)</td></tr>'
          '<tr><td>- - ▷</td><td align="left">uses mixin</td></tr>'
          '<tr><td>◆──</td><td align="left">composition (part cannot exist alone)</td></tr>'
          '<tr><td>◇──</td><td align="left">aggregation (part exists independently)</td></tr>'
          '<tr><td>──&gt;</td><td align="left">association (with multiplicity)</td></tr>'
          '<tr><td>- - &gt;</td><td align="left">dependency (creates / uses)</td></tr>'
          '<tr><td>+ # -</td><td align="left">public / protected / private</td></tr>'
          '<tr><td><i>italic</i></td><td align="left">abstract class or method</td></tr></table>>];')


def render(filename, title, names, detailed=True, rankdir="BT", legend=True, extra="", overview=False, stagger=0):
    names = set(names)
    lines = [f'digraph G {{ graph [rankdir={rankdir}, nodesep=0.7, ranksep=0.9, fontname="Helvetica", '
             f'label="{title}", labelloc=t, fontsize=22, bgcolor=white, pad=0.3, splines=ortho, '
             f'forcelabels=true];',
             'node [fontname="Helvetica", fontsize=10]; edge [fontname="Helvetica", fontsize=10, color="#333333"];']
    lines += [node(n, detailed) for n in C if n in names]
    lines += [edge(a, b, INH) for a, b in INHERITANCE if a in names and b in names]
    for parent in {y for _, y in INHERITANCE}:       # stagger long rows of subclasses onto two levels
        kids = [x for x, y in INHERITANCE if y == parent and x in names and parent in names]
        if len(kids) > 3:
            for upper, lower in zip(kids[0::2], kids[1::2]):
                lines.append(f'"{lower}" -> "{upper}" [style=invis];')
    lines += [edge(a, b, "realize") for a, b in MIXIN if a in names and b in names]
    rels = [r for r in REL if r[0] in names and r[1] in names]
    if overview:   # keep the big picture readable: no dependencies, no facade fan-out
        rels = [r for r in rels if r[2] != "dep" and r[0] != "Hospital"]
    lines += [edge(a, b, k, l, t, h) for a, b, k, l, t, h in rels]
    if overview:   # invisible edges stack billing/events under people/clinical: two rows instead of one band
        for low, high in [("BillableService", "Department"), ("InsurancePlan", "Nurse"),
                          ("EventListener", "Pharmacy"), ("Invoice", "Pharmacist"),
                          ("EventBus", "Scheduler"), ("EmergencyQueue", "IntensiveCareUnit")]:
            lines.append(f'"{low}" -> "{high}" [style=invis];')
    if legend:
        lines.append(LEGEND)
    lines.append(extra)
    lines.append("}")
    dot = "\n".join(lines)
    # unflatten staggers long rows of sibling classes so wide diagrams fit a landscape page
    dot = subprocess.run(["unflatten", "-f", "-l", str(stagger), "-c", "6"], input=dot.encode(),
                         capture_output=True, check=True).stdout.decode() if stagger else dot
    for fmt in ("png",):
        subprocess.run(["dot", f"-T{fmt}", "-Gdpi=130", "-o", os.path.join(HERE, f"{filename}.{fmt}")],
                       input=dot.encode(), check=True)


GROUPS = [
    ("people", "People and medical records",
     ["Person", "Patient", "StaffMember", "Administrator", "Receptionist", "Doctor", "Surgeon", "Nurse",
      "Pharmacist", "MedicalRecord", "ClinicalEntry", "VitalSigns"]),
    ("clinical", "Wards, admissions and appointments",
     ["Department", "Ward", "GeneralWard", "PaediatricWard", "MaternityWard", "IntensiveCareUnit",
      "Bed", "Admission", "Appointment", "Scheduler", "EmergencyQueue"]),
    ("pharmacy", "Pharmacy",
     ["Pharmacy", "Drug", "StockBatch", "Prescription", "PrescriptionItem"]),
    ("billing", "Billing and insurance",
     ["BillableService", "ConsultationService", "LabTestService", "ProcedureService", "BedStayService",
      "MedicationService", "InsurancePlan", "SelfPay", "PrivateInsurance", "GovernmentScheme",
      "Invoice", "InvoiceLine", "Payment"]),
    ("system", "System classes",
     ["Hospital", "AccountManager", "UserAccount", "Session", "StateMachineMixin", "EventBus", "EventListener",
      "AuditLog", "NotificationChannel", "SmsNotifier", "EmailNotifier"]),
]
# The few links drawn between groups in the overview (all others are in the detailed diagrams).
CROSS_LINKS = {("Appointment", "Patient"), ("Appointment", "Doctor"), ("Prescription", "Patient"),
               ("Invoice", "Patient"), ("Patient", "InsurancePlan")}
# Invisible edges (lower -> upper) that stack the groups in two tidy rows.
STACK = [("InsurancePlan", "Patient"), ("BillableService", "Patient"), ("Bed", "Patient"),
         ("EmergencyQueue", "Patient"), ("Department", "Patient"),
         ("InsurancePlan", "Pharmacy"), ("Bed", "SmsNotifier")]


def overview_grouped(filename, title):
    """Class diagram of every class, organised in labelled groups with straight lines."""
    where = {n: key for key, _, names in GROUPS for n in names}
    lines = [f'digraph G {{ graph [rankdir=BT, nodesep=0.5, ranksep=0.8, fontname="Helvetica", '
             f'label="{title}", labelloc=t, fontsize=22, bgcolor=white, pad=0.3, splines=ortho, '
             f'forcelabels=true, newrank=true];',
             'node [fontname="Helvetica", fontsize=11]; edge [fontname="Helvetica", fontsize=10, color="#333333"];']
    for key, label, names in GROUPS:
        lines.append(f'subgraph cluster_{key} {{ label="{label}"; fontsize=15; fontname="Helvetica-Bold"; '
                     f'style=solid; color="#8A96A3"; margin=18;')
        lines += [node(n, detailed=False) for n in names]
        lines.append("}")
    same = lambda a, b: where.get(a) == where.get(b)
    lines += [edge(a, b, INH) for a, b in INHERITANCE]
    lines += [edge(a, b, "realize") for a, b in MIXIN if same(a, b)]
    for a, b, k, l, t, h in REL:
        if k == "dep" or a == "Hospital":
            continue
        if same(a, b) or (a, b) in CROSS_LINKS:
            lines.append(edge(a, b, k, l, t, h))
    lines += [f'"{low}" -> "{high}" [style=invis, minlen=2];' for low, high in STACK]
    lines.append(LEGEND)
    lines.append("}")
    dot = "\n".join(lines)
    for fmt in ("png",):
        subprocess.run(["dot", f"-T{fmt}", "-Gdpi=130", "-o", os.path.join(HERE, f"{filename}.{fmt}")],
                       input=dot.encode(), check=True)


LINK_CLASSES = ["Patient", "Doctor", "InsurancePlan", "Appointment", "Admission", "Prescription",
                "Invoice", "Bed"]
LINK_EXTRA = [("Hospital", "Patient", "agg", "registers", "1", "0..*")]


def _panel_dot(names, include, nodesep=0.45, ranksep=0.7):
    """DOT for one panel: the given classes, straight lines, only edges accepted by include()."""
    names = set(names)
    lines = [f'digraph P {{ graph [rankdir=BT, nodesep={nodesep}, ranksep={ranksep}, bgcolor=white, pad=0.25, '
             'splines=ortho, forcelabels=true];',
             'node [fontname="Helvetica", fontsize=12]; edge [fontname="Helvetica", fontsize=11, color="#333333"];']
    lines += [node(n, detailed=False) for n in C if n in names]
    # stagger: when a parent has more than three subclasses, drop every second one a level lower
    lines += [edge(a, b2, INH) for a, b2 in INHERITANCE if a in names and b2 in names]
    for parent in {y for _, y in INHERITANCE}:
        kids = [x for x, y in INHERITANCE if y == parent and x in names and parent in names]
        if len(kids) > 3:
            for upper, lower in zip(kids[0::2], kids[1::2]):
                lines.append(f'"{lower}" -> "{upper}" [style=invis];')
    lines += [edge(a, b, "realize") for a, b in MIXIN if a in names and b in names]
    for a, b, k, l, t, h in REL + LINK_EXTRA:
        if a in names and b in names and include(a, b, k):
            lines.append(edge(a, b, k, l, t, h))
    lines.append("}")
    return "\n".join(lines)


def overview_panels(filename, title, cols=3):
    """Class diagram of every class as a tidy 3 x 2 grid of panels (one per area + links between areas)."""
    from PIL import Image, ImageDraw, ImageFont

    def png(dot):
        return Image.open(__import__("io").BytesIO(subprocess.run(
            ["dot", "-Tpng", "-Gdpi=110"], input=dot.encode(), capture_output=True, check=True).stdout))

    panels = []
    for _, label, names in GROUPS:
        dot = _panel_dot(names, lambda a, b, k: k != "dep" and a != "Hospital")
        panels.append((label, png(dot)))
    # wider spacing here also avoids a Graphviz crash in its right-angle routing
    link_dot = _panel_dot(LINK_CLASSES, lambda a, b, k: k == "assoc", nodesep=0.8, ranksep=1.0)
    panels.append(("Links between the groups", png(link_dot)))
    order = [0, 1, 2, 3, 5, 4]                       # people, clinical, pharmacy / billing, links, system
    panels = [panels[i] for i in order]

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    try:
        head_font, title_font = ImageFont.truetype(font_path, 30), ImageFont.truetype(font_path, 44)
    except OSError:
        head_font = title_font = ImageFont.load_default()
    gap, band, top = 30, 56, 100
    rows = -(-len(panels) // cols)
    cell_w = max(p.width for _, p in panels)
    cell_h = max(p.height for _, p in panels)
    W = cols * cell_w + (cols + 1) * gap
    H = top + rows * (cell_h + band) + (rows + 1) * gap
    canvas = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(canvas)
    tw = draw.textlength(title, font=title_font)
    draw.text(((W - tw) / 2, 28), title, fill="black", font=title_font)
    for i, (label, img) in enumerate(panels):
        x = gap + (i % cols) * (cell_w + gap)
        y = top + gap + (i // cols) * (cell_h + band + gap)
        draw.rectangle([x, y, x + cell_w, y + band + cell_h], outline="#5B6B7A", width=3)
        draw.rectangle([x, y, x + cell_w, y + band], fill="#E3E8EE", outline="#5B6B7A", width=3)
        draw.text((x + 20, y + 11), label, fill="black", font=head_font)
        canvas.paste(img, (x + (cell_w - img.width) // 2, y + band + (cell_h - img.height) // 2))
    canvas.save(os.path.join(HERE, filename + ".png"))


def state_diagram():
    machines = {
        "Appointment": [("SCHEDULED", "CHECKED_IN", "check_in()"), ("SCHEDULED", "CANCELLED", "cancel()"),
                        ("SCHEDULED", "NO_SHOW", "mark_no_show()"), ("CHECKED_IN", "IN_PROGRESS", "begin()"),
                        ("CHECKED_IN", "CANCELLED", "cancel()"), ("IN_PROGRESS", "COMPLETED", "complete()")],
        "Admission": [("ADMITTED", "DISCHARGED", "discharge()")],
        "Prescription": [("PENDING", "DISPENSED", "Pharmacy.dispense()"), ("PENDING", "CANCELLED", "cancel()")],
        "Invoice": [("DRAFT", "ISSUED", "issue()"), ("DRAFT", "VOID", "void()"),
                    ("ISSUED", "PARTIALLY_PAID", "pay(part)"), ("ISSUED", "PAID", "pay(all) / fully insured"),
                    ("ISSUED", "VOID", "void() if no payments"), ("PARTIALLY_PAID", "PAID", "pay(rest)")],
    }
    out = ['digraph S { graph [rankdir=LR, fontname="Helvetica", label="State Diagram - life-cycles of the four stateful classes", '
           'labelloc=t, fontsize=18, bgcolor=white, pad=0.3, splines=ortho, nodesep=0.8, ranksep=1.8, forcelabels=true];',
           'node [shape=box, style="rounded,filled", fillcolor="#FFFFFF", fontname="Helvetica", fontsize=11];',
           'edge [fontname="Helvetica", fontsize=9];']
    for i, (m, edges) in enumerate(machines.items()):
        out.append(f'subgraph cluster_{i} {{ label="{m}"; fontsize=14; style=rounded; color="#999999";')
        out.append(f'"{m}_start" [shape=point, width=0.15, fillcolor=black];')
        out.append(f'"{m}_start" -> "{m}_{edges[0][0]}";')
        states = {s for e in edges for s in e[:2]}
        terminal = states - {a for a, b, _ in edges if a != b}
        for s in states:
            fill = "#E3E8EE" if s in terminal else "#FFFFFF"
            out.append(f'"{m}_{s}" [label="{s}", fillcolor="{fill}"' + (", peripheries=2" if s in terminal else "") + "];")
        for a, b, label in edges:
            out.append(f'"{m}_{a}" -> "{m}_{b}" [xlabel=" {label} "];')
        out.append("}")
    out.append("}")
    dot = "\n".join(out)
    for fmt in ("png",):
        subprocess.run(["dot", f"-T{fmt}", "-Gdpi=130", "-o", os.path.join(HERE, f"state_machines.{fmt}")],
                       input=dot.encode(), check=True)


if __name__ == "__main__":
    title = "Hospital Management System - Class Diagram (all classes)"
    overview_panels("class_diagram_overview", title, cols=2)          # report (landscape page)
    overview_panels("class_diagram_overview_wide", title, cols=3)     # slides (16:9)
    render("uml_1_people_records", "UML 1 - People, staff roles and medical records",
           ["Person", "Patient", "StaffMember", "Administrator", "Receptionist", "Doctor", "Surgeon", "Nurse",
            "Pharmacist",
            "MedicalRecord", "ClinicalEntry", "VitalSigns", "InsurancePlan", "Department"])
    render("uml_2_clinical", "UML 2 - Clinical operations: wards, admissions, scheduling, pharmacy",
           ["Department", "Ward", "GeneralWard", "PaediatricWard", "MaternityWard", "IntensiveCareUnit",
            "Bed", "Admission", "Appointment", "Scheduler", "Pharmacy", "Drug", "StockBatch",
            "Prescription", "PrescriptionItem", "StateMachineMixin", "Patient", "Doctor"])
    render("uml_3_billing_events", "UML 3 - Billing, insurance, events, staff logins and the Hospital facade",
           ["BillableService", "ConsultationService", "LabTestService", "ProcedureService", "BedStayService",
            "MedicationService", "InsurancePlan", "SelfPay", "PrivateInsurance", "GovernmentScheme",
            "Invoice", "InvoiceLine", "Payment", "StateMachineMixin", "EventBus", "EventListener",
            "AuditLog", "NotificationChannel", "SmsNotifier", "EmailNotifier", "Hospital", "EmergencyQueue",
            "Patient", "AccountManager", "UserAccount", "Session", "StaffMember"])
    state_diagram()
    print("diagrams written to", HERE)
