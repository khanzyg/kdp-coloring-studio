// node _work/reports/2026-12-18/p3/s12/test_bubble.js  — 말풍선 정제 + talk id 대조
const assert = require("assert"), path = require("path");
const root = path.join(__dirname, "../../../../../ai-office-mini");
const { clean } = require(path.join(root, "office-bubble.js"));
const T = require(path.join(root, "talk-schema.js"));
const cases = require("./bubble_cases.json");
for (const c of cases) {
  const out = clean(c.in);
  if ("out" in c) assert.strictEqual(out, c.out, c.name);
  if (c.len) assert.ok(out.length <= c.len && out.endsWith("…"), c.name + " len " + out.length);
  assert.ok(out.length <= 100 && out.split("\n").length <= 2, c.name);
  assert.ok(!/`|===|pid=/.test(out), c.name + " leaked: " + out);
  console.log(JSON.stringify(c.in).slice(0, 60).padEnd(62), "→", out);
}
assert.strictEqual(clean(null), "");
// id 대조: v5.js makeTalkId 규칙(talk_id 우선, 없으면 exec:<job_id>)과 톡방·피드 normalize 결과.
const makeTalkId = (t, j) => /^(board|chef|exec|mailbox):.+/.test(t || "") ? t : j ? (/^exec:/.test(j) ? j : "exec:" + j) : "";
const agent = { key: "codex", job_id: "job_abc123", talk_id: "exec:job_abc123", bubble: "포트 상태를 확인했어요" };
const live = T.normalize("exec", { sourceId: agent.talk_id, author: agent.key, kind: "chat", createdAt: 1780000000, text: agent.bubble });
assert.strictEqual(makeTalkId(agent.talk_id, agent.job_id), "exec:job_abc123");
assert.strictEqual(makeTalkId("", agent.job_id), live.id);
assert.strictEqual(live.kind, "chat");
const feedId = T.normalize("chef", { event_id: "evt-001" }, { ingestedAt: Date.now() }).id;
const roomId = T.normalize("chef", { event_id: "evt-001", at: 1780000001, kind: "status", text: "x" }, { jobId: "job_abc123" }).id;
assert.strictEqual(feedId, "chef:evt-001"); assert.strictEqual(roomId, feedId);
console.log("id 대조:", makeTalkId("", agent.job_id), "=", live.id, "|", feedId, "=", roomId);
// 100건 병합: live 행이 jobs 행과 같은 id 로 겹쳐도 중복 0 · 정렬 역전 0.
const rows = [];
for (let i = 0; i < 40; i++) rows.push({ source: "chef", event_id: "evt-" + String(i).padStart(4, "0"), at: 1780000000 + (i * 7) % 40, text: "e" });
for (let i = 0; i < 30; i++) rows.push({ source: "exec", job_id: "job_" + (i % 20), author: "chef", created_at: 1780000000 + i, text: "j" });
for (let i = 0; i < 30; i++) rows.push({ source: "exec", sourceId: "exec:job_" + (i % 20), author: "codex", kind: "chat", createdAt: 1780000100 + i, text: "b" });
const merged = T.merge(rows);
const ids = merged.map(r => r.id);
const dup = ids.length - new Set(ids).size;
let inversions = 0;
for (let i = 1; i < merged.length; i++) if (T.compare(merged[i - 1], merged[i]) > 0) inversions++;
assert.strictEqual(dup, 0); assert.strictEqual(inversions, 0); assert.strictEqual(merged.length, 60);
console.log("병합: 입력", rows.length, "→", merged.length, "중복", dup, "역전", inversions);
console.log("OK", cases.length, "cases");
