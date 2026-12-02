import unittest
from datetime import date, timedelta

from hospital import (Administrator, AuthenticationError, AuthorizationError, DuplicateRecordError,
                      Nurse, Receptionist, UserAccount, ValidationError)
from hospital.demo_data import DEMO_LOGINS
from tests.helpers import HospitalFixture, doctor, nurse, patient, phone


def pw(username):
    return DEMO_LOGINS[username][0]


class TestLogin(HospitalFixture, unittest.TestCase):
    def test_successful_login_gives_a_session_for_that_staff_member(self):
        session = self.h.accounts.login("okello", pw("okello"))
        self.assertIs(session.staff, self.staff["okello"])
        self.assertTrue(session.is_open)
        self.assertEqual(self.h.accounts.account_for(self.staff["okello"]).last_login, session.started_at)

    def test_username_is_case_insensitive(self):
        self.assertIs(self.h.accounts.login("  OKELLO ", pw("okello")).staff, self.staff["okello"])

    def test_wrong_password_and_unknown_user_give_the_same_message(self):
        with self.assertRaisesRegex(AuthenticationError, "wrong username or password"):
            self.h.accounts.login("nobody", "Whatever123")
        with self.assertRaisesRegex(AuthenticationError, "wrong username or password"):
            self.h.accounts.login("okello", "Wrong12345")

    def test_three_wrong_passwords_lock_the_account_until_reset(self):
        for _ in range(UserAccount.MAX_FAILED_ATTEMPTS):
            with self.assertRaises(AuthenticationError):
                self.h.accounts.login("akello", "Wrong12345")
        with self.assertRaisesRegex(AuthenticationError, "locked"):
            self.h.accounts.login("akello", pw("akello"))            # even the right password
        admin = self.h.accounts.login("admin", pw("admin"))
        self.h.accounts.reset_password(admin, "akello", "NewWard2026")
        self.assertIs(self.h.accounts.login("akello", "NewWard2026").staff, self.staff["akello"])

    def test_success_resets_the_failure_counter(self):
        with self.assertRaises(AuthenticationError):
            self.h.accounts.login("kato", "Wrong12345")
        self.h.accounts.login("kato", pw("kato"))
        self.assertEqual(self.h.accounts.account_for(self.staff["kato"]).failed_attempts, 0)

    def test_password_is_never_stored_in_plain_text(self):
        account = self.h.accounts.account_for(self.staff["okello"])
        self.assertNotIn(pw("okello"), repr(account))
        self.assertTrue(all(pw("okello") not in str(v) for v in vars(account).values()))

    def test_logout_ends_the_session(self):
        session = self.h.accounts.login("mugisha", pw("mugisha"))
        self.h.accounts.logout(session)
        with self.assertRaises(AuthenticationError):
            session.require("can_dispense")

    def test_failed_logins_are_audited(self):
        with self.assertRaises(AuthenticationError):
            self.h.accounts.login("okello", "Wrong12345")
        self.assertIn("login.failed", [e.name for e in self.h.audit.entries])


class TestAdministration(HospitalFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.h.accounts.login("admin", pw("admin"))
        self.medicine = next(d for d in self.h.departments if d.name == "Internal Medicine")

    def test_admin_registers_staff_with_a_login(self):
        new = nurse("New Nurse")
        self.h.register_staff(self.admin, new, self.medicine, "newnurse", "Shift2026")
        self.assertIn(new, self.h.staff)
        self.assertIs(self.h.accounts.login("newnurse", "Shift2026").staff, new)

    def test_only_an_administrator_can_register_staff_or_create_accounts(self):
        doc_session = self.h.accounts.login("okello", pw("okello"))
        with self.assertRaises(AuthorizationError):
            self.h.register_staff(doc_session, nurse("Other Nurse"), self.medicine, "othernurse", "Shift2026")
        with self.assertRaises(AuthorizationError):
            self.h.accounts.create_account(doc_session, self.staff["akello"], "akello2", "Shift2026")

    def test_registration_is_all_or_nothing(self):
        new = nurse("Weak Password Nurse")
        with self.assertRaises(ValidationError):
            self.h.register_staff(self.admin, new, self.medicine, "weaknurse", "password")
        self.assertNotIn(new, self.h.staff)                         # not hired either

    def test_password_and_username_rules(self):
        for bad in ["Short1", "abcdefgh", "12345678", "newdoc2026x"]:   # last one contains the username
            with self.subTest(password=bad), self.assertRaises(ValidationError):
                self.h.register_staff(self.admin, doctor("Dr. New Doc"), self.medicine, "newdoc", bad)
        for bad in ["ab", "1abc", "has space", "x" * 25, "bad!name"]:
            with self.subTest(username=bad), self.assertRaises(ValidationError):
                self.h.register_staff(self.admin, doctor("Dr. New Doc"), self.medicine, bad, "Clinic2026")

    def test_duplicates_refused(self):
        with self.assertRaises(DuplicateRecordError):
            self.h.register_staff(self.admin, nurse("Another Nurse"), self.medicine, "akello", "Shift2026")
        with self.assertRaises(DuplicateRecordError):
            self.h.accounts.create_account(self.admin, self.staff["akello"], "akello2", "Shift2026")

    def test_patients_cannot_have_accounts(self):
        with self.assertRaises(ValidationError):
            self.h.accounts.create_account(self.admin, self.p["sarah"], "sarah", "Patient2026")

    def test_first_administrator_only_once(self):
        with self.assertRaises(AuthorizationError):
            self.h.accounts.create_first_administrator(self.staff["admin"], "admin2", "Mengo2026")

    def test_deactivation(self):
        self.h.accounts.set_active(self.admin, "kato", False)
        with self.assertRaisesRegex(AuthenticationError, "deactivated"):
            self.h.accounts.login("kato", pw("kato"))
        with self.assertRaises(ValidationError):
            self.h.accounts.set_active(self.admin, "admin", False)   # not yourself
        self.h.accounts.set_active(self.admin, "kato", True)
        self.h.accounts.login("kato", pw("kato"))

    def test_change_own_password(self):
        s = self.h.accounts.login("mugisha", pw("mugisha"))
        with self.assertRaises(AuthenticationError):
            self.h.accounts.change_own_password(s, "WrongOld1", "Better2026")
        self.h.accounts.change_own_password(s, pw("mugisha"), "Better2026")
        self.h.accounts.login("mugisha", "Better2026")


class TestRolePermissions(HospitalFixture, unittest.TestCase):
    def session(self, user):
        return self.h.accounts.login(user, pw(user))

    def test_each_role_only_gets_its_own_actions(self):
        expect = {   # permission -> users allowed
            "can_manage_staff": {"admin"},
            "can_handle_front_desk": {"admin", "reception"},
            "can_prescribe": {"okello", "nankya", "kato"},
            "can_operate": {"kato"},
            "can_dispense": {"mugisha"},
            "can_work_night_shifts": {"akello"},
        }
        for permission, allowed in expect.items():
            for user in DEMO_LOGINS:
                with self.subTest(permission=permission, user=user):
                    s = self.session(user)
                    if user in allowed:
                        s.require(permission)
                    else:
                        with self.assertRaises(AuthorizationError):
                            s.require(permission)

    def test_administrator_has_no_clinical_powers(self):
        admin = self.staff["admin"]
        self.assertIsInstance(admin, Administrator)
        self.assertFalse(admin.can_prescribe or admin.can_dispense or admin.can_operate)


class TestNightShiftSignUp(unittest.TestCase):
    def test_sign_up_rules(self):
        n = nurse()
        today = date(2026, 11, 30)
        n.record_night_shift(on=today + timedelta(days=1), today=today)
        with self.assertRaises(ValidationError):
            n.record_night_shift(on=today + timedelta(days=1), today=today)    # same night twice
        with self.assertRaises(ValidationError):
            n.record_night_shift(on=today - timedelta(days=1), today=today)    # in the past
        self.assertEqual(n.night_shift_dates, (today + timedelta(days=1),))
        n.close_pay_period()
        self.assertEqual(n.night_shift_dates, ())


if __name__ == "__main__":
    unittest.main()
