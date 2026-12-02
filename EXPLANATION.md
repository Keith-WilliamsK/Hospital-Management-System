# Hospital Management System — Why Everything Is Where It Is

This document explains every design decision in the project: the folder layout, each class, why attributes are private, why each rule lives where it does, and which design patterns are used and why. Each section ends with the reasoning you can give when the examiner asks "why did you do it this way?".

---

## 1. Scope and assumptions

The system models a mid-sized referral hospital and covers the whole patient journey:

**registration → appointment → vital signs → consultation & diagnosis → lab tests → prescription → pharmacy dispensing → admission, ward transfer & discharge → emergency triage → invoicing with insurance → payment → staff payroll → management reporting**

Assumptions (all can be changed in one place, usually a class constant):

| Area | Assumption |
|---|---|
| Money | Uganda Shillings, stored as `Decimal` to 2 dp (never `float`) |
| Identity | Ugandan phone numbers only (`07…`, `03…`, `04…` or `+256…`); names are letters only (plus space, `-`, `'`, `.`), max 60 characters; National ID optional (children/foreigners) but, when given, Ugandan format `CM`/`CF` + 12 characters, matching the person's sex, and unique |
| Ages | Patients 0–120 years; staff 18–75 years |
| Realistic amounts | Salary UGX 150,000–50,000,000; consultation fee 5,000–1,000,000; lab test 1,000–5,000,000; procedure 10,000–100,000,000; drug price ≤ 5,000,000 |
| Staff logins | Staff only (no patient accounts). Passwords 8–64 characters with a letter and a digit, never containing the username; stored as salted hashes; 3 wrong attempts lock the account |
| Clinic hours | Monday–Saturday, 08:00–17:00; appointments 1–120 min, booked in the future, no double-booking of doctor or patient |
| Consultations | Doctor's fee; +50 % outside clinic hours or on Sunday |
| Lab tests | Fixed price; ×1.5 if urgent |
| Procedures | Surgeons only; base price + UGX 200,000 per theatre hour |
| Wards | General 50k/day; Paediatric (<16 yrs) 60k; Maternity (female) 70k; ICU 450k (doctor's order required) |
| Bed-days | **Midnight census**: one bed-day per midnight spent in a ward; a same-day stay is charged one day |
| Prescriptions | Doctors only; allergy check by drug name or class; controlled drugs max 7 days; ≤6 doses/day, ≤90 days |
| Pharmacy | Batches with expiry; expired stock never dispensed; First-Expiry-First-Out; all-or-nothing dispensing |
| Insurance | Self-pay; Private (percentage cover, co-pay, annual limit, exclusions, expiry date); Government (fixed % per category) |
| Payroll | Doctor: base + 5k per consultation; Surgeon: Doctor pay + 150k per operation; Nurse: base + 30k per night shift (max 15); Pharmacist: base |
| Storage | In memory. A database is the next step (Section 14) |

---

## 2. Folder layout — why it is organised this way

```
hospital_project/
├── main.py            scripted demo, one section per milestone
├── cli.py             interactive console for live questions
├── hospital/          the system itself (the "model")
│   ├── exceptions.py  every error type
│   ├── validators.py  every input rule
│   ├── state.py       reusable state-machine mixin
│   ├── events.py      Observer: EventBus, AuditLog, SMS, Email
│   ├── people.py      Person → Patient / StaffMember → Administrator, Receptionist, Doctor → Surgeon, Nurse, Pharmacist
│   ├── accounts.py    staff logins: UserAccount, Session, AccountManager
│   ├── records.py     MedicalRecord, ClinicalEntry, VitalSigns
│   ├── facilities.py  Department, Ward (+4 types), Bed
│   ├── services.py    BillableService (+5 types)
│   ├── insurance.py   InsurancePlan (+3 strategies)
│   ├── scheduling.py  Appointment, Scheduler
│   ├── admissions.py  Admission
│   ├── pharmacy.py    Drug, StockBatch, Prescription, Pharmacy
│   ├── billing.py     Invoice, InvoiceLine, Payment
│   ├── triage.py      EmergencyQueue
│   ├── clock.py       SimulatedClock
│   ├── hospital.py    Hospital facade
│   └── demo_data.py   sample hospital for demo, console and tests
├── tests/             117 automated tests (95 % code coverage)
├── docs/              diagrams (PNG), design report (.docx) and slides (.pptx)
└── tools/             scripts that regenerate the diagrams, report and slides
```

**Why separate the model (`hospital/`) from the interfaces (`main.py`, `cli.py`)?**
Separation of concerns. The model enforces the rules and never prints or reads the keyboard. The interfaces only display output and collect input. `cli.py` contains **no validation at all**: if you type something invalid, the model refuses it and the console just shows the error. This proves the integrity lives inside the objects, so a future web or mobile front-end gets the same protection automatically.

**Why one module per concept?**
Single Responsibility Principle. Each file has one reason to change. If the insurance rules change, only `insurance.py` changes. Files also mirror the hospital's real departments (records, pharmacy, billing), which makes the code easy to navigate.

**Why `demo_data.py` inside the package?**
The demo, the console and the tests all need the same realistic hospital. Building it in one place avoids three copies drifting apart.

---

## 3. Foundations: exceptions, validators, state machine, clock

### 3.1 `exceptions.py`
```
HospitalError
 ├── ValidationError ── InvalidAmountError
 ├── InvalidStateTransitionError
 ├── AuthorizationError          (role not allowed)
 ├── SchedulingConflictError
 ├── CapacityError               (no bed / wrong ward)
 ├── AllergyConflictError
 ├── InsufficientStockError
 ├── OverpaymentError
 └── DuplicateRecordError
```
- **Why custom types?** The error's type tells the caller *what* went wrong. A real UI could show an allergy conflict as a red safety alert and a scheduling conflict as a "pick another time" prompt.
- **Why one common base?** `cli.py` catches every business error with a single `except HospitalError`, while genuine programming bugs still crash loudly instead of being hidden.

### 3.2 `validators.py`
Each function checks one kind of input and returns a cleaned value. They are called by constructors and setters **before** anything is stored, so an invalid object can never exist.

| Function | Why it matters |
|---|---|
| `to_money` | `Decimal`, 2 dp; rejects text, booleans (`True == 1` in Python!), NaN, infinity, ≤ 0, and values outside a realistic minimum/maximum (e.g. a salary of UGX 1) |
| `require_name` | Letters only, words joined by space, `-`, `'` or `.`; 2+ letters; max 60 characters (rejects `@@ ##`, `J0hn`) |
| `require_words` | Short descriptive text such as a specialty: words of letters, may use `&`, `/`, `-` (rejects `123!!`) |
| `require_phone` | Real Ugandan formats only; rejects `1234567890`, `0000000000`, `0912…` |
| `require_national_id` | Ugandan NIN pattern `CM`/`CF` + 12 letters/digits; `Person` also checks CM = male, CF = female |
| `require_date_of_birth` | Not in the future, not over 120 years old |
| `require_choice` | Sex ∈ {M, F}, blood group ∈ the 8 real groups |
| `require_license` | Professional licence format such as `UMDPC-12345` |
| `require_fraction` | Coverage and rates between 0 and 1 |
| `require_positive_int` | With optional maximum: bed counts, days, doses |

### 3.3 `state.py`: the `StateMachineMixin` (code reuse without a deep hierarchy)
Four classes have a life-cycle: **Appointment, Admission, Prescription, Invoice**. Each one declares only its rules, as data:
```python
class Invoice(StateMachineMixin):
    TRANSITIONS = {DRAFT: {ISSUED, VOID}, ISSUED: {PARTIALLY_PAID, PAID, VOID}, PARTIALLY_PAID: {PAID}}
```
The mixin provides `_transition_to()`, `_require_state()`, `can_transition_to()` and a read-only `state_history`, so the checking code is written once. The state itself is private, so nothing can jump to "PAID" or "DISCHARGED" without going through the rules.

**Why a mixin and not a base class?** An Invoice *is not a* "state machine" in the business sense; it is a billing document that *has* life-cycle behaviour. A mixin adds behaviour without forcing an unnatural "is-a" relationship, and it keeps the real hierarchies (Person, Ward, Service, Plan) shallow.

### 3.4 `clock.py`: `SimulatedClock`
`Hospital` asks its clock for "now" instead of calling `datetime.now()` everywhere (dependency injection). In real use the clock *is* `datetime.now`. In demos and tests a `SimulatedClock` can fast-forward three days to discharge a patient, which makes all output repeatable.

---

## 4. People — `people.py`

```
Person (abstract)
 ├── Patient
 └── StaffMember (abstract)
      ├── Administrator   (registers staff, manages logins)
      ├── Receptionist    (patients, appointments, payments)
      ├── Doctor
      │    └── Surgeon
      ├── Nurse
      └── Pharmacist
```

**`Person` is abstract** (abstract `role()`): nobody is "just a person" in the hospital. It holds the data everyone shares (name, date of birth, sex, phone, email, national ID), so validation is written once.

**Encapsulation decisions:**
| Attribute | Access | Reason |
|---|---|---|
| `national_id`, `date_of_birth`, `sex`, `patient_id`, `staff_id` | read-only | They are identity. Changing them would break duplicate checks and record integrity |
| `name`, `phone`, `email` | setter that re-validates | People legitimately change contact details |
| `allergies` | returned as `frozenset`, changed only via `add_allergy()` | Nobody can silently *remove* an allergy, which would be dangerous |
| `medical_record` | read-only, created inside `Patient.__init__` | **Composition**: the record is born with the patient and belongs only to them |
| `insurance` | setter that only accepts an `InsurancePlan` | Plans can be changed (Strategy) but only to a valid plan |

**Why is `StaffMember` also abstract?**
Every employee must say how they are paid (`monthly_pay()` is abstract). It also defines **safe default permissions**: `can_prescribe`, `can_dispense`, `can_operate`, `can_manage_staff`, `can_handle_front_desk`, `can_work_night_shifts` are all `False`, and `can_write(...)` returns `False`. Subclasses *widen* permissions only where their profession allows. This is "secure by default": a new staff type that forgets to define permissions gets none.

**Why does `Surgeon` inherit from `Doctor`?** A surgeon *is a* doctor: they prescribe, consult and write diagnoses, so all of that is inherited for free. They add operations and an operation bonus. `Surgeon.monthly_pay()` calls `super().monthly_pay()` and adds its bonus, so if doctor pay rules change, surgeons get the change automatically.

**Payroll uses the Template Method pattern.** `close_pay_period()` is fixed in `StaffMember`: compute `monthly_pay()`, then call the `_reset_period()` hook. Each subclass fills in only the parts that differ.

**Why is the nurse night-shift limit in `Nurse`?** It is a rule about nurses' work (safety and labour law), so it belongs with the nurse's data. Nurses sign up for night shifts by date: a past date or the same night twice is refused.

**Why does `Administrator` have no clinical permissions?** Running the hospital's system does not make someone qualified to diagnose or prescribe. The administrator has "overall power" over *staff and logins*, not over patients' treatment.

---

## 5. Medical records — `records.py`

- **`ClinicalEntry` is a frozen dataclass**: once written it can never be edited. **`MedicalRecord` is append-only**: no delete or edit methods exist. This mirrors real clinical and legal practice, where mistakes are corrected by adding a new entry, never by erasing history.
- **Role-based writing**: `add_entry()` asks the author `author.can_write(entry_type)`. A doctor may write anything, a nurse only vitals and nursing notes, and a pharmacist nothing. The record never contains `if role == "Nurse"`. It asks the object, and each class answers differently (polymorphism).
- **`VitalSigns` validates itself** in `__post_init__`: a temperature of 60 °C or a diastolic pressure higher than the systolic is rejected. Its `alerts` property gives early-warning flags (fever, low oxygen, hypertension, tachycardia), which are written into the record automatically.
- **Why are entry types an `Enum`?** A typo like `"Diagnossis"` becomes impossible.

---

## 6. Facilities — `facilities.py`

```
Ward (abstract) ── GeneralWard, PaediatricWard, MaternityWard, IntensiveCareUnit
```
- **Composition `Ward ◆── Bed`**: beds are created inside the ward's constructor and exposed as a tuple, so you cannot add or remove beds from outside or move a bed to another ward.
- **Polymorphic admission rules**: each ward type overrides one hook, `_eligibility_problem(patient, ordered_by)`. The public method `check_admissible()` is written once in `Ward` and raises a consistent error. The children's ward checks age, maternity checks sex, and ICU checks that a doctor ordered it.
- **Polymorphic pricing**: each subclass sets its own `DAILY_RATE`.
- **`Bed._occupy()` / `_release()` are protected**: only `Admission` calls them, and `_occupy` refuses an occupied bed, so two patients can never share a bed.
- **Aggregation `Department ◇── Staff / Ward`**: staff and wards exist on their own and could be reorganised. A staff member can belong to only one department, and the head must be a doctor who is already in that department.

---

## 7. Outpatients — `scheduling.py`

- **`Appointment`** has the life-cycle `SCHEDULED → CHECKED_IN → IN_PROGRESS → COMPLETED` (or `CANCELLED` / `NO_SHOW`). You cannot complete a visit that never started, and you cannot cancel once the doctor has begun.
- **`complete()` does three things together**: writes the consultation (and optional diagnosis with ICD-10 code) to the record, counts the consultation for the doctor's pay, and returns a `ConsultationService` to be billed. Putting these in one method means none of them can be forgotten.
- **Why is clash-checking in `Scheduler` and not in `Appointment`?** An appointment cannot see other appointments. Only the object that holds *all* of them can detect a double booking. This is the "information expert" principle: put a rule where the data it needs lives.
- Cancelled and no-show appointments free their slot automatically, because only *active* appointments are checked.
- `free_slots()` lists the times a doctor is available, which is useful for a booking screen.
- **Assigning a free doctor.** `Hospital.free_doctors(start)` lists every doctor with no appointment in that slot (optionally by specialty), **least busy that day first**, so work is shared fairly. `book_with_free_doctor()` books the first of them, and `book_next_available()` searches forward slot by slot (skipping closed hours, Sundays and times when the *patient* is already booked) for the earliest time any suitable doctor is free. The receptionist never has to guess who is free, and every booking still goes through the same `Scheduler.book()` rules.

---

## 8. Inpatients — `admissions.py`

- **The admission constructor checks everything before changing anything**: valid patient, doctor, bed and reason, then ward eligibility, and only then occupies the bed. If any step fails, nothing has changed.
- **Transfers are atomic**: the new bed is occupied *before* the old one is released. If the new bed turns out to be taken, the patient keeps the old bed.
- **Midnight-census billing**: each segment of the stay records its ward, start and end. On discharge, one `BedStayService` per ward is produced, charged per midnight spent there (minimum one day for same-day stays). A patient who spent the first night in the Children's Ward and two nights in ICU pays 1 × 60k + 2 × 450k, with no double-charging when they are transferred.
- `Hospital.admit()` also blocks a second admission for someone already admitted.

---

## 9. Pharmacy — `pharmacy.py`

| Rule | Where | Why there |
|---|---|---|
| Only prescribers can prescribe | `Prescription.__init__` asks `prescriber.can_prescribe` | Polymorphic permission, no role strings |
| Allergy check (drug name **or** allergen class, e.g. penicillin) | `Prescription.__init__` via `patient.is_allergic_to(drug)` | Patient safety, checked when the prescription is created |
| Controlled drugs ≤ 7 days | `Prescription.MAX_CONTROLLED_DAYS` | Regulatory rule |
| No duplicate drug in one prescription | `Prescription.__init__` | Avoids accidental double dosing |
| Only pharmacists dispense | `Pharmacy.dispense` asks `can_dispense` | Separation of duties: the person who prescribes is not the person who dispenses |
| Expired stock never used | `StockBatch.is_expired`, `Pharmacy.available` | Safety |
| **First-Expiry-First-Out** | `Pharmacy.dispense` sorts batches by expiry | Reduces waste, as real pharmacies do |
| **All or nothing** | `dispense` checks every item first, then deducts | A patient never leaves with half a prescription while stock records show it fully dispensed |
| No negative stock | `StockBatch._take` | Stock can't go below zero |

`PrescriptionItem` is immutable and validates dose frequency (1–6/day) and duration (1–90 days); `quantity` is calculated, never typed in by hand.

---

## 10. Billing and insurance — `services.py`, `insurance.py`, `billing.py`

### 10.1 Billable services: polymorphism
Everything chargeable is a `BillableService` with one abstract method, `cost()`. There are five implementations: after-hours consultation surcharge, urgent lab multiplier, surgery base plus theatre time, ward rate × days, and drug quantities × prices. The invoice just calls `service.cost()`. **To add a new service (e.g. physiotherapy), write one class; billing does not change.**

A service can be billed only once (`_mark_billed`), which prevents charging a patient twice for the same thing.

### 10.2 Insurance: the Strategy pattern
`InsurancePlan.insurer_share(service)` is the strategy interface:
- `SelfPay`: insurer pays 0
- `PrivateInsurance`: percentage cover, consultation co-pay, excluded categories, expiry date, and an **annual limit tracked across invoices** (`_commit`)
- `GovernmentScheme`: a fixed fraction per category (procedures not covered)

**Why Strategy instead of `if plan_type == ...`?** The invoice code is identical for every patient. A patient can change plan at any time (`patient.insurance = ...`), and a new scheme is one new class.

**Why does the invoice commit the limit line by line?** If a patient has 150k of cover left and two 100k tests, the first line gets 100k and the second only 50k. Committing per line guarantees the insurer is never billed beyond the limit, even within a single invoice.

### 10.3 Invoice: its own state machine
`DRAFT → ISSUED → PARTIALLY_PAID → PAID`, or `VOID`.
- Services can only be added in DRAFT. Once issued, lines are frozen `InvoiceLine` records.
- An invoice fully covered by insurance becomes PAID automatically when issued.
- **No overpayment**: a payment above `balance_due` raises `OverpaymentError`.
- **No voiding after payment**: an invoice that has received money must be refunded, not erased. This keeps the audit trail honest.
- `Payment` records are immutable, and each payment requires a method and a reference.

---

## 11. Events — `events.py` (Observer pattern)

The core never calls SMS or email code. It calls `events.publish("appointment.booked", ...)`, and every subscribed listener decides for itself whether and how to react:
- `AuditLog` records **every** event with the hospital clock's timestamp, giving an accountability trail.
- `SmsNotifier` and `EmailNotifier` both inherit from `NotificationChannel`, which defines the message templates and the delivery steps (Template Method). Each subclass supplies only its own address (phone vs email) and format (SMS is cut to 160 characters). A patient without an email simply gets no email.
- Event payloads are wrapped in a read-only `MappingProxyType`, so no listener can modify what other listeners see.

**Why Observer?** Low coupling. A WhatsApp notifier or an analytics dashboard can be added by subscribing a new listener, with no change to booking, billing or pharmacy code. A test proves this by adding a custom listener at runtime.

---

## 12. Emergency triage — `triage.py`

A **priority queue** (`heapq`) built on a 5-level triage scale. Lower numbers are more urgent; among equally urgent patients, the earlier arrival is seen first (a sequence number breaks ties). A patient cannot be queued twice. This is the algorithmic highlight of the project: the queue gives the most urgent patient in O(log n) time instead of re-sorting the whole list on every arrival.

---

## 13. `Hospital` — the Facade

`Hospital` is the single entry point that coordinates all subsystems: `register_patient`, `hire`, `book_appointment`, `complete_appointment`, `admit`, `transfer`, `discharge`, `prescribe`, `dispense`, `charge`, `generate_invoice`, `record_payment`, `run_payroll`, `report`.

It also enforces **cross-object rules that no single object could check**:
- duplicate patients (same national ID, or same name + date of birth + phone)
- the patient, staff member or department must belong to *this* hospital
- one active admission per patient
- per-patient "unbilled services" account, so every chargeable event ends up on exactly one invoice

It publishes events after each successful action, and only then, so the audit log never records something that failed.

---

## 13b. Staff logins — `accounts.py`

Only hospital staff use the system, so only `StaffMember` objects can have a login (a `Patient` is refused).

| Class | Responsibility |
|---|---|
| `UserAccount` | One login per staff member. Stores the password only as a **salted PBKDF2 hash** (the password itself is never kept). Counts wrong attempts and **locks after 3**. |
| `Session` | Returned by a successful login. `session.require("can_prescribe")` asks the logged-in staff member's role (polymorphism) and refuses if the role doesn't allow it, or if the session has ended. |
| `AccountManager` | `login()`/`logout()`. Only a session whose staff member has `can_manage_staff` (the Administrator) can create accounts, reset passwords or (de)activate accounts. |

How it fits together:
1. **Bootstrap:** `create_first_administrator()` works only once, when there are no accounts yet, and only for an `Administrator`.
2. **The administrator registers staff:** `Hospital.register_staff(session, member, department, username, password)` checks the username and password *first*, then hires and creates the login: all or nothing.
3. **Each person logs in and sees only their role's menu** in `cli.py`. Each menu item also calls `session.require(...)`, so the rule is enforced by the objects, not just by hiding buttons.
4. **Security details:** the same "wrong username or password" message is given for an unknown user and a wrong password (so attackers can't discover usernames); password checks use a constant-time comparison; every login, failed login, lock and reset is published to the audit log.

| Role | Main actions after login |
|---|---|
| Administrator | register staff (with login), list staff, reset passwords / unlock, deactivate accounts, payroll, reports, front-desk tasks |
| Receptionist | register patients, **assign a free doctor** (earliest free, free at a chosen time, by specialty) or book by hand, check in / cancel appointments, invoices, payments, emergency queue |
| Doctor | my appointments, start/finish consultations, records, lab tests, prescriptions, admit / transfer / discharge, next emergency patient |
| Surgeon | everything a doctor does + record operations |
| Nurse | sign up for night shifts, my shifts, vital signs, nursing notes, ward overview |
| Pharmacist | prescriptions waiting, dispense, stock levels, receive stock |

---

## 14. Milestone checklist — where to point the examiner

| Milestone | Evidence |
|---|---|
| **1 – OO design & UML** | §1 assumptions; `docs/class_diagram_overview.png` (all 52 main classes); `docs/uml_1/2/3*.png` (attributes, methods, visibility, abstract in italics, multiplicity); `docs/state_machines.png`; relationship table in the report |
| **2 – Encapsulation & abstraction** | private `__` attributes + getter-only properties; validated setters; read-only tuple/frozenset views; abstract `Person`, `StaffMember`, `Ward`, `BillableService`, `InsurancePlan`, `EventListener`; `validators.py`; the facade hides all internals |
| **3 – Inheritance & reuse** | 6 hierarchies (people, wards, services, insurance, listeners, notifiers); 2-level `Surgeon → Doctor → StaffMember`; `super()` extension; mixin reuse; risks in §15 |
| **4 – Polymorphism** | `cost()`, `insurer_share()`, `monthly_pay()`, `can_write()/can_prescribe/can_dispense`, `_eligibility_problem()`, `notify()`, `role()/introduce()` |
| **5 – Integrity & testing** | 4 state machines; no overpayment; no negative stock; no double booking, double admission or shared beds; allergy & controlled-drug checks; atomic dispensing and transfers; immutable records; locked accounts and role permissions; 117 tests, 95 % coverage |

---

## 15. Inheritance risks and how they were avoided (Milestone 3)

1. **Fragile base class / broken contract (Liskov Substitution Principle).** If a subclass overrides a public method completely, it may skip checks the base class relies on.
   *Avoided by:* subclasses override only small protected **hooks** (`_eligibility_problem`, `_reset_period`, `_address_of`, `_format`, `cost`), never the public algorithms (`check_admissible`, `close_pay_period`, `notify`, `issue`). Private `__` attributes stop subclasses from writing state directly, and overrides call `super()` so they extend rather than replace.
2. **Deep or wrong hierarchies.** Using inheritance for something that is not "is-a".
   *Avoided by:* the deepest chain is `Surgeon → Doctor → StaffMember → Person`, and every link is a true "is-a". Life-cycles use a **mixin** rather than a fake parent class. Status uses an **Enum** rather than a subclass per state, because objects can't change class. Insurance is **composition** (patient *has* a plan), not inheritance (an insured patient is not a different kind of patient).
3. **Circular imports between modules.** For example, people need records and records need people.
   *Avoided by:* a few deliberate local imports (e.g. inside `MedicalRecord.add_entry`), each commented.

---

## 16. Polymorphism and extensibility (Milestone 4)

Adding new behaviour means adding one class, with no edits elsewhere (Open/Closed Principle):

| To add… | Write… | Unchanged |
|---|---|---|
| Physiotherapy charges | `class PhysioService(BillableService)` with `cost()` | Invoice, insurance, facade |
| A corporate insurance scheme | `class CorporateScheme(InsurancePlan)` with `insurer_share()` | Invoice, patients |
| A burns unit with special rules | `class BurnsUnit(Ward)` with `_eligibility_problem()` | Admissions, billing |
| A lab technician | `class LabTechnician(StaffMember)` with `monthly_pay()` and `can_write()` | Payroll, records |
| WhatsApp messages | `class WhatsAppNotifier(NotificationChannel)` | Every module that publishes events |

---

## 17. Testing (Milestone 5)

```bash
python3 -m unittest discover -s tests -t . -v
```
**117 tests, all passing, about 95 % of lines executed** (measured with `coverage`). The tests are grouped by subsystem: people, records, scheduling, inpatient, pharmacy, billing, and events/triage/facade. Key points:
- **Negative tests**: every rule is tested by trying to break it.
- **"Nothing changed" tests**: after a failed dispense, stock is unchanged; after a failed admission, the record is empty; after a failed transfer, the patient keeps their bed.
- **Exact-value tests** for money: after-hours surcharge, co-pay, annual limit split, midnight census, FEFO batch quantities, payroll.
- **An end-to-end test** walks a patient through booking → consultation → lab → prescription → dispensing → invoice → payment and checks the audit trail.
- The `SimulatedClock` makes every test deterministic.

---

## 18. Likely questions and short answers

- **Why so many classes?** Each represents one real thing or one responsibility. Small classes are easier to test and to change safely.
- **Why `Decimal` not `float`?** `0.1 + 0.2 != 0.3` in floating point. Money must be exact.
- **Python has no true private.** Double underscores trigger name-mangling, and together with getter-only properties this prevents accidental misuse. The design and the tests enforce the discipline.
- **Composition vs aggregation here?** A medical record, a ward's beds, invoice lines and stock batches cannot exist without their owner (composition). Staff, wards in a department, and registered patients exist independently (aggregation).
- **Where is the most important integrity rule?** Patient safety: the allergy check when a prescription is created, plus immutable medical records.
- **What would you add next?** A database (SQLite, with the same classes), two-factor login, lab-result workflow, appointment reminders via a scheduler, and a web front-end on top of the same `Hospital` facade.
