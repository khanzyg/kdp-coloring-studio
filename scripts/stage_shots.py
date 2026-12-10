#!/usr/bin/env python3
"""stage_shots.py — 무대 V2 5막 실렌더 검수(Playwright, 1280×760).

무대를 목업 서버로 띄워 5막(idle·exec·council·finale·blocked) 스크린숏을 찍고,
겹침·잘림·overflow·콘솔오류·지어낸 수치·정보 유무를 기계적으로 검사한다.

실행 (저장소 루트에서):
    python scripts/stage_shots.py                 # 5막 전부
    python scripts/stage_shots.py --only council  # 한 막만
    python scripts/stage_shots.py --out docs/05-reviews/stage-v2

필요: pip install playwright && python -m playwright install chromium
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STAGE = REPO / "desktop" / "stage"
SCENARIOS = ["idle", "exec", "council", "finale", "blocked"]
EXPECT_ACT = {"idle": "idle", "exec": "exec", "council": "council", "finale": "finale", "blocked": "blocked"}
FORBIDDEN = ["CONSENSUS", "LATENCY", "TOKENS/S", "ROUND 0", "SYNC"]


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def start_mock(scenario: str, port: int) -> subprocess.Popen:
    cmd = [sys.executable, str(Path(__file__).with_name("stage_mock_server.py")),
           "--root", str(REPO), "--scenario", scenario, "--port", str(port)]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/live", timeout=1).read(10)
            return proc
        except Exception:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("mock server did not start")


PROBE_JS = r"""
(() => {
  const stage = document.getElementById('stage');
  if (!stage) return { error: 'no #stage' };
  const box = el => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; };
  const seats = [...document.querySelectorAll('.seat')];
  const seatBoxes = seats.map(s => ({ key: s.dataset.agent, state: s.dataset.state, ...box(s) }));
  // 좌석끼리 겹침
  const overlaps = [];
  for (let i = 0; i < seatBoxes.length; i++) {
    for (let j = i + 1; j < seatBoxes.length; j++) {
      const a = seatBoxes[i], b = seatBoxes[j];
      const ox = Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x));
      const oy = Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
      if (ox * oy > 400) overlaps.push([a.key, b.key, Math.round(ox * oy)]);
    }
  }
  // 잘림(뷰포트 밖으로 나간 좌석/게스트/독)
  const clipped = [];
  const vp = box(document.getElementById('viewport') || stage);
  for (const el of [...seats, ...document.querySelectorAll('.guest-chip')]) {
    const b = box(el);
    if (b.x < -2 || b.y < -2 || b.x + b.w > vp.x + vp.w + 2 || b.y + b.h > vp.y + vp.h + 2) {
      clipped.push(el.dataset.agent || el.dataset.guest);
    }
  }
  const text = el => (el ? (el.textContent || '').trim() : '');
  const info = {
    act: stage.dataset.act,
    mode: text(document.getElementById('mode-badge')),
    topic: text(document.getElementById('cmd-topic')),
    clock: text(document.getElementById('cmd-clock')),
    coreTopic: text(document.getElementById('core-topic')),
    coreProgress: text(document.getElementById('core-progress')),
    seatStates: seatBoxes.map(s => [s.key, s.state]),
    seatCount: seats.length,
    guestCount: document.querySelectorAll('.guest-chip').length,
    hudFilled: [...document.querySelectorAll('.seat .hud-plate')].filter(p => {
      const m = p.querySelector('[data-model]'), e = p.querySelector('[data-elapsed]');
      return (m && text(m) !== '—' && text(m) !== '') || (e && text(e) !== '—' && text(e) !== '');
    }).length,
    overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    overflowY: document.documentElement.scrollHeight - document.documentElement.clientHeight,
    forbidden: %s.filter(w => (document.body.innerText || '').includes(w)),
  };
  info.overlaps = overlaps;
  info.clipped = clipped;
  info.inspectorOpen = document.getElementById('inspector')?.dataset.open ?? '';
  info.dockOpen = document.getElementById('dock')?.dataset.open ?? '';
  return info;
})()
""" % json.dumps(FORBIDDEN)


def shoot(only: list[str] | None, out: Path) -> int:
    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=True)
    report = {}
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--force-device-scale-factor=1"])
        for scenario in (only or SCENARIOS):
            port = free_port()
            mock = start_mock(scenario, port)
            page = browser.new_page(viewport={"width": 1280, "height": 760})
            errors: list[str] = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                page.goto(f"http://127.0.0.1:{port}/frame.html", wait_until="load")
                page.wait_for_timeout(2200)
                # 프레임 안 무대를 직접 조작하려면 frame_locator 가 아니라 frame 객체가 필요하다.
                frame = page.frames[-1]
                act = EXPECT_ACT[scenario]
                try:
                    frame.wait_for_selector(f"#stage[data-act='{act}']", timeout=6000)
                except Exception:
                    failures.append(f"{scenario}: data-act 가 '{act}' 로 오지 않음")
                info = frame.evaluate(PROBE_JS)
                png = out / f"{scenario}.png"
                page.screenshot(path=str(png))
                info["png"] = str(png.relative_to(REPO)) if str(png).startswith(str(REPO)) else str(png)
                info["consoleErrors"] = errors
                report[scenario] = info
                if info.get("overlaps"):
                    failures.append(f"{scenario}: 좌석 겹침 {info['overlaps']}")
                if info.get("clipped"):
                    failures.append(f"{scenario}: 잘림 {info['clipped']}")
                if info.get("overflowX", 0) > 0 or info.get("overflowY", 0) > 0:
                    failures.append(f"{scenario}: body overflow {info['overflowX']}x{info['overflowY']}")
                if errors:
                    failures.append(f"{scenario}: JS 오류 {errors[:3]}")
                if info.get("forbidden"):
                    failures.append(f"{scenario}: 지어낸 수치 {info['forbidden']}")
                if info.get("seatCount", 0) != 5:
                    failures.append(f"{scenario}: 좌석 {info.get('seatCount')}개(5 기대)")
            finally:
                page.close()
                mock.terminate()
                try:
                    mock.wait(timeout=3)
                except Exception:
                    mock.kill()
        browser.close()

    (out / "report.json").write_text(json.dumps({"report": report, "failures": failures}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": not failures, "failures": failures,
                      "acts": {k: v.get("act") for k, v in report.items()}}, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="쉼표 구분 시나리오")
    ap.add_argument("--out", default=str(REPO / "docs" / "05-reviews" / "stage-v2"))
    args = ap.parse_args()
    only = [s.strip() for s in args.only.split(",") if s.strip()]
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH") is None and Path("/workspace").exists():
        pass
    return shoot(only, Path(args.out))


if __name__ == "__main__":
    raise SystemExit(main())
