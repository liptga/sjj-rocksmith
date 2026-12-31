"""SHA-256 of the tap file a song's Rocksmith arrangements were last generated from, stored as the
"marks_sha256" field of NNN_report.json (sjj_rs.py writes it). If the tap file (sjjm_H_NNN_marks.txt) is
later edited - by hand, or by the planned GUI retap/edit-taps feature - the stored hash no longer matches
the file on disk, and `stale()` tells the GUI that everything built from the old taps (the arrangement
XMLs, the check/.ogg audio, the tap_check report, the DLC packages) is out of date and must be treated as
not generated until the pipeline runs again. A report with no stored hash (written before this check
existed) is not considered stale: there is nothing to compare it against."""
from pathlib import Path

from .filehash import sha256


def stale(report, marks):
    """True if `report` (a parsed NNN_report.json dict) was generated from a tap file different from the
    current content of `marks`."""
    stored = report.get('marks_sha256')
    if stored is None or not Path(marks).exists():
        return False
    return sha256(marks) != stored
