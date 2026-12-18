/* P1-S1. Load after the local THREE bundle and before the first renderer. */
(function () {
  "use strict";
  const root = document.getElementById("webgl-diag");
  if (!root || root.shadowRoot) return;

  const ui = root.attachShadow({ mode: "open" });
  ui.innerHTML = `
    <style>
      :host { display:block; flex:none }
      * { box-sizing:border-box }
      button { min-width:46px; min-height:44px; padding:0 10px; cursor:pointer;
        font:700 13px system-ui; color:inherit; background:transparent;
        border:1px solid #8290a5; border-radius:12px; transition:transform 120ms }
      button:hover { background:#8290a526 }
      button:active { transform:scale(.97) }
      button:focus-visible { outline:3px solid #38bdf8; outline-offset:2px }
      @media (prefers-reduced-motion:reduce) { button:active { transform:none } }
      #toggle { color:var(--ink,#eff6ff); border-color:var(--line2,#8290a5) }
      dialog { position:fixed; inset:0; margin:auto; width:min(520px,94vw);
        padding:16px; max-height:90vh; max-height:90dvh; overflow:auto;
        color:#eaf1fa; background:#101925; border:1px solid #46566b; border-radius:20px;
        font:15px/1.5 system-ui,sans-serif; box-shadow:0 16px 64px #0006 }
      dialog:not([open]) { display:none }
      dialog::backdrop { background:#040811ad }
      header { display:flex; gap:8px; align-items:center }
      strong { margin-right:auto; font-size:16px }
      #copy { color:#071821; background:#7dd3fc; border-color:transparent }
      #feedback { color:#a5defb; font-size:13px }
      pre { margin:14px 0 0; padding:14px; border-radius:12px; background:#080f19;
        max-height:68vh; max-height:68dvh; overflow:auto; overscroll-behavior:contain;
        font:14px/1.6 ui-monospace,monospace; white-space:pre-wrap; overflow-wrap:anywhere;
        -webkit-user-select:text; user-select:text; -webkit-touch-callout:default }
    </style>
    <button id="toggle" type="button" aria-label="WebGL 진단 펼치기"
      aria-haspopup="dialog" aria-controls="panel" aria-expanded="false">진단</button>
    <dialog id="panel" aria-labelledby="title">
      <header><strong id="title">WebGL 진단</strong>
        <button id="copy" type="button">전체 복사</button>
        <button id="close" type="button">접기</button>
      </header>
      <button id="retry" type="button" hidden>3D 다시 시도</button>
      <div id="feedback" role="status"></div>
      <pre tabindex="0" aria-label="진단 원문"></pre>
    </dialog>`;
  const panel = ui.querySelector("dialog");
  const toggle = ui.querySelector("#toggle");
  const output = ui.querySelector("pre");
  const feedback = ui.querySelector("#feedback");
  const retry = ui.querySelector("#retry");
  retry.onclick = () => window.HOLO?.retry();
  const phases = [];
  document.addEventListener("holo:state", e => {
    phases.push(e.detail.phase);
    if (phases.length > 32) phases.shift();
    refresh();
  });
  const attempts = [];
  const canvasAttempts = new WeakMap();
  const observed = new WeakMap();
  const contexts = new Set();
  const canTrackGC = typeof WeakRef === "function";
  let live = 0;
  let active = null;
  let serial = 0;
  const dprCap = 2; // v5.js tuneRenderer policy, not a WebGL context attribute.

  function liveCount() {
    if (!canTrackGC) return live;
    let count = 0;
    for (const ref of contexts) {
      const gl = ref.deref();
      if (!gl) contexts.delete(ref);
      else if (!gl.isContextLost?.()) count++;
    }
    return count;
  }

  function describe(a, index) {
    return [
      "#" + a.id + " THREE." + a.name + " · " + a.result + (index ? "\n" + a.time : ""),
      "THREE.REVISION  " + a.revision,
      "#holo rect  " + a.rect,
      "display:none  " + a.hidden,
      "옵션  " + JSON.stringify(a.options, null, 2),
      "DPR 상한  " + dprCap + " (v5 정책)",
      "오류 전문" + (a.errors.length ? "\n" + a.errors.join("\n") : "  없음"),
      "statusMessage" + (a.status.length ? "\n" + a.status.join("\n") : "  수신 없음")
    ].join("\n");
  }

  function render() {
    const d = window.HOLO?.diag();
    retry.hidden = d?.phase !== "giveup" || !d.fallback;
    const summary = [
      "무대  " + (d?.phase || "probe") + (d?.fallback ? " · 2.5D" : ""),
      "최근 전이  " + phases.join(" / "),
      "reason  " + (d?.reason || "없음"),
      "statusMessage  " + (d?.statusMessage || "아래 시도별 기록 참조"),
      "활성 WebGL 컨텍스트  " + liveCount() + (canTrackGC ? " (페이지 관측)" : " (이벤트 기준)"),
      "마지막 시도  " + (attempts.length ? attempts[0].time : "아직 없음")
    ];
    if (!attempts.length) {
      summary.push("THREE.REVISION  " + (window.THREE?.REVISION ?? "미로드"), "렌더러 생성 대기 중");
    }
    for (const b of d?.backoff || []) {
      const delay = b.delayMs == null ? "giveup" : b.delayMs / 1000 + "s";
      summary.push(b.time + " 백오프 " + b.step + "단계 " + delay + " · " + b.reason);
      if (b.statusMessage) summary.push("statusMessage  " + b.statusMessage);
    }
    const text = [summary.join("\n"), ...attempts.map(describe)].join("\n\n");
    if (output.textContent !== text) output.textContent = text;
  }
  function refresh() {
    if (panel.hasAttribute("open")) render();
  }

  function snapshot(name, opts) {
    const host = document.getElementById("holo");
    const rect = host?.getBoundingClientRect();
    const hidden = [];
    for (let el = host; el; el = el.parentElement) {
      if (getComputedStyle(el).display === "none") {
        hidden.push(el.localName + (el.id ? "#" + el.id : "") +
          Array.from(el.classList, c => "." + c).join(""));
      }
    }
    return {
      id: ++serial, name, time: new Date().toISOString(), revision: window.THREE.REVISION,
      rect: rect ? "width=" + rect.width + " height=" + rect.height : "호스트 없음",
      hidden: host ? (hidden.join(", ") || "없음") : "확인 불가",
      options: {
        antialias: opts.antialias ?? "미지정", alpha: opts.alpha ?? "미지정",
        powerPreference: opts.powerPreference ?? "제거(미지정)", canvas: !!opts.canvas
      },
      status: [], errors: [], result: "시도 중"
    };
  }

  // Bind before getContext, including detached canvases created inside THREE.
  // No probe contexts, strong canvas references, or changes to loss handling.
  function observe(canvas, attempt) {
    if (attempt) canvasAttempts.set(canvas, attempt);
    if (observed.has(canvas)) return observed.get(canvas);
    let tracked = false;
    let alive = false;
    function setLive(next) {
      if (alive === next) return;
      alive = next;
      live += next ? 1 : -1;
      refresh();
    }
    function record(event) {
      const a = canvasAttempts.get(canvas);
      if (a) a.status.push(event.type + ": " + (event.statusMessage ?? ""));
      refresh();
    }
    canvas.addEventListener("webglcontextcreationerror", record);
    canvas.addEventListener("webglcontextlost", e => { setLive(false); record(e); });
    canvas.addEventListener("webglcontextrestored", () => setLive(true));
    function track(gl) {
      if (tracked) return;
      tracked = true;
      if (canTrackGC) contexts.add(new WeakRef(gl));
      setLive(!gl.isContextLost?.());
    }
    observed.set(canvas, track);
    return track;
  }

  const proto = HTMLCanvasElement.prototype;
  const getContext = proto.getContext;
  proto.getContext = function (type) {
    if (type !== "webgl" && type !== "webgl2" && type !== "experimental-webgl") {
      return getContext.apply(this, arguments);
    }
    const track = observe(this, active);
    const gl = getContext.apply(this, arguments);
    if (gl) track(gl);
    return gl;
  };

  function instrument(name) {
    const three = window.THREE;
    if (typeof three?.[name] !== "function") return;
    three[name] = new Proxy(three[name], {
      construct(target, args, newTarget) {
        const opts = args[0] || {};
        const a = snapshot(name, opts);
        attempts.unshift(a);
        if (attempts.length > 10) attempts.pop(); // One complete v5 retry ladder.
        const previous = active;
        active = a;
        // v5 temporarily mutes these lines. Forward to its handler unchanged.
        const original = console.error;
        function capture(...parts) {
          if (String(parts[0]).startsWith("THREE.WebGLRenderer")) {
            const line = parts.map(String).join(" ");
            // Keep the final renderer diagnosis above earlier driver messages.
            if (line.startsWith("THREE.WebGLRenderer: Error creating")) a.errors.unshift(line);
            else a.errors.push(line);
          }
          original.apply(console, parts);
        }
        try {
          if (opts.canvas?.addEventListener) observe(opts.canvas, a);
          if (opts.context?.canvas) observe(opts.context.canvas, a)(opts.context);
          // Some embedded consoles expose a read-only error handler.
          try { console.error = capture; } catch {}
          const renderer = Reflect.construct(target, args, newTarget);
          a.result = "생성 성공";
          return renderer;
        } catch (error) {
          a.result = "생성 실패";
          a.errors.push(String(error));
          throw error;
        } finally {
          if (console.error === capture) console.error = original;
          active = previous;
          refresh();
        }
      }
    });
  }
  instrument("WebGLRenderer");
  instrument("WebGL1Renderer");

  toggle.onclick = () => {
    render();
    output.scrollTop = 0;
    feedback.textContent = "";
    toggle.setAttribute("aria-expanded", "true");
    if (panel.showModal) panel.showModal();
    else panel.setAttribute("open", "");
  };
  function collapsed() {
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus();
  }
  panel.onclose = collapsed;
  ui.querySelector("#close").onclick = () => {
    if (panel.close) panel.close();
    else { panel.removeAttribute("open"); collapsed(); }
  };
  ui.querySelector("#copy").onclick = async () => {
    render();
    try {
      await navigator.clipboard.writeText(output.textContent);
      feedback.textContent = "전체 원문을 복사했습니다.";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(output);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      let copied = false;
      try { copied = document.execCommand("copy"); } catch {}
      feedback.textContent = copied ? "전체 원문을 복사했습니다." : "원문을 길게 눌러 복사하세요.";
    }
  };
})();
