from sjjrs import taphash


def marks(tmp_path, data=b'0.0\t1.0\n', n=7):
    p = tmp_path / f'sjjm_H_{n:03d}_marks.txt'
    p.write_bytes(data)
    return p


def test_stale_is_false_without_a_stored_hash_or_without_the_marks_file(tmp_path):
    p = marks(tmp_path)
    assert taphash.stale({}, p) is False                       # older report, written before this check existed
    assert taphash.stale({'marks_sha256': 'x'}, tmp_path / 'sjjm_H_008_marks.txt') is False


def test_stale_detects_a_tap_file_edited_after_generation(tmp_path):
    p = marks(tmp_path)
    digest = taphash.sha256(p)
    report = {'marks_sha256': digest}
    assert taphash.stale(report, p) is False
    p.write_bytes(b'0.0\t1.0\n2.0\n')                           # a retap / tap edit changes the file
    assert taphash.stale(report, p) is True
