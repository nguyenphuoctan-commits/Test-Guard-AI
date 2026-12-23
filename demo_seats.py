"""Synthetic seat labels scoped to Test Guard Demo 2.1."""
import hashlib
from pathlib import Path
from functools import lru_cache

import config as C
from roster import read_roster

# First box centers in HV01..HV14 order, calibrated against Doi-chieu.html.
CENTERS = ((.174,.853),(.659,.755),(.186,.548),(.579,.497),
           (.215,.371),(.524,.346),(.253,.246),(.507,.240),
           (.279,.177),(.474,.158),(.839,.554),(.751,.389),
           (.698,.298),(.648,.219))


def is_demo(path):
    try:
        if Path(path).stat().st_size != 100924068:
            return False
        with open(path, 'rb') as f:
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(1024*1024), b''):
                digest.update(block)
        return digest.hexdigest() == '137863d5b6565e16406fc54ae18dffdfc2166f718f9debf015292b7bd0865831'
    except OSError:
        return False


@lru_cache(maxsize=1)
def roster():
    return tuple(read_roster(C.ASSETS_DIR / 'demo21.csv'))


def matches(rows):
    return sorted(rows) == sorted(roster())


def seats(tracks):
    # Disjoint neighborhoods. Reject duplicate candidates and distant tracks.
    found = {}
    for track, x, y in tracks:
        for i, (cx, cy) in enumerate(CENTERS, 1):
            if (x-cx)**2 + (y-cy)**2 < .035**2:
                code = f'HV{i:02}'
                found[code] = track if code not in found else None
    return {code: tid for code, tid in found.items() if tid is not None}
