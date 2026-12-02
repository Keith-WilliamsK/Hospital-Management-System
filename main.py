"""Hospital Management System - demonstration organised by milestone.

Run:  python3 main.py
A simulated clock is used, so the output is identical every time.
"""
from datetime import date, datetime, timedelta

from hospital import (Admission, ConsultationService, Doctor, EntryType, GovernmentScheme, HospitalError,
                      LabTestService, MedicationService, Nurse, Patient, Person, PrescriptionItem,
                      PaymentMethod, PrivateInsurance, ProcedureService, SelfPay, ServiceCategory,
                      StaffMember, TriageLevel, VitalSigns, Ward)
from hospital.demo_data import build_hospital


def heading(text):
    print(f"\n{'=' * 90}\n{text}\n{'=' * 90}")


def sub(text):
    print(f"\n--- {text}")


def attempt(label, action):
    """Run something that SHOULD be refused and show the system's response."""
    try:
        action()
        print(f"  [!] {label}: unexpectedly allowed")
    except HospitalError as err:
        print(f"  [blocked] {label}\n            -> {type(err).__name__}: {err}")
    except TypeError as err:                       # e.g. instantiating an abstract class
        print(f"  [blocked] {label}\n            -> TypeError: {err}")


def main():
    h, clock, staff, pts, drugs, wards = build_hospital()
    okello, nankya, kato = staff["okello"], staff["nankya"], staff["kato"]
    akello, mugisha = staff["akello"], staff["mugisha"]
    sarah, john, amani = pts["sarah"], pts["john"], pts["amani"]
    print(f"{h.name} - simulated time {h.now():%A %d %B %Y %H:%M}")

    # =====================================================================
    heading("MILESTONE 2 - Encapsulation, abstraction and validation")
    sub("Abstract classes cannot be created")
    attempt("create a plain Person", lambda: Person("X Y", date(1990, 1, 1), "M", "0772000000"))
    attempt("create a plain StaffMember",
            lambda: StaffMember("X Y", date(1990, 1, 1), "M", "0772000000", 100))
    attempt("create a plain Ward", lambda: Ward("W", "W", 2))

    sub("Invalid data is rejected at the door")
    attempt("empty name", lambda: Patient("  ", date(1990, 1, 1), "F", "0772000000"))
    attempt("digits in a name", lambda: Patient("Mary 2", date(1990, 1, 1), "F", "0772000000"))
    attempt("birth date in the future", lambda: Patient("Baby Future", date(2099, 1, 1), "F", "0772000000"))
    attempt("unknown blood group", lambda: Patient("Ann Lee", date(1990, 1, 1), "F", "0772000000", "Z+"))
    attempt("bad phone number", lambda: Patient("Ann Lee", date(1990, 1, 1), "F", "12345"))
    attempt("bad doctor licence", lambda: Doctor("Dr. Fake", date(1980, 1, 1), "M", "0772000000",
                                                  1_000_000, "GP", "12345", 30_000))
    attempt("impossible vital signs", lambda: VitalSigns(60.0, 80, 120, 80, 98))
    attempt("duplicate national ID", lambda: h.register_patient(
        Patient("Sarah Clone", date(1991, 1, 1), "F", "0772999888", national_id="CF90021412345A")))

    sub("Private data is read-only from outside")
    for label, action in [("change a patient's national ID", lambda: setattr(sarah, "national_id", "X")),
                          ("replace the allergy list", lambda: setattr(sarah, "allergies", set())),
                          ("edit a ward's bed list", lambda: wards["general"].beds.append(None))]:
        try:
            action()
            print(f"  [!] {label}: allowed")
        except AttributeError as err:
            print(f"  [blocked] {label}\n            -> AttributeError: {err}")
    print(f"  Allergies are exposed as a frozenset: {sarah.allergies}")

    sub("Staff logins: passwords are hashed, roles limit what each person can do")
    from hospital.demo_data import DEMO_LOGINS
    attempt("log in with a wrong password", lambda: h.accounts.login("okello", "Wrong12345"))
    attempt("log in as a patient (no patient accounts)", lambda: h.accounts.login("sarah", "Anything123"))
    doctor_session = h.accounts.login("okello", DEMO_LOGINS["okello"][0])
    print(f"  Logged in: {doctor_session.staff.name} ({doctor_session.staff.role()})")
    attempt("a doctor creates a staff login", lambda: h.accounts.create_account(
        doctor_session, akello, "nurse2", "Shift2026"))
    attempt("a doctor dispenses medicine", lambda: doctor_session.require("can_dispense", "dispense medicine"))
    print(f"  Stored password? {DEMO_LOGINS['okello'][0] in repr(vars(h.accounts.account_for(okello)))}"
          f" - only a salted hash is kept: {h.accounts.account_for(okello)!r}")
    h.accounts.logout(doctor_session)

    # =====================================================================
    heading("MILESTONE 3 - Inheritance and code reuse")
    for obj in (sarah, okello, kato, akello, mugisha):
        chain = " -> ".join(c.__name__ for c in type(obj).__mro__[:-2])
        print(f"  {chain:<42} {obj.introduce()}")

    sub("Subclasses add their own rules on top of inherited ones (super())")
    attempt("adult patient into the Children's Ward",
            lambda: h.admit(john, okello, wards["children"], "Pneumonia"))
    attempt("male patient into the Maternity Wing",
            lambda: h.admit(john, okello, wards["maternity"], "Observation"))
    attempt("nurse writes a diagnosis", lambda: sarah.medical_record.add_entry(
        akello, EntryType.DIAGNOSIS, "Malaria"))
    attempt("nurse prescribes", lambda: h.prescribe(sarah, akello,
                                                     [PrescriptionItem(drugs["para"], "1g", 3, 3)]))
    attempt("physician bills a surgical procedure",
            lambda: ProcedureService("Appendicectomy", okello, 1_000_000, 2))

    # =====================================================================
    heading("MILESTONE 4 - Polymorphism")
    sub("One call - service.cost() - each service class prices itself differently")
    clock.set(datetime(2026, 11, 30, 9, 0))
    examples = [ConsultationService(okello, at=datetime(2026, 11, 30, 10, 0)),
                ConsultationService(okello, at=datetime(2026, 11, 30, 21, 0)),
                LabTestService("Full blood count", 25_000),
                LabTestService("Malaria RDT", 10_000, urgent=True)]
    for svc in examples:
        print(f"  {type(svc).__name__:<20} {svc}")

    sub("One call - plan.insurer_share(service) - three insurance strategies")
    lab = LabTestService("Chest X-ray", 80_000)
    plans = [SelfPay(), GovernmentScheme("NHS-1"),
             PrivateInsurance("Jubilee Gold", "JH-1", "0.8", 3_000_000, date(2027, 1, 1))]
    for plan in plans:
        share = plan.insurer_share(lab, on=date(2026, 11, 30))
        print(f"  {type(plan).__name__:<18} insurer pays {share:>10,.2f}  patient pays {lab.cost() - share:>10,.2f}")

    sub("One call - listener.notify(event) - audit log, SMS and email react differently")
    appt = h.book_appointment(sarah, okello, datetime(2026, 11, 30, 10, 0), 30, "Fever and headache")
    print(f"  Booked: {appt}")
    print(f"  {h.sms.outbox[-1]}")
    print(f"  {h.email.outbox[-1]}")
    print(f"  Audit: {h.audit.lines()[-1]}")

    # =====================================================================
    heading("MILESTONE 5 - Data integrity across a complete patient journey")
    sub("Scheduling rules")
    attempt("double-book the doctor", lambda: h.book_appointment(
        john, okello, datetime(2026, 11, 30, 10, 15), 30, "Check-up"))
    attempt("book on a Sunday", lambda: h.book_appointment(
        john, okello, datetime(2026, 12, 6, 10, 0), 30, "Check-up"))
    attempt("book in the past", lambda: h.book_appointment(
        john, okello, datetime(2026, 11, 30, 8, 0), 30, "Check-up"))
    attempt("complete before the visit starts", lambda: appt.complete("Notes"))
    print("  Free 30-min slots for Dr. Okello this morning:",
          ", ".join(f"{s:%H:%M}" for s in h.scheduler.free_slots(okello, date(2026, 11, 30))[:6]), "...")

    sub("Outpatient visit: check-in -> vitals -> consultation -> lab -> prescription")
    clock.set(datetime(2026, 11, 30, 9, 55))
    appt.check_in(at=h.now())
    sarah.medical_record.record_vitals(akello, VitalSigns(38.9, 112, 118, 76, 97), at=h.now())
    clock.advance(minutes=5)
    appt.begin(at=h.now())
    h.order_lab_test(sarah, LabTestService("Malaria RDT", 10_000, at=h.now()))
    clock.advance(minutes=25)
    h.complete_appointment(appt, "Fever 3 days, positive RDT.", diagnosis="Uncomplicated malaria",
                           icd_code="B54")
    attempt("complete the same visit twice", lambda: h.complete_appointment(appt, "again"))
    attempt("prescribe amoxicillin to a penicillin-allergic patient",
            lambda: h.prescribe(sarah, okello, [PrescriptionItem(drugs["amox"], "500mg", 3, 5)]))
    attempt("prescribe morphine for 14 days (controlled drug)",
            lambda: h.prescribe(sarah, okello, [PrescriptionItem(drugs["morph"], "10mg", 2, 14)]))
    rx = h.prescribe(sarah, okello, [PrescriptionItem(drugs["al"], "4 tablets", 2, 3),
                                     PrescriptionItem(drugs["para"], "1g", 3, 3)])
    print(f"  Prescription {rx.prescription_id} created: {'; '.join(str(i) for i in rx.items)}")

    sub("Pharmacy: all-or-nothing dispensing, First-Expiry-First-Out")
    attempt("doctor dispenses", lambda: h.dispense(rx, okello))
    h.dispense(rx, mugisha)
    for b in h.pharmacy.batches(drugs["para"]):
        print(f"  Paracetamol batch {b.batch_no} expires {b.expiry}: {b.quantity} left")
    attempt("dispense the same prescription again", lambda: h.dispense(rx, mugisha))
    big = h.prescribe(john, okello, [PrescriptionItem(drugs["al"], "4 tablets", 2, 3),
                                     PrescriptionItem(drugs["azith"], "500mg", 2, 40)])
    attempt("dispense when one item is short (nothing is taken)", lambda: h.dispense(big, mugisha))
    print(f"  Artemether stock still {h.pharmacy.available(drugs['al'], h.now().date())} (unchanged)")

    sub("Billing with private insurance (80% cover, co-pay, annual limit)")
    inv = h.generate_invoice(sarah)
    print(inv.render())
    attempt("overpay the invoice", lambda: h.record_payment(inv, inv.balance_due + 1,
                                                            PaymentMethod.MOBILE_MONEY, "MM-1"))
    h.record_payment(inv, 5_000, PaymentMethod.CASH, "RCPT-001")
    print(f"  Paid 5,000 -> status {inv.state.value}, balance {inv.balance_due:,.2f}")
    attempt("void an invoice that already has payments", lambda: inv.void("mistake"))
    h.record_payment(inv, inv.balance_due, PaymentMethod.MOBILE_MONEY, "MTN-7781")
    print(f"  Paid the rest -> status {inv.state.value}")
    attempt("bill the same services again", lambda: h.generate_invoice(sarah))

    sub("Emergency department: priority queue (most urgent first, then arrival order)")
    walk_in = h.register_patient(Patient("Brian Mwesigwa", date(1999, 3, 3), "M", "0703444555"))
    h.emergency.add(john, TriageLevel.URGENT, "Chest pain", at=h.now())
    h.emergency.add(walk_in, TriageLevel.NON_URGENT, "Sprained ankle", at=h.now())
    h.emergency.add(amani, TriageLevel.EMERGENT, "Convulsions, high fever", at=h.now())
    attempt("queue the same patient twice", lambda: h.emergency.add(john, TriageLevel.URGENT, "again"))
    order = []
    while len(h.emergency):
        t = h.emergency.next_patient()
        order.append(f"{t.patient.name} (level {t.level.value} {t.level.name})")
    print("  Seen in order: " + "  ->  ".join(order))

    sub("Inpatient care: admission, ICU transfer, discharge, bed-day billing")
    adm = h.admit(amani, nankya, wards["children"], "Severe malaria with convulsions")
    print(f"  {adm}")
    attempt("admit the same child twice", lambda: h.admit(amani, nankya, wards["children"], "again"))
    second_child = h.register_patient(Patient("Mercy Atim", date(2021, 7, 9), "F", "0772555666"))
    attempt("put a second child in an occupied bed", lambda: Admission(
        second_child, nankya, adm.bed, "test"))
    clock.advance(hours=20)
    h.transfer(adm, wards["icu"], nankya)
    print(f"  Transferred to {adm.bed.code}")
    clock.advance(days=2, hours=3)
    h.discharge(adm, nankya, "Recovered. Oral antimalarials for 3 days. Review in 1 week.")
    attempt("discharge twice", lambda: h.discharge(adm, nankya, "again"))
    print(f"  Beds free again: CHW {len(wards['children'].free_beds())}/3, ICU {len(wards['icu'].free_beds())}/2")
    inv2 = h.generate_invoice(amani)                 # self-pay
    print(inv2.render())

    sub("Surgery and government scheme (procedures not covered by the scheme)")
    clock.advance(hours=2)
    adm_j = h.admit(john, okello, wards["general"], "Acute appendicitis")
    h.charge(john, ProcedureService("Appendicectomy", kato, 1_200_000, 2, at=h.now()))
    clock.advance(days=3)
    h.discharge(adm_j, okello, "Post-op recovery uneventful.")
    print(h.generate_invoice(john).render())

    # =====================================================================
    heading("POLYMORPHISM AGAIN - payroll: each staff type computes monthly_pay() differently")
    for _ in range(4):
        akello.record_night_shift()
    for member, pay in h.run_payroll():
        print(f"  {member.role():<30} {member.name:<20} UGX {pay:>14,.2f}")

    heading("REPORTS")
    print(h.report())
    print()
    print(sarah.medical_record.summary())
    print("\nNotifications sent:")
    for msg in h.sms.outbox + h.email.outbox:
        print(f"  {msg}")
    print(f"\nAudit log: {len(h.audit.entries)} events recorded. Last five:")
    for line in h.audit.lines()[-5:]:
        print(f"  {line}")


if __name__ == "__main__":
    main()
