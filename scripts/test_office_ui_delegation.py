"""총괄셰프 2단 직원 위임(어벤저스) UI·프록시 계약 검증."""
from __future__ import annotations

import ast
import re
import shutil
import subprocess
import unittest
from pathlib import Path, PureWindowsPath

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


def _load_app_helpers() -> dict:
    """Flask 없이 app.py 의 순수 정규화 도우미만 격리 네임스페이스로 적재한다."""
    src = APP_PY.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(APP_PY))
    want_assign = {"BLOCK_WORDS", "CHEF_AGENTS", "CHEF_TASK_PHASES"}
    want_funcs = {"_safe", "_redact", "_clip", "_chef_text", "_chef_plan_tasks", "_chef_task"}
    selected = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = {t.id for t in node.targets if isinstance(t, ast.Name)}
            if names & want_assign:
                selected.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in want_funcs:
            selected.append(node)
    ns: dict = {"re": re, "PureWindowsPath": PureWindowsPath}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(APP_PY), "exec"), ns)
    return ns


class OfficeUiDelegationContractTests(unittest.TestCase):
    def test_app_py_syntax_and_delegation_markers(self) -> None:
        src = APP_PY.read_text(encoding="utf-8")
        ast.parse(src, filename=str(APP_PY))

        task_fn = _extract_def(src, "_chef_task")
        self.assertIn('"observed_models"', task_fn)
        self.assertIn('_clip(_redact(str(x), ""), 80)', task_fn)

        plan_fn = _extract_def(src, "_chef_plan_payload")
        self.assertIn('clean["tasks"]', plan_fn)

        dispatch_fn = _extract_def(src, "api_chef_dispatch")
        self.assertIn('body.get("tasks")', dispatch_fn)
        self.assertIn('payload["tasks"]', dispatch_fn)

        event_fn = _extract_def(src, "_chef_event")
        self.assertIn('"observed_model"', event_fn)
        self.assertIn('"observed_source"', event_fn)

    def test_chef_plan_tasks_matches_pc_rules(self) -> None:
        ns = _load_app_helpers()
        fn = ns["_chef_plan_tasks"]
        raw = [
            {"task_id": "t1", "title": "bad team", "team": "unknown", "depends_on": []},
            {"task_id": "bad id!", "title": "fix id", "team": "codex", "depends_on": ["t1"]},
            {"task_id": "CON", "title": "reserved", "team": "claude", "depends_on": ["t2", "t3", "missing"]},
            {"task_id": "T2", "title": "case dup", "team": "gemini", "depends_on": ["t2"]},
            {"task_id": "ok-5", "title": "keep", "team": "grok", "depends_on": ["t2", "t2", "ok-5", "t3", "t1"]},
        ]
        res = fn(raw)
        self.assertEqual([x["task_id"] for x in res], ["t2", "t3", "ok-5"])
        self.assertEqual([x["team"] for x in res], ["codex", "claude", "grok"])
        self.assertEqual(res[0]["depends_on"], [])
        self.assertEqual(res[1]["depends_on"], ["t2"])
        self.assertEqual(res[2]["depends_on"], ["t2", "t3"])

    def test_chef_task_observed_models_redacts_and_clips(self) -> None:
        ns = _load_app_helpers()
        fn = ns["_chef_task"]
        long_model = "m" * 95
        task = fn({
            "task_id": "f2",
            "agent": "gemini",
            "model": "gemini-4-neon",
            "observed_models": [
                "gpt-6.3-astra",
                "key sk-secret9999 leaked",
                "   ",
                123,
                long_model,
                "AIzaSySecret12345",
                "m5", "m6", "m7", "m8", "m9", "m10",
            ],
        })
        obs = task["observed_models"]
        self.assertEqual(len(obs), 8)
        self.assertEqual(obs[0], "gpt-6.3-astra")
        self.assertEqual(obs[1], "key *** leaked")
        self.assertLessEqual(len(obs[2]), 80)
        self.assertTrue(obs[2].endswith("…"))
        self.assertEqual(obs[3], "***")
        self.assertEqual(obs[4:], ["m5", "m6", "m7", "m8"])

    def test_inapp_chef_js_markers(self) -> None:
        src = CHEF_JS.read_text(encoding="utf-8")
        for token in (
            "observed_models",
            "qp-tasks",
            "팀별 분배",
            "body.tasks = payload.tasks",
            "tasks: p.tasks",
            '((current.model || modelOf(a)) + (seen.length ? " · 관측 " + seen.join(" · ") : ""))',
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
