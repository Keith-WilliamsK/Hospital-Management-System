import unittest
from datetime import date, datetime

from hospital import (DuplicateRecordError, EmailNotifier, EventBus, EventListener, Hospital,
                      HospitalError, PaymentMethod, PrescriptionItem, SimulatedClock, SmsNotifier, TriageLevel,
                      ValidationError, LabTestService)
from hospital.state import StateMachineMixin
from tests.helpers import HospitalFixture, doctor, patient


class TestEvents(HospitalFixture, unittest.TestCase):
    def test_listeners_receive_events_polymorphically(self):
        self.h.book_appointment(self.p["sarah"], self.staff["okello"], datetime(2026, 11, 30, 10), 30, "x")
        self.assertTrue(self.h.sms.outbox[-1].startswith("SMS to 0772111222"))
        self.assertTrue(self.h.email.outbox[-1].startswith("EMAIL to sarah.n@example.com"))
        self.assertEqual(self.h.audit.entries[-1].name, "appointment.booked")
        self.assertEqual(self.h.audit.entries[-1].timestamp, datetime(2026, 11, 30, 9, 0))

    def test_email_skipped_when_patient_has_none(self):
        before = len(self.h.email.outbox)
        self.h.book_appointment(self.p["john"], self.staff["okello"], datetime(2026, 11, 30, 10), 30, "x")
        self.assertEqual(len(self.h.email.outbox), before)

    def test_sms_length_limit(self):
        sms = SmsNotifier()
        self.assertLessEqual(len(sms._format("0700000000", "x" * 500)), 160 + len("SMS to 0700000000: "))

    def test_custom_listener_can_be_added_without_changing_core(self):
        class Counter(EventListener):
            INTERESTED_IN = {"patient.registered"}
            count = 0

            def notify(self, event):
                Counter.count += 1
        self.h.events.subscribe(Counter())
        self.h.register_patient(patient("New Person"))
        self.assertEqual(Counter.count, 1)

    def test_bus_rejects_non_listeners(self):
        with self.assertRaises(TypeError):
            EventBus().subscribe(print)

    def test_event_payload_is_read_only(self):
        e = EventBus().publish("x", a=1)
        with self.assertRaises(TypeError):
            e.payload["a"] = 2


class TestTriage(HospitalFixture, unittest.TestCase):
    def test_priority_then_arrival_order(self):
        q = self.h.emergency
        extra = self.h.register_patient(patient("Late Arrival"))
        q.add(self.p["john"], TriageLevel.URGENT, "Chest pain")
        q.add(self.p["sarah"], TriageLevel.NON_URGENT, "Rash")
        q.add(self.p["amani"], TriageLevel.RESUSCITATION, "Unresponsive")
        q.add(extra, TriageLevel.URGENT, "Chest pain")
        self.assertIs(q.peek().patient, self.p["amani"])
        order = [q.next_patient().patient for _ in range(4)]
        self.assertEqual(order, [self.p["amani"], self.p["john"], extra, self.p["sarah"]])

    def test_queue_rules(self):
        q = self.h.emergency
        q.add(self.p["john"], TriageLevel.URGENT, "x")
        with self.assertRaises(DuplicateRecordError):
            q.add(self.p["john"], TriageLevel.EMERGENT, "x")
        with self.assertRaises(ValidationError):
            q.add(self.p["sarah"], 3, "x")
        q.next_patient()
        q.add(self.p["john"], TriageLevel.URGENT, "back again")      # allowed once seen
        q.next_patient()
        with self.assertRaises(ValidationError):
            q.next_patient()


class TestStateMachineMixin(unittest.TestCase):
    def test_reusable_by_any_class(self):
        from enum import Enum

        class Light(Enum):
            RED, GREEN = "red", "green"

        class TrafficLight(StateMachineMixin):
            TRANSITIONS = {Light.RED: {Light.GREEN}}

            def __init__(self):
                self._init_state(Light.RED)

        t = TrafficLight()
        self.assertTrue(t.can_transition_to(Light.GREEN))
        t._transition_to(Light.GREEN)
        with self.assertRaises(HospitalError):
            t._transition_to(Light.RED)
        self.assertEqual(len(t.state_history), 2)


class TestHospitalFacade(HospitalFixture, unittest.TestCase):
    def test_duplicate_patients(self):
        with self.assertRaises(DuplicateRecordError):
            self.h.register_patient(patient("Someone", national_id="CF90021412345A"))
        s = self.p["sarah"]
        from hospital import Patient
        with self.assertRaises(DuplicateRecordError):
            self.h.register_patient(Patient(s.name, s.date_of_birth, "F", s.phone))

    def test_lookup_and_ownership(self):
        pid = self.p["sarah"].patient_id
        self.assertIs(self.h.find_patient(f"  {pid.lower()} "), self.p["sarah"])   # case/space tolerant
        with self.assertRaises(ValidationError):
            self.h.find_patient("P99999")
        stranger = patient("Not Registered")
        with self.assertRaises(ValidationError):
            self.h.charge(stranger, LabTestService("FBC", 10_000))
        other = Hospital("Other Hospital")
        dept = other.add_department("Medicine")
        with self.assertRaises(ValidationError):
            self.h.hire(doctor("Dr. New Hire"), dept)      # department belongs to another hospital

    def test_payroll_and_report(self):
        slips = self.h.run_payroll()
        self.assertEqual(len(slips), 7)              # 5 clinical staff + administrator + receptionist
        self.assertIn("Management Report", self.h.report())

    def test_simulated_clock(self):
        c = SimulatedClock(datetime(2026, 1, 1))
        c.advance(hours=2)
        self.assertEqual(c(), datetime(2026, 1, 1, 2))
        with self.assertRaises(ValueError):
            c.set(datetime(2025, 1, 1))

    def test_end_to_end_patient_journey(self):
        h, s, p = self.h, self.staff, self.p["sarah"]
        appt = h.book_appointment(p, s["okello"], datetime(2026, 11, 30, 10), 30, "Fever")
        self.clock.set(datetime(2026, 11, 30, 10, 0))
        appt.check_in(); appt.begin()
        h.order_lab_test(p, LabTestService("Malaria RDT", 10_000))
        h.complete_appointment(appt, "RDT positive", diagnosis="Malaria", icd_code="B54")
        rx = h.prescribe(p, s["okello"], [PrescriptionItem(self.drugs["al"], "4 tabs", 2, 3)])
        h.dispense(rx, s["mugisha"])
        inv = h.generate_invoice(p)
        self.assertEqual(len(inv.lines), 3)
        self.assertGreater(inv.insurer_total, 0)
        h.record_payment(inv, inv.balance_due, PaymentMethod.CARD, "VISA-1")
        self.assertEqual(h.outstanding_balance(p), 0)
        names = [e.name for e in h.audit.entries]
        for expected in ("appointment.booked", "appointment.completed", "prescription.dispensed",
                         "invoice.issued", "invoice.payment"):
            self.assertIn(expected, names)


if __name__ == "__main__":
    unittest.main()
