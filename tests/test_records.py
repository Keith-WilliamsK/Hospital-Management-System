import unittest
from dataclasses import FrozenInstanceError

from hospital import AuthorizationError, EntryType, ValidationError, VitalSigns
from tests.helpers import doctor, nurse, patient, pharmacist


class TestMedicalRecord(unittest.TestCase):
    def setUp(self):
        self.p, self.d, self.n = patient(), doctor(), nurse()

    def test_record_is_composed_with_patient(self):
        self.assertIs(self.p.medical_record.patient, self.p)

    def test_doctor_writes_diagnosis_with_code(self):
        e = self.p.medical_record.add_entry(self.d, EntryType.DIAGNOSIS, "Malaria", " b54 ")
        self.assertEqual(e.code, "B54")
        self.assertEqual(self.p.medical_record.diagnoses(), (e,))

    def test_role_permissions(self):
        rec = self.p.medical_record
        rec.add_entry(self.n, EntryType.NURSING_NOTE, "Patient comfortable")
        with self.assertRaises(AuthorizationError):
            rec.add_entry(self.n, EntryType.DIAGNOSIS, "Malaria")
        with self.assertRaises(AuthorizationError):
            rec.add_entry(pharmacist(), EntryType.NURSING_NOTE, "x")
        with self.assertRaises(AuthorizationError):
            rec.add_entry("Dr. Anonymous", EntryType.NURSING_NOTE, "x")

    def test_entries_are_append_only_and_immutable(self):
        rec = self.p.medical_record
        e = rec.add_entry(self.d, EntryType.CONSULTATION, "Seen")
        self.assertIsInstance(rec.entries, tuple)
        with self.assertRaises(FrozenInstanceError):
            e.text = "changed"

    def test_empty_text_rejected(self):
        with self.assertRaises(ValidationError):
            self.p.medical_record.add_entry(self.d, EntryType.CONSULTATION, "  ")


class TestVitalSigns(unittest.TestCase):
    def test_valid_and_alerts(self):
        v = VitalSigns(38.5, 130, 150, 95, 90)
        self.assertEqual(set(v.alerts), {"fever", "low oxygen", "high blood pressure", "tachycardia"})
        self.assertEqual(VitalSigns(36.8, 72, 118, 76, 98).alerts, ())

    def test_impossible_values(self):
        bad = [(25, 70, 120, 80, 98), (37, 300, 120, 80, 98), (37, 70, 80, 90, 98),
               (37, 70, 120, 80, 101), (True, 70, 120, 80, 98), ("37", 70, 120, 80, 98)]
        for args in bad:
            with self.subTest(args=args), self.assertRaises(ValidationError):
                VitalSigns(*args)

    def test_nurse_records_vitals_with_alert_text(self):
        p = patient()
        e = p.medical_record.record_vitals(nurse(), VitalSigns(39.0, 80, 120, 80, 98))
        self.assertIn("ALERT: fever", e.text)
        self.assertEqual(e.entry_type, EntryType.VITALS)


if __name__ == "__main__":
    unittest.main()
