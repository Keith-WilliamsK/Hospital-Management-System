# Hospital Management System (Advanced Python OOP Project)

An object-oriented model of a referral hospital. It covers patients, staff (doctors, surgeons, nurses, pharmacists), electronic medical records, appointments, wards and beds, admissions with transfers, pharmacy stock with expiry dates, prescriptions with allergy checks, emergency triage, billing with insurance, notifications, payroll and reports.

Design patterns used: **State machine (mixin), Strategy, Observer, Template Method, Facade, Priority queue, Dependency injection (clock)**.

## Requirements
Python 3.8 or newer. No third-party packages are needed to run it.
(Optional, only to regenerate files in `tools/`: Graphviz for the diagrams, `python-docx` for the report, Node.js with `pptxgenjs` for the slides.)

## Run
```bash
python3 main.py                                   # scripted demo, one section per milestone
python3 cli.py                                    # interactive console (sample hospital pre-loaded)
python3 -m unittest discover -s tests -t . -v     # 85 automated tests
```

## Where to find each milestone
| Milestone | Where |
|---|---|
| 1. OO design & UML | `docs/class_diagram_overview.png`, `docs/uml_1_people_records.png`, `docs/uml_2_clinical.png`, `docs/uml_3_billing_events.png`, `docs/state_machines.png`, report §3 |
| 2. Encapsulation & abstraction | private attributes + properties in every class, `hospital/validators.py`, abstract base classes |
| 3. Inheritance & reuse | `people.py`, `facilities.py`, `services.py`, `insurance.py`, `events.py`, `state.py` |
| 4. Polymorphism | `cost()`, `insurer_share()`, `monthly_pay()`, `can_write()`, `_eligibility_problem()`, `notify()` |
| 5. Testing & integrity | `tests/` (85 tests, ~94% coverage), state machines, overpayment / stock / allergy / booking rules |

`EXPLANATION.md` explains why every class, attribute and rule is where it is.

## Structure
```
hospital/      the system (model)       tests/   unit + end-to-end tests
main.py        milestone demo           docs/    diagrams (PNG), report (.docx), slides (.pptx)
cli.py         interactive console      EXPLANATION.md  design rationale
                                        tools/   scripts that regenerate the diagrams, report and slides
```
