"""build_report() works from the main loop, where report is only imported inside main()."""
import json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench


class BuildReport(unittest.TestCase):
    def test_no_global_report_needed(self):
        import report
        bench.__dict__.pop("report", None)
        data = tempfile.mkdtemp()
        json.dump({"findings": [{"severity": "error", "pick": "P", "model": "m", "check": "c", "detail": "d"}]},
                  open(os.path.join(data, "qa.json"), "w"))
        logged = []
        with mock.patch.object(report, "build") as b, mock.patch.object(bench, "DATA", data), \
                mock.patch.object(bench, "QA_SEEN", os.path.join(data, "qa_seen.json")), \
                mock.patch.object(bench, "log", logged.append):
            bench.build_report()
        b.assert_called_once()
        self.assertTrue(any("PICK CHECK ERROR" in x for x in logged))


if __name__ == "__main__":
    unittest.main()
