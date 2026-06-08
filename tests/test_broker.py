import datetime as dt
import unittest

from trade_agent.broker import PaperBroker


class PaperBrokerTest(unittest.TestCase):
    def test_buy_and_sell_updates_cash_and_position(self):
        broker = PaperBroker(cash=1_000.0)
        timestamp = dt.datetime(2026, 6, 1)

        broker.execute_market(
            symbol="AAPL",
            side="BUY",
            quantity=2,
            price=100.0,
            timestamp=timestamp,
        )
        self.assertEqual(broker.cash, 800.0)
        self.assertEqual(broker.position("AAPL").quantity, 2)
        self.assertEqual(broker.position("AAPL").avg_price, 100.0)

        broker.execute_market(
            symbol="AAPL",
            side="SELL",
            quantity=1,
            price=110.0,
            timestamp=timestamp,
        )
        self.assertEqual(broker.cash, 910.0)
        self.assertEqual(broker.position("AAPL").quantity, 1)


if __name__ == "__main__":
    unittest.main()

