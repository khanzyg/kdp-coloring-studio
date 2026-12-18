"""PC 앱 S3 통합 톡방 계약·스키마·라우팅·승계 아카이브 검증."""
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
SCHEMA_JS = UI_DIR / "js" / "office-talk-schema.js"
SUPERSEDE_JS = UI_DIR / "js" / "office-talk-supersede.js"
UNIFIED_JS = UI_DIR / "js" / "chef-unified-talk.js"
CHEF_CORE_JS = UI_DIR / "js" / "chef-core.js"
CHEF_TALKROOM_JS = UI_DIR / "js" / "chef-talkroom.js"
UNIFIED_CSS = UI_DIR / "styles" / "chef-unified-talk.css"

NODE = shutil.which("node")


def _run_node(code: str, env_vars: dict[str, str] | None = None) -> dict:
    proc = subprocess.run(
        [NODE, "-e", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed ({proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return json.loads(proc.stdout)


class OfficeUiUnifiedTalkStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = BUILT_HTML.read_text(encoding="utf-8")

    def test_five_tabs_and_accessibility_markers_present(self) -> None:
        for token in (
            'id="ut-tabs"',
            'role="tablist"',
            "role','tab'",
            "aria-selected",
            "all:'전체'",
            "crew:'4대장'",
            "muse:'말랑이'",
            "user:'내 지시'",
            "approval:'승인대기'",
            "ArrowLeft",
            "ArrowRight",
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.html)

    def test_schema_routing_and_api_contracts_present(self) -> None:
        for token in (
            "office.talk.v1",
            "/api/talk/mailbox",
            "/api/talk/outbox",
            "clientMessageId",
            "/api/chef/talk",
            "office.talk.v1.pending",
            "origin_uid",
            "compositionstart",
            "isComposing",
            "keyCode===229",
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.html)

    def test_supersede_archive_markers_present(self) -> None:
        for token in (
            "tp-arch",
            "승계 완료",
            "SUPERSEDABLE",
            "supersededMap",
            "seriesKey",
            "후속 회차가 마감",
            "후속 회차 ",
            'id="ut-live"',
            'id="ut-pending"',
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.html)

    def test_two_column_layout_and_theme_safety_present(self) -> None:
        css = UNIFIED_CSS.read_text(encoding="utf-8")
        for token in (".ut-cols", ".ut-side", ".ut-main", ".ut-room", ".ut-bubble", ".tp-arch", "--id-muse"):
            with self.subTest(token=token):
                self.assertIn(token, css)
                self.assertIn(token, self.html)
        self.assertNotIn("https://", css)
        self.assertNotIn("http://", css)
        self.assertNotIn("@import", css)


@unittest.skipUnless(NODE, "node runtime required for JS syntax/unit tests")
class OfficeUiUnifiedTalkNodeTests(unittest.TestCase):
    def test_js_files_pass_node_syntax_check(self) -> None:
        for path in (SCHEMA_JS, SUPERSEDE_JS, CHEF_CORE_JS, CHEF_TALKROOM_JS, UNIFIED_JS):
            with self.subTest(file=path.name):
                proc = subprocess.run(
                    [NODE, "--check", str(path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"{path.name}: {proc.stderr}")

    def test_assembled_main_script_parses_cleanly(self) -> None:
        html = BUILT_HTML.read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
        self.assertGreaterEqual(len(scripts), 1)
        main_script = max(scripts, key=len)
        proc = subprocess.run(
            [NODE, "-e", "new Function(require('fs').readFileSync(0,'utf8'));"],
            input=main_script,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"assembled script syntax error: {proc.stderr}")

    def test_schema_normalize_merge_intab_and_route(self) -> None:
        script = f"""
const T = require({json.dumps(str(SCHEMA_JS))});
const base = Date.parse("2026-12-18T03:00:00Z");

// 1. normalize + clockSkew + external trust
const b1 = T.normalize("board", {{
  id: "bm_1", seq: 1, author: {{id: "codex", name: "코덱스"}},
  text: "보드 안건 답변", created_at: "2026-12-18T03:00:00Z", clientMessageId: "k1"
}}, {{topicId: "top_1"}});
const m1 = T.normalize("mailbox", {{
  row: 7, author: "말랑이", text: "우체통 메시지",
  createdAt: new Date(base - 600000).toISOString(),
  ingestedAt: new Date(base).toISOString()
}});
const uLocal = T.normalize("board", {{
  sourceId: "local-k1", clientMessageId: "k1",
  author: {{id: "user", role: "user"}}, text: "보드 안건 답변",
  createdAt: "2026-12-18T03:00:10Z", syncState: "queued_retry"
}}, {{topicId: "top_1"}});
const mEcho = T.normalize("mailbox", {{
  id: "tout_echo", origin_uid: "board:bm_1", idempotency_key: "k1",
  author: {{id: "user", role: "user"}}, text: "보드 안건 답변",
  created_at: "2026-12-18T03:00:05Z", syncState: "queued_retry"
}});
const ap = T.normalize("chef", {{
  event_id: "approval-ap_1", job_id: "job_aaaaaaaaaaaa", kind: "approval",
  status: "pending", author: "chef", text: "배포 승인 요청",
  at: "2026-12-18T03:01:00Z", approval_id: "ap_1"
}});
const merged = T.merge([uLocal, mEcho, b1, m1, ap]);

// 2. route matrix
const routes = {{
  mallang: T.route("@말랑 확인해줘", null, null),
  mallangi: T.route("@말랑이 확인해줘", null, null),
  muse: T.route("@muse check", null, null),
  crew: T.route("@4대장 논의", null, null),
  codex: T.route("@코덱스 패치", null, null),
  claude: T.route("@클로드 검토", null, null),
  gemini: T.route("@제미나이 스타일", null, null),
  grok: T.route("@그록 의견", null, null),
  chef: T.route("@셰프 작업 상태", null, null),
  both: T.route("@말랑 @4대장 동시 전달", null, null),
  unknown: T.route("@홍길동 누구야", null, null),
  bareAt: T.route("안녕 @ ", null, null),
  defaultBoard: T.route("태그 없는 일반 글", null, null),
  replyExec: T.route("@말랑 무시", {{source: "exec", threadKey: "exec:job_1"}}, null),
  replyMailbox: T.route("@4대장 무시", {{source: "mailbox", threadKey: "mailbox:main"}}, null),
  explicitChoice: T.route("@말랑 무시", null, "chef")
}};

// 3. inTab counts
const tabs = {{
  all: merged.filter(r => T.inTab(r, "all")).length,
  crew: merged.filter(r => T.inTab(r, "crew")).length,
  muse: merged.filter(r => T.inTab(r, "muse")).length,
  user: merged.filter(r => T.inTab(r, "user")).length,
  approval: merged.filter(r => T.inTab(r, "approval")).length
}};

console.log(JSON.stringify({{
  schemaVersion: T.schemaVersion,
  m1Trusted: m1.trusted,
  m1Role: m1.author.role,
  m1Skew: m1.clockSkew,
  m1TimeLabel: m1.timeLabel,
  mergedIds: merged.map(r => r.id),
  b1SyncState: merged.find(r => r.id === "board:bm_1")?.syncState,
  routes,
  tabs
}}));
"""
        out = _run_node(script)
        self.assertEqual(out["schemaVersion"], "office.talk.v1")
        self.assertFalse(out["m1Trusted"])
        self.assertEqual(out["m1Role"], "muse")
        self.assertTrue(out["m1Skew"])
        self.assertEqual(out["m1TimeLabel"], "시각 불일치")
        # uLocal & mEcho must collapse into board:bm_1 (synced preferred)
        self.assertEqual(out["mergedIds"], ["board:bm_1", "mailbox:7", "chef:approval-ap_1"])
        self.assertEqual(out["b1SyncState"], "synced")
        self.assertEqual(
            out["routes"],
            {
                "mallang": "mailbox",
                "mallangi": "mailbox",
                "muse": "mailbox",
                "crew": "board",
                "codex": "board",
                "claude": "board",
                "gemini": "board",
                "grok": "board",
                "chef": "chef",
                "both": "both",
                "unknown": None,
                "bareAt": None,
                "defaultBoard": "board",
                "replyExec": "chef",
                "replyMailbox": "mailbox",
                "explicitChoice": "chef",
            },
        )
        self.assertEqual(out["tabs"], {"all": 3, "crew": 2, "muse": 1, "user": 0, "approval": 1})

    def test_supersede_archive_p1_p2_fixture_and_approval_demote(self) -> None:
        script = f"""
const T = require({json.dumps(str(SCHEMA_JS))});
const A = require({json.dumps(str(SUPERSEDE_JS))});

// 실제 브리지 18건 형태(최신순): P1/P2 옛 needs_human·failed·stalled 회차 + 진행/활성 회차 혼합
const jobs = [
  {{job_id: "job_200000000018", title: "PC앱 통합 톡방 S3 이어달리기", goal: "job_200000000017 승계 완성", status: "running", created_at: "2026-12-18T03:40:00Z"}},
  {{job_id: "job_200000000017", title: "PC앱 통합 톡방 S3", goal: "S3 구현", status: "needs_human", created_at: "2026-12-18T03:10:00Z"}},
  {{job_id: "job_200000000016", title: "PC앱 통합 톡방 S2 마무리 2차", goal: "job_200000000015 마무리", status: "done", created_at: "2026-12-18T02:30:00Z"}},
  {{job_id: "job_200000000015", title: "PC앱 통합 톡방 S2 1차", goal: "뷰 탭 추가", status: "needs_human", created_at: "2026-12-18T02:00:00Z"}},
  {{job_id: "job_200000000014", title: "PC앱 통합 톡방 S1 재시도", goal: "서버 API", status: "done", created_at: "2026-12-18T01:40:00Z"}},
  {{job_id: "job_200000000013", title: "PC앱 통합 톡방 S1", goal: "서버 API 초안", status: "failed", created_at: "2026-12-18T01:10:00Z"}},
  {{job_id: "job_200000000012", title: "P2-S9 폰 통합 톡방 마무리", goal: "job_200000000011 이어달리기", status: "done", created_at: "2026-12-17T22:00:00Z"}},
  {{job_id: "job_200000000011", title: "P2-S9 폰 통합 톡방 2차", goal: "job_200000000010 재개", status: "stalled", created_at: "2026-12-17T21:00:00Z"}},
  {{job_id: "job_200000000010", title: "P2-S9 폰 통합 톡방 1차", goal: "초기 구현", status: "needs_human", created_at: "2026-12-17T20:00:00Z"}},
  {{job_id: "job_200000000009", title: "P2-S8 승계 아카이브", goal: "승계 접기", status: "done", created_at: "2026-12-17T18:00:00Z"}},
  {{job_id: "job_200000000008", title: "P1-S3 토큰 체계 정리 2차", goal: "토큰 마무리", status: "done", created_at: "2026-12-17T15:00:00Z"}},
  {{job_id: "job_200000000007", title: "P1-S3 토큰 체계 정리 1차", goal: "토큰 초안", status: "timeout", created_at: "2026-12-17T14:00:00Z"}},
  {{job_id: "job_200000000006", title: "P1-S1 레이아웃 감사 재개", goal: "감사 완료", status: "done", created_at: "2026-12-17T12:00:00Z"}},
  {{job_id: "job_200000000005", title: "P1-S1 레이아웃 감사", goal: "1차 감사", status: "expired", created_at: "2026-12-17T11:00:00Z"}},
  {{job_id: "job_200000000004", title: "실제 승인 대기 작업", goal: "승인 필요", status: "approval_pending", approval_id: "ap_live", created_at: "2026-12-18T03:45:00Z"}},
  {{job_id: "job_200000000003", title: "해결 안 된 독립 오류", goal: "후속 없음", status: "needs_human", created_at: "2026-12-18T03:00:00Z"}},
  {{job_id: "job_200000000002", title: "짧은 2차", goal: "3자 미만 접두", status: "done", created_at: "2026-12-17T10:30:00Z"}},
  {{job_id: "job_200000000001", title: "짧은 1차", goal: "3자 미만 접두", status: "failed", created_at: "2026-12-17T10:00:00Z"}}
];

const map = A.supersededMap(jobs);

// exec + chef rows including a stale pending approval on a superseded job
const execRows = jobs.map(j => T.normalize("exec", {{
  ...j, author: "chef",
  kind: j.status === "approval_pending" ? "approval" : "status",
  status: j.status === "approval_pending" ? "pending" : j.status
}}));
const staleChefApproval = T.normalize("chef", {{
  event_id: "approval-ap_stale", job_id: "job_200000000015",
  kind: "approval", status: "pending", author: "chef",
  text: "옛 승계 회차 승인 요청", at: "2026-12-18T02:05:00Z", approval_id: "ap_stale"
}});
const liveChefApproval = T.normalize("chef", {{
  event_id: "approval-ap_live_detail", job_id: "job_200000000004",
  kind: "approval", status: "pending", author: "chef",
  text: "실제 대기 승인", at: "2026-12-18T03:46:00Z", approval_id: "ap_live_detail"
}});

const demoted = A.demote(T.merge([...execRows, staleChefApproval, liveChefApproval]), map);
const pendingApprovals = demoted.filter(r => T.inTab(r, "approval"));
const supersededRows = demoted.filter(r => r.status === "superseded");

console.log(JSON.stringify({{
  seriesKeySamples: {{
    s2: A.seriesKey("PC앱 통합 톡방 S2 마무리 2차"),
    short: A.seriesKey("짧은 1차")
  }},
  map,
  pendingApprovalIds: pendingApprovals.map(r => r.id),
  supersededCount: supersededRows.length,
  staleDemoted: demoted.find(r => r.id === "chef:approval-ap_stale")
}}));
"""
        out = _run_node(script)
        self.assertEqual(out["seriesKeySamples"]["s2"], "pc앱 통합 톡방 s2")
        self.assertEqual(out["seriesKeySamples"]["short"], "")
        self.assertEqual(
            out["map"],
            {
                "job_200000000015": "job_200000000016",
                "job_200000000013": "job_200000000014",
                "job_200000000011": "job_200000000012",
                "job_200000000010": "job_200000000012",
                "job_200000000007": "job_200000000008",
                "job_200000000005": "job_200000000006",
            },
        )
        # Running heir (job_18) does NOT fold job_17 yet; short title (job_01) & independent job_03 stay live
        self.assertNotIn("job_200000000017", out["map"])
        self.assertNotIn("job_200000000003", out["map"])
        self.assertNotIn("job_200000000001", out["map"])
        # Stale approval on superseded job_15 MUST NOT appear in approval tab
        self.assertNotIn("chef:approval-ap_stale", out["pendingApprovalIds"])
        self.assertEqual(
            out["pendingApprovalIds"],
            ["exec:job_200000000004", "chef:approval-ap_live_detail"],
        )
        self.assertEqual(out["staleDemoted"]["status"], "superseded")
        self.assertEqual(out["staleDemoted"]["supersededBy"], "job_200000000016")

    def test_r3_1_to_r3_6_regressions(self) -> None:
        script = f"""
const fs = require("fs");
const vm = require("vm");
const T = require({json.dumps(str(SCHEMA_JS))});
const A = require({json.dumps(str(SUPERSEDE_JS))});
const unifiedSrc = fs.readFileSync({json.dumps(str(UNIFIED_JS))}, "utf8");
const talkroomSrc = fs.readFileSync({json.dumps(str(CHEF_TALKROOM_JS))}, "utf8");

function makeEl(tag = "div") {{
  const el = {{
    tagName: tag.toUpperCase(),
    id: "",
    className: "",
    textContent: "",
    value: "",
    hidden: false,
    disabled: false,
    open: false,
    tabIndex: 0,
    scrollHeight: 200,
    clientHeight: 200,
    scrollTop: 0,
    selectionStart: 0,
    selectionEnd: 0,
    dataset: {{}},
    style: {{}},
    attrs: {{}},
    children: [],
    listeners: {{}},
    classList: {{
      _set: new Set(),
      add(...xs) {{ xs.forEach(x => this._set.add(x)); }},
      has(x) {{ return this._set.has(x); }}
    }},
    get firstElementChild() {{ return this.children[0] || null; }},
    append(...nodes) {{
      for (const n of nodes) {{
        if (typeof n === "string") this.textContent += n;
        else if (n) {{ n.parentElement = this; this.children.push(n); }}
      }}
    }},
    unshift(n) {{ if (n) {{ n.parentElement = this; this.children.unshift(n); }} }},
    replaceChildren(...nodes) {{ this.children = []; this.append(...nodes); }},
    add(opt) {{ this.children.push(opt); }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return this.attrs[k] ?? null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener(type, fn) {{ (this.listeners[type] ||= []).push(fn); }},
    dispatchEvent(ev) {{ for (const fn of (this.listeners[ev.type] || [])) fn(ev); }},
    click() {{ this.dispatchEvent({{type: "click", currentTarget: this, preventDefault(){{}}, stopPropagation(){{}}}}); }},
    focus() {{}},
    remove() {{}},
    getBoundingClientRect() {{ return el._rect || {{width: 1416, height: 776}}; }},
    querySelectorAll(sel) {{
      const out = [];
      const walk = node => {{
        for (const c of node.children || []) {{
          if ((sel.startsWith(".") && String(c.className || "").split(/\\s+/).includes(sel.slice(1))) ||
              (sel === "button" && c.tagName === "BUTTON") ||
              (sel === "details.tp-arch" && c.tagName === "DETAILS" && String(c.className).includes("tp-arch"))) {{
            out.push(c);
          }}
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }}
  }};
  return el;
}}

function makeHarness(fetchImpl) {{
  const els = new Map();
  const ids = [
    "app", "chef-panel", "tp-thread", "tp-empty", "tp-status", "tp-back", "tp-input",
    "ut-threads", "ut-live", "ut-unread", "ut-pending", "ut-tabs", "ut-topic",
    "ut-notice", "ut-feed", "ut-target", "ut-cancel", "ut-newjob", "ut-choices",
    "ut-mentions", "ut-input", "ut-send", "ut-unified"
  ];
  for (const id of ids) {{
    const el = makeEl(id === "ut-topic" ? "select" : id === "ut-input" ? "textarea" : "div");
    el.id = id;
    els.set("#" + id, el);
  }}
  els.get("#app").dataset.chefView = "talk";
  els.get("#tp-thread").hidden = true;
  els.get("#ut-choices").hidden = true;
  els.get("#ut-notice").hidden = true;
  const winListeners = {{}}, docListeners = {{}};
  const storage = new Map();
  let uuidSeq = 0;

  const ctx = {{
    console, setTimeout, clearTimeout, Date, Math, JSON, Map, Set, Array, Object, RegExp, Error, Promise,
    URLSearchParams, encodeURIComponent, AbortController, AbortSignal,
    Option: function(text, value) {{ const o = makeEl("option"); o.textContent = text; o.value = value; return o; }},
    ResizeObserver: class {{ observe() {{}} disconnect() {{}} }},
    localStorage: {{
      getItem: k => storage.has(k) ? storage.get(k) : null,
      setItem: (k, v) => storage.set(k, String(v)),
      removeItem: k => storage.delete(k)
    }},
    document: {{
      hidden: false,
      createElement: tag => makeEl(tag),
      addEventListener: (t, fn) => (docListeners[t] ||= []).push(fn),
      dispatchEvent: ev => (docListeners[ev.type] || []).forEach(fn => fn(ev))
    }},
    window: {{
      OfficeTalk: T,
      OfficeTalkArchive: A,
      addEventListener: (t, fn) => (winListeners[t] ||= []).push(fn),
      dispatchEvent: ev => (winListeners[ev.type] || []).forEach(fn => fn(ev))
    }},
    $: (sel, root) => root ? root.querySelector(sel) : els.get(sel) || null,
    $$: (sel, root) => root ? root.querySelectorAll(sel) : [],
    CFG: {{local: true}},
    authBlocked: false,
    authHeaders: () => ({{}}),
    showTokenGate: () => {{}},
    toast: () => {{}},
    clip: (s, n) => String(s || "").slice(0, n),
    state: {{chef: {{mode: "chef", view: "talk", jobId: "", threadId: null, jobs: [], health: {{enabled: true, boot_id: "b1"}}}}}},
    tpLabels: {{pending: "대기", granted: "승인", rejected: "거절", expired: "만료", done: "완료", running: "진행 중", needs_human: "확인 필요"}},
    tpLine: s => String(s || "").replace(/\\s+/g, " ").trim(),
    tpJob: id => ctx.state.chef.jobs.find(j => j.job_id === id),
    tpLastRead: () => null,
    tpNewer: () => true,
    tpUuid: () => "uuid-" + (++uuidSeq),
    tpNode: (tag, cls, text) => {{
      const n = makeEl(tag);
      if (cls) n.className = cls;
      if (text != null) n.textContent = text;
      return n;
    }},
    tpChip: st => {{ const n = makeEl("span"); n.className = "tp-chip"; n.dataset.status = st || ""; n.textContent = ctx.tpLabels[st] || st; return n; }},
    tpCard: t => {{
      const c = makeEl("button");
      c.className = "tp-card";
      c.dataset.jobId = t.job_id;
      c.append(ctx.tpChip(t.status));
      return c;
    }},
    fetch: fetchImpl
  }};
  vm.createContext(ctx);
  vm.runInContext(unifiedSrc + "\\nthis.__ut = {{ut, utBuildDetail, utJobChanged, utRender, utSubmit, utDrain, utDestination, utCheck, utStop, utVisible, utSetThreads}};", ctx);
  return {{ctx, els, winListeners, docListeners}};
}}

(async () => {{
  // --- R3-1: decided approval (granted/rejected) must NOT stay pending ---
  const h1 = makeHarness(async () => ({{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true}})}}));
  const {{utBuildDetail, utRender, ut: ut1}} = h1.ctx.__ut;
  h1.ctx.state.chef.jobId = "job_done00000001";
  ut1.jobsRaw = [{{job_id: "job_done00000001", title: "완료 작업", status: "done", created_at: 1780000000}}];
  ut1.parts.detail = utBuildDetail(
    {{messages: [
      {{event_id: "evt-1", job_id: "job_done00000001", kind: "approval", approval_id: "ap1", status: "pending", at: 1780000010, text: "결재 요청"}},
      {{event_id: "evt-2", job_id: "job_done00000001", kind: "approval", approval_id: "ap1", status: "granted", at: 1780000020, text: "결재 승인"}},
      {{event_id: "evt-3", job_id: "job_done00000001", kind: "approval", approval_id: "ap2", status: "pending", at: 1780000030, text: "이력만 pending"}}
    ]}},
    {{events: [
      {{event_id: "evt-1", job_id: "job_done00000001", event_type: "approval.pending", server_time: 1780000010, payload: {{approval_id: "ap1", status: "pending"}}}}
    ]}},
    {{job: {{job_id: "job_done00000001", status: "done"}}, approvals: [
      {{approval_id: "ap1", status: "granted", summary: "승인 완료", created_at: 1780000010, decided_at: 1780000020}},
      {{approval_id: "ap2", status: "granted", summary: "상태 우선 승인", created_at: 1780000030, decided_at: 1780000040}}
    ]}},
    "job_done00000001"
  );
  utRender(true);
  const r3_1_doneCount = ut1.counts.approval;
  const r3_1_pendingText = h1.els.get("#ut-pending").textContent;
  // Also verify genuinely pending approval still counts as 1
  ut1.parts.detail = utBuildDetail(
    {{messages: [{{event_id: "evt-4", job_id: "job_done00000001", kind: "approval", approval_id: "ap3", status: "pending", at: 1780000050, text: "대기중"}}]}},
    {{events: []}},
    {{approvals: [{{approval_id: "ap3", status: "pending", summary: "실제 대기", created_at: 1780000050}}]}},
    "job_done00000001"
  );
  utRender(true);
  const r3_1_liveCount = ut1.counts.approval;

  // --- R3-2: job switch race cancels stale detail and keeps @셰프 target aligned ---
  let releaseJob9 = null;
  let job9Aborted = false;
  const h2 = makeHarness((url, opts) => {{
    if (url.includes("job_000000000009")) {{
      if (opts?.signal) opts.signal.addEventListener("abort", () => {{ job9Aborted = true; }});
      return new Promise(resolve => {{
        const prev = releaseJob9;
        releaseJob9 = () => {{
          if (prev) prev();
          resolve({{
            ok: true, status: 200, headers: new Map(),
            json: async () => url.includes("/talk") ? {{ok: true, messages: [{{event_id: "evt-9", job_id: "job_000000000009", kind: "agent", author: "chef", text: "상세 job_000000000009", at: 1780000009}}]}}
              : url.includes("/events") ? {{ok: true, events: []}}
              : {{ok: true, job: {{job_id: "job_000000000009", status: "done"}}, approvals: []}}
          }});
        }};
      }});
    }}
    if (url.includes("job_000000000008")) {{
      return Promise.resolve({{
        ok: true, status: 200, headers: new Map(),
        json: async () => url.includes("/talk") ? {{ok: true, messages: [{{event_id: "evt-8", job_id: "job_000000000008", kind: "agent", author: "chef", text: "상세 job_000000000008", at: 1780000008}}]}}
          : url.includes("/events") ? {{ok: true, events: []}}
          : {{ok: true, job: {{job_id: "job_000000000008", status: "running"}}, approvals: []}}
      }});
    }}
    return Promise.resolve({{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, jobs: [], threads: [], topics: [], rows: [], items: []}})}});
  }});
  const {{ut: ut2, utJobChanged, utDestination, utStop: utStop2}} = h2.ctx.__ut;
  ut2.active = true;
  h2.ctx.state.chef.jobId = "job_000000000009";
  utJobChanged("job_000000000009");
  await new Promise(r => setTimeout(r, 10));
  // Switch to job 8 while job 9 is still in flight
  h2.ctx.state.chef.jobId = "job_000000000008";
  utJobChanged("job_000000000008");
  await new Promise(r => setTimeout(r, 20));
  // Now resolve delayed job 9 even though signal was aborted
  if (releaseJob9) releaseJob9();
  await new Promise(r => setTimeout(r, 20));
  h2.els.get("#ut-input").value = "@셰프 상태 확인";
  const r3_2_detailTexts = ut2.parts.detail.map(r => r.text);
  const r3_2_dest = utDestination();
  utStop2();

  // --- R3-3: local PC author id="pc" stays in user tab after refetch ---
  const pcRow = T.normalize("board", {{
    id: "bm_pc1", seq: 1, author: {{id: "pc", name: "PC 사무실"}},
    text: "@4대장 PC확인", created_at: "2026-12-18T03:00:00Z"
  }}, {{topicId: "top_1"}});
  const spoofPc = T.normalize("board", {{
    id: "bm_spoof", seq: 2, author: {{id: "pc", name: "외부위장"}},
    caller_trusted: false, text: "spoof", created_at: "2026-12-18T03:00:05Z"
  }}, {{topicId: "top_1"}});
  const h3 = makeHarness(async url => {{
    if (url.startsWith("/api/board?status=open")) {{
      return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, topics: [{{id: "top_1", title: "안건", status: "open", updated_at: "2026-12-18T03:00:00Z"}}]}})}};
    }}
    if (url.startsWith("/api/board/top_1")) {{
      return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, topic: {{id: "top_1", messages: [
        {{id: "bm_pc1", seq: 1, author: {{id: "pc", name: "PC 사무실", icon: "🖥️"}}, text: "@4대장 PC확인", created_at: "2026-12-18T03:00:00Z"}}
      ]}}}})}};
    }}
    return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, jobs: [], threads: [], rows: [], items: []}})}};
  }});
  h3.ctx.__ut.ut.active = true;
  await h3.ctx.__ut.ut.channels.get("board").poll(true);
  const r3_3_userCount = h3.ctx.__ut.ut.counts.user;
  h3.ctx.__ut.utStop();

  // --- R3-4: superseded jobs & their approvals excluded from all/crew tab counts (review.json exact fixture) ---
  const raw9 = [
    [9, "현재 작업", "done"],
    [8, "진행 검증 2차", "running"],
    [7, "진행 검증 1차", "needs_human"],
    [6, "완료 job_000000000005", "done"],
    [5, "옛 실패", "failed"],
    [4, "별개 제목", "done", "job_000000000003"],
    [3, "고립 실패", "failed"],
    [2, "회차 검증 마무리 2차", "done"],
    [1, "회차 검증 1차", "needs_human"]
  ].map(([n, title, status, goal]) => ({{
    job_id: "job_" + String(n).padStart(12, "0"),
    title, status, ...(goal ? {{goal}} : {{}}),
    created_at: 1780000000 + n - 1
  }}));
  const map9 = A.supersededMap(raw9);
  const exec9 = raw9.map(j => T.normalize("exec", {{...j, author: "chef", kind: "status"}}));
  const ap1 = T.normalize("chef", {{event_id: "a1", job_id: "job_000000000001", kind: "approval", status: "pending", author: "chef", text: "과거승인", at: 1780000040}});
  const ap7 = T.normalize("chef", {{event_id: "a7", job_id: "job_000000000007", kind: "approval", status: "pending", author: "chef", text: "활성승인", at: 1780000040}});
  const demoted9 = A.demote(T.merge([...exec9, ap1, ap7]), map9);
  const r3_4_nodeCounts = ["all", "crew", "muse", "user", "approval"].map(tab => demoted9.filter(r => T.inTab(r, tab)).length);

  // Also test browser-like utRender with 9 jobs + 1 board msg -> expect all=7, crew=7, archive details=3
  const h4 = makeHarness(async () => ({{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true}})}}));
  h4.ctx.__ut.ut.jobsRaw = raw9;
  h4.ctx.__ut.ut.threads = raw9.map(j => ({{job_id: j.job_id, title: j.title, status: j.status, unread: 1, last_activity_at: j.created_at}}));
  h4.ctx.__ut.ut.parts.board = [T.normalize("board", {{id: "bm_1", author: {{id: "codex"}}, text: "보드 1건", created_at: 1780000050}}, {{topicId: "top_1"}})];
  h4.ctx.__ut.utRender(true);
  const archDetails = h4.els.get("#ut-threads").querySelector("details.tp-arch");
  const r3_4_ui = {{
    all: h4.ctx.__ut.ut.counts.all,
    crew: h4.ctx.__ut.ut.counts.crew,
    archCount: archDetails ? archDetails.querySelectorAll(".tp-card").length : 0
  }};

  // --- R3-5: both route board ok + outbox 503 keeps manual retry button after board refetch ---
  let boardPosts = 0, outboxPosts = 0, savedBoardMsg = null;
  const h5 = makeHarness(async (url, opts) => {{
    if (url === "/api/board/top_1/messages" && opts?.method === "POST") {{
      boardPosts++;
      const body = JSON.parse(opts.body);
      savedBoardMsg = {{id: "m2", seq: 2, author: {{id: "pc", name: "PC 사무실"}}, text: body.text, created_at: "2026-12-18T03:00:00Z", clientMessageId: body.clientMessageId}};
      return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, message: savedBoardMsg}})}};
    }}
    if (url === "/api/talk/outbox" && opts?.method === "POST") {{
      outboxPosts++;
      if (outboxPosts === 1) {{
        return {{ok: false, status: 503, headers: new Map(), json: async () => ({{ok: false, error: "unavailable", message: "우체통 일시 오류"}})}};
      }}
      const body = JSON.parse(opts.body);
      return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, item: {{id: "tout_2", origin_uid: body.origin_uid, idempotency_key: body.idempotency_key, text: body.text, created_at: "2026-12-18T03:00:01Z"}}}})}};
    }}
    if (url === "/api/board?status=open") {{
      return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, topics: [{{id: "top_1", title: "안건", status: "open", updated_at: "2026-12-18T03:00:00Z"}}]}})}};
    }}
    if (url === "/api/board/top_1") {{
      return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, topic: {{id: "top_1", messages: savedBoardMsg ? [savedBoardMsg] : []}}}})}};
    }}
    return {{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true, jobs: [], threads: [], rows: [], items: []}})}};
  }});
  const {{ut: ut5, utSubmit, utStop: utStop5}} = h5.ctx.__ut;
  ut5.active = true;
  ut5.topic = "top_1";
  h5.els.get("#ut-input").value = "@말랑 @4대장 동시 확인";
  utSubmit();
  await new Promise(r => setTimeout(r, 30));
  // Simulate board refetch returning synced board:m2 while outbox is still failed in queue
  await ut5.channels.get("board").poll(true);
  const feedBtnsBefore = h5.els.get("#ut-feed").querySelectorAll("button").filter(b => b.textContent === "다시 보내기");
  const r3_5_retryBefore = feedBtnsBefore.length;
  const r3_5_warnBefore = h5.els.get("#ut-feed").querySelectorAll(".ut-warn").map(w => w.textContent);
  // Click manual retry button
  feedBtnsBefore[0].click();
  await new Promise(r => setTimeout(r, 40));
  const feedBtnsAfter = h5.els.get("#ut-feed").querySelectorAll("button").filter(b => b.textContent === "다시 보내기");
  const r3_5 = {{
    retryBefore: r3_5_retryBefore,
    warnBefore: r3_5_warnBefore,
    retryAfter: feedBtnsAfter.length,
    boardPosts,
    outboxPosts,
    queueLeft: ut5.queue.length
  }};
  utStop5();

  // --- R3-6: kitchen view suppresses legacy /api/chef/talk/threads and resumes on return to talk ---
  const fetchedUrls = [];
  const h6 = makeHarness(async () => ({{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true}})}}));
  h6.els.get("#tp-input").parentElement = makeEl("div");
  const tpCtx = {{
    ...h6.ctx,
    $: sel => h6.els.get(sel) || (h6.els.set(sel, makeEl("div")), h6.els.get(sel)),
    $$: () => [],
    META: {{}},
    AGENT_KEYS: [],
    chefGet: async url => {{ fetchedUrls.push(url); return {{ok: true, threads: [{{job_id: "job_1", title: "작업", status: "running"}}], messages: []}}; }},
    chefPost: async () => ({{ok: true}}),
    selectChefJob: async () => {{}},
    refreshChefState: async () => {{}},
    wireChefQuick: () => {{}},
    utSetThreads: ts => ts.length,
    utSyncPane: () => {{}},
    utIsSuperseded: () => false
  }};
  vm.createContext(tpCtx);
  vm.runInContext(talkroomSrc + "\\nthis.__tp = {{tp, tpPanelVisible, tpSyncVisibility, renderTalkroom, tpLoad}};", tpCtx);
  // Switch to kitchen view (panel hidden / 0x0 rect)
  h6.els.get("#app").dataset.chefView = "kitchen";
  tpCtx.state.chef.view = "kitchen";
  h6.els.get("#chef-panel")._rect = {{width: 0, height: 0}};
  tpCtx.__tp.renderTalkroom(null);
  await tpCtx.__tp.tpLoad(tpCtx.__tp.tp.view);
  const r3_6_inKitchen = fetchedUrls.filter(u => u.includes("/api/chef/talk/threads")).length;
  // Return to talk view -> must refresh immediately
  h6.els.get("#app").dataset.chefView = "talk";
  tpCtx.state.chef.view = "talk";
  h6.els.get("#chef-panel")._rect = {{width: 1416, height: 776}};
  tpCtx.__tp.tpSyncVisibility();
  await new Promise(r => setTimeout(r, 20));
  const r3_6_afterReturn = fetchedUrls.filter(u => u.includes("/api/chef/talk/threads")).length;

  console.log(JSON.stringify({{
    r3_1: {{doneCount: r3_1_doneCount, pendingText: r3_1_pendingText, liveCount: r3_1_liveCount}},
    r3_2: {{job9Aborted, detailTexts: r3_2_detailTexts, dest: r3_2_dest}},
    r3_3: {{pcRole: pcRow.author.role, pcInUser: T.inTab(pcRow, "user"), spoofRole: spoofPc.author.role, uiUserCount: r3_3_userCount}},
    r3_4: {{nodeCounts: r3_4_nodeCounts, ui: r3_4_ui}},
    r3_5,
    r3_6: {{inKitchen: r3_6_inKitchen, afterReturn: r3_6_afterReturn}}
  }}));
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
        out = _run_node(script)
        # R3-1
        self.assertEqual(out["r3_1"]["doneCount"], 0)
        self.assertEqual(out["r3_1"]["pendingText"], "승인대기 0")
        self.assertEqual(out["r3_1"]["liveCount"], 1)
        # R3-2
        self.assertTrue(out["r3_2"]["job9Aborted"])
        self.assertEqual(out["r3_2"]["detailTexts"], ["상세 job_000000000008"])
        self.assertEqual(out["r3_2"]["dest"], {"route": "chef", "id": "job_000000000008"})
        # R3-3
        self.assertEqual(out["r3_3"]["pcRole"], "user")
        self.assertTrue(out["r3_3"]["pcInUser"])
        self.assertEqual(out["r3_3"]["spoofRole"], "agent")
        self.assertEqual(out["r3_3"]["uiUserCount"], 1)
        # R3-4
        self.assertEqual(out["r3_4"]["nodeCounts"], [7, 7, 0, 0, 1])
        self.assertEqual(out["r3_4"]["ui"], {"all": 7, "crew": 7, "archCount": 3})
        # R3-5
        self.assertEqual(out["r3_5"]["retryBefore"], 1)
        self.assertIn("우체통 전송 실패", out["r3_5"]["warnBefore"])
        self.assertEqual(out["r3_5"]["retryAfter"], 0)
        self.assertEqual(out["r3_5"]["boardPosts"], 1)
        self.assertEqual(out["r3_5"]["outboxPosts"], 2)
        self.assertEqual(out["r3_5"]["queueLeft"], 0)
        # R3-6
        self.assertEqual(out["r3_6"]["inKitchen"], 0)
        self.assertEqual(out["r3_6"]["afterReturn"], 1)


if __name__ == "__main__":
    unittest.main()
