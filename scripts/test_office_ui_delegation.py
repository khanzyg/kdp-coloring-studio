"""총괄셰프 2단 직원 위임(어벤저스) UI·프록시 계약 검증."""
from __future__ import annotations

import ast
import re
import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_DIR = SCRIPTS_DIR.parent
APP_PY = REPO_DIR / "ai-office-mini" / "app.py"
CHEF_JS = REPO_DIR / "ai-office-mini" / "chef.js"
CHEF_QUICK_JS = SCRIPTS_DIR / "office_ui" / "js" / "chef-quick.js"
BUILT_HTML = SCRIPTS_DIR / "pc_office_ui.html"

NODE = shutil.which("node")


def _extract_def(source: str, func_name: str) -> str:
    m = re.search(rf"^def {re.escape(func_name)}\b.*?(?=^\S|\Z)", source, flags=re.M | re.S)
    return m.group(0) if m else ""


class OfficeUiDelegationContractTests(unittest.TestCase):
    def test_app_py_syntax_and_delegation_markers(self) -> None:
        src = APP_PY.read_text(encoding="utf-8")
        ast.parse(src, filename=str(APP_PY))

        task_fn = _extract_def(src, "_chef_task")
        self.assertIn('"observed_models"', task_fn)

        plan_fn = _extract_def(src, "_chef_plan_payload")
        self.assertIn('clean["tasks"]', plan_fn)

        dispatch_fn = _extract_def(src, "api_chef_dispatch")
        self.assertIn('body.get("tasks")', dispatch_fn)
        self.assertIn('payload["tasks"]', dispatch_fn)

        event_fn = _extract_def(src, "_chef_event")
        self.assertIn('"observed_model"', event_fn)
        self.assertIn('"observed_source"', event_fn)

    def test_inapp_chef_js_markers(self) -> None:
        src = CHEF_JS.read_text(encoding="utf-8")
        for token in (
            "observed_models",
            "qp-tasks",
            "팀별 분배",
            "body.tasks = payload.tasks",
            "tasks: p.tasks",
        ):
            with self.subTest(token=token):
                self.assertIn(token, src)

    def test_pc_chef_quick_js_and_built_html_markers(self) -> None:
        src = CHEF_QUICK_JS.read_text(encoding="utf-8")
        for token in (
            "qp-tasks",
            "팀별 분배",
            "Array.isArray(proposal.tasks)",
            "out.tasks=tasks",
        ):
            with self.subTest(file="chef-quick.js", token=token):
                self.assertIn(token, src)

        html = BUILT_HTML.read_text(encoding="utf-8")
        for token in ("qp-tasks", "팀별 분배", "out.tasks=tasks"):
            with self.subTest(file="pc_office_ui.html", token=token):
                self.assertIn(token, html)


@unittest.skipUnless(NODE, "node runtime required for JS syntax checks")
class OfficeUiDelegationNodeTests(unittest.TestCase):
    def test_js_syntax_check(self) -> None:
        for path in (CHEF_JS, CHEF_QUICK_JS):
            with self.subTest(file=str(path.relative_to(REPO_DIR))):
                proc = subprocess.run(
                    [NODE, "--check", str(path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"{path.name}: {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
