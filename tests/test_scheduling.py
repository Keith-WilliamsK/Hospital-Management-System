import unittest
from datetime import date, datetime

from hospital import (AppointmentStatus, InvalidStateTransitionError, SchedulingConflictError,
                      ServiceCategory, ValidationError)
from tests.helpers import HospitalFixture, patient


class TestScheduling(HospitalFixture, unittest.TestCase):
    def book(self, p=None, d=None, hour=10, minute=0, length=30):
        return self.h.book_appointment(p or self.p["sarah"], d or self.staff["okello"],
                                       datetime(2026, 11, 30, hour, minute), length, "Review")

    def test_book_and_full_lifecycle(self):
        a = self.book()
        a.check_in(); a.begin()
        svc = self.h.complete_appointment(a, "Seen", diagnosis="Malaria", icd_code="B54")
        self.assertEqual(a.state, AppointmentStatus.COMPLETED)
        self.assertEqual(svc.category, ServiceCategory.CONSULTATION)
        self.assertEqual(self.staff["okello"].consultations_this_period, 1)
        self.assertEqual(len(self.p["sarah"].medical_record.diagnoses()), 1)
        self.assertEqual([s for s, _ in a.state_history],
                         [AppointmentStatus.SCHEDULED, AppointmentStatus.CHECKED_IN,
                          AppointmentStatus.IN_PROGRESS, AppointmentStatus.COMPLETED])

    def test_doctor_double_booking(self):
        self.book()
        with self.assertRaises(SchedulingConflictError):
            self.book(p=self.p["john"], minute=15)
        self.book(p=self.p["john"], minute=30)           # back-to-back is fine

    def test_patient_double_booking(self):
        self.book()
        with self.assertRaises(SchedulingConflictError):
            self.book(d=self.staff["nankya"], minute=15)

    def test_cancelled_slot_can_be_rebooked(self):
        a = self.book()
        self.h.cancel_appointment(a, "Patient travelling")
        self.book(p=self.p["john"])

    def test_time_rules(self):
        for start in [datetime(2026, 11, 30, 8, 30),      # before 'now' (09:00)
                      datetime(2026, 12, 6, 10, 0),       # Sunday
                      datetime(2026, 12, 1, 7, 30),       # before opening
                      datetime(2026, 12, 1, 16, 45)]:     # would end after closing
            with self.subTest(start=start), self.assertRaises(SchedulingConflictError):
                self.h.book_appointment(self.p["sarah"], self.staff["okello"], start, 30, "x")

    def test_input_validation(self):
        with self.assertRaises(ValidationError):
            self.book(length=0)
        with self.assertRaises(ValidationError):
            self.book(length=240)
        with self.assertRaises(ValidationError):
            self.h.book_appointment(self.p["sarah"], self.staff["akello"],
                                    datetime(2026, 11, 30, 10), 30, "x")    # nurse, not doctor

    def test_unregistered_patient_rejected(self):
        with self.assertRaises(ValidationError):
            self.h.book_appointment(patient(), self.staff["okello"], datetime(2026, 11, 30, 10), 30, "x")

    def test_illegal_transitions(self):
        a = self.book()
        with self.assertRaises(InvalidStateTransitionError):
            a.begin()                                    # must check in first
        with self.assertRaises(InvalidStateTransitionError):
            self.h.complete_appointment(a, "x")
        a.mark_no_show()
        for action in (a.check_in, lambda: a.cancel("x"), a.mark_no_show):
            with self.assertRaises(InvalidStateTransitionError):
                action()

    def test_cannot_cancel_once_in_progress(self):
        a = self.book()
        a.check_in(); a.begin()
        with self.assertRaises(InvalidStateTransitionError):
            a.cancel("changed mind")

    def test_free_slots(self):
        self.book(hour=10)
        slots = self.h.scheduler.free_slots(self.staff["okello"], date(2026, 11, 30))
        self.assertNotIn(datetime(2026, 11, 30, 10, 0), slots)
        self.assertIn(datetime(2026, 11, 30, 10, 30), slots)
        self.assertEqual(len(slots), 17)                 # 18 half-hour slots 08:00-17:00, minus one


if __name__ == "__main__":
    unittest.main()


class TestAssigningFreeDoctors(HospitalFixture, unittest.TestCase):
    """The front desk can ask the system for a free doctor instead of choosing one by hand."""

    T10 = datetime(2026, 11, 30, 10, 0)

    def test_free_doctors_excludes_busy_ones(self):
        self.h.book_appointment(self.p["sarah"], self.staff["okello"], self.T10, 30, "Fever")
        free = self.h.free_doctors(self.T10)
        self.assertNotIn(self.staff["okello"], free)
        self.assertIn(self.staff["nankya"], free)

    def test_each_patient_gets_a_different_free_doctor(self):
        doctors = {self.h.book_with_free_doctor(p, self.T10, 30, "x").doctor
                   for p in (self.p["sarah"], self.p["john"], self.p["amani"])}
        self.assertEqual(len(doctors), 3)
        fourth = self.h.register_patient(patient("Fourth Patient"))
        with self.assertRaises(SchedulingConflictError):         # all three doctors are now busy
            self.h.book_with_free_doctor(fourth, self.T10, 30, "x")

    def test_least_busy_doctor_is_chosen(self):
        self.h.book_appointment(self.p["sarah"], self.staff["okello"], datetime(2026, 11, 30, 11, 0), 30, "x")
        self.h.book_appointment(self.p["john"], self.staff["kato"], datetime(2026, 11, 30, 11, 30), 30, "x")
        appt = self.h.book_with_free_doctor(self.p["amani"], self.T10, 30, "x")
        self.assertIs(appt.doctor, self.staff["nankya"])         # the only doctor with nothing booked today

    def test_specialty_filter(self):
        appt = self.h.book_with_free_doctor(self.p["amani"], self.T10, 30, "Rash", specialty="paediatric")
        self.assertIs(appt.doctor, self.staff["nankya"])
        with self.assertRaises(SchedulingConflictError):          # the only paediatrician is now busy
            self.h.book_with_free_doctor(self.p["sarah"], self.T10, 30, "x", specialty="Paediatrics")
        with self.assertRaises(SchedulingConflictError):          # no such specialty at all
            self.h.book_with_free_doctor(self.p["sarah"], self.T10, 30, "x", specialty="Dermatology")

    def test_next_available_skips_booked_slots_and_closed_times(self):
        start, doc = self.h.next_available(specialty="Paediatrics")        # clock is 09:00 on Monday
        self.assertEqual((start, doc), (datetime(2026, 11, 30, 9, 30), self.staff["nankya"]))
        self.clock.set(datetime(2026, 12, 5, 16, 45))                       # Saturday, 15 min before closing
        start, _ = self.h.next_available(specialty="Paediatrics")
        self.assertEqual(start, datetime(2026, 12, 7, 8, 0))                # skips Sunday -> Monday 08:00

    def test_book_next_available_skips_times_the_patient_is_busy(self):
        self.h.book_appointment(self.p["sarah"], self.staff["okello"], datetime(2026, 11, 30, 9, 30), 30, "x")
        appt = self.h.book_next_available(self.p["sarah"], 30, "Review", specialty="Paediatrics")
        self.assertEqual(appt.start, datetime(2026, 11, 30, 10, 0))
