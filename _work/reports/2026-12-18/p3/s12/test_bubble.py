"""python -B _work/reports/2026-12-18/p3/s12/test_bubble.py — Python 판 2벌이 JS 와 같은 표를 통과하는지."""
import ast
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from office_talk import bubble_summary  # noqa: E402


def app_copy():
    """app.py 는 Flask 의존이라 import 하지 않고 정제 블록만 떼어 실행한다."""
    src = (ROOT / "ai-office-mini" / "app.py").read_text(encoding="utf-8")
    ast.parse(src)
    block = src[src.index("# ── P3-S12 말풍선 정제"):src.index("PC_LOCKED = ")]
    scope = {"re": re}
    exec(compile(block, "app.py:bubble", "exec"), scope)
    return scope["_bubble_summary"]


cases = json.loads((HERE / "bubble_cases.json").read_text(encoding="utf-8"))
for name, fn in (("office_talk", bubble_summary), ("app.py", app_copy())):
    for c in cases:
        out = fn(c["in"])
        if "out" in c:
            assert out == c["out"], (name, c["name"], out)
        if c.get("len"):
            assert len(out) <= c["len"] and out.endswith("…"), (name, c["name"], len(out))
        assert len(out) <= 100 and "`" not in out and "===" not in out and "pid=" not in out
    assert fn(None) == ""
    print("OK", name, len(cases), "cases")
ast.parse((ROOT / "scripts" / "pc_office_server.py").read_text(encoding="utf-8"))
print("ast OK")
