"""Portable subprocess fixtures for the office's local CLI tests."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from unittest import mock


def use_fixture_commands(case, directory, names):
    """Resolve only this test's fixtures, even on a PC with live AI clients installed."""
    commands = {name: directory / name for name in names}
    which = shutil.which

    def fixture_which(name, *args, **kwargs):
        path = commands.get(str(name).removesuffix(".exe"))
        if path is None:
            return which(name, *args, **kwargs)
        return str(path) if path.is_file() else None

    lookup = mock.patch.object(shutil, "which", fixture_which)
    lookup.start()
    case.addCleanup(lookup.stop)
    if os.name == "nt":
        # Windows does not execute shebangs. Run the same fixture body through
        # Python, preserving real pipes, exit codes, timeouts and child cleanup.
        popen = subprocess.Popen
        paths = set(commands.values())

        def spawn(argv, *args, **kwargs):
            if isinstance(argv, (list, tuple)) and Path(argv[0]) in paths:
                argv = [sys.executable, "-X", "utf8", *argv]
            return popen(argv, *args, **kwargs)

        launch = mock.patch.object(subprocess, "Popen", spawn)
        launch.start()
        case.addCleanup(launch.stop)


def assert_private_file(case, path):
    if os.name != "nt":
        case.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        return
    # Read the actual Windows DACL. Windows stat() cannot express owner-only access.
    with tempfile.TemporaryDirectory() as tmp:
        acl = Path(tmp) / "acl"
        subprocess.run(["icacls.exe", str(path), "/save", str(acl)], capture_output=True, check=True)
        _, dacl = acl.read_text(encoding="utf-16-le").splitlines()
        case.assertEqual(dacl, "D:P(A;;FA;;;OW)")
