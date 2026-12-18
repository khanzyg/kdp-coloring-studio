"""python -B _work/reports/2026-12-18/p3/r2/verify-r2-py.py — 3-way bubble parity, _safe/PC_LOCKED, orphan ngrok edge cases."""
import ast
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / "scripts"))

import launch_office  # noqa: E402
from office_talk import bubble_summary  # noqa: E402

# 1. Extract app.py bubble block + _safe + PC_LOCKED + _pc_agents
app_src = (ROOT / "ai-office-mini" / "app.py").read_text(encoding="utf-8")
ast.parse(app_src)
pc_srv_src = (ROOT / "scripts" / "pc_office_server.py").read_text(encoding="utf-8")
ast.parse(pc_srv_src)

# Extract BLOCK_WORDS and _safe
m_block = re.search(r"(BLOCK_WORDS\s*=\s*\[[\s\S]*?\])", app_src)
m_safe = re.search(r"(def _safe\(text\):[\s\S]*?\n\n)", app_src)
bubble_block = app_src[app_src.index("# ── P3-S12 말풍선 정제"):app_src.index("def _pc_summaries(")]

scope = {
    "re": re,
    "PC_AGENT_ORDER": ("codex", "claude", "gemini", "grok"),
    "PC_AGENT_NAMES": {"codex": "코덱스", "claude": "클로드", "gemini": "제미나이", "grok": "그록"},
    "_clip": lambda t, n: str(t or "")[:n],
}
exec(compile(m_block.group(1) + "\n" + m_safe.group(1) + "\n" + bubble_block, "app.py:r2", "exec"), scope)
app_bubble_summary = scope["_bubble_summary"]
app_safe = scope["_safe"]
app_pc_agents = scope["_pc_agents"]
PC_LOCKED = scope["PC_LOCKED"]
BLOCK_WORDS = scope["BLOCK_WORDS"]

# 2. 3-way parity check against bubble-parity-js.json
js_cases = json.loads((HERE / "bubble-parity-js.json").read_text(encoding="utf-8"))
mismatches = []
for c in js_cases:
    inp = c["in"]
    js_out = c["out"]
    ot_out = bubble_summary(inp)
    ap_out = app_bubble_summary(inp)
    if js_out != ot_out or js_out != ap_out:
        mismatches.append({"name": c["name"], "js": js_out, "office_talk": ot_out, "app": ap_out})

# 3. _safe / PC_LOCKED guard before cleaning check
sample_blocked = BLOCK_WORDS[0]
# Even if blocked word is inside a fenced code block that clean() would strip, _safe MUST catch it first!
tricky_raw = f"```bash\n{sample_blocked}\n```\n모든 작업이 정상 완료되었습니다."
agents_out = app_pc_agents(
    {"agents": {
        "codex": {"state": "done", "status": "ok", "bubble": tricky_raw, "job_id": "job_sec_1"},
        "claude": {"state": "done", "status": "ok", "bubble": "`=== A. ports ===` `8765 pid=31388` `8770...", "job_id": "job_clean_2"},
        "gemini": {"state": "done", "status": "ok", "bubble": PC_LOCKED, "job_id": "job_lock_3"},
        "grok": {"state": "idle", "status": "idle", "bubble": "", "job_id": "bad/id;drop"},
    }},
    {"clis": {}}
)
by_key = {r["key"]: r for r in agents_out}
safe_checks = {
    "blocked_in_fence_returns_PC_LOCKED": by_key["codex"]["bubble"] == PC_LOCKED,
    "raw_port_log_cleaned": by_key["claude"]["bubble"] == "포트 상태를 확인했어요",
    "PC_LOCKED_preserved": by_key["gemini"]["bubble"] == PC_LOCKED,
    "talk_id_exec_prefix": by_key["codex"]["talk_id"] == "exec:job_sec_1" and by_key["claude"]["talk_id"] == "exec:job_clean_2",
    "job_id_sanitized": by_key["grok"]["job_id"] == "badiddrop" and by_key["grok"]["talk_id"] == "exec:badiddrop",
}

# 4. launch_office orphan ngrok extra edge cases
target_cases = [
    ("ngrok http 8765", True),
    ("ngrok http 127.0.0.1:8765", True),
    ("ngrok http localhost:8765", True),
    ("ngrok http [::1]:8765", True),
    ("ngrok http http://127.0.0.1:8765/", True),
    ("ngrok http https://localhost:8765", True),
    ("ngrok http \"http://[::1]:8765\"", True),
    ("ngrok http 127.0.0.1:8770", False),
    ("ngrok http 18765", False),
    ("ngrok http 87650", False),
    ("ngrok http 10.0.0.1:8765", False),
    ("ngrok http 3000 --url=https://x8765.ngrok-free.app", False),
    ("ngrok http 3000 --inspect-addr=127.0.0.1:8765", False),
    ("", False),
]
target_failures = [
    {"cmd": cmd, "expected": exp, "actual": launch_office._ngrok_targets_port(cmd, 8765)}
    for cmd, exp in target_cases
    if launch_office._ngrok_targets_port(cmd, 8765) != exp
]

# Non-blocking on failure
list_err_killed = launch_office.cleanup_orphan_ngrok(
    8765,
    list_rows=lambda: (_ for _ in ()).throw(RuntimeError("cim failed")),
)
kill_calls = []
def flaky_kill(pid):
    kill_calls.append(pid)
    if pid == 20:
        raise PermissionError("access denied")
rows_flaky = [
    {"pid": 20, "ppid": 999, "name": "ngrok.exe", "cmd": "ngrok http 127.0.0.1:8765"},
    {"pid": 21, "ppid": 999, "name": "ngrok.exe", "cmd": "ngrok http 8765"},
]
flaky_killed = launch_office.cleanup_orphan_ngrok(8765, list_rows=lambda: rows_flaky, kill=flaky_kill)

# Check keep_pids quirk: passing parent launcher pid in keep_pids
rows_keep_quirk = [
    {"pid": 10, "ppid": 1, "name": "python.exe", "cmd": r"python C:\repo\scripts\launch_office.py"},
    {"pid": 11, "ppid": 10, "name": "ngrok.exe", "cmd": "ngrok http 127.0.0.1:8765"},
]
keep_parent_result = launch_office.orphan_ngrok_pids(rows_keep_quirk, 8765, keep_pids=[10])

report = {
    "parity_total": len(js_cases),
    "parity_mismatches": mismatches,
    "safe_checks": safe_checks,
    "target_cases_total": len(target_cases),
    "target_failures": target_failures,
    "list_error_nonblocking": list_err_killed == [],
    "kill_error_continues": flaky_killed == [21] and kill_calls == [20, 21],
    "keep_parent_quirk_selected": keep_parent_result,
}
(HERE / "verify-r2-py-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
