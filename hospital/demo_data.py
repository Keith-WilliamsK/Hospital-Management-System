"""Builds a realistic sample hospital, shared by main.py, cli.py and the tests."""
from datetime import date, datetime, timedelta

from .clock import SimulatedClock
from .events import EmailNotifier, SmsNotifier
from .facilities import GeneralWard, IntensiveCareUnit, MaternityWard, PaediatricWard
from .hospital import Hospital
from .insurance import GovernmentScheme, PrivateInsurance
from .people import Administrator, Doctor, Nurse, Patient, Pharmacist, Receptionist, Surgeon
from .pharmacy import Drug
from .services import ServiceCategory

START = datetime(2026, 11, 30, 7, 30)      # a Monday morning

# Demo logins (username -> password). For demonstrations only - real staff choose their own.
DEMO_LOGINS = {
    "admin": ("Mengo2026", "Administrator"),
    "reception": ("Desk2026", "Receptionist"),
    "okello": ("Clinic2026", "Doctor"),
    "nankya": ("Clinic2026", "Doctor"),
    "kato": ("Theatre2026", "Surgeon"),
    "akello": ("Ward2026", "Nurse"),
    "mugisha": ("Pills2026", "Pharmacist"),
}


def build_hospital(start=START):
    clock = SimulatedClock(start)
    h = Hospital("Mengo Hill Referral Hospital", clock=clock)
    h.sms = h.events.subscribe(SmsNotifier())
    h.email = h.events.subscribe(EmailNotifier())

    medicine = h.add_department("Internal Medicine")
    surgery = h.add_department("Surgery")
    paeds = h.add_department("Paediatrics")
    obs = h.add_department("Obstetrics")
    pharmacy_dept = h.add_department("Pharmacy")
    admin_dept = h.add_department("Administration")

    general = medicine.add_ward(GeneralWard("Medical Ward A", "MWA", 4))
    icu = surgery.add_ward(IntensiveCareUnit("Intensive Care", "ICU", 2))
    children = paeds.add_ward(PaediatricWard("Children's Ward", "CHW", 3))
    maternity = obs.add_ward(MaternityWard("Maternity Wing", "MAT", 3))

    s = {}
    s["okello"] = h.hire(Doctor("Dr. James Okello", date(1980, 4, 12), "M", "0772100200", 6_000_000,
                                "Internal Medicine", "UMDPC-10234", 50_000,
                                email="j.okello@mengohill.ug"), medicine)
    s["nankya"] = h.hire(Doctor("Dr. Ruth Nankya", date(1985, 9, 3), "F", "0772300400", 5_500_000,
                                "Paediatrics", "UMDPC-11876", 40_000), paeds)
    s["kato"] = h.hire(Surgeon("Dr. Moses Kato", date(1975, 1, 20), "M", "0701500600", 9_000_000,
                               "General Surgery", "UMDPC-09012", 80_000), surgery)
    s["akello"] = h.hire(Nurse("Grace Akello", date(1992, 6, 15), "F", "0752700800", 1_800_000), medicine)
    s["mugisha"] = h.hire(Pharmacist("Paul Mugisha", date(1988, 11, 2), "M", "0782900100", 2_500_000,
                                     "PSU-20456"), pharmacy_dept)
    s["admin"] = h.hire(Administrator("Esther Nalwoga", date(1983, 2, 17), "F", "0704600700", 4_000_000,
                                      email="admin@mengohill.ug"), admin_dept)
    s["reception"] = h.hire(Receptionist("Joan Nabukenya", date(1998, 10, 8), "F", "0755123987", 1_200_000),
                            admin_dept)
    medicine.appoint_head(s["okello"])

    # Logins: the administrator account is created first, then the administrator creates the others.
    h.accounts.create_first_administrator(s["admin"], "admin", DEMO_LOGINS["admin"][0])
    admin_session = h.accounts.login("admin", DEMO_LOGINS["admin"][0])
    for key in ("reception", "okello", "nankya", "kato", "akello", "mugisha"):
        h.accounts.create_account(admin_session, s[key], key, DEMO_LOGINS[key][0])
    h.accounts.logout(admin_session)
    surgery.appoint_head(s["kato"])

    p = {}
    p["sarah"] = h.register_patient(Patient("Sarah Nabirye", date(1990, 2, 14), "F", "0772111222", "O+",
                                            email="sarah.n@example.com", national_id="CF90021412345A",
                                            next_of_kin="Peter Nabirye", next_of_kin_phone="0772111333"))
    p["john"] = h.register_patient(Patient("John Ssempala", date(1962, 8, 30), "M", "0701222333", "A+",
                                           national_id="CM62083012345B"))
    p["amani"] = h.register_patient(Patient("Amani Okoth", date(2019, 5, 5), "M", "0752333444", "B+",
                                            next_of_kin="Joy Okoth", next_of_kin_phone="0752333444"))
    p["sarah"].insurance = PrivateInsurance("Jubilee Health Gold", "JH-5531", "0.8", 3_000_000,
                                            date(2027, 6, 30), excluded={ServiceCategory.PROCEDURE},
                                            consultation_copay=10_000)
    p["john"].insurance = GovernmentScheme("NHS-778812")
    p["sarah"].add_allergy("penicillin")

    d = {}
    ph = h.pharmacy
    d["amox"] = ph.add_drug(Drug("AMX500", "Amoxicillin 500mg", 500, "capsule", allergen_class="penicillin"))
    d["azith"] = ph.add_drug(Drug("AZT250", "Azithromycin 250mg", 1200, "tablet", allergen_class="macrolide"))
    d["para"] = ph.add_drug(Drug("PCM500", "Paracetamol 500mg", 100))
    d["al"] = ph.add_drug(Drug("ALU480", "Artemether-Lumefantrine 20/120", 800))
    d["morph"] = ph.add_drug(Drug("MOR010", "Morphine 10mg", 3000, "injection", controlled=True))
    today = clock().date()
    ph.receive_stock(d["amox"], "AMX-A1", 200, today + timedelta(days=200), on=today)
    ph.receive_stock(d["azith"], "AZT-B7", 60, today + timedelta(days=400), on=today)
    ph.receive_stock(d["para"], "PCM-C1", 100, today + timedelta(days=30), on=today)    # expires first
    ph.receive_stock(d["para"], "PCM-C2", 500, today + timedelta(days=300), on=today)
    ph.receive_stock(d["al"], "ALU-D3", 48, today + timedelta(days=90), on=today)
    ph.receive_stock(d["morph"], "MOR-E1", 20, today + timedelta(days=60), on=today)

    wards = {"general": general, "icu": icu, "children": children, "maternity": maternity}
    return h, clock, s, p, d, wards
