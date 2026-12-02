import unittest
from datetime import date, datetime
from decimal import Decimal

from hospital import (Admission, AdmissionStatus, CapacityError, Department, GeneralWard,
                      IntensiveCareUnit, InvalidStateTransitionError, ValidationError, Ward)
from tests.helpers import HospitalFixture, doctor, nurse, patient


class TestWards(unittest.TestCase):
    def test_ward_is_abstract_and_composes_beds(self):
        with self.assertRaises(TypeError):
            Ward("W", "W", 2)
        w = GeneralWard("Ward X", "wx", 3)
        self.assertEqual([b.code for b in w.beds], ["WX-01", "WX-02", "WX-03"])
        self.assertTrue(all(b.ward is w for b in w.beds))
        self.assertIsInstance(w.beds, tuple)

    def test_bed_count_validation(self):
        for bad in (0, -1, 500, 2.5):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                GeneralWard("W", "W", bad)

    def test_icu_needs_doctor_order(self):
        icu = IntensiveCareUnit("ICU", "ICU", 1)
        with self.assertRaises(CapacityError):
            icu.check_admissible(patient(), nurse())
        icu.check_admissible(patient(), doctor())

    def test_department_rules(self):
        dept, other = Department("Medicine"), Department("Surgery")
        d = doctor()
        with self.assertRaises(ValidationError):
            dept.appoint_head(d)                        # not a member yet
        dept.add_staff(d)
        dept.appoint_head(d)
        self.assertIs(d.department, dept)
        with self.assertRaises(ValidationError):
            other.add_staff(d)                          # one department at a time
        with self.assertRaises(ValidationError):
            dept.appoint_head(nurse())


class TestAdmissions(HospitalFixture, unittest.TestCase):
    def test_admit_occupies_bed_and_writes_record(self):
        a = self.h.admit(self.p["john"], self.staff["okello"], self.wards["general"], "Pneumonia")
        self.assertIs(a.bed.occupant, self.p["john"])
        self.assertEqual(len(self.wards["general"].free_beds()), 3)
        self.assertIn("Admitted", self.p["john"].medical_record.entries[-1].text)

    def test_ward_eligibility_rules(self):
        with self.assertRaises(CapacityError):
            self.h.admit(self.p["john"], self.staff["okello"], self.wards["children"], "x")
        with self.assertRaises(CapacityError):
            self.h.admit(self.p["john"], self.staff["okello"], self.wards["maternity"], "x")
        self.h.admit(self.p["sarah"], self.staff["okello"], self.wards["maternity"], "Labour")
        self.h.admit(self.p["amani"], self.staff["nankya"], self.wards["children"], "Malaria")

    def test_no_double_admission_and_full_ward(self):
        self.h.admit(self.p["john"], self.staff["okello"], self.wards["icu"], "x")
        with self.assertRaises(CapacityError):
            self.h.admit(self.p["john"], self.staff["okello"], self.wards["general"], "x")
        self.h.admit(self.p["sarah"], self.staff["okello"], self.wards["icu"], "x")
        extra = self.h.register_patient(patient("Extra Person"))
        with self.assertRaises(CapacityError):
            self.h.admit(extra, self.staff["okello"], self.wards["icu"], "x")

    def test_occupied_bed_rejected_without_side_effects(self):
        a = self.h.admit(self.p["john"], self.staff["okello"], self.wards["general"], "x")
        other = self.h.register_patient(patient("Other Person"))
        with self.assertRaises(CapacityError):
            Admission(other, self.staff["okello"], a.bed, "x")
        self.assertEqual(other.medical_record.entries, ())

    def test_transfer_and_midnight_census_billing(self):
        a = self.h.admit(self.p["john"], self.staff["okello"], self.wards["general"], "x")   # Mon 09:00
        old_bed = a.bed
        self.clock.set(datetime(2026, 12, 1, 14, 0))                                         # 1 midnight
        self.h.transfer(a, self.wards["icu"], self.staff["okello"])
        self.assertTrue(old_bed.is_free)
        self.clock.set(datetime(2026, 12, 3, 10, 0))                                         # 2 midnights
        self.h.discharge(a, self.staff["okello"], "Well")
        costs = [s.cost() for s in self.h.unbilled(self.p["john"])]
        self.assertEqual(costs, [Decimal("50000.00"), Decimal("900000.00")])
        self.assertTrue(all(b.is_free for b in self.wards["icu"].beds))
        self.assertEqual(a.state, AdmissionStatus.DISCHARGED)

    def test_same_day_stay_charges_one_day(self):
        a = self.h.admit(self.p["john"], self.staff["okello"], self.wards["general"], "x")
        self.clock.advance(hours=5)
        self.h.discharge(a, self.staff["okello"], "Day case")
        (svc,) = self.h.unbilled(self.p["john"])
        self.assertEqual(svc.cost(), Decimal("50000.00"))

    def test_transfer_rules(self):
        a = self.h.admit(self.p["john"], self.staff["okello"], self.wards["general"], "x")
        with self.assertRaises(ValidationError):
            a.transfer(self.wards["icu"].beds[0], self.staff["akello"])        # nurse cannot order
        with self.assertRaises(CapacityError):
            a.transfer(a.bed, self.staff["okello"])                            # same bed
        with self.assertRaises(CapacityError):
            self.h.transfer(a, self.wards["children"], self.staff["okello"])   # adult -> paediatric
        self.assertIs(a.bed.occupant, self.p["john"])                          # nothing changed

    def test_discharge_rules(self):
        a = self.h.admit(self.p["john"], self.staff["okello"], self.wards["general"], "x")
        with self.assertRaises(ValidationError):
            a.discharge(self.staff["akello"], "x")                             # must be a doctor
        with self.assertRaises(ValidationError):
            a.discharge(self.staff["okello"], "x", at=datetime(2026, 11, 29))  # before admission
        self.h.discharge(a, self.staff["okello"], "Well")
        with self.assertRaises(InvalidStateTransitionError):
            self.h.discharge(a, self.staff["okello"], "again")
        with self.assertRaises(InvalidStateTransitionError):
            self.h.transfer(a, self.wards["icu"], self.staff["okello"])


if __name__ == "__main__":
    unittest.main()
