"""Interactive console for the Hospital Management System - with staff logins.

Run:  python cli.py

Staff log in with a username and password. After logging in, each person only sees
the actions their role allows (administrator, receptionist, doctor, surgeon, nurse,
pharmacist). The console contains NO business rules: every check - including the
permission check behind each menu item - happens inside the hospital package, and
the console just shows the errors it raises.

Demo accounts are listed on the login screen (option 2).
"""
import getpass
import sys
from datetime import date, datetime

from hospital import (Administrator, AppointmentStatus, Doctor, EntryType, HospitalError,
                      LabTestService, Nurse, Patient, PaymentMethod, Pharmacist, PrescriptionItem,
                      PrescriptionStatus, ProcedureService, Receptionist, Surgeon, TriageLevel,
                      VitalSigns)
from hospital.demo_data import DEMO_LOGINS, build_hospital
from hospital.validators import (BLOOD_GROUPS, SEXES, require_choice, require_date_of_birth, require_email,
                                 require_name, require_national_id, require_phone)


class Menu:
    """One menu entry: a label, the permission it needs (None = any logged-in staff) and its handler."""

    def __init__(self, label, permission, handler, action):
        self.label, self.permission, self.handler, self.action = label, permission, handler, action

    def visible_to(self, staff):
        return self.permission is None or getattr(staff, self.permission, False)


class HospitalConsole:
    def __init__(self):
        self.h, self.clock, *_ = build_hospital()
        self.session = None
        self.menu = [
            # everyone
            Menu("My profile", None, self.profile, "view a profile"),
            Menu("Change my password", None, self.change_password, "change a password"),
            # administrator
            Menu("Register a new staff member (with login)", "can_manage_staff", self.register_staff, "register staff"),
            Menu("List staff and their logins", "can_manage_staff", self.list_staff, "list staff"),
            Menu("Reset a password / unlock an account", "can_manage_staff", self.reset_password, "reset passwords"),
            Menu("Deactivate or reactivate an account", "can_manage_staff", self.toggle_account, "manage accounts"),
            Menu("Run payroll", "can_manage_staff", self.payroll, "run payroll"),
            Menu("Management report and audit log", "can_manage_staff", self.report, "view reports"),
            # front desk (receptionist and administrator)
            Menu("Register a patient", "can_handle_front_desk", self.register_patient, "register patients"),
            Menu("List patients", "can_handle_front_desk", self.list_patients, "list patients"),
            Menu("Book an appointment (assign a free doctor)", "can_handle_front_desk", self.book, "book appointments"),
            Menu("Which doctors are free?", "can_handle_front_desk", self.who_is_free, "check doctors' availability"),
            Menu("Check in / cancel an appointment", "can_handle_front_desk", self.front_desk_appointment, "manage appointments"),
            Menu("Generate an invoice", "can_handle_front_desk", self.invoice, "generate invoices"),
            Menu("Take a payment", "can_handle_front_desk", self.payment, "take payments"),
            Menu("Add a patient to the emergency queue", "can_handle_front_desk", self.triage_add, "triage patients"),
            # doctors (and surgeons)
            Menu("My appointments", "can_prescribe", self.my_appointments, "view appointments"),
            Menu("Start / finish a consultation", "can_prescribe", self.consult, "hold consultations"),
            Menu("View a patient's medical record", "can_prescribe", self.view_record, "view medical records"),
            Menu("Order a lab test", "can_prescribe", self.order_lab, "order lab tests"),
            Menu("Write a prescription", "can_prescribe", self.prescribe, "prescribe"),
            Menu("Admit / transfer / discharge a patient", "can_prescribe", self.inpatient, "manage admissions"),
            Menu("Call the next emergency patient", "can_prescribe", self.triage_next, "see emergency patients"),
            Menu("Record an operation", "can_operate", self.operate, "perform operations"),
            # nurses
            Menu("Sign up for a night shift", "can_work_night_shifts", self.night_shift, "sign up for night shifts"),
            Menu("My night shifts", "can_work_night_shifts", self.my_shifts, "view night shifts"),
            Menu("Record vital signs", "can_work_night_shifts", self.vitals, "record vital signs"),
            Menu("Write a nursing note", "can_work_night_shifts", self.nursing_note, "write nursing notes"),
            Menu("Ward overview", "can_work_night_shifts", self.ward_overview, "view wards"),
            # pharmacists
            Menu("Prescriptions waiting to be dispensed", "can_dispense", self.pending_rx, "view prescriptions"),
            Menu("Dispense a prescription", "can_dispense", self.dispense, "dispense"),
            Menu("Stock levels", "can_dispense", self.stock, "view stock"),
            Menu("Receive new stock", "can_dispense", self.receive_stock, "receive stock"),
        ]

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def ask(prompt):
        return input(f"  {prompt}: ").strip()

    @staticmethod
    def ask_secret(prompt):
        if sys.stdin.isatty():
            return getpass.getpass(f"  {prompt} (hidden): ")
        return input(f"  {prompt}: ")

    def pick(self, items, label=str, title=None):
        items = list(items)
        if not items:
            raise HospitalError(f"there is nothing to choose from{' (' + title + ')' if title else ''}")
        for i, item in enumerate(items, 1):
            print(f"    {i}. {label(item)}")
        return items[int(self.ask("Number")) - 1]

    def ask_date(self, prompt):
        return datetime.strptime(self.ask(prompt + " (YYYY-MM-DD)"), "%Y-%m-%d").date()

    def ask_valid(self, prompt, check, optional=False, tries=3):
        """Ask until the answer passes `check` - the SAME validator the model uses - so typos are caught
        immediately instead of after the whole form. Blank is allowed (returns None) when optional."""
        for attempt in range(tries):
            answer = self.ask(prompt)
            if optional and not answer:
                return None
            try:
                return check(answer)
            except (HospitalError, ValueError) as err:
                print(f"    -> {err}" + ("" if attempt == tries - 1 else " - try again"))
        raise HospitalError(f"too many invalid answers for '{prompt}'")

    def ask_person(self):
        """The fields every person has, each checked as soon as it is typed."""
        name = self.ask_valid("Full name", require_name)
        dob = self.ask_valid("Date of birth (YYYY-MM-DD)",
                             lambda v: require_date_of_birth(datetime.strptime(v, "%Y-%m-%d").date()))
        sex = self.ask_valid("Sex (M/F)", lambda v: require_choice(v, SEXES, "sex"))
        phone = self.ask_valid("Phone (e.g. 0772123456)", require_phone)
        return name, dob, sex, phone

    @property
    def me(self):
        return self.session.staff

    def patient(self):
        return self.pick(self.h.patients, lambda p: f"{p.patient_id}  {p.name}", "patients")

    def doctor(self):
        return self.pick([s for s in self.h.staff if isinstance(s, Doctor)],
                         lambda d: f"{d.name} ({d.role()})", "doctors")

    # ---------------------------------------------------------------- everyone
    def profile(self):
        account = self.h.accounts.account_for(self.me)
        print(f"  {self.me.introduce()}")
        print(f"  Username: {account.username}   Last login: {account.last_login:%d %b %Y %H:%M}")
        print(f"  Pay this period so far: UGX {self.me.monthly_pay():,.2f}")

    def change_password(self):
        self.h.accounts.change_own_password(self.session, self.ask_secret("Current password"),
                                            self.ask_secret("New password"))
        print("  Password changed.")

    # ---------------------------------------------------------------- administrator
    ROLES = {"1": Doctor, "2": Surgeon, "3": Nurse, "4": Pharmacist, "5": Receptionist, "6": Administrator}

    def register_staff(self):
        role = self.ROLES[self.ask("Role 1=Doctor 2=Surgeon 3=Nurse 4=Pharmacist 5=Receptionist 6=Administrator")]
        common = [*self.ask_person(), self.ask("Monthly base salary (UGX)")]
        email = self.ask_valid("Email (blank for none)", require_email, optional=True)
        if role in (Doctor, Surgeon):
            member = role(*common, self.ask("Specialty"), self.ask("Licence no. (e.g. UMDPC-12345)"),
                          self.ask("Consultation fee (UGX)"), email=email)
        elif role is Pharmacist:
            member = role(*common, self.ask("Licence no. (e.g. PSU-12345)"), email=email)
        else:
            member = role(*common, email=email)
        department = self.pick(self.h.departments, lambda d: d.name, "departments")
        account = self.h.register_staff(self.session, member, department,
                                        self.ask("Username for their login"), self.ask_secret("Temporary password"))
        print(f"  Registered {member.introduce()} with login '{account.username}'.")

    def list_staff(self):
        self.session.require("can_manage_staff", "list staff")
        for member in self.h.staff:
            account = self.h.accounts.account_for(member)
            login = f"{account.username:<12} {account.status()}" if account else "(no login)"
            print(f"    {member.staff_id}  {member.name:<22} {member.role():<28} {login}")

    def reset_password(self):
        account = self.pick(self.h.accounts.accounts, lambda a: f"{a.username:<12} {a.staff.name:<22} {a.status()}")
        self.h.accounts.reset_password(self.session, account.username, self.ask_secret("New temporary password"))
        print(f"  Password reset; {account.username} is unlocked.")

    def toggle_account(self):
        account = self.pick(self.h.accounts.accounts, lambda a: f"{a.username:<12} {a.staff.name:<22} {a.status()}")
        self.h.accounts.set_active(self.session, account.username, not account.is_active)
        print(f"  {account.username} is now {account.status()}.")

    def payroll(self):
        self.session.require("can_manage_staff", "run payroll")
        for member, pay in self.h.run_payroll():
            print(f"    {member.name:<22} {member.role():<28} UGX {pay:>14,.2f}")

    def report(self):
        self.session.require("can_manage_staff", "view reports")
        print(self.h.report())
        for line in self.h.audit.lines()[-12:]:
            print(f"    {line}")

    # ---------------------------------------------------------------- front desk
    def register_patient(self):
        self.session.require("can_handle_front_desk", "register patients")
        name, dob, sex, phone = self.ask_person()
        blood = self.ask_valid("Blood group, e.g. O+ (blank if unknown)",
                               lambda v: require_choice(v, BLOOD_GROUPS, "blood group"), optional=True)
        email = self.ask_valid("Email (blank for none)", require_email, optional=True)
        def nin_for_sex(value):                     # CM = male, CF = female: checked against the sex just entered
            nin = require_national_id(value)
            if nin[1] != sex:
                raise HospitalError(f"{nin} is a {'male' if nin[1] == 'M' else 'female'} ID but the patient's sex is {sex}")
            return nin
        nin = self.ask_valid("National ID, e.g. CF90021412345A (blank if none)", nin_for_sex, optional=True)
        p = Patient(name, dob, sex, phone, blood, email=email, national_id=nin)
        allergy = self.ask("Known allergy (blank for none)")
        if allergy:
            p.add_allergy(allergy)
        self.h.register_patient(p)
        print(f"  Registered {p.name} as {p.patient_id}")
        if self.ask("Book them with a free doctor now? y/n").lower() == "y":
            self.assign_free_doctor(p)

    def list_patients(self):
        self.session.require("can_handle_front_desk", "list patients")
        for p in self.h.patients:
            print(f"    {p.introduce()}")

    def book(self):
        self.session.require("can_handle_front_desk", "book appointments")
        self.assign_free_doctor(self.patient())

    def ask_specialty(self):
        specialties = sorted({d.specialty for d in self.h.doctors()})
        print("    Specialties: " + ", ".join(specialties))
        return self.ask("Specialty needed (blank = any doctor)") or None

    def assign_free_doctor(self, patient):
        """Front desk: let the system find a free doctor, or pick one by hand."""
        self.session.require("can_handle_front_desk", "book appointments")
        how = self.ask("1=Earliest free doctor  2=Free doctor at a time I choose  3=Choose the doctor myself")
        reason = self.ask("Reason for visit")
        minutes = int(self.ask("Minutes (default 30)") or 30)
        if how == "1":
            appt = self.h.book_next_available(patient, minutes, reason, self.ask_specialty())
        elif how == "2":
            specialty = self.ask_specialty()
            start = datetime.strptime(self.ask("Start (YYYY-MM-DD HH:MM)"), "%Y-%m-%d %H:%M")
            appt = self.h.book_with_free_doctor(patient, start, minutes, reason, specialty)
        else:
            doctor = self.doctor()
            free = [t for t in self.h.scheduler.free_slots(doctor, self.h.now().date(), minutes) if t > self.h.now()]
            if free:
                print("    Free today: " + ", ".join(f"{t:%H:%M}" for t in free[:12]))
            start = datetime.strptime(self.ask("Start (YYYY-MM-DD HH:MM)"), "%Y-%m-%d %H:%M")
            appt = self.h.book_appointment(patient, doctor, start, minutes, reason)
        print(f"  Booked {appt}")

    def who_is_free(self):
        self.session.require("can_handle_front_desk", "check doctors' availability")
        start = datetime.strptime(self.ask("Time (YYYY-MM-DD HH:MM)"), "%Y-%m-%d %H:%M")
        free = self.h.free_doctors(start, int(self.ask("Minutes (default 30)") or 30))
        if not free:
            print("  No doctor is free then.")
        for d in free:
            busy = len(self.h.scheduler.for_doctor(d, start.date()))
            print(f"    {d.name:<20} {d.specialty:<22} ({busy} appointment(s) that day)")

    def front_desk_appointment(self):
        self.session.require("can_handle_front_desk", "manage appointments")
        a = self.pick([a for a in self.h.scheduler.appointments if a.state is AppointmentStatus.SCHEDULED],
                      title="scheduled appointments")
        step = self.ask("1=Check in  2=Cancel  3=Mark no-show")
        if step == "1":
            a.check_in(self.h.now())
        elif step == "2":
            self.h.cancel_appointment(a, self.ask("Reason for cancelling"))
        elif step == "3":
            a.mark_no_show(self.h.now())
        print(f"  {a}")

    def invoice(self):
        self.session.require("can_handle_front_desk", "generate invoices")
        print(self.h.generate_invoice(self.patient()).render())

    def payment(self):
        self.session.require("can_handle_front_desk", "take payments")
        inv = self.pick([i for i in self.h.invoices if i.balance_due > 0],
                        lambda i: f"{i.invoice_id} {i.patient.name:<18} due {i.balance_due:,.2f}", "unpaid invoices")
        method = self.pick(list(PaymentMethod), lambda m: m.value)
        self.h.record_payment(inv, self.ask("Amount"), method, self.ask("Receipt / reference"))
        print(inv.render())

    def triage_add(self):
        self.session.require("can_handle_front_desk", "triage patients")
        p = self.patient()
        level = self.pick(list(TriageLevel), lambda l: f"{l.value} {l.name}")
        self.h.emergency.add(p, level, self.ask("Complaint"), at=self.h.now())
        print(f"  {len(self.h.emergency)} patient(s) waiting.")

    # ---------------------------------------------------------------- doctors
    def my_appointments(self):
        self.session.require("can_prescribe", "view appointments")
        mine = sorted((a for a in self.h.scheduler.appointments if a.doctor is self.me), key=lambda a: a.start)
        if not mine:
            print("  You have no appointments.")
        for a in mine:
            print(f"    {a}")

    def consult(self):
        self.session.require("can_prescribe", "hold consultations")
        a = self.pick([a for a in self.h.scheduler.appointments if a.doctor is self.me and
                       a.state in (AppointmentStatus.CHECKED_IN, AppointmentStatus.IN_PROGRESS)],
                      title="your checked-in patients")
        if a.state is AppointmentStatus.CHECKED_IN:
            a.begin(self.h.now())
            print(f"  Consultation with {a.patient.name} started.")
            return
        self.h.complete_appointment(a, self.ask("Consultation notes"),
                                    self.ask("Diagnosis (blank for none)") or None,
                                    self.ask("ICD-10 code (blank for none)") or None)
        print(f"  {a}")

    def view_record(self):
        self.session.require("can_prescribe", "view medical records")
        print(self.patient().medical_record.summary())

    def order_lab(self):
        self.session.require("can_prescribe", "order lab tests")
        p = self.patient()
        svc = LabTestService(self.ask("Test name"), self.ask("Price (UGX)"),
                             self.ask("Urgent? y/n").lower() == "y", at=self.h.now())
        self.h.order_lab_test(p, svc)
        print(f"  Ordered: {svc}")

    def prescribe(self):
        self.session.require("can_prescribe", "prescribe")
        p, items = self.patient(), []
        while True:
            drug = self.pick(self.h.pharmacy.catalogue, lambda d: f"{d.code:<7} {d.name}")
            items.append(PrescriptionItem(drug, self.ask("Dose"), int(self.ask("Times per day")),
                                          int(self.ask("Number of days"))))
            if self.ask("Add another drug? y/n").lower() != "y":
                break
        rx = self.h.prescribe(p, self.me, items)
        print(f"  Prescription {rx.prescription_id} sent to the pharmacy.")

    def inpatient(self):
        self.session.require("can_prescribe", "manage admissions")
        step = self.ask("1=Admit  2=Transfer  3=Discharge")
        if step == "1":
            p = self.patient()
            ward = self.pick(self.h.wards(), lambda w: w.describe())
            print(f"  {self.h.admit(p, self.me, ward, self.ask('Reason for admission'))}")
            return
        adm = self.pick([a for a in self.h.admissions if a.is_active], title="admitted patients")
        if step == "2":
            self.h.transfer(adm, self.pick(self.h.wards(), lambda w: w.describe()), self.me)
        elif step == "3":
            self.h.discharge(adm, self.me, self.ask("Discharge summary"))
        print(f"  {adm}")

    def triage_next(self):
        self.session.require("can_prescribe", "see emergency patients")
        t = self.h.emergency.next_patient()
        print(f"  Next: {t.patient.name} - level {t.level.value} {t.level.name} - {t.complaint}")

    def operate(self):
        self.session.require("can_operate", "perform operations")
        p = self.patient()
        svc = ProcedureService(self.ask("Procedure name"), self.me, self.ask("Base price (UGX)"),
                               int(self.ask("Theatre hours")), at=self.h.now())
        self.h.charge(p, svc)
        p.medical_record.add_entry(self.me, EntryType.PROCEDURE, svc.description, at=self.h.now())
        print(f"  Recorded: {svc}")

    # ---------------------------------------------------------------- nurses
    def night_shift(self):
        self.session.require("can_work_night_shifts", "sign up for night shifts")
        self.me.record_night_shift(on=self.ask_date("Night shift date"), today=self.h.now().date())
        print(f"  Signed up. Night shifts this period: {self.me.night_shifts_this_period}")

    def my_shifts(self):
        self.session.require("can_work_night_shifts", "view night shifts")
        dates = self.me.night_shift_dates
        print("  " + (", ".join(f"{d:%a %d %b}" for d in dates) if dates else "No night shifts booked."))

    def vitals(self):
        self.session.require("can_work_night_shifts", "record vital signs")
        p = self.patient()
        v = VitalSigns(float(self.ask("Temperature (C)")), int(self.ask("Pulse")), int(self.ask("Systolic BP")),
                       int(self.ask("Diastolic BP")), int(self.ask("SpO2 %")))
        print(f"  {p.medical_record.record_vitals(self.me, v, at=self.h.now())}")

    def nursing_note(self):
        self.session.require("can_work_night_shifts", "write nursing notes")
        p = self.patient()
        print(f"  {p.medical_record.add_entry(self.me, EntryType.NURSING_NOTE, self.ask('Note'), at=self.h.now())}")

    def ward_overview(self):
        self.session.require("can_work_night_shifts", "view wards")
        for w in self.h.wards():
            occupants = [f"{b.code}: {b.occupant.name}" for b in w.beds if not b.is_free]
            print(f"    {w.describe()}  {'; '.join(occupants)}")

    # ---------------------------------------------------------------- pharmacists
    def pending_rx(self):
        self.session.require("can_dispense", "view prescriptions")
        waiting = [rx for rx in self.h.prescriptions if rx.state is PrescriptionStatus.PENDING]
        if not waiting:
            print("  No prescriptions waiting.")
        for rx in waiting:
            print(f"    {rx.prescription_id} {rx.patient.name:<18} " + "; ".join(str(i) for i in rx.items))

    def dispense(self):
        self.session.require("can_dispense", "dispense")
        rx = self.pick([rx for rx in self.h.prescriptions if rx.state is PrescriptionStatus.PENDING],
                       lambda r: f"{r.prescription_id} {r.patient.name}", "waiting prescriptions")
        print(f"  Dispensed: {self.h.dispense(rx, self.me)}")

    def stock(self):
        self.session.require("can_dispense", "view stock")
        today = self.h.now().date()
        for d in self.h.pharmacy.catalogue:
            print(f"    {d.code:<7} {d.name:<32} {self.h.pharmacy.available(d, today):>6} units")

    def receive_stock(self):
        self.session.require("can_dispense", "receive stock")
        drug = self.pick(self.h.pharmacy.catalogue, lambda d: f"{d.code:<7} {d.name}")
        batch = self.h.pharmacy.receive_stock(drug, self.ask("Batch number"), int(self.ask("Quantity")),
                                              self.ask_date("Expiry date"), on=self.h.now().date())
        print(f"  Received batch {batch.batch_no}: {batch.quantity} units, expires {batch.expiry}")

    # ---------------------------------------------------------------- screens
    def login_screen(self):
        print(f"\n=== {self.h.name} ===   {self.h.now():%a %d %b %Y %H:%M}")
        print("   1. Log in\n   2. Show demo accounts\n   3. Advance the clock (demo)\n   0. Exit")
        choice = self.ask("Choose")
        if choice == "1":
            self.session = self.h.accounts.login(self.ask("Username"), self.ask_secret("Password"))
            print(f"\n  Welcome, {self.me.name} ({self.me.role()}).")
        elif choice == "2":
            for user, (password, role) in DEMO_LOGINS.items():
                print(f"    {role:<14} username: {user:<10} password: {password}")
        elif choice == "3":
            self.clock.advance(hours=int(self.ask("Hours") or 0), minutes=int(self.ask("Minutes") or 0))
        elif choice == "0":
            return False
        return True

    def staff_screen(self):
        options = [m for m in self.menu if m.visible_to(self.me)]   # only this role's actions
        print(f"\n--- {self.me.name} ({self.me.role()}) ---   {self.h.now():%a %d %b %H:%M}")
        for i, m in enumerate(options, 1):
            print(f"  {i:>2}. {m.label}")
        print("   0. Log out")
        choice = self.ask("Choose")
        if choice == "0":
            self.h.accounts.logout(self.session)
            print(f"  Goodbye, {self.me.name}.")
            self.session = None
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(options):
            print("  Invalid choice.")
            return
        item = options[int(choice) - 1]
        if item.permission:
            self.session.require(item.permission, item.action)        # enforced by the model, not just hidden
        item.handler()

    def run(self):
        while True:
            try:
                if self.session is None:
                    if not self.login_screen():
                        print("  Goodbye.")
                        return
                else:
                    self.staff_screen()
            except HospitalError as err:
                print(f"  REFUSED -> {type(err).__name__}: {err}")
            except (ValueError, IndexError, KeyError, TypeError) as err:
                print(f"  REFUSED -> invalid input ({err})")


if __name__ == "__main__":
    try:
        HospitalConsole().run()
    except (KeyboardInterrupt, EOFError):
        print("\n  Goodbye.")
