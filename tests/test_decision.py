import unittest

from trade_agent.models import Decision


class DecisionTest(unittest.TestCase):
    def test_parses_json_inside_extra_text(self):
        decision = Decision.from_json_text(
            'Result: {"action":"buy","quantity":3,"confidence":0.9,"reason":"trend"}'
        )
        self.assertEqual(decision.action, "BUY")
        self.assertEqual(decision.quantity, 3)
        self.assertEqual(decision.confidence, 0.9)

    def test_hold_forces_zero_quantity(self):
        decision = Decision.from_json_text(
            '{"action":"HOLD","quantity":99,"confidence":0.8,"reason":"wait"}'
        )
        self.assertEqual(decision.quantity, 0)


if __name__ == "__main__":
    unittest.main()

