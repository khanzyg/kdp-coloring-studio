"""총괄셰프 관제 UI 계약 — 프로젝트 전환·작업 중 정렬·출동 결과 마크다운.

2026-12-20 용민 님 피드백("위 git 프로젝트를 눌러도 변경이 안 된다 · 작업 중 프로젝트가 맨 앞에 ·
상황판이 살아 있지 않고 시인성도 별로")에 대한 회귀 검증.

- 프로젝트 칩 클릭 → switchOfficeProjectByName(등록 프로젝트 전환 / PC 로컬이면 이웃 폴더 등록 후 전환)
- 작업 중(현재 프로젝트·총괄셰프 작업 중·커밋 안 한 변경) 맨 앞, 임시 워크트리·복사본은 뒤로
- 출동 결과의 **굵게**·`코드`·[링크](주소)·번호 목록 렌더링
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
UI_DIR = SCRIPTS_DIR / "office_ui"
BUILT_HTML = SCRIPTS_DIR / "pc_office_ui.html"
PANEL_JS = UI_DIR / "js" / "panel.js"
CHEF_CORE_JS = UI_DIR / "js" / "chef-core.js"
CHEF_KITCHEN_JS = UI_DIR / "js" / "chef-kitchen.js"
CHEF_CSS = UI_DIR / "styles" / "chef.css"
KITCHEN_CSS = UI_DIR / "styles" / "themes" / "open-kitchen.css"
MINI_DIR = SCRIPTS_DIR.parent / "ai-office-mini"

NODE = shutil.which("node")


def _run_node(code: str) -> dict:
    proc = subprocess.run(
        [NODE, "-e", code],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed ({proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return json.loads(proc.stdout)


class OfficeUiLiveBoardStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = BUILT_HTML.read_text(encoding="utf-8")
        cls.panel = PANEL_JS.read_text(encoding="utf-8")
        cls.core = CHEF_CORE_JS.read_text(encoding="utf-8")
        cls.kitchen = CHEF_KITCHEN_JS.read_text(encoding="utf-8")
        cls.chef_css = CHEF_CSS.read_text(encoding="utf-8")
        cls.kitchen_css = KITCHEN_CSS.read_text(encoding="utf-8")
        cls.mini_js = (MINI_DIR / "chef.js").read_text(encoding="utf-8")
        cls.mini_css = (MINI_DIR / "chef.css").read_text(encoding="utf-8")
        cls.mini_app = (MINI_DIR / "app.py").read_text(encoding="utf-8")

    def test_project_switch_markers(self) -> None:
        for token in ("switchOfficeProjectByName", "findOfficeProjectByName",
                      "officeProjectParentDirs", "joinFsPath", "notifyProjectsChanged",
                      "office:projects"):
            with self.subTest(file="panel.js", token=token):
                self.assertIn(token, self.panel)
                self.assertIn(token, self.html)
        for token in ("switchChefProjectByChip", "chefProjectRows", "office:projects",
                      "aria-current", "pw-badge-run", "pw-badge-work", "pw-badge-change",
                      "pw-badge-wait", "pw-badge-cur", "pw-badge-temp", "is-working",
                      "is-running", "is-waiting", "CHEF_TEMP_PATTERNS", "CHEF_JOB_RUNNING",
                      "chefProjectRunState", "projectsActiveName"):
            with self.subTest(file="chef-core.js", token=token):
                self.assertIn(token, self.core)
                self.assertIn(token, self.html)

    def test_working_project_sorted_first_and_temp_separated(self) -> None:
        css = self.chef_css
        for token in (".pw-proj-chip.is-active", ".pw-proj-chip.is-working", ".pw-proj-chip.is-running",
                      ".pw-badge-run", ".pw-badge-work", ".pw-badge-change", ".pw-badge-cur",
                      ".pw-badge-temp", "pw-proj-pulse"):
            with self.subTest(token=token):
                self.assertIn(token, css)
                self.assertIn(token, self.html)

    def test_results_markdown_markers(self) -> None:
        for token in ("renderMarkdown", "inlineMd", "ck-md-h", "ck-md-list", "ck-file",
                      "ck-result-head", "앞 700자 요약"):
            with self.subTest(file="chef-kitchen.js", token=token):
                self.assertIn(token, self.kitchen)
                self.assertIn(token, self.html)
        for token in (".ck-md-h", ".ck-md-list", ".ck-md-n", ".ck-link", ".ck-file",
                      ".ck-station[data-state=done]", ".ck-station[data-state=running]",
                      "ck-pulse"):
            with self.subTest(file="open-kitchen.css", token=token):
                self.assertIn(token, self.kitchen_css)
                self.assertIn(token, self.html)

    def test_mini_app_ticker_aligned(self) -> None:
        for token in ("projectRows", "isTempProject", "f1-badge-work", "f1-badge-temp",
                      "f1-pop-state", "is-dirty"):
            with self.subTest(file="ai-office-mini/chef.js", token=token):
                self.assertIn(token, self.mini_js)
        for token in (".f1-badge-work", ".f1-badge-temp", ".f1-proj.is-dirty",
                      ".f1-proj.is-temp", ".f1-proj-name"):
            with self.subTest(file="ai-office-mini/chef.css", token=token):
                self.assertIn(token, self.mini_css)

    def test_chef_exec_live_markers(self) -> None:
        for token in ("chefExecJobsFromLive", "chefExecForAgent", "chefExecRowState",
                      "pollChefLive", "단건 실행", "/api/live", "execDrives", "openChip"):
            with self.subTest(file="chef-core.js", token=token):
                self.assertIn(token, self.core)
                self.assertIn(token, self.html)
        for token in ("단건 조리 중", "단건 대기", "execMeta", "dataset.exec",
                      "execStale", "갱신 지연"):
            with self.subTest(file="chef-kitchen.js", token=token):
                self.assertIn(token, self.kitchen)
                self.assertIn(token, self.html)
        for token in ("data-exec", "data-state=queued"):
            with self.subTest(file="open-kitchen.css", token=token):
                self.assertIn(token, self.kitchen_css)
                self.assertIn(token, self.html)
        for token in ("liveExecProjectState", "liveExecForAgent", "단건 조리 중",
                      "단건 대기", "live_rev", "live_boot", "liveAt", "liveExecStale",
                      "dataset.proj", "execWait", "갱신 지연"):
            with self.subTest(file="ai-office-mini/chef.js", token=token):
                self.assertIn(token, self.mini_js)
        for token in (".f1-badge-run", ".f1-badge-wait", ".f1-proj.is-running",
                      'data-exec="queued"'):
            with self.subTest(file="ai-office-mini/chef.css", token=token):
                self.assertIn(token, self.mini_css)
        for token in ("live_exec", "live_rev", "live_unchanged", "/api/live"):
            with self.subTest(file="ai-office-mini/app.py", token=token):
                self.assertIn(token, self.mini_app)


@unittest.skipUnless(NODE, "node runtime required for JS syntax/unit tests")
class OfficeUiLiveBoardNodeTests(unittest.TestCase):
    def test_js_files_pass_node_syntax_check(self) -> None:
        for path in (PANEL_JS, CHEF_CORE_JS, CHEF_KITCHEN_JS, MINI_DIR / "chef.js"):
            with self.subTest(file=str(path.name)):
                proc = subprocess.run([NODE, "--check", str(path)], capture_output=True,
                                      text=True, encoding="utf-8", check=False)
                self.assertEqual(proc.returncode, 0, f"{path.name}: {proc.stderr}")

    def test_temp_worktree_classification(self) -> None:
        src = CHEF_CORE_JS.read_text(encoding="utf-8")
        m = re.search(r"const CHEF_TEMP_PATTERNS=\[(.*?)\];", src)
        self.assertIsNotNone(m, "CHEF_TEMP_PATTERNS 를 찾지 못했습니다")
        patterns = m.group(1)
        code = (
            "const pats=[" + patterns + "];\n"
            "const f=n=>pats.some(re=>re.test(String(n||'')));\n"
            "console.log(JSON.stringify({"
            "yes:['kdp-deploy-exec2','wt-stage-a','kdp-stitch-stage-wt','kdp-chef-step2','kdp-chef-review-new'].map(f),"
            "no:['kdp-coloring-studio','antigravity-beginner-polish-1219','muse-warubashi-studio','www-studio','product-review','my-deploy-tools'].map(f)}));"
        )
        out = _run_node(code)
        self.assertEqual(out["yes"], [True, True, True, True, True])
        self.assertEqual(out["no"], [False, False, False, False, False, False])

    def test_markdown_renderer_structures_real_summary(self) -> None:
        kitchen = CHEF_KITCHEN_JS.read_text(encoding="utf-8")
        start = kitchen.index("    /* 인라인 마크다운")
        end = kitchen.index("    /* 출동 결과 —")
        snippet = kitchen[start:end]
        sample = (
            "함수 이름 추출 직원 1명을 배치해 `scripts/chef/delegation.py` 추출을 맡김.\n\n"
            "**1. 2단 대장 규칙 3줄 요약** ([delegation.py](file:///C:/work/delegation.py)\n"
            "1. 승인된 작업표는 바로 진행하고 `av_route_preview.py`로 확인한다.\n"
            "2. 핵심 설계는 대장이 맡고 단위 작업은 직원에게 배정한다.\n"
            "3. `write_scope` 밖 파일은 수정하지 않는다.\n\n"
            "**2. 공용 스킬 확인 및 직원 위임·검수 결과**\n"
            "- 공용 스킬 4종 확인: [avengers](https://example.com/avengers)\n"
            "- 괄호 링크 [위키](https://example.org/A_(B))\n"
            "- 잘린 링크 [보고서](https://example.com/trun\n"
            "- 위임 직원 1명 완료"
        )
        sample_js = json.dumps(sample, ensure_ascii=False)
        code = f"""
const document = {{
  createTextNode: t => ({{ text: String(t) }}),
  createDocumentFragment: () => ({{ frag: true, children: [],
    append(...n) {{ for (const x of n) {{ if (x && x.frag) this.children.push(...x.children); else if (x != null) this.children.push(x); }} }} }}),
  createElement: tag => {{
    const el = {{
      tag, className: '', children: [], _text: '', title: '', href: '', target: '', rel: '',
      append(...n) {{ for (const x of n) {{ if (x && x.frag) this.children.push(...x.children); else if (x != null) this.children.push(x); }} }},
      get textContent() {{ return this._text + this.children.map(c => c.text != null ? c.text : c.textContent).join(''); }},
      set textContent(v) {{ this._text = String(v); this.children = []; }},
    }};
    return el;
  }},
}};
const node = (tag, cls, text) => {{ const el = document.createElement(tag); if (cls) el.className = cls; if (text != null) el.textContent = text; return el; }};
{snippet}
const frag = renderMarkdown({sample_js});
const flat = [];
const walk = (n, depth) => {{ if (n.text != null) return; flat.push({{ tag: n.tag, cls: n.className, text: n.textContent, href: n.href }}); for (const c of n.children || []) walk(c, depth + 1); }};
for (const c of frag.children) walk(c, 0);
const text = frag.children.map(c => c.text != null ? c.text : c.textContent).join('\\n');
console.log(JSON.stringify({{
  count: frag.children.length,
  flat: flat.map(x => [x.tag, x.cls, x.text.slice(0, 60)]),
  rawStars: text.includes('**'),
  h4: flat.filter(x => x.tag === 'h4').map(x => x.text.slice(0, 40)),
  ol: flat.filter(x => x.tag === 'ol').length,
  li: flat.filter(x => x.tag === 'li').length,
  codes: flat.filter(x => x.tag === 'code').map(x => x.text),
  files: flat.filter(x => x.tag === 'span' && x.cls === 'ck-file').map(x => x.text),
  links: flat.filter(x => x.tag === 'a').map(x => [x.text, x.cls, x.href || null]),
  strong: flat.filter(x => x.tag === 'strong').map(x => x.text),
}}));
"""
        out = _run_node(code)
        self.assertFalse(out["rawStars"], "별표 원문이 남아 있습니다")
        self.assertEqual(out["ol"], 1, "번호 목록은 ol 하나로 묶여야 합니다")
        self.assertEqual(out["li"], 7, "번호 3개 + 불릿 4개")
        self.assertTrue(any("2단 대장 규칙 3줄 요약" in h for h in out["h4"]))
        self.assertTrue(any("공용 스킬 확인 및 직원 위임·검수 결과" in h for h in out["h4"]))
        self.assertIn("scripts/chef/delegation.py", out["codes"])
        self.assertIn("av_route_preview.py", out["codes"])
        self.assertIn("write_scope", out["codes"])
        self.assertTrue(any("delegation.py" in f for f in out["files"]), "file:// 링크는 파일 배지로")
        self.assertEqual(out["links"], [["avengers", "ck-link", "https://example.com/avengers"],
                                         ["위키", "ck-link", "https://example.org/A_(B)"]],
                         "괄호까지 온 http(s) 링크만 새 탭 링크 — 700자에서 잘린 주소는 링크로 만들지 않고 균형 괄호는 유지한다")
        self.assertTrue(any("avengers" in s for s in out["strong"]) or out["links"], "링크 렌더링")

    def test_chef_exec_live_helpers(self) -> None:
        src = CHEF_CORE_JS.read_text(encoding="utf-8")
        start_marker = "/* [chef-exec-live] helpers"
        end_marker = "/* [/chef-exec-live] helpers */"
        start = src.index(start_marker)
        end = src.index(end_marker) + len(end_marker)
        snippet = src[start:end]
        code = snippet + """
const data={ok:true,jobs:[
 {job_id:'job_a',kind:'exec',status:'running',topic:'[초짜 운전석] 나머지 마무리\\n\\n본문',project_id:'',
  caller:{id:'muse',name:'MUSE'},agents:[{key:'claude',label:'클로드',status:'running'}],started_at:'2026-12-20T14:25:49+09:00',elapsed:451.0,queue_position:null},
 {job_id:'job_b',kind:'exec',status:'queued',topic:'표지 수정',project_id:'antigravity-beginner',
  caller:{id:'mungchi',name:'뭉치'},agents:[{key:'codex',label:'코덱스',status:'pending'}],started_at:null,elapsed:0,queue_position:2},
 {job_id:'job_c',kind:'run',status:'running',topic:'회의',project_id:'',caller:{name:'뭉치'},agents:[{key:'grok'}]},
 {job_id:'job_d',kind:'exec',status:'done',topic:'끝',project_id:'',caller:{name:'MUSE'},agents:[{key:'gemini'}]},
 {job_id:'job_e',kind:'exec',status:'running',topic:'대기보다 실행 우선',project_id:'',caller:{id:'muse',name:'MUSE'},agents:[{key:'claude'}]}
]};
const projects=[{id:'kdp-coloring-studio',label:'kdp-coloring-studio',dir_name:'kdp-coloring-studio'},{id:'antigravity-beginner',label:'antigravity-beginner',dir_name:'antigravity-beginner'}];
const exec=chefExecJobsFromLive(data);
const byAgent=chefExecForAgent(exec);
console.log(JSON.stringify({ids:exec.map(j=>j.jobId), agentByJob:exec.map(j=>j.agent), callers:exec.map(j=>j.callerName),
  first:exec[0], queued:exec[1],
  claude:byAgent.claude&&byAgent.claude.jobId, codex:byAgent.codex&&byAgent.codex.jobId, grok:byAgent.grok||null,
  defRun:chefExecRowState('kdp-coloring-studio',exec,projects,'kdp-coloring-studio',''),
  otherRun:chefExecRowState('antigravity-beginner',exec,projects,'kdp-coloring-studio',''),
  none:chefExecRowState('muse-warubashi-studio',exec,projects,'kdp-coloring-studio',''),
  queuedOnly:chefExecRowState('antigravity-beginner',[exec[1]],projects,'kdp-coloring-studio','')}));
"""
        out = _run_node(code)
        self.assertEqual(out["ids"], ["job_a", "job_b", "job_e"])
        self.assertEqual(out["agentByJob"], ["claude", "codex", "claude"])
        self.assertEqual(out["callers"], ["MUSE", "뭉치", "MUSE"])
        self.assertEqual(out["first"]["topic"], "[초짜 운전석] 나머지 마무리\n\n본문")
        self.assertEqual(out["first"]["startedAt"], "2026-12-20T14:25:49+09:00")
        self.assertEqual(out["first"]["elapsed"], 451)
        self.assertEqual(out["queued"]["projectId"], "antigravity-beginner")
        self.assertEqual(out["queued"]["queuePosition"], 2)
        self.assertEqual(out["claude"], "job_a")
        self.assertEqual(out["codex"], "job_b")
        self.assertIsNone(out["grok"])
        self.assertEqual(out["defRun"], "run")
        self.assertEqual(out["otherRun"], "wait")
        self.assertEqual(out["none"], "")
        self.assertEqual(out["queuedOnly"], "wait")


if __name__ == "__main__":
    unittest.main()
