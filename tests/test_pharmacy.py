import unittest
from datetime import date, timedelta
from decimal import Decimal

from hospital import (AllergyConflictError, AuthorizationError, DuplicateRecordError, Drug,
                      InsufficientStockError, InvalidStateTransitionError, PrescriptionItem,
                      PrescriptionStatus, ValidationError)
from tests.helpers import HospitalFixture


class TestPrescriptions(HospitalFixture, unittest.TestCase):
    def item(self, key="para", times=3, days=3):
        return PrescriptionItem(self.drugs[key], "1 tab", times, days)

    def test_item_validation(self):
        for args in [(0, 3), (7, 3), (2, 0), (2, 91)]:
            with self.subTest(args=args), self.assertRaises(ValidationError):
                self.item(times=args[0], days=args[1])
        with self.assertRaises(ValidationError):
            PrescriptionItem("Paracetamol", "1", 1, 1)
        self.assertEqual(self.item(times=3, days=5).quantity, 15)

    def test_only_prescribers(self):
        with self.assertRaises(AuthorizationError):
            self.h.prescribe(self.p["john"], self.staff["akello"], [self.item()])
        with self.assertRaises(AuthorizationError):
            self.h.prescribe(self.p["john"], self.staff["mugisha"], [self.item()])

    def test_allergy_conflict_by_class_and_name(self):
        with self.assertRaises(AllergyConflictError):
            self.h.prescribe(self.p["sarah"], self.staff["okello"], [self.item("amox")])
        self.p["john"].add_allergy("Paracetamol 500mg")
        with self.assertRaises(AllergyConflictError):
            self.h.prescribe(self.p["john"], self.staff["okello"], [self.item("para")])

    def test_controlled_drug_limit_and_duplicates(self):
        with self.assertRaises(ValidationError):
            self.h.prescribe(self.p["john"], self.staff["okello"], [self.item("morph", 2, 8)])
        self.h.prescribe(self.p["john"], self.staff["okello"], [self.item("morph", 2, 7)])
        with self.assertRaises(ValidationError):
            self.h.prescribe(self.p["john"], self.staff["okello"], [self.item(), self.item()])
        with self.assertRaises(ValidationError):
            self.h.prescribe(self.p["john"], self.staff["okello"], [])

    def test_prescription_written_to_record(self):
        self.h.prescribe(self.p["john"], self.staff["okello"], [self.item()])
        self.assertIn("Paracetamol", self.p["john"].medical_record.entries[-1].text)


class TestDispensing(HospitalFixture, unittest.TestCase):
    def rx(self, *items):
        return self.h.prescribe(self.p["john"], self.staff["okello"], items)

    def test_fefo_uses_earliest_expiry_first(self):
        rx = self.rx(PrescriptionItem(self.drugs["para"], "1g", 6, 20))   # 120 units
        self.h.dispense(rx, self.staff["mugisha"])
        b1, b2 = self.h.pharmacy.batches(self.drugs["para"])
        self.assertEqual((b1.quantity, b2.quantity), (0, 480))            # 100 from C1, 20 from C2
        self.assertEqual(rx.state, PrescriptionStatus.DISPENSED)
        self.assertIs(rx.dispensed_by, self.staff["mugisha"])

    def test_all_or_nothing(self):
        rx = self.rx(PrescriptionItem(self.drugs["para"], "1g", 3, 3),
                     PrescriptionItem(self.drugs["azith"], "500mg", 2, 40))  # 80 > 60 in stock
        before = self.h.pharmacy.available(self.drugs["para"], self.clock().date())
        with self.assertRaises(InsufficientStockError):
            self.h.dispense(rx, self.staff["mugisha"])
        self.assertEqual(self.h.pharmacy.available(self.drugs["para"], self.clock().date()), before)
        self.assertEqual(rx.state, PrescriptionStatus.PENDING)

    def test_expired_stock_is_never_used(self):
        later = self.clock().date() + timedelta(days=95)                  # ALU batch has expired
        self.assertEqual(self.h.pharmacy.available(self.drugs["al"], later), 0)
        rx = self.rx(PrescriptionItem(self.drugs["al"], "4 tabs", 2, 3))
        with self.assertRaises(InsufficientStockError):
            self.h.pharmacy.dispense(rx, self.staff["mugisha"], on=later)
        removed = self.h.pharmacy.remove_expired(later)
        self.assertIn("ALU-D3", [b.batch_no for b in removed])

    def test_permissions_and_states(self):
        rx = self.rx(PrescriptionItem(self.drugs["para"], "1g", 3, 3))
        with self.assertRaises(AuthorizationError):
            self.h.dispense(rx, self.staff["okello"])
        service = self.h.dispense(rx, self.staff["mugisha"])
        self.assertEqual(service.cost(), Decimal("900.00"))
        with self.assertRaises(InvalidStateTransitionError):
            self.h.dispense(rx, self.staff["mugisha"])
        with self.assertRaises(InvalidStateTransitionError):
            rx.cancel()
        rx2 = self.rx(PrescriptionItem(self.drugs["para"], "1g", 1, 1))
        rx2.cancel()
        with self.assertRaises(InvalidStateTransitionError):
            self.h.dispense(rx2, self.staff["mugisha"])

    def test_stock_receiving_rules(self):
        ph, today = self.h.pharmacy, self.clock().date()
        with self.assertRaises(ValidationError):
            ph.receive_stock(self.drugs["para"], "OLD-1", 10, today - timedelta(days=1), on=today)
        with self.assertRaises(DuplicateRecordError):
            ph.receive_stock(self.drugs["para"], "PCM-C1", 10, today + timedelta(days=10), on=today)
        with self.assertRaises(ValidationError):
            ph.receive_stock(Drug("NEW1", "Unknown drug", 10), "B1", 10, today + timedelta(days=10), on=today)
        with self.assertRaises(ValidationError):
            ph.receive_stock(self.drugs["para"], "NEG-1", -5, today + timedelta(days=10), on=today)
        with self.assertRaises(DuplicateRecordError):
            ph.add_drug(Drug("pcm500", "Duplicate code", 10))

    def test_low_stock_event(self):
        rx = self.rx(PrescriptionItem(self.drugs["azith"], "500mg", 2, 10))   # 60 -> 40 left
        self.h.dispense(rx, self.staff["mugisha"])
        names = [e.payload.get("drug") for e in self.h.audit.entries if e.name == "stock.low"]
        self.assertIn("Azithromycin 250mg", names)


if __name__ == "__main__":
    unittest.main()
