import unittest
from datetime import date
from decimal import Decimal

from hospital import (AuthorizationError, EntryType, InvalidAmountError, Person, StaffMember,
                      ValidationError)
from tests.helpers import doctor, nurse, patient, pharmacist, phone, surgeon


class TestPersonValidation(unittest.TestCase):
    def test_abstract_classes(self):
        with self.assertRaises(TypeError):
            Person("A B", date(1990, 1, 1), "M", phone())
        with self.assertRaises(TypeError):
            StaffMember("A B", date(1990, 1, 1), "M", phone(), 100)

    def test_valid_patient_is_normalised(self):
        p = patient("  mary   nakato ", blood_group="ab+", email="Mary@Example.COM",
                    national_id="cf90021412345a")
        self.assertEqual(p.name, "mary nakato")
        self.assertEqual(p.blood_group, "AB+")
        self.assertEqual(p.email, "mary@example.com")
        self.assertEqual(p.national_id, "CF90021412345A")
        self.assertTrue(p.patient_id.startswith("P"))

    def test_invalid_names(self):
        for bad in ["", "   ", None, "A", "J0hn", 42]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                patient(bad)

    def test_invalid_fields(self):
        cases = [dict(sex="X"), dict(dob=date(2999, 1, 1)), dict(dob=date(1800, 1, 1)),
                 dict(dob="1990-01-01"), dict(blood_group="C+"), dict(email="not-an-email"),
                 dict(national_id="123")]
        for kw in cases:
            with self.subTest(kw=kw), self.assertRaises(ValidationError):
                patient(**kw)

    def test_age_calculation(self):
        p = patient(dob=date(2000, 6, 15))
        self.assertEqual(p.age(on=date(2026, 6, 14)), 25)
        self.assertEqual(p.age(on=date(2026, 6, 15)), 26)
        self.assertTrue(patient(dob=date(2015, 1, 1)).is_minor(on=date(2026, 1, 1)))

    def test_setters_revalidate(self):
        p = patient()
        with self.assertRaises(ValidationError):
            p.phone = "abc"
        p.phone = "+256772123456"
        self.assertEqual(p.phone, "+256772123456")

    def test_read_only_identity(self):
        p = patient()
        for attr in ("national_id", "date_of_birth", "sex", "patient_id", "medical_record", "allergies"):
            with self.subTest(attr=attr), self.assertRaises(AttributeError):
                setattr(p, attr, None)

    def test_allergies_are_a_read_only_view(self):
        p = patient()
        p.add_allergy("  Penicillin ")
        self.assertEqual(p.allergies, frozenset({"penicillin"}))
        with self.assertRaises(AttributeError):
            p.allergies.add("x")

    def test_insurance_must_be_a_plan(self):
        with self.assertRaises(ValidationError):
            patient().insurance = "Jubilee"

    def test_staff_must_be_adult(self):
        from hospital import Nurse
        with self.assertRaises(ValidationError):
            Nurse("Young Person", date(2015, 1, 1), "F", phone(), 100_000)

    def test_doctor_licence_and_fee(self):
        from hospital import Doctor
        with self.assertRaises(ValidationError):
            Doctor("Dr. X", date(1980, 1, 1), "M", phone(), 1, "GP", "BAD", 1)
        with self.assertRaises(InvalidAmountError):
            Doctor("Dr. X", date(1980, 1, 1), "M", phone(), 1, "GP", "UMDPC-1234", -5)


class TestStaffPolymorphism(unittest.TestCase):
    def test_permissions_differ_by_role(self):
        d, n, ph = doctor(), nurse(), pharmacist()
        self.assertEqual([d.can_prescribe, n.can_prescribe, ph.can_prescribe], [True, False, False])
        self.assertEqual([d.can_dispense, n.can_dispense, ph.can_dispense], [False, False, True])
        self.assertTrue(n.can_write(EntryType.VITALS))
        self.assertFalse(n.can_write(EntryType.DIAGNOSIS))
        self.assertFalse(ph.can_write(EntryType.VITALS))
        self.assertTrue(d.can_write(EntryType.DIAGNOSIS))

    def test_monthly_pay_and_period_reset(self):
        d, s, n, ph = doctor(), surgeon(), nurse(), pharmacist()
        d._record_consultation(); d._record_consultation()
        s._record_consultation(); s._record_operation()
        for _ in range(3):
            n.record_night_shift()
        self.assertEqual(d.close_pay_period(), Decimal("5010000.00"))
        self.assertEqual(s.close_pay_period(), Decimal("8155000.00"))     # base + 1 consult + 1 op
        self.assertEqual(n.close_pay_period(), Decimal("1590000.00"))
        self.assertEqual(ph.close_pay_period(), Decimal("2000000.00"))
        self.assertEqual([d.monthly_pay(), s.monthly_pay(), n.monthly_pay()],
                         [d.base_salary, s.base_salary, n.base_salary])   # counters reset

    def test_night_shift_limit(self):
        n = nurse()
        for _ in range(n.MAX_NIGHT_SHIFTS):
            n.record_night_shift()
        with self.assertRaises(ValidationError):
            n.record_night_shift()

    def test_surgeon_is_a_doctor(self):
        from hospital import Doctor
        s = surgeon()
        self.assertIsInstance(s, Doctor)
        self.assertTrue(s.can_prescribe)
        self.assertIn("Surgeon", s.role())


if __name__ == "__main__":
    unittest.main()


class TestRealisticData(unittest.TestCase):
    """Inputs that look valid in shape but are not realistic must be refused."""

    def test_phone_numbers(self):
        from hospital import Patient
        make = lambda ph: Patient("Ann Lee", date(1990, 1, 1), "F", ph)
        for good in ["0772123456", "+256772123456", "256772123456", "0414 123 456", "0752-123-456"]:
            with self.subTest(good=good):
                make(good)
        for bad in ["1234567890", "0000000000", "0777777777", "0912345678", "+256912345678", "07721234567"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                make(bad)

    def test_names(self):
        for good in ["Dr. Ruth O'Neil-Nankya", "Sr. Agnes M. Nakato", "Jean-Paul Mugisha"]:
            with self.subTest(good=good):
                patient(good)
        for bad in ["@@ ##", "Mary_Ann", "Mary!", "A.", "x" * 61, "-Mary"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                patient(bad)

    def test_national_id_format_and_sex(self):
        patient(sex="F", national_id="CF90021412345A")
        for nin, sex in [("ABCDEFGHIJKLMN", "F"), ("CM90021412345A", "F"), ("CF90021412345A", "M")]:
            with self.subTest(nin=nin, sex=sex), self.assertRaises(ValidationError):
                patient(sex=sex, national_id=nin)

    def test_ages(self):
        with self.assertRaises(ValidationError):
            patient(dob=date(1890, 1, 1))                     # 136 years old
        from hospital import Nurse
        with self.assertRaises(ValidationError):
            Nurse("Old Nurse", date(1940, 1, 1), "F", phone(), 1_500_000)   # over 75

    def test_money_ranges(self):
        from hospital import Doctor, LabTestService, Nurse
        with self.assertRaises(InvalidAmountError):
            Nurse("Low Pay", date(1990, 1, 1), "F", phone(), 1)
        with self.assertRaises(InvalidAmountError):
            Nurse("High Pay", date(1990, 1, 1), "F", phone(), 900_000_000)
        with self.assertRaises(InvalidAmountError):
            Doctor("Dr. Cheap", date(1980, 1, 1), "M", phone(), 5_000_000, "GP", "UMDPC-12345", 1)
        for price in (1, 10_000_000_000):
            with self.subTest(price=price), self.assertRaises(InvalidAmountError):
                LabTestService("FBC", price)

    def test_specialty_must_be_words(self):
        from hospital import Doctor
        Doctor("Dr. Okot", date(1980, 1, 1), "M", phone(), 5_000_000, "Obstetrics & Gynaecology", "UMDPC-12345", 50_000)
        with self.assertRaises(ValidationError):
            Doctor("Dr. Okot", date(1980, 1, 1), "M", phone(), 5_000_000, "123!!", "UMDPC-12345", 50_000)
