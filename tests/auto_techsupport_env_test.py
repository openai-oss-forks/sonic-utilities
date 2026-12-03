"""Importing a helper must not reorder command lookup for its caller."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch


HELPER = Path(__file__).resolve().parents[1] / "utilities_common" / "auto_techsupport_helper.py"
SYSTEM = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def load_helper():
    spec = importlib.util.spec_from_file_location("isolated_auto_ts", HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestCommandEnvironment(unittest.TestCase):
    def test_import_preserves_command_lookup(self):
        with patch.dict(os.environ, {"PATH": "/source/scripts"}, clear=True):
            load_helper()
            self.assertEqual(os.environ["PATH"], "/source/scripts")

    def exercise(self, initial, caller, expected):
        with patch.dict(os.environ, initial, clear=True):
            helper = load_helper()
            os.environ.clear()
            os.environ.update(caller)
            os.environ["TEST_LATE_SETTING"] = "after-import"
            seen = []

            def command(argv, env):
                seen.append((argv[0], env.get("PATH"), env.get("TEST_LATE_SETTING")))
                env["TEST_LATE_SETTING"] = "child-only"
                return 0, "sonic_dump_test.tar.gz", ""

            db = Mock()
            db.get.return_value = "two days ago"
            with patch.object(helper, "subprocess_exec", side_effect=command), patch.object(helper, "syslog"):
                helper.invoke_ts_cmd(db)
            self.assertEqual(seen, [(name, expected, "after-import") for name in ("date", "show")])
            self.assertEqual(os.environ.get("PATH"), caller.get("PATH"))
            self.assertEqual(os.environ["TEST_LATE_SETTING"], "after-import")

    def test_native_uses_current_path_for_both_commands(self):
        self.exercise({"PATH": "/initial"}, {"PATH": "/later"}, SYSTEM + ":/later")

    def test_cross_preserves_toolchain_order(self):
        self.exercise({}, {"CROSS_BUILD_ENVIRON": "y", "PATH": "/cross"}, "/cross")

    def test_missing_path_does_not_add_current_directory(self):
        self.exercise({}, {}, SYSTEM)

    def test_empty_path_does_not_add_current_directory(self):
        self.exercise({}, {"PATH": ""}, SYSTEM)
