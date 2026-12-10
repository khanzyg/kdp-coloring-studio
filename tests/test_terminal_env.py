"""Tests for ACP terminal environment overrides."""

import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from local_council import terminal_env  # noqa: E402


class TerminalEnvTest(unittest.TestCase):
    def test_dict_overrides_preserve_base_and_stringify_entries(self):
        base = {"KEEP": "yes", "REPLACE": "old"}
        result = terminal_env({"REPLACE": "new", 4: 5}, base)

        self.assertEqual(result, {"KEEP": "yes", "REPLACE": "new", "4": "5"})
        self.assertEqual(base, {"KEEP": "yes", "REPLACE": "old"})

    def test_list_overrides_and_key_alias(self):
        result = terminal_env([
            {"name": "REPLACE", "value": "new"},
            {"key": "ALIAS", "value": 42},
            {"name": "PRIMARY", "key": "IGNORED", "value": ""},
        ], {"KEEP": "yes", "REPLACE": "old"})

        self.assertEqual(result, {"KEEP": "yes", "REPLACE": "new", "ALIAS": "42",
                                  "PRIMARY": ""})

    def test_list_skips_malformed_entries(self):
        result = terminal_env([
            "TEXT", None, {}, {"value": "missing name"}, {"name": "MISSING_VALUE"},
            {"key": "MISSING_VALUE"}, {"name": "", "value": "empty name"},
            {"name": "  ", "value": "blank name"}, {"name": 12, "value": "numeric name"},
            {"name": "BAD=NAME", "value": "equals sign"},
            {"name": "BAD\0NAME", "value": "null character"},
            {"name": "BAD_VALUE", "value": "null\0character"},
            {"name": "VALID", "value": "yes"},
        ], {})

        self.assertEqual(result, {"VALID": "yes"})

    def test_default_inherits_environment_and_empty_base_does_not(self):
        with patch.dict(os.environ, {"BASE": "inherited"}, clear=True):
            result = terminal_env({})
            self.assertEqual(result, {"BASE": "inherited"})
            result["BASE"] = "changed"
            self.assertEqual(os.environ["BASE"], "inherited")
            self.assertEqual(terminal_env([], {}), {})

    def test_unsupported_top_level_values_leave_a_copy_of_base(self):
        base = {"KEEP": "yes"}
        for env_param in ("KEY=value", 12, None, ({"name": "KEY", "value": "value"},)):
            with self.subTest(env_param=env_param):
                result = terminal_env(env_param, base)
                self.assertEqual(result, base)
                self.assertIsNot(result, base)
