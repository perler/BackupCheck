#!/usr/bin/env python3
"""python3 test_airgap_check.py: verdict per state of the media. curl and the scans are stubbed,
except in the timeout test, which runs a real child that never answers."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("airgap", os.path.join(HERE, "airgap-check.py"))
airgap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(airgap)

URL = "https://hc.example/ping/uuid"
STUCK = "scan did not finish within 900s (wedged disk?), abandoned"


def machine(status):
    return {"MachineName": "WKS001", "Status": status, "Detail": "", "Medium": "usbshare1"}


class VerdictTest(unittest.TestCase):
    def ping(self, results, reachable, unreachable):
        """Return (pinged URL or None, body)."""
        calls = []

        def run(cmd, input=None, **_):
            calls.append((cmd[-1], input.decode()))
            return mock.Mock(returncode=0)

        argv = ["x", "--root", "/a=usbshare1", "--root", "/b=usbshare2", "--ping-url", URL]
        with mock.patch.object(airgap, "run_scans", lambda *a: (results, reachable, unreachable)), \
                mock.patch.object(airgap.subprocess, "run", run), mock.patch.object(sys, "argv", argv), \
                mock.patch("builtins.print"):
            airgap.main()
        return calls[0] if calls else (None, "")

    def test_all_readable_is_success(self):
        self.assertEqual(self.ping([machine("OK")], 2, [])[0], URL)

    def test_copy_in_progress_is_success(self):
        self.assertEqual(self.ping([machine("BUSY")], 2, [])[0], URL)

    def test_one_stuck_medium_fails_although_the_other_is_fine(self):
        # RAHR 2026-11-17: 1 BUSY, 0 fail, usbshare2 abandoned, was sent as success
        url, body = self.ping([machine("BUSY")], 1, [("usbshare2", STUCK)])
        self.assertEqual(url, URL + "/fail")
        self.assertIn("FAIL medium usbshare2 not reachable: scan did not finish", body)

    def test_one_missing_medium_fails(self):
        self.assertEqual(self.ping([machine("OK")], 1, [("usbshare2", airgap.NOT_MOUNTED)])[0], URL + "/fail")

    def test_all_stuck_fails(self):
        self.assertEqual(self.ping([], 0, [("usbshare1", STUCK), ("usbshare2", STUCK)])[0], URL + "/fail")

    def test_nothing_attached_does_not_ping(self):
        gone = airgap.NOT_MOUNTED
        self.assertIsNone(self.ping([], 0, [("usbshare1", gone), ("usbshare2", gone)])[0])

    def test_failed_machine_still_fails(self):
        self.assertEqual(self.ping([machine("FAIL")], 2, [])[0], URL + "/fail")


class ScanTest(unittest.TestCase):
    def test_hanging_scan_is_reported_as_unreachable(self):
        real = subprocess.Popen
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(airgap, "LOCK_DIR", tmp), \
                mock.patch("builtins.print"), \
                mock.patch.object(airgap.subprocess, "Popen", lambda cmd, **k: real(["sleep", "30"], **k)):
            results, reachable, unreachable = airgap.run_scans([("/a", "usbshare1")], 1, None)
        self.assertEqual((results, reachable), ([], 0))
        self.assertIn("did not finish within 1s", unreachable[0][1])


if __name__ == "__main__":
    unittest.main()
