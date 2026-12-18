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
            "familyKey",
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

    def test_supersede_shared_ref_and_family_prefix_edges(self) -> None:
        script = f"""
const T = require({json.dumps(str(SCHEMA_JS))});
const A = require({json.dumps(str(SUPERSEDE_JS))});

// 1. familyKey 단위 검증
const familySamples = {{
  pcS3: A.familyKey("PC앱 S3 통합 톡방 5탭·office.talk.v1·라우팅 + 승계 아카이브 (클로드 구현·제미나이 검수)"),
  pcS3Punct: A.familyKey("[PC앱] S3—수정: 이어달리기"),
  uiuxP1: A.familyKey("UIUX P1(계약·복구) — 3D복구"),
  uiuxP2: A.familyKey("UIUX P2 — 2.5D 입체방(S6)"),
  pcUnified: A.familyKey("PC앱 통합 톡방 이어달리기 — 승계"),
  p1s1: A.familyKey("P1-S1 레이아웃 감사"),
  singleWord: A.familyKey("단일어"),
  tooShort2: A.familyKey("가 나 테스트"),
  tooShort3: A.familyKey("가 나다 테스트")
}};

// 2. 간선 ① 공통 선행 참조 단독 검증(제목·가족 접두가 전혀 다르고 직접 언급도 없음)
const sharedRefJobs = [
  {{job_id: "job_bbbbbbbb0004", title: "후속 확인 필요", goal: "job_aaaaaaaa0001 언급", status: "needs_human", created_at: "2026-12-18T04:10:00Z"}},
  {{job_id: "job_bbbbbbbb0003", title: "최종 마감 작업", goal: "job_aaaaaaaa0001 기반 수정", status: "done", created_at: "2026-12-18T04:05:00Z"}},
  {{job_id: "job_bbbbbbbb0002", title: "중간 검토 실패", goal: "선행 job_aaaaaaaa0001 승계", status: "needs_human", created_at: "2026-12-18T04:00:00Z"}},
  {{job_id: "job_bbbbbbbb0001", title: "초기 진행 중 분기", goal: "job_cccccccc0001 승계", status: "running", created_at: "2026-12-18T04:06:00Z"}},
  {{job_id: "job_bbbbbbbb0000", title: "미완료 선행 분기", goal: "job_cccccccc0001 승계", status: "failed", created_at: "2026-12-18T04:01:00Z"}}
];
const sharedRefMap = A.supersededMap(sharedRefJobs);

// 3. 간선 ② 가족 접두 + 다른 가족 격리 검증(공통 참조·직접 참조 없음)
const isolationJobs = [
  {{job_id: "job_dddddddd0006", title: "PC앱 S3 수정 이어달리기 — 완료", goal: "", status: "done", created_at: "2026-12-18T05:30:00Z"}},
  {{job_id: "job_dddddddd0005", title: "PC앱 통합 톡방 탭 분리", goal: "", status: "needs_human", created_at: "2026-12-18T05:20:00Z"}},
  {{job_id: "job_dddddddd0004", title: "PC앱 S3 초기 시도", goal: "", status: "failed", created_at: "2026-12-18T05:15:00Z"}},
  {{job_id: "job_dddddddd0003", title: "UIUX P2 이어달리기 2차", goal: "", status: "done", created_at: "2026-12-18T05:10:00Z"}},
  {{job_id: "job_dddddddd0002", title: "UIUX P1 마무리 5차", goal: "", status: "needs_human", created_at: "2026-12-18T05:05:00Z"}},
  {{job_id: "job_dddddddd0001", title: "터널 1→2→3 우선순위 고정", goal: "", status: "needs_human", created_at: "2026-12-18T05:00:00Z"}}
];
const isolationMap = A.supersededMap(isolationJobs);

// 4. 실서버 22건 동일 형태(2026-12-18 13:40 KST, 최신순)
const live22 = [
  {{job_id: "job_22b058f4971f", status: "done", created_at: "2026-12-18T13:06:44+09:00", title: "PC앱 S3 수정 이어달리기 — r3 차단 6건 수정(제미나이) + 재검수(코덱스)", goal: "앞 job_1f285c62257f 이어달리기"}},
  {{job_id: "job_4aa8eb4e511a", status: "needs_human", created_at: "2026-12-18T12:56:38+09:00", title: "PC앱 S3 승계 + 최종 검수(코덱스 최소 1회) — 통합 톡방 5탭·라우팅·승계 아카이브", goal: "앞 job_1f285c62257f 승계"}},
  {{job_id: "job_1f285c62257f", status: "failed", created_at: "2026-12-18T12:43:41+09:00", title: "PC앱 S3 이어달리기 — 통합 톡방 5탭·라우팅·승계 아카이브(제미나이) + 검수(클로드)", goal: "PC앱 통합 톡방 S3 구현"}},
  {{job_id: "job_c5fe594b4b49", status: "failed", created_at: "2026-12-18T12:28:40+09:00", title: "PC앱 S3 통합 톡방 5탭·office.talk.v1·라우팅 + 승계 아카이브 (클로드 구현·제미나이 검수)", goal: "PC앱 통합 톡방 S3 구현"}},
  {{job_id: "job_50bface05acf", status: "done", created_at: "2026-12-18T12:26:12+09:00", title: "우체통 sync 자격증명 오탐 수정 — 자연어 Bearer 허용(클로드) + 검수(제미나이)", goal: "우체통 sync 버그 수정"}},
  {{job_id: "job_0c6191c0fdd6", status: "done", created_at: "2026-12-18T11:56:02+09:00", title: "터널 이어달리기 — 승계 + B1 Tailscale 경로·B2 selfcheck lite 수정(제미나이) + 최종 검수(클로드)", goal: "앞 job_67bba5e6d70c 이어달리기"}},
  {{job_id: "job_4883b96a1d91", status: "done", created_at: "2026-12-18T11:49:25+09:00", title: "PC앱 통합 톡방 이어달리기 — 승계 + S1 차단 결함 수정(클로드) + 최종 교차검수(r1 제미나이·r2 클로드)", goal: "앞 job_55e2c514ff79 이어달리기"}},
  {{job_id: "job_67bba5e6d70c", status: "needs_human", created_at: "2026-12-18T11:37:59+09:00", title: "터널 1→2→3 우선순위 고정·Tailscale mismatch 해소 (클로드 구현·제미나이 검수)", goal: "터널 우선순위 고정"}},
  {{job_id: "job_55e2c514ff79", status: "needs_human", created_at: "2026-12-18T11:18:00+09:00", title: "PC앱 통합 톡방 탭 분리·배지 겹침·승계 정리 — S1 API·S2 레이아웃 (r1·r2 교차검수)", goal: "S1·S2 구현"}},
  {{job_id: "job_93e727a9a0b3", status: "done", created_at: "2026-12-18T02:20:00+09:00", title: "UIUX P2 이어달리기 2차 — 전체 승계 + r2 재교차검수(제미나이)", goal: "job_d223d4a86e8c 승계"}},
  {{job_id: "job_d223d4a86e8c", status: "needs_human", created_at: "2026-12-18T01:40:00+09:00", title: "UIUX P2 이어달리기 — S6·S8 승계 + S9(코덱스 대체)·S7·교차검수 r1·r2", goal: "job_df07a1b649cf 승계"}},
  {{job_id: "job_df07a1b649cf", status: "needs_human", created_at: "2026-12-18T01:00:00+09:00", title: "UIUX P2 — 2.5D 입체방(S6)·폴백 상태머신(S7)·셰프 컴포넌트 6종(S8)·통합 톡방 5탭(S9)", goal: "P2 단계 구현"}},
  {{job_id: "job_14808cb3ca18", status: "done", created_at: "2026-12-18T00:10:00+09:00", title: "UIUX P1 마무리 6차 — S5 조회 정책(코덱스 수정·제미나이 검수)", goal: "job_00eb53b270b9 승계"}},
  {{job_id: "job_00eb53b270b9", status: "needs_human", created_at: "2026-12-17T23:46:36+09:00", title: "UIUX P1 마무리 5차 — S5 숨김·복귀 조회 정책·r4 재검수", goal: "job_2ecbd5b048b4 승계"}},
  {{job_id: "job_2ecbd5b048b4", status: "needs_human", created_at: "2026-12-17T23:24:23+09:00", title: "UIUX P1 마무리 4차 — S5 경합 수정·r4 재검수", goal: "job_3c4ca3c44cba 승계"}},
  {{job_id: "job_3c4ca3c44cba", status: "needs_human", created_at: "2026-12-17T23:02:08+09:00", title: "UIUX P1 마무리 3차 — S5 재작업·r2·r4 재검수", goal: "job_e706ba9248a7 승계"}},
  {{job_id: "job_e706ba9248a7", status: "needs_human", created_at: "2026-12-17T22:41:07+09:00", title: "UIUX P1 마무리 2차 — S1~S5 승계 + S3토큰 재작업·r2재검수·r3·r4", goal: "job_41c91d524952 승계"}},
  {{job_id: "job_41c91d524952", status: "needs_human", created_at: "2026-12-17T22:04:56+09:00", title: "UIUX P1 마무리 — S1~S3 승계 + S4·S5·교차검수(그록 제외)", goal: "job_53506ec5fbee 승계"}},
  {{job_id: "job_53506ec5fbee", status: "needs_human", created_at: "2026-12-17T21:37:03+09:00", title: "UIUX P1 2차 이어달리기 — t1승계 + S2~S5·교차검수(t3 제미나이 대체)", goal: "job_632ab0f71b04 승계"}},
  {{job_id: "job_632ab0f71b04", status: "failed", created_at: "2026-12-17T21:25:20+09:00", title: "UIUX P1 이어달리기 — t1승계 + S2~S5·교차검수(t3 클로드 재시도)", goal: "job_8ac4af4571c7 승계"}},
  {{job_id: "job_8ac4af4571c7", status: "failed", created_at: "2026-12-17T21:05:49+09:00", title: "UIUX 전면 재설계 P1(계약·복구) — 3D복구·토큰·톡스키마·셰프3열", goal: "P1 초기 구현"}},
  {{job_id: "job_96e1dc7fc236", status: "stopped", created_at: "2026-12-17T20:31:39+09:00", title: "[뭉치 연결 확인] 즉시 철회", goal: "연결 확인용"}}
];
const liveMap = A.supersededMap(live22);
const liveRemaining = live22.filter(j => !liveMap[j.job_id]);
const liveSupersedable = liveRemaining.filter(j => A.SUPERSEDABLE.includes(j.status));
const execRows = live22.map(j => T.normalize("exec", {{...j, author: "chef", kind: "status"}}));
const demoted = A.demote(execRows, liveMap);
const liveTabAll = demoted.filter(r => !A.isSupersededRow(r, liveMap) && T.inTab(r, "all")).length;

console.log(JSON.stringify({{
  familySamples,
  sharedRefMap,
  isolationMap,
  liveCount: liveRemaining.length,
  liveIds: liveRemaining.map(j => j.job_id),
  supersededCount: Object.keys(liveMap).length,
  liveSupersedableCount: liveSupersedable.length,
  liveMap,
  liveTabAll
}}));
"""
        out = _run_node(script)
        self.assertEqual(
            out["familySamples"],
            {
                "pcS3": "pc앱 s3",
                "pcS3Punct": "pc앱 s3",
                "uiuxP1": "uiux p1",
                "uiuxP2": "uiux p2",
                "pcUnified": "pc앱 통합",
                "p1s1": "p1 s1",
                "singleWord": "",
                "tooShort2": "",
                "tooShort3": "",
            },
        )
        # Rule ① shared predecessor ref: only older needs_human -> newer done folds; newer needs_human & running branch stay live
        self.assertEqual(out["sharedRefMap"], {"job_bbbbbbbb0002": "job_bbbbbbbb0003"})
        # Rule ② family prefix: pc앱 s3 folds, unrelated families stay isolated
        self.assertEqual(out["isolationMap"], {"job_dddddddd0004": "job_dddddddd0006"})
        # Live 22-job fixture: 15 superseded, 7 live, 0 SUPERSEDABLE remaining
        self.assertEqual(out["supersededCount"], 15)
        self.assertEqual(out["liveCount"], 7)
        self.assertEqual(out["liveSupersedableCount"], 0)
        self.assertEqual(out["liveTabAll"], 7)
        self.assertEqual(
            out["liveIds"],
            [
                "job_22b058f4971f",
                "job_50bface05acf",
                "job_0c6191c0fdd6",
                "job_4883b96a1d91",
                "job_93e727a9a0b3",
                "job_14808cb3ca18",
                "job_96e1dc7fc236",
            ],
        )
        self.assertEqual(out["liveMap"]["job_c5fe594b4b49"], "job_22b058f4971f")
        self.assertEqual(out["liveMap"]["job_1f285c62257f"], "job_22b058f4971f")
        self.assertEqual(out["liveMap"]["job_4aa8eb4e511a"], "job_22b058f4971f")
        self.assertEqual(out["liveMap"]["job_55e2c514ff79"], "job_4883b96a1d91")
        self.assertEqual(out["liveMap"]["job_67bba5e6d70c"], "job_0c6191c0fdd6")
        self.assertEqual(out["liveMap"]["job_df07a1b649cf"], "job_93e727a9a0b3")
        self.assertEqual(out["liveMap"]["job_d223d4a86e8c"], "job_93e727a9a0b3")
        self.assertEqual(out["liveMap"]["job_8ac4af4571c7"], "job_14808cb3ca18")

    def test_r5_1_family_key_punctuation_and_approval_preservation(self) -> None:
        script = f"""
const fs = require("fs");
const vm = require("vm");
const T = require({json.dumps(str(SCHEMA_JS))});
const A = require({json.dumps(str(SUPERSEDE_JS))});
const unifiedSrc = fs.readFileSync({json.dumps(str(UNIFIED_JS))}, "utf8");

// 1. familyKey punctuation/symbol tokenization
const keys = {{
  hashP1: A.familyKey("# UIUX P1 검수"),
  hashP2: A.familyKey("# UIUX P2 구현"),
  refP1: A.familyKey("※ UIUX P1 검수"),
  refP2: A.familyKey("※ UIUX P2 구현"),
  commaS3: A.familyKey("PC앱 S3, 검수"),
  plainS3: A.familyKey("PC앱 S3 구현"),
  symbolsOnly: A.familyKey("### ※※ !!!"),
  oneWordWithSym: A.familyKey("# UIUX"),
  short3WithComma: A.familyKey("가, 나다 테스트"),
  len4WithComma: A.familyKey("가, 나다라 테스트")
}};

// 2. # prefix: UIUX P1 (needs_human + pending approval) must NOT be superseded by UIUX P2 (done)
const hashJobs = [
  {{job_id: "job_000000000002", status: "done", title: "# UIUX P2 구현", created_at: 1780000002}},
  {{job_id: "job_000000000001", status: "needs_human", title: "# UIUX P1 검수", created_at: 1780000001}}
];
const hashMap = A.supersededMap(hashJobs);

// 3. ※ prefix: UIUX P1 (needs_human + pending approval) must NOT be superseded by UIUX P2 (done)
const refJobs = [
  {{job_id: "job_000000000004", status: "done", title: "※ UIUX P2 구현", created_at: 1780000004}},
  {{job_id: "job_000000000003", status: "needs_human", title: "※ UIUX P1 검수", created_at: 1780000003}}
];
const refMap = A.supersededMap(refJobs);
const refExec = refJobs.map(j => T.normalize("exec", {{...j, author: "chef", kind: "status"}}));
const refAp = T.normalize("chef", {{
  event_id: "ap-ref-1", job_id: "job_000000000003",
  kind: "approval", status: "pending", author: "chef", text: "승인 대기", at: 1780000003
}});
const refDemoted = A.demote(T.merge([...refExec, refAp]), refMap);
const refApprovalCount = refDemoted.filter(r => T.inTab(r, "approval")).length;

// 4. Comma punctuation inside family: PC앱 S3, 검수 -> PC앱 S3 구현 (same family)
const commaJobs = [
  {{job_id: "job_000000000006", status: "done", title: "PC앱 S3 구현", created_at: 1780000006}},
  {{job_id: "job_000000000005", status: "needs_human", title: "PC앱 S3, 검수", created_at: 1780000005}}
];
const commaMap = A.supersededMap(commaJobs);

// 5. Full utRender check on R5-1 repro (# UIUX P1 + pending approval + # UIUX P2)
function makeEl(tag = "div") {{
  const el = {{
    tagName: tag.toUpperCase(), id: "", className: "", textContent: "", value: "",
    hidden: false, disabled: false, open: false, tabIndex: 0,
    scrollHeight: 200, clientHeight: 200, scrollTop: 0, selectionStart: 0, selectionEnd: 0,
    dataset: {{}}, style: {{}}, attrs: {{}}, children: [], listeners: {{}},
    classList: {{ _set: new Set(), add(...xs) {{ xs.forEach(x => this._set.add(x)); }} }},
    get firstElementChild() {{ return this.children[0] || null; }},
    append(...nodes) {{
      for (const n of nodes) {{
        if (typeof n === "string") this.textContent += n;
        else if (n) {{ n.parentElement = this; this.children.push(n); }}
      }}
    }},
    replaceChildren(...nodes) {{ this.children = []; this.append(...nodes); }},
    add(opt) {{ this.children.push(opt); }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return this.attrs[k] ?? null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener(type, fn) {{ (this.listeners[type] ||= []).push(fn); }},
    focus() {{}}, remove() {{}},
    getBoundingClientRect() {{ return {{width: 1416, height: 776}}; }},
    querySelectorAll(sel) {{
      const out = [];
      const walk = node => {{
        for (const c of node.children || []) {{
          if ((sel.startsWith(".") && String(c.className || "").split(/\\s+/).includes(sel.slice(1))) ||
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
const els = new Map();
for (const id of [
  "app", "chef-panel", "tp-thread", "tp-empty", "tp-status", "tp-back", "tp-input",
  "ut-threads", "ut-live", "ut-unread", "ut-pending", "ut-tabs", "ut-topic",
  "ut-notice", "ut-feed", "ut-target", "ut-cancel", "ut-newjob", "ut-choices",
  "ut-mentions", "ut-input", "ut-send", "ut-unified"
]) {{
  const el = makeEl(id === "ut-topic" ? "select" : id === "ut-input" ? "textarea" : "div");
  el.id = id;
  els.set("#" + id, el);
}}
els.get("#app").dataset.chefView = "talk";
const ctx = {{
  console, setTimeout, clearTimeout, Date, Math, JSON, Map, Set, Array, Object, RegExp, Error, Promise,
  URLSearchParams, encodeURIComponent, AbortController, AbortSignal,
  Option: function(text, value) {{ const o = makeEl("option"); o.textContent = text; o.value = value; return o; }},
  ResizeObserver: class {{ observe() {{}} disconnect() {{}} }},
  localStorage: {{ getItem: () => null, setItem() {{}}, removeItem() {{}} }},
  document: {{ hidden: false, createElement: tag => makeEl(tag), addEventListener() {{}} }},
  window: {{ OfficeTalk: T, OfficeTalkArchive: A, addEventListener() {{}} }},
  $: (sel, root) => root ? root.querySelector(sel) : els.get(sel) || null,
  $$: (sel, root) => root ? root.querySelectorAll(sel) : [],
  CFG: {{local: true}}, authBlocked: false, authHeaders: () => ({{}}),
  showTokenGate() {{}}, toast() {{}}, clip: (s, n) => String(s || "").slice(0, n),
  state: {{chef: {{mode: "chef", view: "talk", jobId: "job_000000000001", threadId: null, jobs: hashJobs, health: {{enabled: true, boot_id: "b1"}}}}}},
  tpLabels: {{pending: "대기", done: "완료", needs_human: "확인 필요"}},
  tpLine: s => String(s || "").replace(/\\s+/g, " ").trim(),
  tpJob: id => hashJobs.find(j => j.job_id === id),
  tpLastRead: () => null, tpNewer: () => true, tpUuid: () => "u-1",
  tpNode: (tag, cls, text) => {{ const n = makeEl(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }},
  tpChip: st => {{ const n = makeEl("span"); n.className = "tp-chip"; n.textContent = st; return n; }},
  tpCard: t => {{ const c = makeEl("button"); c.className = "tp-card"; c.dataset.jobId = t.job_id; return c; }},
  fetch: async () => ({{ok: true, status: 200, headers: new Map(), json: async () => ({{ok: true}})}})
}};
vm.createContext(ctx);
vm.runInContext(unifiedSrc + "\\nthis.__ut = {{ut, utRender}};", ctx);
ctx.__ut.ut.jobsRaw = hashJobs;
ctx.__ut.ut.threads = hashJobs.map(j => ({{job_id: j.job_id, title: j.title, status: j.status, unread: 0, last_activity_at: j.created_at}}));
ctx.__ut.ut.parts.detail = [T.normalize("chef", {{
  event_id: "ap-hash-1", job_id: "job_000000000001",
  kind: "approval", status: "pending", author: "chef", text: "P1 승인 대기", at: 1780000001
}})];
ctx.__ut.utRender(true);
const archDetails = els.get("#ut-threads").querySelector("details.tp-arch");
const ui = {{
  archCount: archDetails ? archDetails.querySelectorAll(".tp-card").length : 0,
  all: ctx.__ut.ut.counts.all,
  crew: ctx.__ut.ut.counts.crew,
  approval: ctx.__ut.ut.counts.approval,
  pendingText: els.get("#ut-pending").textContent
}};

console.log(JSON.stringify({{keys, hashMap, refMap, refApprovalCount, commaMap, ui}}));
"""
        out = _run_node(script)
        self.assertEqual(
            out["keys"],
            {
                "hashP1": "uiux p1",
                "hashP2": "uiux p2",
                "refP1": "uiux p1",
                "refP2": "uiux p2",
                "commaS3": "pc앱 s3",
                "plainS3": "pc앱 s3",
                "symbolsOnly": "",
                "oneWordWithSym": "",
                "short3WithComma": "",
                "len4WithComma": "가 나다라",
            },
        )
        self.assertEqual(out["hashMap"], {})
        self.assertEqual(out["refMap"], {})
        self.assertEqual(out["refApprovalCount"], 1)
        self.assertEqual(out["commaMap"], {"job_000000000005": "job_000000000006"})
        self.assertEqual(
            out["ui"],
            {"archCount": 0, "all": 3, "crew": 3, "approval": 1, "pendingText": "승인대기 1"},
        )


if __name__ == "__main__":
    unittest.main()
