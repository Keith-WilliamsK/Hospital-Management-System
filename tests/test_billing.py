import unittest
from datetime import date, datetime
from decimal import Decimal

from hospital import (BedStayService, ConsultationService, GeneralWard, GovernmentScheme,
                      InsurancePlan, Invoice, InvoiceStatus, InvalidStateTransitionError,
                      LabTestService, OverpaymentError, PaymentMethod, PrivateInsurance,
                      ProcedureService, SelfPay, ServiceCategory, ValidationError,
                      AuthorizationError, InvalidAmountError)
from tests.helpers import HospitalFixture, doctor, patient, surgeon

D = Decimal


class TestServicesPolymorphism(unittest.TestCase):
    def test_each_service_prices_itself(self):
        d = doctor(fee=40_000)
        cases = [
            (ConsultationService(d, at=datetime(2026, 11, 30, 10)), D("40000.00")),
            (ConsultationService(d, at=datetime(2026, 11, 30, 20)), D("60000.00")),   # after hours
            (ConsultationService(d, at=datetime(2026, 12, 6, 10)), D("60000.00")),    # Sunday
            (LabTestService("FBC", 20_000), D("20000.00")),
            (LabTestService("FBC", 20_000, urgent=True), D("30000.00")),
            (ProcedureService("Hernia repair", surgeon(), 900_000, 2), D("1300000.00")),
            (BedStayService(GeneralWard("G", "G", 1), 3), D("150000.00")),
        ]
        for service, expected in cases:
            with self.subTest(service=type(service).__name__):
                self.assertEqual(service.cost(), expected)

    def test_procedure_needs_surgeon_and_counts_operation(self):
        with self.assertRaises(AuthorizationError):
            ProcedureService("x", doctor(), 1, 1)
        s = surgeon()
        ProcedureService("x", s, 100_000, 1)
        self.assertEqual(s.operations_this_period, 1)

    def test_invalid_prices(self):
        with self.assertRaises(InvalidAmountError):
            LabTestService("FBC", 0)


class TestInsuranceStrategies(unittest.TestCase):
    def setUp(self):
        self.lab = LabTestService("X-ray", 100_000)
        self.proc = ProcedureService("Op", surgeon(), 1_000_000, 1)

    def test_abstract(self):
        with self.assertRaises(TypeError):
            InsurancePlan("x")

    def test_self_pay_and_government(self):
        self.assertEqual(SelfPay().insurer_share(self.lab), 0)
        g = GovernmentScheme("N1")
        self.assertEqual(g.insurer_share(self.lab), D("100000.00"))
        self.assertEqual(g.insurer_share(self.proc), 0)
        self.assertEqual(g.insurer_share(BedStayService(GeneralWard("G", "G", 1), 2)), D("50000.00"))

    def test_private_cover_exclusions_expiry_copay(self):
        plan = PrivateInsurance("Gold", "G1", "0.8", 1_000_000, date(2027, 1, 1),
                                excluded={ServiceCategory.PROCEDURE}, consultation_copay=10_000)
        on = date(2026, 12, 1)
        self.assertEqual(plan.insurer_share(self.lab, on), D("80000.00"))
        self.assertEqual(plan.insurer_share(self.proc, on), 0)
        self.assertEqual(plan.insurer_share(self.lab, date(2027, 2, 1)), 0)          # expired
        consult = ConsultationService(doctor(fee=50_000), at=datetime(2026, 12, 1, 10))
        self.assertEqual(plan.insurer_share(consult, on), D("32000.00"))             # (50k-10k)*80%

    def test_annual_limit_is_respected_across_lines(self):
        plan = PrivateInsurance("Silver", "S1", "1.0", 150_000, date(2027, 1, 1))
        p = patient()
        p.insurance = plan
        inv = Invoice(p)
        inv.add(LabTestService("A", 100_000)); inv.add(LabTestService("B", 100_000))
        inv.issue(on=date(2026, 12, 1))
        self.assertEqual([l.insurer_share for l in inv.lines], [D("100000.00"), D("50000.00")])
        self.assertEqual(plan.remaining_limit, 0)
        self.assertEqual(inv.patient_total, D("50000.00"))

    def test_plan_validation(self):
        for kw in [dict(coverage="1.5"), dict(annual_limit=-1), dict(valid_until="2027"),
                   dict(excluded={"PROCEDURE"})]:
            args = dict(name="X", member_number="1", coverage="0.5", annual_limit=1000,
                        valid_until=date(2027, 1, 1))
            args.update(kw)
            with self.subTest(kw=kw), self.assertRaises(ValidationError):
                PrivateInsurance(**args)


class TestInvoices(HospitalFixture, unittest.TestCase):
    def invoice_for(self, p, *services):
        for s in services:
            self.h.charge(p, s)
        return self.h.generate_invoice(p)

    def test_payment_flow_and_no_overpayment(self):
        inv = self.invoice_for(self.p["amani"], LabTestService("FBC", 30_000))   # self-pay
        self.assertEqual(inv.state, InvoiceStatus.ISSUED)
        with self.assertRaises(OverpaymentError):
            inv.pay(D("30000.01"), PaymentMethod.CASH, "R1")
        inv.pay(10_000, PaymentMethod.CASH, "R1")
        self.assertEqual(inv.state, InvoiceStatus.PARTIALLY_PAID)
        inv.pay(20_000, PaymentMethod.MOBILE_MONEY, "MM1")
        self.assertEqual((inv.state, inv.balance_due), (InvoiceStatus.PAID, 0))
        with self.assertRaises(InvalidStateTransitionError):
            inv.pay(1, PaymentMethod.CASH, "R2")

    def test_fully_covered_invoice_is_paid_on_issue(self):
        inv = self.invoice_for(self.p["john"], LabTestService("FBC", 30_000))    # government 100%
        self.assertEqual(inv.state, InvoiceStatus.PAID)
        self.assertEqual(inv.insurer_total, D("30000.00"))

    def test_payment_validation(self):
        inv = self.invoice_for(self.p["amani"], LabTestService("FBC", 30_000))
        for args in [(0, PaymentMethod.CASH, "R"), (-5, PaymentMethod.CASH, "R"),
                     (100, "cash", "R"), (100, PaymentMethod.CASH, " ")]:
            with self.subTest(args=args), self.assertRaises(ValidationError):
                inv.pay(*args)

    def test_service_cannot_be_billed_twice(self):
        lab = LabTestService("FBC", 30_000)
        self.invoice_for(self.p["amani"], lab)
        with self.assertRaises(ValidationError):
            self.h.charge(self.p["amani"], lab)
        inv = Invoice(self.p["amani"])
        with self.assertRaises(ValidationError):
            inv.add(lab)
        with self.assertRaises(ValidationError):
            self.h.generate_invoice(self.p["amani"])                             # nothing unbilled

    def test_draft_rules_and_void(self):
        inv = Invoice(self.p["amani"])
        with self.assertRaises(ValidationError):
            inv.issue()                                                          # empty
        inv.add(LabTestService("FBC", 30_000))
        with self.assertRaises(InvalidStateTransitionError):
            inv.pay(1, PaymentMethod.CASH, "R")                                  # still draft
        inv.issue()
        with self.assertRaises(InvalidStateTransitionError):
            inv.add(LabTestService("Late", 10_000))                              # frozen
        inv.pay(1_000, PaymentMethod.CASH, "R")
        with self.assertRaises(ValidationError):
            inv.void("mistake")                                                  # has payments
        clean = Invoice(self.p["amani"]); clean.add(LabTestService("X", 5_000))
        clean.void("Entered in error")
        self.assertEqual(clean.state, InvoiceStatus.VOID)

    def test_lines_are_immutable(self):
        inv = self.invoice_for(self.p["amani"], LabTestService("FBC", 30_000))
        self.assertIsInstance(inv.lines, tuple)
        with self.assertRaises(Exception):
            inv.lines[0].amount = D(1)

    def test_outstanding_balance(self):
        self.invoice_for(self.p["amani"], LabTestService("FBC", 30_000))
        self.assertEqual(self.h.outstanding_balance(self.p["amani"]), D("30000.00"))


if __name__ == "__main__":
    unittest.main()
