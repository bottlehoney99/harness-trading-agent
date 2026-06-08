import unittest

from trade_agent.models import Decision
from trade_agent.risk import RiskConfig, RiskManager


class RiskManagerTest(unittest.TestCase):
    def test_clamps_buy_to_trade_notional(self):
        manager = RiskManager(
            RiskConfig(
                allowed_symbols={"AAPL"},
                max_trade_notional=250.0,
                max_position_notional=1_000.0,
                max_quantity_per_order=10,
            )
        )
        result = manager.evaluate(
            symbol="AAPL",
            decision=Decision("BUY", 10, 0.9, "ok"),
            price=100.0,
            cash=1_000.0,
            current_quantity=0,
        )
        self.assertTrue(result.approved)
        self.assertEqual(result.quantity, 2)

    def test_rejects_low_confidence(self):
        manager = RiskManager(RiskConfig(allowed_symbols={"AAPL"}, min_confidence=0.8))
        result = manager.evaluate(
            symbol="AAPL",
            decision=Decision("BUY", 1, 0.5, "weak"),
            price=100.0,
            cash=1_000.0,
            current_quantity=0,
        )
        self.assertFalse(result.approved)

    def test_does_not_sell_more_than_current_position(self):
        manager = RiskManager(RiskConfig(allowed_symbols={"AAPL"}))
        result = manager.evaluate(
            symbol="AAPL",
            decision=Decision("SELL", 10, 0.9, "exit"),
            price=100.0,
            cash=1_000.0,
            current_quantity=3,
        )
        self.assertTrue(result.approved)
        self.assertEqual(result.quantity, 3)

    def test_clamps_buy_to_total_exposure_limit(self):
        manager = RiskManager(
            RiskConfig(
                allowed_symbols={"005930"},
                max_trade_notional=500_000.0,
                max_position_notional=1_000_000.0,
                max_total_notional=1_000_000.0,
                max_quantity_per_order=100,
            )
        )
        result = manager.evaluate(
            symbol="005930",
            decision=Decision("BUY", 10, 0.9, "ok"),
            price=75_000.0,
            cash=1_000_000.0,
            current_quantity=0,
            portfolio_notional=900_000.0,
        )
        self.assertTrue(result.approved)
        self.assertEqual(result.quantity, 1)


if __name__ == "__main__":
    unittest.main()
