"""Interactive console for the Hospital Management System.

Run:  python3 cli.py
Starts with a sample hospital (staff, wards, drugs, 3 patients) on a simulated
clock, so you can demonstrate any scenario live. The console contains NO
business rules: every check happens inside the hospital package, and the
console just shows the errors it raises.
"""
from datetime import date, datetime

from hospital import (HospitalError, PaymentMethod, Patient, PrescriptionItem, TriageLevel,
                      VitalSigns, LabTestService)
from hospital.demo_data import build_hospital


class HospitalConsole:
    def __init__(self):
        self.h, self.clock, self.staff, _, _, self.wards = build_hospital()
        self.menu = {
            "1": ("List patients, staff and appointments", self.list_all),
            "2": ("Register patient", self.register),
            "3": ("Book appointment", self.book),
            "4": ("Run appointment (check-in / start / complete / cancel)", self.run_appointment),
            "5": ("Record vital signs", self.vitals),
            "6": ("Order lab test", self.lab),
            "7": ("Prescribe", self.prescribe),
            "8": ("Dispense prescription", self.dispense),
            "9": ("Admit / transfer / discharge", self.inpatient),
            "10": ("Emergency triage", self.triage),
            "11": ("Generate invoice / take payment", self.billing),
            "12": ("View medical record", self.record),
            "13": ("Advance the clock", self.advance),
            "14": ("Run payroll", self.payroll),
            "15": ("Management report + audit log", self.report),
            "0": ("Exit", None),
        }
        self.prescriptions = []

    # helpers ------------------------------------------------------------------
    @staticmethod
    def ask(prompt):
        return input(f"  {prompt}: ").strip()

    def pick(self, items, label=str):
        items = list(items)
        if not items:
            raise HospitalError("nothing to choose from")
        for i, item in enumerate(items, 1):
            print(f"    {i}. {label(item)}")
        return items[int(self.ask("Number")) - 1]

    def patient(self):
        return self.pick(self.h.patients, lambda p: f"{p.patient_id} {p.name}")

    def doctor(self):
        return self.pick([s for s in self.h.staff if s.can_prescribe], lambda d: f"{d.name} ({d.role()})")

    def ask_date(self, prompt):
        return datetime.strptime(self.ask(prompt), "%Y-%m-%d").date()

    # actions --------------------------------------------------------------------
    def list_all(self):
        print("  Patients:")
        for p in self.h.patients:
            print(f"    {p.introduce()}")
        print("  Staff:")
        for s in self.h.staff:
            print(f"    {s.introduce()}")
        print("  Appointments:")
        for a in self.h.scheduler.appointments:
            print(f"    {a}")

    def register(self):
        p = Patient(self.ask("Full name"), self.ask_date("Date of birth (YYYY-MM-DD)"),
                    self.ask("Sex (M/F)"), self.ask("Phone"), self.ask("Blood group (blank if unknown)") or None,
                    email=self.ask("Email (blank for none)") or None)
        allergy = self.ask("Known allergy (blank for none)")
        if allergy:
            p.add_allergy(allergy)
        self.h.register_patient(p)
        print(f"  Registered {p.patient_id}")

    def book(self):
        p, d = self.patient(), self.doctor()
        start = datetime.strptime(self.ask("Start (YYYY-MM-DD HH:MM)"), "%Y-%m-%d %H:%M")
        print(f"  Booked {self.h.book_appointment(p, d, start, int(self.ask('Minutes') or 30), self.ask('Reason'))}")

    def run_appointment(self):
        a = self.pick(self.h.scheduler.appointments)
        step = self.ask("1=Check in 2=Start 3=Complete 4=Cancel 5=No-show")
        if step == "1":
            a.check_in(self.h.now())
        elif step == "2":
            a.begin(self.h.now())
        elif step == "3":
            self.h.complete_appointment(a, self.ask("Notes"), self.ask("Diagnosis (blank for none)") or None,
                                        self.ask("ICD-10 code (blank for none)") or None)
        elif step == "4":
            self.h.cancel_appointment(a, self.ask("Reason"))
        elif step == "5":
            a.mark_no_show(self.h.now())
        print(f"  {a}")

    def vitals(self):
        p = self.patient()
        author = self.pick(self.h.staff, lambda s: f"{s.name} ({s.role()})")
        v = VitalSigns(float(self.ask("Temperature C")), int(self.ask("Pulse")), int(self.ask("Systolic")),
                       int(self.ask("Diastolic")), int(self.ask("SpO2 %")))
        print(f"  {p.medical_record.record_vitals(author, v, at=self.h.now())}")

    def lab(self):
        p = self.patient()
        svc = LabTestService(self.ask("Test name"), self.ask("Price"), self.ask("Urgent? y/n").lower() == "y",
                             at=self.h.now())
        self.h.order_lab_test(p, svc)
        print(f"  Charged: {svc}")

    def prescribe(self):
        p = self.patient()
        prescriber = self.pick(self.h.staff, lambda s: f"{s.name} ({s.role()})")
        items = []
        while True:
            drug = self.pick(self.h.pharmacy.catalogue,
                             lambda d: f"{d.code} {d.name} UGX {d.unit_price} "
                                       f"(stock {self.h.pharmacy.available(d, self.h.now().date())})")
            items.append(PrescriptionItem(drug, self.ask("Dose"), int(self.ask("Times per day")),
                                          int(self.ask("Days"))))
            if self.ask("Add another drug? y/n").lower() != "y":
                break
        rx = self.h.prescribe(p, prescriber, items)
        self.prescriptions.append(rx)
        print(f"  Created {rx.prescription_id}")

    def dispense(self):
        rx = self.pick(self.prescriptions, lambda r: f"{r.prescription_id} {r.patient.name} {r.state.value}")
        who = self.pick(self.h.staff, lambda s: f"{s.name} ({s.role()})")
        print(f"  Dispensed: {self.h.dispense(rx, who)}")

    def inpatient(self):
        step = self.ask("1=Admit 2=Transfer 3=Discharge")
        if step == "1":
            p, d = self.patient(), self.doctor()
            ward = self.pick(self.h.wards(), lambda w: w.describe())
            print(f"  {self.h.admit(p, d, ward, self.ask('Reason'))}")
            return
        adm = self.pick([a for a in self.h.admissions if a.is_active])
        if step == "2":
            self.h.transfer(adm, self.pick(self.h.wards(), lambda w: w.describe()), self.doctor())
        elif step == "3":
            self.h.discharge(adm, self.doctor(), self.ask("Discharge summary"))
        print(f"  {adm}")

    def triage(self):
        if self.ask("1=Add patient 2=Call next") == "1":
            p = self.patient()
            level = self.pick(list(TriageLevel), lambda l: f"{l.value} {l.name}")
            self.h.emergency.add(p, level, self.ask("Complaint"), at=self.h.now())
        else:
            t = self.h.emergency.next_patient()
            print(f"  Next: {t.patient.name} - level {t.level.value} {t.level.name} - {t.complaint}")
        print(f"  Waiting: {len(self.h.emergency)}")

    def billing(self):
        if self.ask("1=Generate invoice 2=Take payment") == "1":
            print(self.h.generate_invoice(self.patient()).render())
            return
        inv = self.pick([i for i in self.h.invoices if i.balance_due > 0],
                        lambda i: f"{i.invoice_id} {i.patient.name} due {i.balance_due:,.2f}")
        method = self.pick(list(PaymentMethod), lambda m: m.value)
        self.h.record_payment(inv, self.ask("Amount"), method, self.ask("Reference"))
        print(inv.render())

    def record(self):
        print(self.patient().medical_record.summary())

    def advance(self):
        self.clock.advance(hours=int(self.ask("Hours") or 0), minutes=int(self.ask("Minutes") or 0))

    def payroll(self):
        for member, pay in self.h.run_payroll():
            print(f"    {member.name:<22} {member.role():<28} UGX {pay:>14,.2f}")

    def report(self):
        print(self.h.report())
        for line in self.h.audit.lines()[-10:]:
            print(f"    {line}")

    def run(self):
        print(f"\n=== {self.h.name} ===")
        while True:
            print(f"\n  Clock: {self.h.now():%a %d %b %Y %H:%M}")
            for key, (label, _) in self.menu.items():
                print(f"  {key:>2}. {label}")
            choice = self.ask("Choose")
            if choice == "0":
                print("  Goodbye.")
                return
            if choice not in self.menu:
                print("  Invalid choice.")
                continue
            try:
                self.menu[choice][1]()
            except HospitalError as err:
                print(f"  REJECTED -> {type(err).__name__}: {err}")
            except (ValueError, IndexError, TypeError) as err:
                print(f"  REJECTED -> invalid input ({err})")


if __name__ == "__main__":
    try:
        HospitalConsole().run()
    except (KeyboardInterrupt, EOFError):
        print("\n  Goodbye.")
