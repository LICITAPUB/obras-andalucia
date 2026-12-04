import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "actualizar.py"
SPEC = importlib.util.spec_from_file_location("actualizar", SCRIPT)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class FairFeedSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.names = ["perfiles", "agregadas"]

    def test_alternates_when_both_feeds_are_pending(self):
        states = {"perfiles": {"done": False}, "agregadas": {"done": False}}
        blocked, cursor, order = set(), 0, []
        for _ in range(6):
            name, cursor = mod.next_pending_feed(self.names, states, blocked, cursor)
            order.append(name)
        self.assertEqual(order, ["perfiles", "agregadas"] * 3)

    def test_skips_feed_already_completed(self):
        states = {"perfiles": {"done": True}, "agregadas": {"done": False}}
        name, cursor = mod.next_pending_feed(self.names, states, set(), 0)
        self.assertEqual(name, "agregadas")

    def test_skips_feed_that_failed_this_run(self):
        states = {"perfiles": {"done": False}, "agregadas": {"done": False}}
        name, cursor = mod.next_pending_feed(self.names, states, {"perfiles"}, 0)
        self.assertEqual(name, "agregadas")


    def test_completed_feed_releases_remaining_budget_to_other(self):
        states = {"perfiles": {"done": False}, "agregadas": {"done": False}}
        blocked, cursor, order = set(), 0, []
        name, cursor = mod.next_pending_feed(self.names, states, blocked, cursor)
        order.append(name)
        states[name]["done"] = True
        for _ in range(4):
            name, cursor = mod.next_pending_feed(self.names, states, blocked, cursor)
            order.append(name)
        self.assertEqual(order, ["perfiles", "agregadas", "agregadas", "agregadas", "agregadas"])

    def test_returns_none_when_no_feed_is_available(self):
        states = {"perfiles": {"done": True}, "agregadas": {"done": True}}
        name, cursor = mod.next_pending_feed(self.names, states, set(), 0)
        self.assertIsNone(name)
        self.assertEqual(cursor, 0)


if __name__ == "__main__":
    unittest.main()
