"""The Hospital facade: one entry point that coordinates every subsystem.

Callers (main.py, cli.py, tests) talk to Hospital; Hospital delegates to the
Scheduler, Pharmacy, wards, EmergencyQueue and Invoice classes, collects each
patient's billable services, and publishes events to the EventBus.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from .accounts import AccountManager
from .admissions import Admission
from .billing import Invoice, InvoiceStatus
from .events import AuditLog, EventBus
from .exceptions import CapacityError, DuplicateRecordError, SchedulingConflictError, ValidationError
from .facilities import Department, Ward
from .pharmacy import Pharmacy, Prescription
from .people import Doctor, Patient, StaffMember
from .scheduling import Scheduler
from .services import BillableService
from .triage import EmergencyQueue
from .validators import require_text

ZERO = Decimal("0.00")


class Hospital:
    def __init__(self, name, clock=datetime.now):
        self.__name = require_text(name, "hospital name")
        self.__clock = clock                     # injectable: tests can control "now"
        self.__patients = {}
        self.__staff = {}
        self.__departments = {}
        self.__admissions = []
        self.__invoices = []
        self.__prescriptions = []
        self.__unbilled = {}                     # patient_id -> [BillableService]
        self.events = EventBus(clock)
        self.audit = self.events.subscribe(AuditLog())
        self.accounts = AccountManager(self.events, clock)   # staff logins
        self.scheduler = Scheduler()
        self.pharmacy = Pharmacy()
        self.emergency = EmergencyQueue()

    @property
    def name(self):
        return self.__name

    def now(self):
        return self.__clock()

    # registries -------------------------------------------------------------
    @property
    def patients(self):
        return tuple(self.__patients.values())

    @property
    def staff(self):
        return tuple(self.__staff.values())

    @property
    def departments(self):
        return tuple(self.__departments.values())

    @property
    def admissions(self):
        return tuple(self.__admissions)

    @property
    def invoices(self):
        return tuple(self.__invoices)

    @property
    def prescriptions(self):
        return tuple(self.__prescriptions)

    def wards(self):
        return [w for d in self.__departments.values() for w in d.wards]

    def register_patient(self, patient):
        if not isinstance(patient, Patient):
            raise ValidationError("only Patient objects can be registered")
        if patient.national_id and any(p.national_id == patient.national_id
                                       for p in self.__patients.values()):
            raise DuplicateRecordError(f"national ID {patient.national_id} is already registered")
        if any(p.name.lower() == patient.name.lower() and p.date_of_birth == patient.date_of_birth
               and p.phone == patient.phone for p in self.__patients.values()):
            raise DuplicateRecordError(f"{patient.name} appears to be registered already")
        self.__patients[patient.patient_id] = patient
        self.__unbilled[patient.patient_id] = []
        self.events.publish("patient.registered", patient=patient.name, id=patient.patient_id)
        return patient

    def find_patient(self, patient_id):
        try:
            return self.__patients[patient_id.strip().upper()]
        except (KeyError, AttributeError):
            raise ValidationError(f"no patient with ID {patient_id!r}") from None

    def hire(self, member, department):
        if not isinstance(member, StaffMember):
            raise ValidationError("only staff members can be hired")
        if member.staff_id in self.__staff:
            raise DuplicateRecordError(f"{member.name} is already employed")
        self._require_department(department).add_staff(member)
        self.__staff[member.staff_id] = member
        return member

    def register_staff(self, session, member, department, username, password):
        """Administrator only: employ a new staff member AND create their login, all or nothing."""
        session.require("can_manage_staff", "register staff")
        self.accounts.check_new_account(member, username, password)   # validate before changing anything
        self.hire(member, department)
        return self.accounts.create_account(session, member, username, password)

    def find_staff(self, staff_id):
        try:
            return self.__staff[staff_id.strip().upper()]
        except (KeyError, AttributeError):
            raise ValidationError(f"no staff member with ID {staff_id!r}") from None

    def add_department(self, name):
        dept = Department(name)
        if dept.name.lower() in self.__departments:
            raise DuplicateRecordError(f"department {dept.name} already exists")
        self.__departments[dept.name.lower()] = dept
        return dept

    def _require_department(self, department):
        if self.__departments.get(getattr(department, "name", "").lower()) is not department:
            raise ValidationError("department does not belong to this hospital")
        return department

    def _require_patient(self, patient):
        if self.__patients.get(getattr(patient, "patient_id", None)) is not patient:
            raise ValidationError(f"{getattr(patient, 'name', patient)} is not registered here")
        return patient

    def _require_staff(self, member):
        if self.__staff.get(getattr(member, "staff_id", None)) is not member:
            raise ValidationError(f"{getattr(member, 'name', member)} does not work here")
        return member

    # billing account ---------------------------------------------------------
    def charge(self, patient, service):
        """Add a billable service to the patient's account (billed later)."""
        self._require_patient(patient)
        if not isinstance(service, BillableService):
            raise ValidationError("only billable services can be charged")
        if service.is_billed or service in self.__unbilled[patient.patient_id]:
            raise ValidationError("service already charged")
        self.__unbilled[patient.patient_id].append(service)
        return service

    def unbilled(self, patient):
        return tuple(self.__unbilled[self._require_patient(patient).patient_id])

    def generate_invoice(self, patient):
        self._require_patient(patient)
        pending = self.__unbilled[patient.patient_id]
        if not pending:
            raise ValidationError(f"{patient.name} has no unbilled services")
        invoice = Invoice(patient)
        for service in pending:
            invoice.add(service)
        invoice.issue(on=self.now().date())
        self.__unbilled[patient.patient_id] = []
        self.__invoices.append(invoice)
        self.events.publish("invoice.issued", patient=patient.name, patient_obj=patient,
                            invoice=invoice.invoice_id, due=f"{invoice.balance_due:,.0f}")
        return invoice

    def record_payment(self, invoice, amount, method, reference):
        payment = invoice.pay(amount, method, reference, at=self.now())
        self.events.publish("invoice.payment", invoice=invoice.invoice_id,
                            amount=f"{payment.amount:,.2f}", status=invoice.state.value)
        return payment

    def outstanding_balance(self, patient):
        return sum((i.balance_due for i in self.__invoices
                    if i.patient is patient and i.state is not InvoiceStatus.VOID), ZERO)

    # outpatient flow --------------------------------------------------------
    def book_appointment(self, patient, doctor, start, duration_minutes=30, reason="Consultation"):
        self._require_patient(patient)
        self._require_staff(doctor)
        appt = self.scheduler.book(patient, doctor, start, duration_minutes, reason, now=self.now())
        self.events.publish("appointment.booked", patient=patient.name, patient_obj=patient,
                            doctor=doctor.name, when=f"{appt.start:%a %d %b %H:%M}",
                            id=appt.appointment_id)
        return appt

    # assigning free doctors (front desk) -------------------------------------
    def doctors(self, specialty=None):
        """Employed doctors (surgeons included), optionally only those whose specialty matches."""
        found = [s for s in self.__staff.values() if isinstance(s, Doctor)]
        if specialty:
            wanted = require_text(specialty, "specialty").lower()
            found = [d for d in found if wanted in d.specialty.lower()]
        return found

    def free_doctors(self, start, duration_minutes=30, specialty=None):
        """Doctors free for the whole slot, least busy that day first (so work is shared fairly)."""
        free = self.scheduler.free_doctors(self.doctors(specialty), start, duration_minutes)
        return sorted(free, key=lambda d: (len(self.scheduler.for_doctor(d, start.date())), d.name))

    def book_with_free_doctor(self, patient, start, duration_minutes=30, reason="Consultation", specialty=None):
        """Book the patient with whichever suitable doctor is free at `start` (the least busy one)."""
        self._require_patient(patient)
        if not self.doctors(specialty):
            raise SchedulingConflictError(f"the hospital has no {specialty or ''} doctor".replace("  ", " "))
        free = self.free_doctors(start, duration_minutes, specialty)
        if not free:
            raise SchedulingConflictError(
                f"no {specialty + ' ' if specialty else ''}doctor is free at {start:%a %d %b %H:%M}")
        return self.book_appointment(patient, free[0], start, duration_minutes, reason)

    def next_available(self, duration_minutes=30, specialty=None, after=None, days_ahead=14, step_minutes=30):
        """The earliest (start, doctor) when a suitable doctor is free, searching forward from `after`."""
        if not self.doctors(specialty):
            raise SchedulingConflictError(f"the hospital has no {specialty or ''} doctor".replace("  ", " "))
        after = after or self.now()
        day = after.date()
        for _ in range(days_ahead + 1):
            cursor = datetime.combine(day, self.scheduler.OPENING)
            while cursor.date() == day:
                if cursor > after and self.scheduler.is_open(cursor, duration_minutes):
                    free = self.free_doctors(cursor, duration_minutes, specialty)
                    if free:
                        return cursor, free[0]
                cursor += timedelta(minutes=step_minutes)
            day += timedelta(days=1)
        raise SchedulingConflictError(f"no doctor is free in the next {days_ahead} days")

    def book_next_available(self, patient, duration_minutes=30, reason="Consultation", specialty=None):
        """Book the patient at the earliest time any suitable doctor is free."""
        self._require_patient(patient)
        after = self.now()
        while True:                                    # skip times when the PATIENT is already busy
            start, doctor = self.next_available(duration_minutes, specialty, after)
            try:
                return self.book_appointment(patient, doctor, start, duration_minutes, reason)
            except SchedulingConflictError:
                after = start

    def cancel_appointment(self, appointment, reason):
        appointment.cancel(reason, at=self.now())
        self.events.publish("appointment.cancelled", patient=appointment.patient.name,
                            patient_obj=appointment.patient,
                            when=f"{appointment.start:%a %d %b %H:%M}", id=appointment.appointment_id)

    def complete_appointment(self, appointment, notes, diagnosis=None, icd_code=None):
        service = appointment.complete(notes, at=self.now(), diagnosis=diagnosis, icd_code=icd_code)
        self.charge(appointment.patient, service)
        self.events.publish("appointment.completed", id=appointment.appointment_id,
                            doctor=appointment.doctor.name)
        return service

    def order_lab_test(self, patient, service):
        return self.charge(patient, service)

    # inpatient flow ---------------------------------------------------------
    def active_admission(self, patient):
        return next((a for a in self.__admissions if a.patient is patient and a.is_active), None)

    def admit(self, patient, doctor, ward, reason):
        self._require_patient(patient)
        self._require_staff(doctor)
        if not isinstance(ward, Ward) or ward not in self.wards():
            raise ValidationError("ward does not belong to this hospital")
        if self.active_admission(patient):
            raise CapacityError(f"{patient.name} is already admitted")
        ward.check_admissible(patient, doctor)      # check rules before looking for a bed
        admission = Admission(patient, doctor, ward.first_free_bed(), reason, at=self.now())
        self.__admissions.append(admission)
        self.events.publish("patient.admitted", patient=patient.name, bed=admission.bed.code)
        return admission

    def transfer(self, admission, ward, doctor):
        old = admission.bed.code
        admission.transfer(ward.first_free_bed(), doctor, at=self.now())
        self.events.publish("patient.transferred", patient=admission.patient.name,
                            from_bed=old, to_bed=admission.bed.code)

    def discharge(self, admission, doctor, summary):
        for service in admission.discharge(doctor, summary, at=self.now()):
            self.charge(admission.patient, service)
        self.events.publish("patient.discharged", patient=admission.patient.name,
                            id=admission.admission_id)

    # pharmacy flow ----------------------------------------------------------
    def prescribe(self, patient, doctor, items):
        self._require_patient(patient)
        self._require_staff(doctor)
        rx = Prescription(patient, doctor, items, at=self.now())
        self.__prescriptions.append(rx)
        return rx

    def dispense(self, prescription, pharmacist):
        self._require_staff(pharmacist)
        service = self.pharmacy.dispense(prescription, pharmacist, on=self.now().date(), at=self.now())
        self.charge(prescription.patient, service)
        self.events.publish("prescription.dispensed", patient=prescription.patient.name,
                            patient_obj=prescription.patient, id=prescription.prescription_id)
        for drug in self.pharmacy.low_stock(self.now().date()):
            self.events.publish("stock.low", drug=drug.name,
                                units=self.pharmacy.available(drug, self.now().date()))
        return service

    # management -------------------------------------------------------------
    def run_payroll(self):
        """Polymorphism: every staff type computes its own pay."""
        payslips = [(m, m.close_pay_period()) for m in self.__staff.values()]
        self.events.publish("payroll.run", staff=len(payslips),
                            total=f"{sum((p for _, p in payslips), ZERO):,.2f}")
        return payslips

    def revenue(self):
        """Money actually received from patients plus insurer claims on issued invoices."""
        live = [i for i in self.__invoices if i.state is not InvoiceStatus.VOID]
        return (sum((i.amount_paid for i in live), ZERO), sum((i.insurer_total for i in live), ZERO))

    def report(self) -> str:
        paid, claims = self.revenue()
        lines = [f"===== {self.name} - Management Report ({self.now():%d %b %Y %H:%M}) =====",
                 f"Patients: {len(self.__patients)}   Staff: {len(self.__staff)}   "
                 f"Departments: {len(self.__departments)}",
                 f"Currently admitted: {sum(a.is_active for a in self.__admissions)}   "
                 f"Emergency queue: {len(self.emergency)}",
                 f"Cash received: UGX {paid:,.2f}   Insurance claims: UGX {claims:,.2f}   "
                 f"Outstanding: UGX {sum((i.balance_due for i in self.__invoices if i.state is not InvoiceStatus.VOID), ZERO):,.2f}",
                 "Wards:"]
        lines += [f"  {w.describe()}" for w in self.wards()]
        low = self.pharmacy.low_stock(self.now().date())
        lines.append("Low stock: " + (", ".join(d.name for d in low) if low else "none"))
        return "\n".join(lines)
