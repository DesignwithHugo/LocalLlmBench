"""Use-case settings respect the row's own speed bar (board review F37) and the regrade note names the suite (F38)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import report  # noqa: E402


class SpeedBar(unittest.TestCase):
    def setUp(self):
        self.saved = dict(report.SWEEP_WIN), dict(report.SWEEP_NEAR)
        base = {"key": "m", "tg_d8k": 43.0, "mem_gb": 20}
        self.mtp = {"key": "m@s-mtp", "tg_d8k": 39.2, "mem_gb": 21, "sweep": {"tag": "mtp", "load": {"speculative_draft_mtp": True}}}
        self.ctx = {"key": "m@s-ctx", "tg_d8k": 41.0, "mem_gb": 19, "sweep": {"tag": "ctx", "chat": {"top_k": 20}}}
        self.base = base
        report.SWEEP_WIN.clear(); report.SWEEP_NEAR.clear()

    def tearDown(self):
        report.SWEEP_WIN.clear(); report.SWEEP_WIN.update(self.saved[0])
        report.SWEEP_NEAR.clear(); report.SWEEP_NEAR.update(self.saved[1])

    def test_slow_winner_falls_back_to_defaults(self):
        report.SWEEP_WIN["m"] = self.mtp
        report.SWEEP_NEAR["m"] = [self.base, self.mtp]
        load, chat, app, src = report.use_case_settings(self.base, "general", {"m": self.base, "m@s-mtp": self.mtp})
        self.assertNotIn("speculative_draft_mtp", load)
        self.assertIn("under this use's 40 tok/s bar", src)
        self.assertTrue(src.startswith("LM Studio defaults"))

    def test_fastest_tied_setting_that_clears_the_bar(self):
        report.SWEEP_WIN["m"] = self.mtp
        report.SWEEP_NEAR["m"] = [self.mtp, self.ctx]
        load, chat, app, src = report.use_case_settings(self.base, "general", {})
        self.assertEqual(chat.get("top_k"), 20)
        self.assertNotIn("speculative_draft_mtp", load)

    def test_no_bar_keeps_the_winner(self):
        report.SWEEP_WIN["m"] = self.mtp
        report.SWEEP_NEAR["m"] = [self.base, self.mtp]
        load, _, _, src = report.use_case_settings(self.base, "agents", {})
        self.assertTrue(load.get("speculative_draft_mtp"))
        self.assertNotIn("bar", src)


class RegradeNoteSuite(unittest.TestCase):
    def test_hard_tier_slips_named(self):
        m = {"key": "q", "name": "Q", "regrade_diff": {("hx:hx_rollback", 0): -1, ("hx:hx_rollback", 1): -1, ("fx:fx_dry_run", 2): 1}}
        note = report.regrade_note([m], "These picks")
        self.assertIn("Q (3 runs, 1 more serious slip in the real cases, 2 fewer serious slips on the hard tier)", note)


if __name__ == "__main__":
    unittest.main()
