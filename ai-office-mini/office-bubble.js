/* P3-S12 말풍선 정제 — raw 로그·백틱·마크다운을 자연어 1~2문장(≤100자)으로.
   브라우저(window.OfficeBubble)와 Node(require) 양쪽에서 쓴다.
   같은 규칙의 Python 판: scripts/office_talk.py bubble_summary, ai-office-mini/app.py _bubble_summary.
   세 구현은 _work/reports/2026-12-18/p3/s12/bubble_cases.json 한 벌로 함께 검사한다. */
(function () {
  "use strict";
  var MAX = 100;
  var NEUTRAL = "작업 결과를 정리했어요";
  // 자연어가 하나도 없을 때 원문 낱말로 고르는 짧은 요지(위에서부터 첫 일치).
  var HINTS = [
    [/traceback|exception|error|실패|오류/i, "오류 내용을 확인하고 있어요"],
    [/port|포트|listen/i, "포트 상태를 확인했어요"],
    [/passed|failed|pytest|unittest|테스트/i, "테스트 결과를 정리했어요"],
    [/git |commit|diff|branch/i, "변경 내역을 확인했어요"],
    [/[\\/][\w.-]+[\\/]|\.(py|js|json|md|css|html|ps1)\b/i, "파일 목록을 확인했어요"]
  ];
  var MACHINE = /={3,}|-{3,}|_{3,}|\bpid\s*=|^\s*[\[{]|^\s*[\w.-]+\s*[=:]\s*\S+\s*$|^\s*(\d{4}-\d\d-\d\d|\d\d:\d\d:\d\d|\[\w+\]|INFO\b|DEBUG\b|WARN|Traceback|File "|\w+(?:Error|Exception):|PS [A-Z]:|\$ |> )/;
  var PATH = /^(?:[A-Za-z]:[\\/]|\.{0,2}[\\/]|~[\\/])\S*$|^[\w.-]+(?:[\\/][\w.-]+)+$|^[\w-]+\.(?:py|js|json|md|css|html|ps1|txt|log|png)$/;
  var LETTER = /[A-Za-z\u00c0-\u024f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]/;

  function natural(line) {
    if (!line || MACHINE.test(line)) return false;
    var words = line.split(/\s+/);
    var paths = words.filter(function (w) { return PATH.test(w.replace(/[,;:]+$/, "")); }).length;
    if (paths * 2 >= words.length) return false;
    var body = line.replace(/\s/g, ""), good = 0, letters = 0;
    for (var i = 0; i < body.length; i++) {
      if (LETTER.test(body[i])) { good++; letters++; }
      else if (body.charCodeAt(i) > 0x2000) good++;   // 이모지·전각 문장부호는 자연어 쪽
    }
    return good > 0 && good * 2 >= body.length && (letters >= 2 || good === body.length);
  }

  function tidy(line) {
    // 인라인 코드: 기계 토큰이면 통째로 버리고, 낱말이면 알맹이만 남긴다.
    line = line.replace(/`([^`]*)`/g, function (_, inner) {
      return /={2,}|\bpid\b|[=\\/{}\[\]<>|$]|\d{3,}/.test(inner) ? " " : inner;
    }).replace(/`/g, " ");
    if (/^\s*\|?\s*:?-{2,}/.test(line)) return "";            // 표 구분 행
    return line.replace(/\|/g, " ").replace(/\*+|~~|__/g, "")
      .replace(/^\s*(?:#{1,6}|>+|[-+•·]|\d+[.)])\s+/, "")
      .replace(/\s+/g, " ").trim();
  }

  function clean(text, opts) {
    var raw = text == null ? "" : String(text);
    if (!raw.trim()) return "";
    var max = Math.min(MAX, Math.max(20, Number(opts && opts.max) || MAX));
    var lines = raw.replace(/```[\s\S]*?(?:```|$)/g, "\n").split(/\r?\n/).map(tidy).filter(natural);
    if (!lines.length) {
      for (var i = 0; i < HINTS.length; i++) if (HINTS[i][0].test(raw)) return HINTS[i][1];
      return NEUTRAL;
    }
    // 문장 끝(.!?。 뒤 공백)에서만 끊는다 — 소수점·파일명 안의 마침표는 끊지 않는다.
    var parts = lines.slice(0, 2).join(" ").split(/([.!?。]+)\s+/);
    var first = parts[0] + (parts[1] || "");
    var second = parts.length > 2 ? parts[2] + (parts[3] || "") : "";
    var out = second && (first + " " + second).length <= max ? first + " " + second : first;
    if (out.length > max) out = out.slice(0, max - 1).replace(/[\s,·—-]+$/, "") + "…";
    return out;
  }

  var api = Object.freeze({ clean: clean, version: "1.0.0", NEUTRAL: NEUTRAL });
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else (typeof window !== "undefined" ? window : globalThis).OfficeBubble = api;
})();
