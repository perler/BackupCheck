#!/usr/bin/env python3
"""python3 test_usbcopy_run_check.py: verdict per state of the USB Copy tasks. DSM and curl are stubbed."""
import importlib.util
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("runcheck", os.path.join(HERE, "usbcopy-run-check.py"))
runcheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runcheck)

NOW = 1800000000
HOUR = 3600
EXPECT = ["backup_wks_", "backup_srv_"]


def task(name, status="successful", age_h=10, mounted=True):
    return {"name": name, "status": status, "error_code": 0, "is_usb_mounted": mounted,
            "latest_finish_time": 0 if age_h is None else NOW - age_h * HOUR}


class VerdictTest(unittest.TestCase):
    def ok(self, *tasks):
        return runcheck.verdict(list(tasks), EXPECT, 144, NOW)[0]

    def test_both_finished(self):
        self.assertTrue(self.ok(task("backup_wks_bak005"), task("backup_srv_bak006")))

    def test_disk_set_off_site_is_ignored(self):
        self.assertTrue(self.ok(task("backup_wks_bak005"), task("backup_srv_bak006"),
                                task("backup_wks_bak007", "failed", 400, False)))

    def test_run_never_started_since_last_week(self):
        self.assertFalse(self.ok(task("backup_wks_bak005"), task("backup_srv_bak006", age_h=174)))

    def test_never_written(self):
        self.assertFalse(self.ok(task("backup_wks_bak005", age_h=None), task("backup_srv_bak006")))

    def test_failed_or_still_running(self):
        for status in ("failed", "copying"):
            self.assertFalse(self.ok(task("backup_wks_bak005", status), task("backup_srv_bak006")))

    def test_one_or_no_disk_attached(self):
        self.assertFalse(self.ok(task("backup_wks_bak005")))
        self.assertFalse(self.ok())

    def test_dsm_not_answering_pings_fail(self):
        argv = ["x", "--expect", "backup_wks_", "--ping-url", "https://hc.example/ping/uuid"]
        with mock.patch.object(runcheck, "list_tasks", side_effect=ValueError("no json")), \
                mock.patch("sys.argv", argv), mock.patch.object(runcheck.subprocess, "run") as run:
            self.assertEqual(runcheck.main(), 2)
        self.assertEqual(run.call_args[0][0][-1], "https://hc.example/ping/uuid/fail")


if __name__ == "__main__":
    unittest.main()
