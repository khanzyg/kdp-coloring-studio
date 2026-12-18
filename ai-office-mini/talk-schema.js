/* office.talk.v1 — browser script or CommonJS, no renderer or network dependencies. */
(function () {
  "use strict";
  const schemaVersion = "office.talk.v1";
  const sources = ["board", "chef", "exec", "mailbox"];
  const names = new Map(Object.entries({
    codex: "코덱스", claude: "클로드", gemini: "제미나이", grok: "그록",
    mungchi: "뭉치", muse: "말랑이", user: "나", chef: "셰프", system: "시스템"
  }));
  const qualified = /^(board|chef|exec|mailbox):/;
  const muse = /^(muse|molkang|mallang|말랑이|뮤즈)$/i;
  const errors = ["error", "failed", "stalled", "timeout", "needs_human", "expired"];

  function millis(value) {
    if (typeof value === "number") return value < 1e11 ? value * 1000 : value;
    if (!value) return NaN;
    // Match the PC proxy's UTC fallback for ISO times without an offset.
    const s = String(value).trim();
    return Date.parse(/^\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(s)
      ? s.replace(" ", "T") + "Z" : s);
  }

  function identity(source, row) {
    const a = row.author || row.sender || row.from || row.agent || row.actor;
    let id = String(a?.id || (typeof a === "string" && a) || a?.name ||
      (source === "mailbox" ? "muse" : "system")).trim();
    const isMuse = muse.test(id) || muse.test(a?.name) || a?.role === "muse" ||
      row.role === "muse" || muse.test(row.actor);
    if (isMuse) id = "muse";
    const external = isMuse || source === "mailbox" || row.actor === "external" || row.external === true ||
      row.caller_trusted === false || row.trusted === false;
    let role = a?.role || row.role;
    if (isMuse) role = "muse";
    else if (external && source !== "mailbox") role = "agent";
    else if (!["user", "chief", "agent", "system"].includes(role)) {
      if (id === "user" || row.actor === "user" || row.kind === "user") role = "user";
      else if (["codex", "claude", "gemini", "grok", "chef"].includes(id)) role = "chief";
      else role = id === "system" ? "system" : "agent";
    }
    const color = names.has(id) ? id : "system";
    return {author: {id, name: String(a?.name || names.get(id) || id), role,
      colorToken: "--id-" + color}, trusted: !external};
  }

  function messageKind(source, row, trusted, media) {
    if (!trusted) return media.length ? "media" : "chat";
    if (row.kind === "approval" || row.kind === "media") return row.kind;
    if (errors.includes(row.status) || row.kind === "error") return "error";
    if (row.kind === "user" || row.kind === "instruction") return "instruction";
    if (row.kind === "status" || row.kind === "system") return "status";
    if (media.length) return "media";
    return source === "exec" && row.kind !== "chat" ? "status" : "chat";
  }

  // Pass a board topic id with each message, or supply {topicId} as context.
  // P3-S12: live bubbles pass sourceId "exec:<job_id>" (prefix is stripped) so the avatar bubble,
  // the talk room and the chef feed (chef:<event_id>) all carry the same id in data-talk-id.
  // For mailbox rows persist the first observed ingestedAt across refreshes.
  function normalize(source, row, context = {}) {
    if (typeof source === "object") {
      row = source;
      source = row.source;
    }
    if (!sources.includes(source)) throw new TypeError("Unknown talk source");
    const nativeId = {board: row.id, chef: row.event_id, exec: row.job_id,
      mailbox: row.row ?? row.rowNumber ?? row.row_number}[source];
    let sourceId = String(row.sourceId ?? nativeId ?? row.id ?? "").trim();
    if (sourceId.startsWith(source + ":")) sourceId = sourceId.slice(source.length + 1);
    if (!sourceId) throw new TypeError("Missing " + source + " sourceId");
    const id = source + ":" + sourceId;
    const seq = Number(row.seq ?? row.sequence ?? (source === "chef" ? sourceId.replace(/^evt-/, "") :
      source === "mailbox" ? sourceId : 0));
    const thread = {board: row.topic_id || row.topicId || context.topicId || sourceId,
      chef: row.job_id || context.jobId || sourceId, exec: sourceId, mailbox: "main"}[source];
    const created = millis(row.createdAt ?? row.created_at ?? row.at ?? row.timestamp ?? row.server_time);
    const received = millis(row.ingestedAt ?? row.ingested_at ?? context.ingestedAt);
    const createdMs = Number.isFinite(created) ? created : received;
    if (!Number.isFinite(createdMs)) throw new TypeError("Missing talk time: " + id);
    const ingestedMs = Number.isFinite(received) ? received : createdMs;
    const clockSkew = Math.abs(createdMs - ingestedMs) > 300000;
    const media = Array.isArray(row.media) ? row.media.slice() : row.media ? [row.media] : [];
    const {author, trusted} = identity(source, row);
    const reply = row.replyTo || row.reply_to;
    return {
      id, source, sourceId, seq: Number.isSafeInteger(seq) ? seq : 0,
      threadKey: row.threadKey || source + ":" + thread,
      clientMessageId: String(row.clientMessageId || row.idempotency_key || "") || null,
      author, kind: messageKind(source, row, trusted, media),
      text: String(row.text ?? row.body ?? row.message ?? row.topic ?? row.title ?? ""), media,
      createdAt: new Date(createdMs).toISOString(), ingestedAt: new Date(ingestedMs).toISOString(),
      replyTo: reply ? (qualified.test(reply) ? String(reply) : source + ":" + reply) : null,
      trusted, syncState: ["sending", "queued_retry", "failed"].includes(row.syncState)
        ? row.syncState : "synced", schemaVersion,
      clockSkew, timeLabel: clockSkew ? "시각 불일치" : "",
      ...(row.origin_uid && {origin_uid: String(row.origin_uid)}),
      ...(row.status && {status: String(row.status)}),
      ...(trusted && row.approval_id && {approval_id: String(row.approval_id)})
    };
  }

  function time(row) {
    return Date.parse(row.clockSkew ? row.ingestedAt : row.createdAt);
  }
  function compare(a, b) {
    return time(a) - time(b) || sources.indexOf(a.source) - sources.indexOf(b.source) ||
      a.seq - b.seq || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  }

  function prefer(a, b) {
    if (a.syncState !== b.syncState) {
      if (a.syncState === "synced") return a;
      if (b.syncState === "synced") return b;
    }
    if (a.trusted !== b.trusted) return a.trusted ? a : b;
    return compare(a, b) <= 0 ? a : b;
  }

  // Input: mixed source-tagged rows, or {board: [...], chef: [...], ...}.
  function merge(input) {
    const rows = Array.isArray(input) ? input.map(row => normalize(row)) :
      sources.flatMap(source => (input[source] || []).map(row => normalize(source, row)));
    const byId = new Map();
    for (const row of rows) {
      const old = byId.get(row.id);
      byId.set(row.id, old ? prefer(old, row) : row);
    }
    const originals = new Map();
    for (const row of byId.values()) {
      const origin = row.origin_uid;
      const key = !origin ? row.id : qualified.test(origin) ? origin : "board:" + origin;
      const old = originals.get(key);
      if (!old || row.id === key || (old.id !== key && prefer(old, row) === row)) {
        originals.set(key, row);
      }
    }
    const result = [], echoes = new Map();
    for (const row of [...originals.values()].sort(compare)) {
      const key = row.clientMessageId;
      const index = key && echoes.get(key);
      if (key && index !== undefined && time(row) - time(result[index]) <= 60000) {
        result[index] = prefer(result[index], row);
      } else {
        if (key) echoes.set(key, result.length);
        result.push(row);
      }
    }
    return result.sort(compare);
  }

  function inTab(row, tab) {
    switch (tab) {
      case "all": return true;
      case "crew": return ["board", "chef", "exec"].includes(row.source);
      case "muse": return row.source === "mailbox" || row.author.role === "muse";
      case "user": return row.author.role === "user";
      case "approval": return row.kind === "approval" && row.status === "pending";
      default: return false;
    }
  }

  // Reply context and explicit recipient chips take precedence over text.
  function route(text, reply, choice) {
    if (reply) return reply.source === "exec" ? "chef" : reply.source;
    if (["board", "chef", "mailbox", "both"].includes(choice)) return choice;
    if (/(?:^|\s)@(?![\p{L}\p{N}_-])/u.test(text)) return null;
    const tags = Array.from(text.toLowerCase().matchAll(/(?:^|[^\p{L}\p{N}_.])@([\p{L}\p{N}_-]+)/gu), m => m[1]);
    const targets = new Set();
    for (const tag of tags) {
      if (/^(말랑이?|뮤즈|muse)$/.test(tag)) targets.add("mailbox");
      else if (/^(셰프|chef)$/.test(tag)) targets.add("chef");
      else if (/^(4대장|전체|덱스|코덱스|클로드|로두|제미나이|나이|그록|록|codex|claude|gemini|grok)$/.test(tag)) targets.add("board");
      else return null;
    }
    if (targets.has("mailbox")) return targets.size > 1 ? "both" : "mailbox";
    return targets.has("chef") ? "chef" : "board";
  }

  const api = Object.freeze({schemaVersion, normalize, compare, merge, inTab, route});
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else globalThis.OfficeTalk = api;
})();
