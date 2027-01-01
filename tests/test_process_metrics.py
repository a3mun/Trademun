from api.process_metrics import read_process_rss_bytes


def test_reads_process_rss_from_proc_status(tmp_path):
    status = tmp_path / "status"
    status.write_text("Name:\tpython\nVmPeak:\t1000 kB\nVmRSS:\t12345 kB\n", encoding="ascii")
    assert read_process_rss_bytes(status) == 12_345 * 1024


def test_returns_none_when_proc_status_is_missing(tmp_path):
    assert read_process_rss_bytes(tmp_path / "missing") is None


def test_returns_none_for_malformed_rss_line(tmp_path):
    status = tmp_path / "status"
    status.write_text("VmRSS:\tunknown kB\n", encoding="ascii")
    assert read_process_rss_bytes(status) is None
