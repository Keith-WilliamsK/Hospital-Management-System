from datetime import date, datetime
from itertools import count

from hospital import Doctor, Nurse, Patient, Pharmacist, Surgeon
from hospital.demo_data import build_hospital

_phone = count(701000000)   # realistic Ugandan numbers: 0701000000, 0701000001, ...


def phone():
    return f"0{next(_phone)}"


def patient(name="Test Patient", dob=date(1990, 1, 1), sex="F", **kw):
    return Patient(name, dob, sex, phone(), **kw)


def doctor(name="Dr. Test Doctor", fee=50_000):
    return Doctor(name, date(1980, 1, 1), "M", phone(), 5_000_000, "General Practice", "UMDPC-12345", fee)


def surgeon(name="Dr. Test Surgeon"):
    return Surgeon(name, date(1975, 1, 1), "M", phone(), 8_000_000, "Surgery", "UMDPC-54321", 80_000)


def nurse(name="Test Nurse"):
    return Nurse(name, date(1992, 1, 1), "F", phone(), 1_500_000)


def pharmacist(name="Test Pharmacist"):
    return Pharmacist(name, date(1988, 1, 1), "M", phone(), 2_000_000, "PSU-11111")


class HospitalFixture:
    """Mixin giving each test a fresh sample hospital on a simulated clock."""

    def setUp(self):
        (self.h, self.clock, self.staff, self.p, self.drugs, self.wards) = build_hospital()
        self.clock.set(datetime(2026, 11, 30, 9, 0))
