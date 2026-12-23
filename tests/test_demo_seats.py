import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config as C
import demo_seats as demo
from database import AlertDB


class DemoSeats(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        config = patch.multiple(C, DB_PATH=folder/'test.db', ALERTS_DIR=folder,
                                SCREENSHOTS_DIR=folder/'shots')
        config.start()
        self.addCleanup(config.stop)
        self.db = AlertDB()
        self.tracks = [(41-i, x, y) for i, (x,y) in enumerate(demo.CENTERS)]

    def test_live_batches_and_isolation(self):
        self.db.replace_students(0, [('X', 'Prepared', 'A1')])
        sid = self.db.start_session('copy.mp4', 0, demo=True)
        self.assertEqual(self.db.save_tracks(sid, self.tracks[:12], demo=True), 12)
        self.db.assign(sid, 'HV01', None)
        self.assertEqual(self.db.save_tracks(sid, self.tracks[12:], demo=True), 2)
        rows = self.db.students(sid)
        self.assertIsNone(rows[0]['track'])
        self.assertEqual(rows[1]['track'], 40)
        self.assertFalse(self.db.students(self.db.start_session('other.mp4', sid)))
        self.assertEqual(self.db.students(0)[0]['name'], 'Prepared')

    def test_saved_no_overwrite(self):
        sid = self.db.start_session('Phong-thi.mp4', 0)
        self.db.replace_students(sid, reversed(demo.roster()))
        self.db.save_tracks(sid, self.tracks)
        self.db.assign(sid, 'HV01', 40)
        self.assertEqual(self.db.match_saved_demo(sid), 12)
        self.assertEqual(self.db.match_saved_demo(sid), 0)
        self.assertEqual(self.db.students(sid)[-1]['track'], 40)

    def test_no_filename_only_or_ambiguous_match(self):
        path = C.ALERTS_DIR/'Phong-thi.mp4'
        path.write_bytes(b'other')
        self.assertFalse(demo.is_demo(path))
        sid = self.db.start_session(path.name, 0)
        self.db.replace_students(sid, demo.roster())
        self.db.save_tracks(sid, self.tracks[:-1]+[(2,.01,.01)])
        self.assertEqual(self.db.match_saved_demo(sid), 0)
        self.assertNotIn('HV01', demo.seats(self.tracks+[(99,.174,.853)]))
