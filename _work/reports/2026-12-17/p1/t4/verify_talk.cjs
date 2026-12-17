// Run from any directory with Node. Only synthetic inputs.
"use strict";
const assert = require("node:assert/strict");
const {normalize, merge} = require("../../../../../ai-office-mini/talk-schema.js");
const start = Date.parse("2026-12-17T21:15:00+09:00");
const at = ms => new Date(start + ms).toISOString();
const rows = [];
const expected = [];
for (let n = 1; n <= 23; n++) {
  const t = Math.floor(n / 3) * 10000;
  const event = "evt-" + String(n).padStart(10, "0");
  const fixtures = [
    {source: "board", id: "bm_" + n, topic_id: "top_1", seq: n, created_at: at(t),
      author: {id: "codex"}, text: "글 " + n, reply_to: n > 1 ? "bm_1" : ""},
    {source: "chef", job_id: "job_1", event_id: event, at: at(t), actor: "worker",
      author: "gemini", kind: "agent", text: "보고 " + n},
    {source: "exec", job_id: "job_" + n, created_at: at(t), seq: n, topic: "회의 " + n},
    {source: "mailbox", row: n, timestamp: at(t), sender: "말랑이", trusted: true,
      kind: "instruction", message: "외부 글 " + n}
  ];
  if (n === 1) {
    fixtures[0].clientMessageId = "key-A";
    fixtures[1].idempotency_key = "key-B";
    fixtures[2].clientMessageId = "key-C";
    fixtures[3].ingestedAt = at(t + 300001);
  }
  if (n === 2) {
    fixtures[0].ingestedAt = at(t - 300001);
    fixtures[1].ingestedAt = at(t + 300000);
    fixtures[2].ingestedAt = at(t - 300000);
  }
  if (n === 3) Object.assign(fixtures[1], {actor: "external", kind: "user", author: "molkang"});
  if (n === 4) Object.assign(fixtures[1], {kind: "media", media: {mime: "image/png"}});
  if (n === 5) Object.assign(fixtures[1], {kind: "approval", status: "pending", approval_id: "apr_1"});
  if (n === 6) fixtures[0].seq = 7; // tie with bm_7: resolve by id
  rows.push(...fixtures);
  const ids = ["board:bm_" + n, "chef:" + event, "exec:job_" + n, "mailbox:" + n];
  ids.forEach((id, rank) => expected.push({id, rank, seq: rank === 0 && n === 6 ? 7 : n,
    time: id === "mailbox:1" ? 300001 : id === "board:bm_2" ? -300001 : t}));
}
rows.push({...rows[0]}, {...rows[1]}, {...rows[2]},
  {...rows[0], id: "local", syncState: "sending", created_at: at(-100)},
  {...rows[1], event_id: "evt-0000000100", at: at(60000)},
  {...rows[2], job_id: "pending", syncState: "queued_retry"},
  {...rows[3], row: 101, origin_uid: "board:bm_3"},
  {...rows[3], row: 102, origin_uid: "bm_3"});
assert.equal(rows.length, 100);
const result = merge(rows.slice().reverse());
assert.deepEqual(result, merge(rows));
assert.deepEqual(merge(result), result);
expected.sort((a, b) => a.time - b.time || a.rank - b.rank || a.seq - b.seq ||
  (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
const positions = new Map(expected.map((e, i) => [e.id, i]));
const inversions = result.filter((r, i) => i && positions.get(result[i-1].id) > positions.get(r.id)).length;
const duplicates = result.length - new Set(result.map(r => r.id)).size;
assert.equal(duplicates, 0);
assert.equal(inversions, 0);
assert.deepEqual(result.map(r => r.id), expected.map(e => e.id));
assert.deepEqual(result.filter(r => r.clockSkew).map(r => r.id), ["board:bm_2", "mailbox:1"]);
for (const r of result) {
  assert.equal(r.schemaVersion, "office.talk.v1");
  assert.equal(r.syncState, "synced");
  assert.equal(r.timeLabel, r.clockSkew ? "시각 불일치" : "");
  assert.equal(r.seq, expected[positions.get(r.id)].seq);
  if (r.source === "mailbox" || r.id === "chef:evt-0000000003") {
    assert.equal(r.trusted, false);
    assert.equal(r.author.role, "muse");
    assert.equal(r.kind, "chat");
  }
}
assert.equal(result[0].replyTo, "board:bm_1");
assert.equal(result[0].threadKey, "board:top_1");
assert.equal(result[0].author.colorToken, "--id-codex");
assert.equal(result.find(r => r.kind === "media").media[0].mime, "image/png");
assert.equal(result.find(r => r.kind === "approval").approval_id, "apr_1");
assert.equal(merge([rows[0], {...rows[0], id: "later", created_at: at(60001)}]).length, 2);
assert.equal(merge({board: [rows[0]], mailbox: [{...rows[3], clientMessageId: "key-A",
  ingestedAt: at(0)}]})[0].id, "board:bm_1");
assert.equal(merge(rows.slice(-2)).length, 1);
assert.equal(normalize("chef", {...rows[1], actor: "external", kind: "approval"}).kind, "chat");
assert.equal(normalize("board", {...rows[0], author: {id: "muse"}}).trusted, false);
console.log({input: rows.length, output: result.length, duplicates, inversions,
  clockSkew: result.filter(r => r.clockSkew).length, untrusted: result.filter(r => !r.trusted).length});
