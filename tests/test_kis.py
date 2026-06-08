import os
import unittest

from trade_agent.kis import KisConfig, KisDomesticStockClient


class KisClientTest(unittest.TestCase):
    def test_cash_order_dry_run_uses_demo_buy_tr_id(self):
        client = KisDomesticStockClient(
            KisConfig(
                env="demo",
                app_key="app",
                app_secret="secret",
                account_no="12345678",
            )
        )
        result = client.place_cash_order(
            side="buy",
            symbol="005930",
            quantity=1,
            price=70_000,
            dry_run=True,
        )
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["tr_id"], "VTTC0012U")
        self.assertEqual(result["body"]["PDNO"], "005930")

    def test_order_submission_requires_explicit_confirmation(self):
        os.environ.pop("KIS_ENABLE_API_ORDERS", None)
        client = KisDomesticStockClient(
            KisConfig(
                env="demo",
                app_key="app",
                app_secret="secret",
                account_no="12345678",
            )
        )
        with self.assertRaises(PermissionError):
            client.place_cash_order(
                side="sell",
                symbol="005930",
                quantity=1,
                price=70_000,
                dry_run=False,
            )


if __name__ == "__main__":
    unittest.main()

