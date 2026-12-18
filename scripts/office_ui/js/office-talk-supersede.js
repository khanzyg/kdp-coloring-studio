/* 승계 아카이브(P2-S8 동등 + M1/M2 보완) — ai-office-mini/chef.js 의 seriesKey/supersededMap 포팅. 서버 무수정.
   후속 간선 old→new: new 가 더 최신이고
   (1) new.goal/title 이 old job_id 를 언급하거나
   (2) 'N차'·'마무리 N차' 접미를 뗀 시리즈 접두(seriesKey)가 같거나(4자 이상)
   (3) old·new 의 goal/title 에 공통 선행 job_id 참조가 있거나
   (4) 문자·숫자 외 문장부호·기호를 공백으로 정규화한 제목 첫 두 낱말(familyKey, 합쳐 4자 이상)이 같다.
   실패·반려류 회차에서 간선을 따라 done 회차에 닿으면 그 회차는 "승계 완료". */
(function () {
  "use strict";
  const SUPERSEDABLE = ["needs_human", "failed", "rejected", "stalled", "timeout", "expired", "unverified"];
  function seriesKey(title) {
    let t = String(title || "").replace(/\s+/g, " ").trim().toLowerCase(), prev;
    do {
      prev = t;
      t = t.replace(/[\s·\-—:(\[]*(마무리|재시도|이어달리기|재개)?\s*\d+\s*(차|회차)\s*[)\]]?\s*$/, "")
        .replace(/[\s·\-—:(\[]*(마무리|재시도|이어달리기|재개)\s*[)\]]?\s*$/, "").trim();
    } while (t !== prev);
    return t.length >= 4 ? t : "";
  }
  function familyKey(title) {
    const words = String(title || "")
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim()
      .split(" ")
      .filter(Boolean);
    if (words.length < 2) return "";
    const pair = words.slice(0, 2);
    return (pair[0].length + pair[1].length) >= 4 ? pair.join(" ") : "";
  }
  function sharesRef(a, b) {
    if (!a.size || !b.size) return false;
    for (const id of a) {
      if (b.has(id)) return true;
    }
    return false;
  }
  function stamp(value) {
    if (typeof value === "number") return value < 1e11 ? value * 1000 : value;
    if (!value) return 0;
    const s = String(value).trim();
    const ms = Date.parse(/^\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(s)
      ? s.replace(" ", "T") + "Z" : s);
    return Number.isFinite(ms) ? ms : 0;
  }
  // {옛 job_id: 마감한 done job_id}
  function supersededMap(jobs) {
    // 서버는 최신순으로 준다 → created_at 이 없거나 같으면 목록 역순이 오래된 순이다.
    const rows = (Array.isArray(jobs) ? jobs : []).filter(j => j && j.job_id)
      .map((j, i) => ({j, i, at: stamp(j.created_at)}))
      .sort((a, b) => (a.at && b.at && a.at !== b.at) ? a.at - b.at : b.i - a.i).map(r => r.j);
    const keys = rows.map(j => seriesKey(j.title));
    const families = rows.map(j => familyKey(j.title));
    const refs = rows.map(j => new Set((String(j.goal || "") + " " + String(j.title || "")).match(/job_[0-9a-f]{12}/g) || []));
    const memo = {}, out = {};
    function doneHeir(k) {
      if (k in memo) return memo[k];
      memo[k] = null;
      for (let n = k + 1; n < rows.length; n++) {
        if (!(
          refs[n].has(rows[k].job_id) ||
          (keys[k] && keys[k] === keys[n]) ||
          sharesRef(refs[k], refs[n]) ||
          (families[k] && families[k] === families[n])
        )) continue;
        const heir = rows[n].status === "done" ? rows[n].job_id : doneHeir(n);
        if (heir) { memo[k] = heir; break; }
      }
      return memo[k];
    }
    rows.forEach((j, k) => {
      if (!SUPERSEDABLE.includes(j.status)) return;
      const heir = doneHeir(k);
      if (heir) out[j.job_id] = heir;
    });
    return out;
  }
  function rowJobId(row) {
    if (!row) return "";
    if (row.source === "exec") return row.sourceId || "";
    if (row.source === "chef" && row.threadKey && row.threadKey.startsWith("chef:")) {
      return row.threadKey.slice(5);
    }
    return "";
  }
  function isSupersededRow(row, map) {
    if (!row) return false;
    if (row.status === "superseded") return true;
    const key = rowJobId(row);
    return Boolean(key && map && map[key]);
  }
  // office.talk.v1 행에서 승계 완료 회차의 작업·셰프 행을 '승계 완료' 상태 행으로 내린다.
  // 탭 개수·배지는 이 결과로만 센다.
  function demote(rows, map) {
    return rows.map(row => {
      const key = rowJobId(row);
      if (!key || !map || !map[key]) return row;
      if (row.source !== "exec" && row.source !== "chef") return row;
      return {
        ...row,
        kind: (row.source === "exec" || (row.kind === "approval" && row.status === "pending")) ? "status" : row.kind,
        status: "superseded",
        supersededBy: map[key]
      };
    });
  }
  const api = Object.freeze({SUPERSEDABLE, seriesKey, familyKey, supersededMap, isSupersededRow, demote});
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else globalThis.OfficeTalkArchive = api;
})();
