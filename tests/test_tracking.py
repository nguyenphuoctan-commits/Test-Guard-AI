import unittest
from detector import StudentState


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.state = StudentState(["Phone"], 12)

    def hit(self, index):
        return self.state.observe(index, {"Phone": .85})

    def test_one_alert_per_continuous_event(self):
        for i in range(1, 15):
            self.assertEqual(self.hit(i), {"Phone"} if i == 4 else set())

    def test_missing_frames_break_a_streak(self):
        for i in (1, 2, 4, 5):
            self.assertFalse(self.hit(i))
        self.assertEqual(self.hit(6), {"Phone"})

    def test_stale_evidence_expires(self):
        for i in range(1, 5):
            self.hit(i)
        for i in range(50, 53):
            self.assertFalse(self.hit(i))
            self.assertFalse(self.state.confirmed)
        self.assertEqual(self.hit(53), {"Phone"})

    def test_exchange_needs_consecutive_pair_evidence(self):
        st = StudentState(["Paper exchange"], 12)
        event = {"Paper exchange": .8}
        self.assertFalse(st.observe(1, event))
        self.assertFalse(st.observe(4, event))
        self.assertEqual(st.observe(5, event), set(event))
        self.assertFalse(st.observe(6, event))
