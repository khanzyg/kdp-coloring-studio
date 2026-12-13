/* ============================================================================
   world3d.js — 무대 V3 · Three.js 하이엔드 3D 작전실
   ────────────────────────────────────────────────────────────────────────────
   · 홀로그램 원형 전략 테이블: 회전 링·발광 코어·GLSL 스캔/에너지 펄스
   · 사이버 그리드 바닥(파동·스캔 스윕) + 볼류메트릭 스포트라이트 콘
   · 5석 고디테일 메카 아바타 + 게스트 3석 (캐릭터별 고유 실루엣)
   · EffectComposer + UnrealBloomPass + 시네마 패스(비네트·그레인·색수차)
   · GPU 파티클: 데이터 먼지 / 에너지 스트림 / FINALE 쇼크웨이브·황금 버스트
   · 카메라: 드래그 회전 · 휠 줌 · 프리셋(전체/테이블/리셋) · 5막 시네마틱
   · 캔버스는 우측 콘솔 폭을 뺀 무대 영역에 정확히 맞춘다 → 항상 정중앙
   ========================================================================== */
(function (root) {
  'use strict';

  const T = root.THREE;
  if (!T) { root.StageWorld = { init: () => false, ready: false }; return; }

  /* ── 상수 ─────────────────────────────────────────────────────────────── */
  const TABLE_Y = 1.02;
  const TABLE_R = 3.35;
  const SEAT_R = 6.55;
  const EYE = new T.Vector3(0, TABLE_Y, 0);   // 카메라 타겟 = 테이블 중심 → 화면 정중앙

  const CAST = [
    { id: 'codex',   label: 'CODEX',   angle: 252, color: 0x2dd4a7, variant: 'codex' },
    { id: 'claude',  label: 'CLAUDE',  angle: 324, color: 0xfb923c, variant: 'claude' },
    { id: 'mungchi', label: 'MUNGHI',  angle: 180, color: 0x38bdf8, variant: 'mungchi' },
    { id: 'gemini',  label: 'GEMINI',  angle: 36,  color: 0x7c9dff, variant: 'gemini' },
    { id: 'grok',    label: 'GROK',    angle: 108, color: 0xc084fc, variant: 'grok' }
  ];
  const GUESTS = [
    { id: 'muse',    label: 'MUSE · 뮤즈',    angle: 244, radius: 9.6, y: 1.35, color: 0xff7ac8, variant: 'muse' },
    { id: 'ai-a30f', label: 'KEYRING · 키링', angle: 116, radius: 9.6, y: 1.35, color: 0xffd166, variant: 'keyring' }
  ];
  const EMPTY_GUEST = { angle: 180, radius: 11.4, y: 2.2 };

  const PALETTES = {
    idle:    { key: 0xbcd6ff, rim: 0x2b6bff, accent: 0x38bdf8, accent2: 0x123a5e, bloom: 0.62, exposure: 0.84, ambient: 0.26, bg: 0x03060d, fog: 0x04070f },
    exec:    { key: 0xd8fff2, rim: 0x18c99a, accent: 0x2dd4a7, accent2: 0x0b5c4b, bloom: 0.7, exposure: 0.88, ambient: 0.24, bg: 0x020806, fog: 0x03100b },
    council: { key: 0xffd9a0, rim: 0xff9a3d, accent: 0xffc46b, accent2: 0x5e2c06, bloom: 0.8, exposure: 0.92, ambient: 0.3, bg: 0x070610, fog: 0x0b0a14 },
    finale:  { key: 0xfff2cf, rim: 0xff7ad8, accent: 0xffd479, accent2: 0x5a1f6e, bloom: 1.1, exposure: 0.98, ambient: 0.38, bg: 0x0e0803, fog: 0x160d05 },
    blocked: { key: 0xffb3ac, rim: 0xff3b2f, accent: 0xff5a4e, accent2: 0x5a0a06, bloom: 0.8, exposure: 0.8, ambient: 0.22, bg: 0x0e0304, fog: 0x140405 }
  };

  const state = {
    ready: false, lost: false, opts: {}, act: 'idle', target: null,
    renderer: null, scene: null, camera: null, composer: null, bloom: null, cinema: null,
    clock: null, time: 0, raf: 0, host: null, canvas: null,
    width: 1, height: 1, dpr: 1, lite: false,
    avatars: new Map(), streams: new Map(), guests: new Map(),
    dust: null, dustMat: null, burst: null, shock: [], sparks: null,
    keyLight: null, rimL: null, rimR: null, alertLight: null, frontLight: null,
    floorMat: null, holoMat: null, ringMats: [], tableCore: null, coreGlow: null,
    topicTex: null, topicPlane: null, topicText: '',
    cam: { theta: 0.42, phi: 0.99, radius: 19.2, thetaT: 0.42, phiT: 0.99, radiusT: 19.2 },
    fit: 1, manualUntil: 0, dragging: false, pointer: { x: 0, y: 0 }, lastActAt: 0,
    shockT: -1, burstT: -1, alertT: 0, finaleFired: false, rippleT: 1, lastAnchors: {},
    pal: { key: new T.Color(PALETTES.idle.key), rim: new T.Color(PALETTES.idle.rim), accent: new T.Color(PALETTES.idle.accent), accent2: new T.Color(PALETTES.idle.accent2) },
    palT: { key: new T.Color(PALETTES.idle.key), rim: new T.Color(PALETTES.idle.rim), accent: new T.Color(PALETTES.idle.accent), accent2: new T.Color(PALETTES.idle.accent2) },
    bloomV: 0.82, exposureV: 1.04, ambientV: 0.62,
    focusSeat: null, cast: null, guestOnline: { muse: true, 'ai-a30f': false },
    snap: null
  };

  const tmpV = new T.Vector3();
  const tmpV2 = new T.Vector3();
  const lookM = new T.Matrix4();

  /* ── 작은 도우미 ─────────────────────────────────────────────────────── */
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function damp(cur, target, lambda, dt) { return lerp(cur, target, 1 - Math.exp(-lambda * dt)); }
  function rad(deg) { return (deg * Math.PI) / 180; }
  function arr(n) { return new Array(n); }
  function rand(a, b) { return a + Math.random() * (b - a); }

  function part(parent, geo, mat, x, y, z, rx, ry, rz, sx, sy, sz) {
    const m = new T.Mesh(geo, mat);
    m.position.set(x || 0, y || 0, z || 0);
    if (rx || ry || rz) m.rotation.set(rx || 0, ry || 0, rz || 0);
    if (sx !== undefined) m.scale.set(sx, sy === undefined ? sx : sy, sz === undefined ? sx : sz);
    parent.add(m);
    return m;
  }
  // 정적 파츠를 재질별로 합쳐 드로우콜을 줄인다(실루엣은 그대로, 비용만 내려간다).
  function compact(group, cast) {
    if (!group || !T.BufferGeometryUtils || !T.BufferGeometryUtils.mergeBufferGeometries) return;
    const meshes = group.children.filter((o) => o && o.isMesh);
    if (meshes.length < 2) return;
    const byMat = new Map();
    for (const m of meshes) {
      m.updateMatrix();
      const key = m.material.uuid;
      if (!byMat.has(key)) byMat.set(key, { mat: m.material, geos: [], meshes: [] });
      const g = m.geometry.clone();
      g.applyMatrix4(m.matrix);
      byMat.get(key).geos.push(g);
      byMat.get(key).meshes.push(m);
    }
    for (const v of byMat.values()) {
      let merged = null;
      try {
        merged = v.geos.length === 1 ? v.geos[0] : T.BufferGeometryUtils.mergeBufferGeometries(v.geos, false);
      } catch (_) { merged = null; }
      if (!merged) continue;              // 병합 실패 시 원본을 그대로 둔다
      const mesh = new T.Mesh(merged, v.mat);
      mesh.castShadow = Boolean(cast);
      mesh.receiveShadow = false;
      group.add(mesh);
      for (const m of v.meshes) group.remove(m);
    }
  }

  function cyl(rt, rb, h, seg) { return new T.CylinderGeometry(rt, rb, h, seg || 12, 1); }
  function sph(r, w, h) { return new T.SphereGeometry(r, w || 16, h || 12); }
  function tor(r, t, rs, ts) { return new T.TorusGeometry(r, t, rs || 8, ts || 24); }
  function box(x, y, z) { return new T.BoxGeometry(x, y, z); }
  function plane(x, y) { return new T.PlaneGeometry(x, y); }
  function ico(r, d) { return new T.IcosahedronGeometry(r, d || 0); }
  function octa(r, d) { return new T.OctahedronGeometry(r, d || 0); }

  function radialTexture() {
    const c = root.document.createElement('canvas');
    c.width = c.height = 128;
    const g = c.getContext('2d');
    const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grd.addColorStop(0, 'rgba(255,255,255,1)');
    grd.addColorStop(0.28, 'rgba(255,255,255,0.65)');
    grd.addColorStop(0.62, 'rgba(255,255,255,0.16)');
    grd.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = grd; g.fillRect(0, 0, 128, 128);
    const tex = new T.CanvasTexture(c);
    return tex;
  }

  function gridTexture() {
    const c = root.document.createElement('canvas');
    c.width = c.height = 256;
    const g = c.getContext('2d');
    g.clearRect(0, 0, 256, 256);
    g.strokeStyle = 'rgba(160,235,255,0.85)';
    g.lineWidth = 1.5;
    for (let i = 0; i <= 8; i += 1) {
      const p = (i / 8) * 256;
      g.beginPath(); g.moveTo(p, 0); g.lineTo(p, 256); g.stroke();
      g.beginPath(); g.moveTo(0, p); g.lineTo(256, p); g.stroke();
    }
    g.strokeStyle = 'rgba(255,255,255,0.35)';
    g.strokeRect(1, 1, 254, 254);
    const tex = new T.CanvasTexture(c);
    tex.wrapS = tex.wrapT = T.RepeatWrapping;
    return tex;
  }

  function nameTexture(text, color) {
    const c = root.document.createElement('canvas');
    c.width = 512; c.height = 96;
    const g = c.getContext('2d');
    g.clearRect(0, 0, 512, 96);
    g.font = '700 34px "Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",sans-serif';
    g.textAlign = 'center'; g.textBaseline = 'middle';
    g.shadowColor = color; g.shadowBlur = 18;
    g.fillStyle = color;
    g.fillText(text, 256, 50);
    const tex = new T.CanvasTexture(c);
    return tex;
  }

  /* ── 렌더러 · 씬 · 카메라 ─────────────────────────────────────────────── */
  function init(opts) {
    if (state.ready) return true;
    state.opts = opts || {};
    const canvas = opts.canvas;
    const host = opts.host;
    if (!canvas || !host) return false;
    state.canvas = canvas; state.host = host;

    let renderer;
    try {
      renderer = new T.WebGLRenderer({
        canvas, antialias: true, alpha: false, stencil: false,
        powerPreference: 'high-performance', preserveDrawingBuffer: false
      });
    } catch (err) { return false; }
    if (!renderer || !renderer.getContext || !renderer.getContext()) return false;

    state.renderer = renderer;
    renderer.setClearColor(0x04060d, 1);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = T.PCFSoftShadowMap;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = state.exposureV;
    renderer.outputEncoding = T.LinearEncoding; // 시네마 패스에서 감마 처리
    renderer.info.autoReset = false;

    state.scene = new T.Scene();
    state.scene.background = new T.Color(0x04060d);
    state.scene.fog = new T.FogExp2(0x04060d, 0.016);

    state.camera = new T.PerspectiveCamera(44, 1, 0.1, 240);
    state.camera.position.set(0, 8.4, 16.6);
    state.camera.lookAt(EYE);

    state.clock = new T.Clock();

    buildEnvironment();
    buildLights();
    buildRoom();
    buildTable();
    buildCast();
    buildGuests();
    buildParticles();
    buildPost();

    bindInput();
    observe();
    resize();
    applyPalette(0, true);

    state.canvas.addEventListener('webglcontextlost', onContextLost, false);
    state.canvas.addEventListener('webglcontextrestored', () => {
      state.lost = false;
      if (state.opts.onRecover) state.opts.onRecover();
    }, false);

    state.ready = true;
    state.raf = root.requestAnimationFrame(animate);
    return true;
  }

  function onContextLost(event) {
    event.preventDefault();
    state.lost = true;
    if (state.opts.onFail) state.opts.onFail('webgl_context_lost');
  }

  function buildEnvironment() {
    // 금속 반사를 위한 프로시저럴 환경맵 — 외부 HDR 없이도 유리·메탈이 산다.
    try {
      const pmrem = new T.PMREMGenerator(state.renderer);
      pmrem.compileEquirectangularShader();
      const envScene = new T.Scene();
      envScene.background = new T.Color(0x02040a);
      const add = (color, x, y, z, sx, sy, sz) => {
        const m = new T.Mesh(new T.BoxGeometry(sx, sy, sz), new T.MeshBasicMaterial({ color }));
        m.position.set(x, y, z); envScene.add(m);
      };
      add(0x0a2b4d, 0, 5, -14, 30, 8, 1);
      add(0x1a3cff, -12, 3, -6, 6, 10, 1);
      add(0x8a2bff, 12, 3, -6, 6, 10, 1);
      add(0x6fd6ff, 0, 12, 2, 10, 1, 10);
      add(0xffb56a, 0, -4, 6, 18, 1, 6);
      const rt = pmrem.fromScene(envScene, 0.04);
      state.scene.environment = rt.texture;
      pmrem.dispose();
    } catch (_) { /* 환경맵 실패해도 조명만으로 돈다 */ }
  }

  function buildLights() {
    const scene = state.scene;
    const hemi = new T.HemisphereLight(0x101d33, 0x010205, state.ambientV);
    scene.add(hemi);
    state.hemi = hemi;

    const back = new T.DirectionalLight(0x8fb6ff, 1.9);
    back.position.set(-4, 8, -16);
    scene.add(back);

    const key = new T.SpotLight(0xcfe8ff, 1.15, 60, 0.6, 0.62, 1.4);
    key.position.set(0.5, 15, 4.5);
    key.target.position.set(0, 0.8, 0);
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    key.shadow.bias = -0.0006;
    key.shadow.camera.near = 4;
    key.shadow.camera.far = 36;
    scene.add(key); scene.add(key.target);
    state.keyLight = key;

    const front = new T.SpotLight(0x8fd0ff, 0.9, 46, 0.72, 0.9, 1.2);
    front.position.set(0, 6.5, 13);
    front.target.position.set(0, 1.2, 0);
    scene.add(front); scene.add(front.target);
    state.frontLight = front;

    const rimL = new T.PointLight(0x2f7bff, 1.1, 42, 1.8);
    rimL.position.set(-11, 7, -7);
    scene.add(rimL);
    state.rimL = rimL;

    const rimR = new T.PointLight(0xb45cff, 1.0, 42, 1.8);
    rimR.position.set(11, 7, -7);
    scene.add(rimR);
    state.rimR = rimR;

    const alert = new T.PointLight(0xff3b2f, 0, 34, 2);
    alert.position.set(0, 3.2, 0);
    scene.add(alert);
    state.alertLight = alert;

    const tableLight = new T.PointLight(0x8fdcff, 1.5, 12, 2);
    tableLight.position.set(0, TABLE_Y + 0.9, 0);
    scene.add(tableLight);
    state.tableLight = tableLight;
  }

  /* ── 방: 바닥 · 배경 · 천장 ───────────────────────────────────────────── */
  function buildRoom() {
    const scene = state.scene;

    // 원형 플랫폼
    const floor = new T.Mesh(new T.CircleGeometry(38, 128), new T.MeshStandardMaterial({
      color: 0x010205, metalness: 0.7, roughness: 0.6, envMapIntensity: 0.15
    }));
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);

    // GLSL 그리드 + 파동 + 스윕
    const floorMat = new T.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 }, uPulse: { value: 1 }, uAlert: { value: 0 },
        uColor: { value: new T.Color(0x04111d) }, uAccent: { value: new T.Color(0x1d7cb5) }
      },
      vertexShader: `
        varying vec3 vWorld;
        void main() {
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorld = wp.xyz;
          gl_Position = projectionMatrix * viewMatrix * wp;
        }`,
      fragmentShader: `
        uniform float uTime; uniform float uPulse; uniform float uAlert;
        uniform vec3 uColor; uniform vec3 uAccent;
        varying vec3 vWorld;
        void main() {
          vec2 p = vWorld.xz;
          float d = length(p);
          vec2 gp = p / 1.6;
          vec2 g = abs(fract(gp) - 0.5) / max(fwidth(gp), vec2(0.0001));
          float line = 1.0 - min(min(g.x, g.y), 1.0);
          float fade = smoothstep(34.0, 2.0, d);
          float wave = 0.5 + 0.5 * sin(d * 0.85 - uTime * 1.5);
          float ripple = exp(-pow((d - uPulse * 30.0) * 0.55, 2.0)) * (1.0 - uPulse) * 1.6;
          float a = atan(p.y, p.x);
          float sweep = pow(max(0.0, sin(a - uTime * 0.65)), 6.0) * smoothstep(30.0, 5.0, d);
          float ring = smoothstep(0.03, 0.0, abs(fract(d / 5.0) - 0.5) - 0.47) * 0.35;
          vec3 col = mix(uColor, uAccent, wave * 0.35 + sweep * 0.75);
          float alpha = (line * 0.22 + sweep * 0.18 + ripple * 0.7 + ring * 0.45) * fade * 0.7;
          col = mix(col, vec3(1.0, 0.16, 0.10), uAlert * 0.85);
          alpha *= mix(1.0, 0.55 + 0.45 * sin(uTime * 7.0), uAlert);
          gl_FragColor = vec4(col, alpha);
        }`,
      transparent: true, depthWrite: false, blending: T.AdditiveBlending,
      extensions: { derivatives: true }, side: T.DoubleSide
    });
    const grid = new T.Mesh(new T.CircleGeometry(34, 128), floorMat);
    grid.rotation.x = -Math.PI / 2;
    grid.position.y = 0.012;
    scene.add(grid);
    state.floorMat = floorMat;

    // 좌석 링(바닥 각인)
    const seatRing = new T.Mesh(new T.TorusGeometry(SEAT_R, 0.02, 6, 180), new T.MeshBasicMaterial({
      color: 0x2b6f9c, transparent: true, opacity: 0.55, blending: T.AdditiveBlending, depthWrite: false
    }));
    seatRing.rotation.x = -Math.PI / 2;
    seatRing.position.y = 0.02;
    scene.add(seatRing);

    // 배경 돔 그라디언트
    const sky = new T.Mesh(new T.SphereGeometry(110, 32, 24), new T.ShaderMaterial({
      side: T.BackSide, depthWrite: false,
      uniforms: { uTop: { value: new T.Color(0x010206) }, uBottom: { value: new T.Color(0x050c18) }, uAccent: { value: new T.Color(0x0b2038) } },
      vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: `
        uniform vec3 uTop; uniform vec3 uBottom; uniform vec3 uAccent; varying vec3 vP;
        void main(){
          float h = clamp(normalize(vP).y * 0.5 + 0.5, 0.0, 1.0);
          vec3 col = mix(uBottom, uTop, pow(h, 1.35));
          float horizon = exp(-pow((h - 0.46) * 9.0, 2.0));
          col += uAccent * horizon * 0.3;
          gl_FragColor = vec4(col, 1.0);
        }`
    }));
    scene.add(sky);

    // 원경 기둥(심도)
    const pillarGroup = new T.Group();
    scene.add(pillarGroup);
    const pillarMat = new T.MeshStandardMaterial({ color: 0x03060c, metalness: 0.7, roughness: 0.6, envMapIntensity: 0.2 });
    const stripMat = new T.MeshBasicMaterial({ color: 0x2c8fd6, transparent: true, opacity: 0.6, blending: T.AdditiveBlending, depthWrite: false });
    for (let i = 0; i < 18; i += 1) {
      const a = (i / 18) * Math.PI * 2;
      const r = 27 + (i % 3) * 2.4;
      const h = 6 + (i % 4) * 1.8;
      const pillar = new T.Mesh(box(1.1, h, 1.1), pillarMat);
      pillar.position.set(Math.sin(a) * r, h / 2, Math.cos(a) * r);
      pillarGroup.add(pillar);
      const strip = new T.Mesh(box(0.07, h * 0.72, 0.07), stripMat);
      strip.position.set(Math.sin(a) * (r - 0.58), h * 0.5, Math.cos(a) * (r - 0.58));
      pillarGroup.add(strip);
    }

    // 천장 링 라이트
    const ceil = new T.Mesh(new T.RingGeometry(4.6, 12.5, 64), new T.MeshBasicMaterial({
      color: 0x08131f, transparent: true, opacity: 0.9, side: T.DoubleSide, depthWrite: false
    }));
    ceil.rotation.x = Math.PI / 2;
    ceil.position.y = 9.6;
    scene.add(ceil);
    for (let i = 0; i < 3; i += 1) {
      const r = 5.2 + i * 2.1;
      const ring = new T.Mesh(new T.TorusGeometry(r, 0.045, 6, 96), new T.MeshBasicMaterial({
        color: 0x5fd0ff, transparent: true, opacity: 0.5 - i * 0.1, blending: T.AdditiveBlending, depthWrite: false
      }));
      ring.rotation.x = Math.PI / 2;
      ring.position.y = 9.4;
      scene.add(ring);
    }

    // 볼류메트릭 스포트라이트 콘 3기
    state.cones = [];
    const coneGeo = new T.ConeGeometry(3.6, 8.6, 40, 1, true);
    for (let i = 0; i < 3; i += 1) {
      const mat = new T.ShaderMaterial({
        uniforms: { uTime: { value: 0 }, uColor: { value: new T.Color(0x6fd6ff) }, uIntensity: { value: 0.5 } },
        vertexShader: `
          varying vec2 vUv; varying vec3 vN; varying vec3 vV;
          void main(){
            vUv = uv;
            vec4 mv = modelViewMatrix * vec4(position, 1.0);
            vV = -mv.xyz;
            vN = normalize(normalMatrix * normal);
            gl_Position = projectionMatrix * mv;
          }`,
        fragmentShader: `
          uniform float uTime; uniform vec3 uColor; uniform float uIntensity;
          varying vec2 vUv; varying vec3 vN; varying vec3 vV;
          void main(){
            float fres = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 2.2);
            float top = smoothstep(0.0, 0.3, vUv.y);
            float flick = 0.82 + 0.18 * sin(uTime * 2.2 + vUv.y * 18.0);
            float a = (0.06 + fres * 0.3) * top * (1.0 - vUv.y * 0.6) * flick * uIntensity;
            gl_FragColor = vec4(uColor, a);
          }`,
        transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide
      });
      const cone = new T.Mesh(coneGeo, mat);
      const a = (i / 3) * Math.PI * 2 + 0.4;
      cone.position.set(Math.sin(a) * 2.2, 4.6, Math.cos(a) * 2.2);
      cone.rotation.z = Math.sin(a) * 0.12;
      scene.add(cone);
      state.cones.push({ mat, mesh: cone, baseX: cone.position.x, baseZ: cone.position.z });
    }
  }

  /* ── 홀로그램 전략 테이블 ─────────────────────────────────────────────── */
  function buildTable() {
    const scene = state.scene;
    const g = new T.Group();
    g.position.y = 0;
    scene.add(g);
    state.tableGroup = g;

    const dark = new T.MeshStandardMaterial({ color: 0x05080f, metalness: 0.9, roughness: 0.42, envMapIntensity: 0.25 });
    const mid = new T.MeshStandardMaterial({ color: 0x0d1726, metalness: 0.9, roughness: 0.34, envMapIntensity: 0.4 });
    const trim = new T.MeshStandardMaterial({ color: 0x082237, metalness: 0.7, roughness: 0.22, emissive: 0x2f8fc4, emissiveIntensity: 0.28 });
    const trimMat = trim;

    const base = new T.Mesh(new T.CylinderGeometry(3.05, 3.5, 0.55, 64), dark);
    base.position.y = 0.3; base.castShadow = true; base.receiveShadow = true; g.add(base);
    const baseRing = new T.Mesh(new T.TorusGeometry(3.5, 0.05, 8, 96), trimMat);
    baseRing.rotation.x = Math.PI / 2; baseRing.position.y = 0.03; g.add(baseRing);
    const neck = new T.Mesh(new T.CylinderGeometry(2.2, 2.7, 0.42, 48), mid);
    neck.position.y = 0.72; neck.castShadow = true; g.add(neck);
    const underGlowMat = new T.MeshBasicMaterial({ color: 0x3ad7ff, transparent: true, opacity: 0.26, blending: T.AdditiveBlending, depthWrite: false });
    const underGlow = new T.Mesh(new T.TorusGeometry(2.35, 0.06, 8, 96), underGlowMat);
    state.underGlowMat = underGlowMat;
    underGlow.rotation.x = Math.PI / 2; underGlow.position.y = 0.9; g.add(underGlow);

    const glass = new T.Mesh(new T.CylinderGeometry(3.3, 3.3, 0.1, 72), new T.MeshPhysicalMaterial({
      color: 0x01040a, metalness: 0.0, roughness: 0.42, clearcoat: 0.4, clearcoatRoughness: 0.3,
      transparent: true, opacity: 1.0, envMapIntensity: 0.08
    }));
    glass.position.y = TABLE_Y - 0.06; glass.receiveShadow = true; g.add(glass);

    const rim = new T.Mesh(new T.TorusGeometry(3.32, 0.055, 8, 128), trimMat);
    rim.rotation.x = Math.PI / 2; rim.position.y = TABLE_Y; g.add(rim);
    state.trimMat = trimMat;

    const screen = new T.Mesh(new T.CircleGeometry(3.02, 96), new T.MeshBasicMaterial({ color: 0x02050b }));
    screen.rotation.x = -Math.PI / 2;
    screen.position.y = TABLE_Y + 0.005;
    g.add(screen);

    // 상판 각인 링 + 12시 방향 틱 (구조가 보이는 전략 테이블)
    const topRingMat = new T.MeshBasicMaterial({ color: 0xffc46b, transparent: true, opacity: 0.3, blending: T.AdditiveBlending, depthWrite: false });
    for (const rr of [1.05, 2.2, 2.95]) {
      const tr = new T.Mesh(new T.TorusGeometry(rr, 0.009, 6, 120), topRingMat);
      tr.rotation.x = Math.PI / 2;
      tr.position.y = TABLE_Y + 0.012;
      g.add(tr);
    }
    for (let i = 0; i < 24; i += 1) {
      const a = (i / 24) * Math.PI * 2;
      const tick = new T.Mesh(box(0.09, 0.006, 0.022), topRingMat);
      tick.position.set(Math.sin(a) * 3.12, TABLE_Y + 0.012, Math.cos(a) * 3.12);
      tick.rotation.y = a;
      g.add(tick);
    }
    for (let i = 0; i < 6; i += 1) {
      const a = (i / 6) * Math.PI * 2;
      const spoke = new T.Mesh(box(0.012, 0.005, 1.85), topRingMat);
      spoke.position.set(Math.sin(a) * 1.98, TABLE_Y + 0.011, Math.cos(a) * 1.98);
      spoke.rotation.y = a;
      g.add(spoke);
    }
    state.topRingMat = topRingMat;

    // 베이스 패널링
    const seamMat = new T.MeshBasicMaterial({ color: 0x2f8fc4, transparent: true, opacity: 0.35, blending: T.AdditiveBlending, depthWrite: false });
    for (let i = 0; i < 20; i += 1) {
      const a = (i / 20) * Math.PI * 2;
      const seam = new T.Mesh(box(0.02, 0.4, 0.02), seamMat);
      seam.position.set(Math.sin(a) * 3.28, 0.3, Math.cos(a) * 3.28);
      g.add(seam);
    }
    state.seamMat = seamMat;

    // 대형 발광 링 3겹(회전)
    state.ringMats = [];
    state.rings = [];
    const specs = [
      { r: 2.15, t: 0.018, y: TABLE_Y + 0.06, speed: 0.22, tilt: 0 },
      { r: 2.62, t: 0.022, y: TABLE_Y + 0.1, speed: -0.16, tilt: 0 },
      { r: 3.02, t: 0.026, y: TABLE_Y + 0.14, speed: 0.1, tilt: 0 }
    ];
    for (const s of specs) {
      const mat = new T.MeshBasicMaterial({ color: 0x6fe3ff, transparent: true, opacity: 0.55, blending: T.AdditiveBlending, depthWrite: false });
      const ring = new T.Mesh(new T.TorusGeometry(s.r, s.t, 8, 160), mat);
      ring.rotation.x = Math.PI / 2;
      ring.position.y = s.y;
      g.add(ring);
      state.ringMats.push(mat);
      state.rings.push({ mesh: ring, speed: s.speed, mat });
    }

    // 홀로그램 디스크 셰이더
    const holoMat = new T.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 }, uIntensity: { value: 1 },
        uColor: { value: new T.Color(0x38bdf8) }, uColor2: { value: new T.Color(0xc084fc) }, uAlert: { value: 0 }
      },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: `
        uniform float uTime; uniform float uIntensity; uniform vec3 uColor; uniform vec3 uColor2; uniform float uAlert;
        varying vec2 vUv;
        void main(){
          vec2 p = vUv * 2.0 - 1.0;
          float r = length(p);
          if (r > 1.0) discard;
          float a = atan(p.y, p.x);
          float rot = a + uTime * 0.22;
          float ring1 = smoothstep(0.035, 0.0, abs(fract(r * 3.2 - uTime * 0.14) - 0.5) - 0.42);
          float ring2 = smoothstep(0.05, 0.0, abs(fract(r * 7.0 + uTime * 0.07) - 0.5) - 0.46);
          float seg = step(0.42, fract(rot * 2.546 + r * 3.0));
          float scan = smoothstep(0.02, 0.0, abs(r - fract(uTime * 0.16) * 1.05));
          float sweepA = mod(uTime * 0.7, 6.2831853);
          float da = abs(mod(a - sweepA + 3.1415926, 6.2831853) - 3.1415926);
          float radar = smoothstep(0.5, 0.0, da) * smoothstep(0.1, 0.9, r) * 0.4;
          float core = exp(-r * r * 9.0);
          float dots = 1.0 - smoothstep(0.06, 0.13, length(fract(p * 7.0) - 0.5));
          vec3 col = mix(uColor, uColor2, 0.5 + 0.5 * sin(a * 3.0 + uTime * 0.6 + r * 4.0));
          col = mix(col, vec3(1.0, 0.2, 0.15), uAlert * 0.9);
          float edge = smoothstep(0.55, 0.98, r);
          float alpha = (ring1 * 0.3 * (0.3 + seg))
                        * (0.3 + 0.8 * edge) * uIntensity
                        + scan * 0.18 + core * 0.1 + radar;
          gl_FragColor = vec4(col, alpha);
        }`,
      transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide
    });
    holoMat.uniforms.uIntensity.value = 0.4;
    const disc = new T.Mesh(new T.CircleGeometry(3.05, 96), holoMat);
    disc.rotation.x = -Math.PI / 2;
    disc.position.y = TABLE_Y + 0.02;
    g.add(disc);
    state.holoMat = holoMat;

    // 코어
    const coreGroup = new T.Group();
    coreGroup.position.y = TABLE_Y + 0.75;
    g.add(coreGroup);
    state.coreGroup = coreGroup;

    const inner = new T.Mesh(new T.SphereGeometry(0.16, 24, 18), new T.MeshBasicMaterial({ color: 0xbfeaff, toneMapped: false }));
    coreGroup.add(inner);
    state.coreInner = inner;

    const wireA = new T.Mesh(new T.IcosahedronGeometry(0.46, 1), new T.MeshBasicMaterial({
      color: 0x7fe7ff, wireframe: true, transparent: true, opacity: 0.9, blending: T.AdditiveBlending, depthWrite: false
    }));
    coreGroup.add(wireA);
    state.coreWireA = wireA;

    const wireB = new T.Mesh(new T.IcosahedronGeometry(0.8, 0), new T.MeshBasicMaterial({
      color: 0xc084fc, wireframe: true, transparent: true, opacity: 0.55, blending: T.AdditiveBlending, depthWrite: false
    }));
    coreGroup.add(wireB);
    state.coreWireB = wireB;

    const pillarMat = new T.MeshBasicMaterial({ color: 0xffc46b, transparent: true, opacity: 0.12, blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide });
    const pillar = new T.Mesh(new T.CylinderGeometry(0.55, 2.2, 6.2, 32, 1, true), pillarMat);
    pillar.position.y = TABLE_Y + 3.1;
    g.add(pillar);
    state.corePillarMat = pillarMat;

    const glowTex = radialTexture();
    const glow = new T.Sprite(new T.SpriteMaterial({
      map: glowTex, color: 0x7fe7ff, transparent: true, opacity: 0.9,
      blending: T.AdditiveBlending, depthWrite: false, toneMapped: false
    }));
    glow.scale.set(2.0, 2.0, 1);
    glow.material.opacity = 0.38;
    coreGroup.add(glow);
    state.coreGlow = glow;

    // 코어 주위 부유 조각
    state.shards = [];
    for (let i = 0; i < 10; i += 1) {
      const shard = new T.Mesh(new T.TetrahedronGeometry(0.05 + Math.random() * 0.05), new T.MeshBasicMaterial({
        color: i % 2 ? 0x9ad9ff : 0xd3a4ff, transparent: true, opacity: 0.9, blending: T.AdditiveBlending, depthWrite: false
      }));
      const a = (i / 10) * Math.PI * 2;
      shard.position.set(Math.cos(a) * 1.05, Math.sin(a * 2) * 0.35, Math.sin(a) * 1.05);
      coreGroup.add(shard);
      state.shards.push({ mesh: shard, a, r: 0.9 + (i % 3) * 0.12, sp: 0.15 + (i % 4) * 0.05 });
    }

    // 테이블 위 홀로그램 글러브(전술 지구본)
    const globe = new T.Mesh(new T.SphereGeometry(0.55, 14, 10), new T.MeshBasicMaterial({
      color: 0x6fe3ff, wireframe: true, transparent: true, opacity: 0.16,
      blending: T.AdditiveBlending, depthWrite: false
    }));
    globe.position.set(0, TABLE_Y + 2.15, 0);
    scene.add(globe);
    state.globe = globe;
    const globeRing = new T.Mesh(new T.TorusGeometry(0.72, 0.006, 5, 72), new T.MeshBasicMaterial({
      color: 0x9fe9ff, transparent: true, opacity: 0.3, blending: T.AdditiveBlending, depthWrite: false
    }));
    globeRing.position.set(0, TABLE_Y + 2.15, 0);
    globeRing.rotation.x = 1.2;
    scene.add(globeRing);
    state.globeRing = globeRing;

    // 홀로그램 안건 패널
    const c = root.document.createElement('canvas');
    c.width = 1024; c.height = 224;
    state.topicCanvas = c;
    state.topicCtx = c.getContext('2d');
    const tex = new T.CanvasTexture(c);
    tex.minFilter = T.LinearFilter;
    state.topicTex = tex;
    const tmat = new T.MeshBasicMaterial({
      map: tex, transparent: true, opacity: 0.94,
      depthWrite: false, side: T.DoubleSide, toneMapped: false
    });
    state.topicPlane = null;

    // 테이블 프로젝터 빛기둥 4기
    const projMat = new T.MeshBasicMaterial({ color: 0x49c8ff, transparent: true, opacity: 0.16, blending: T.AdditiveBlending, depthWrite: false });
    const projGroup = new T.Group();
    g.add(projGroup);
    for (let i = 0; i < 4; i += 1) {
      const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
      const m = new T.Mesh(new T.CylinderGeometry(0.02, 0.06, 1.5, 6, 1, true), projMat);
      m.position.set(Math.sin(a) * 2.85, TABLE_Y + 0.72, Math.cos(a) * 2.85);
      m.rotation.z = Math.sin(a) * 0.1;
      projGroup.add(m);
    }
    compact(projGroup, false);
  }

  function drawTopic(text) {
    const c = state.topicCanvas, g = state.topicCtx;
    if (!c || !g) return;
    const t = String(text || '').trim();
    if (t === state.topicText) return;
    state.topicText = t;
    g.clearRect(0, 0, 1024, 224);
    g.fillStyle = 'rgba(3,8,16,0.72)';
    g.beginPath();
    if (g.roundRect) g.roundRect(6, 6, 1012, 212, 26); else g.rect(6, 6, 1012, 212);
    g.fill();
    g.strokeStyle = 'rgba(90,190,255,0.45)'; g.lineWidth = 2; g.stroke();
    g.font = '600 20px "Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",sans-serif';
    g.fillStyle = 'rgba(122,214,255,0.9)';
    g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    g.fillText('LIVE BRIEF', 46, 52);
    g.strokeStyle = 'rgba(90,190,255,0.5)';
    g.lineWidth = 2;
    g.beginPath(); g.moveTo(46, 66); g.lineTo(978, 66); g.stroke();
    g.font = '700 44px "Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",sans-serif';
    g.fillStyle = 'rgba(232,246,255,0.98)';
    g.shadowColor = 'rgba(70,190,255,0.85)';
    g.shadowBlur = 22;
    const words = t.split(/\s+/);
    const lines = [];
    let line = '';
    for (const w of words) {
      const next = line ? `${line} ${w}` : w;
      if (g.measureText(next).width > 900 && line) { lines.push(line); line = w; }
      else line = next;
      if (lines.length === 1) break;
    }
    if (line) lines.push(line);
    lines.slice(0, 2).forEach((ln, i) => {
      g.fillText(ln, 46, 126 + i * 54);
    });
    g.shadowBlur = 0;
    state.topicTex.needsUpdate = true;
  }

  // 네온 림 실루엣 — 어두운 무대에서 캐릭터 윤곽이 살아나게 하는 역광 외곽선
  function addOutline(av) {
    const chassis = av.chassis, head = av.head;
    if (!chassis || !head) return;
    av.body.updateMatrixWorld(true);
    const inv = new T.Matrix4().copy(av.body.matrixWorld).invert();
    const geos = [];
    for (const g of [chassis, head]) {
      for (const m of g.children) {
        if (!m || !m.isMesh) continue;
        m.updateMatrixWorld(true);
        const local = new T.Matrix4().multiplyMatrices(inv, m.matrixWorld);
        const geo = m.geometry.clone();
        geo.applyMatrix4(local);
        geos.push(geo);
      }
    }
    if (!geos.length) return;
    let merged = null;
    try { merged = T.BufferGeometryUtils.mergeBufferGeometries(geos, false); } catch (_) { merged = null; }
    if (!merged) return;
    const mat = new T.MeshBasicMaterial({
      color: av.meta.color, side: T.BackSide, transparent: true, opacity: 0.55,
      blending: T.AdditiveBlending, depthWrite: false, toneMapped: false
    });
    const outline = new T.Mesh(merged, mat);
    outline.scale.setScalar(1.05);
    outline.renderOrder = -1;
    av.body.add(outline);
    av.outline = outline;
  }

  /* ── 아바타 소재 ─────────────────────────────────────────────────────── */
  function materialsFor(color) {
    return {
      dark: new T.MeshStandardMaterial({ color: 0x070b12, metalness: 0.95, roughness: 0.36, envMapIntensity: 0.7 }),
      mid: new T.MeshStandardMaterial({ color: 0x151f2e, metalness: 0.93, roughness: 0.26, envMapIntensity: 0.85 }),
      trim: new T.MeshStandardMaterial({ color: 0x0a121c, metalness: 0.75, roughness: 0.26, emissive: color, emissiveIntensity: 0.7, envMapIntensity: 1.2 }),
      glow: new T.MeshStandardMaterial({ color: 0x000000, emissive: color, emissiveIntensity: 2.4, toneMapped: false }),
      visor: new T.MeshStandardMaterial({ color: 0x000000, emissive: color, emissiveIntensity: 2.8, toneMapped: false }),
      glass: new T.MeshPhysicalMaterial({ color: 0x0b2036, metalness: 0.2, roughness: 0.06, clearcoat: 1, transparent: true, opacity: 0.55, envMapIntensity: 1.6 })
    };
  }

  const PAD_TEX = null;

  function buildAvatar(meta, position, rotation, scale, isGuest) {
    const mats = materialsFor(meta.color);
    const av = {
      id: meta.id, meta, mats, headY: 2.62, phase: Math.random() * Math.PI * 2,
      status: 'idle', speaking: false, hoverBase: position.y, isGuest: Boolean(isGuest),
      parts: {}, extras: {}, group: null
    };

    const group = new T.Group();
    group.position.copy(position);
    group.rotation.y = rotation;
    group.scale.setScalar(scale || 1);
    state.scene.add(group);
    av.group = group;

    const body = new T.Group();
    group.add(body);
    av.body = body;
    const chassis = new T.Group();
    body.add(chassis);
    av.chassis = chassis;

    // ── 골반 · 허리 · 흉갑 ────────────────────────────────────────────
    part(chassis, cyl(0.27, 0.33, 0.24, 12), mats.dark, 0, 1.03, 0);
    part(chassis, tor(0.31, 0.028, 8, 24), mats.trim, 0, 1.16, 0, Math.PI / 2);
    part(chassis, cyl(0.33, 0.28, 0.3, 12), mats.mid, 0, 1.34, 0);
    part(chassis, cyl(0.43, 0.31, 0.46, 14), mats.dark, 0, 1.65, 0);
    part(chassis, box(0.62, 0.32, 0.18), mats.mid, 0, 1.68, 0.28);
    part(chassis, box(0.42, 0.14, 0.05), mats.trim, 0, 1.72, 0.37);
    part(chassis, tor(0.3, 0.05, 8, 24), mats.mid, 0, 1.9, 0, Math.PI / 2);
    part(chassis, box(0.5, 0.4, 0.18), mats.dark, 0, 1.6, -0.3);
    // 등 뒤 파워팩 · 스파인 · 힙 스커트 (실루엣을 만드는 장갑판)
    part(chassis, box(0.5, 0.52, 0.2), mats.dark, 0, 1.66, -0.42);
    part(chassis, box(0.34, 0.1, 0.06), mats.trim, 0, 1.82, -0.53);
    part(chassis, box(0.34, 0.1, 0.06), mats.trim, 0, 1.52, -0.53);
    part(chassis, cyl(0.07, 0.09, 0.34, 10), mats.mid, 0.22, 1.62, -0.5);
    part(chassis, cyl(0.07, 0.09, 0.34, 10), mats.mid, -0.22, 1.62, -0.5);
    part(chassis, cyl(0.055, 0.055, 0.03, 10), mats.glow, 0.22, 1.45, -0.5);
    part(chassis, cyl(0.055, 0.055, 0.03, 10), mats.glow, -0.22, 1.45, -0.5);
    for (let i = 0; i < 3; i += 1) part(chassis, box(0.06, 0.07, 0.04), mats.trim, 0, 1.7 - i * 0.12, -0.54);
    part(chassis, box(0.34, 0.26, 0.12), mats.mid, 0, 0.98, 0.24, 0.22, 0, 0);
    part(chassis, box(0.2, 0.22, 0.1), mats.dark, 0.36, 0.94, 0.1, 0, 0.5, 0.25);
    part(chassis, box(0.2, 0.22, 0.1), mats.dark, -0.36, 0.94, 0.1, 0, -0.5, -0.25);
    part(chassis, box(0.1, 0.1, 0.05), mats.trim, 0.19, 1.58, 0.38);
    part(chassis, box(0.1, 0.1, 0.05), mats.trim, -0.19, 1.58, 0.38);
    for (let i = 0; i < 3; i += 1) part(chassis, box(0.09, 0.05, 0.05), mats.mid, 0, 1.32 - i * 0.09, -0.35);
    part(chassis, tor(0.2, 0.014, 5, 24, 0), mats.trim, 0.3, 1.3, -0.12, 0.5, 0, 1.1);
    part(chassis, tor(0.2, 0.014, 5, 24, 0), mats.trim, -0.3, 1.3, -0.12, 0.5, 0, -1.1);

    // 흉부 리액터
    part(chassis, cyl(0.18, 0.18, 0.09, 24), mats.mid, 0, 1.6, 0.33, Math.PI / 2);
    const core = part(chassis, sph(0.115, 20, 14), mats.glow, 0, 1.6, 0.4);
    part(chassis, tor(0.19, 0.016, 8, 28), mats.trim, 0, 1.6, 0.4);
    part(chassis, tor(0.24, 0.01, 6, 28), mats.trim, 0, 1.6, 0.395);
    av.parts.core = core;

    // ── 머리 ──────────────────────────────────────────────────────────
    const head = new T.Group();
    head.position.set(0, 2.1, 0);
    body.add(head);
    av.head = head;
    part(head, cyl(0.09, 0.12, 0.16, 10), mats.dark, 0, -0.07, 0);
    part(head, tor(0.14, 0.022, 6, 20), mats.trim, 0, -0.15, 0, Math.PI / 2);
    part(head, sph(0.225, 24, 18), mats.mid, 0, 0.13, 0, 0, 0, 0, 1, 1.1, 0.98);
    part(head, sph(0.25, 24, 16, 0, Math.PI * 2, 0, Math.PI * 0.58), mats.dark, 0, 0.145, 0);
    part(head, box(0.3, 0.24, 0.1), mats.dark, 0, 0.09, 0.15);
    const visor = part(head, box(0.26, 0.068, 0.05), mats.visor, 0, 0.14, 0.215);
    part(head, box(0.31, 0.028, 0.075), mats.trim, 0, 0.235, 0.19);
    part(head, box(0.18, 0.065, 0.09), mats.dark, 0, -0.03, 0.135);
    part(head, box(0.05, 0.17, 0.13), mats.mid, 0.2, 0.06, 0.11, 0, 0.18, 0);
    part(head, box(0.05, 0.17, 0.13), mats.mid, -0.2, 0.06, 0.11, 0, -0.18, 0);
    part(head, cyl(0.055, 0.055, 0.07, 10), mats.trim, 0.26, 0.11, 0, 0, 0, Math.PI / 2);
    part(head, cyl(0.055, 0.055, 0.07, 10), mats.trim, -0.26, 0.11, 0, 0, 0, Math.PI / 2);
    part(head, box(0.16, 0.18, 0.08), mats.mid, 0, 0.12, -0.21);
    part(head, box(0.1, 0.03, 0.03), mats.trim, 0, 0.18, -0.26);
    part(head, box(0.03, 0.14, 0.03), mats.glow, 0.12, 0.12, -0.24);
    part(head, box(0.03, 0.14, 0.03), mats.glow, -0.12, 0.12, -0.24);
    part(head, cyl(0.016, 0.016, 0.26, 6), mats.trim, 0.15, 0.34, -0.02);
    part(head, sph(0.03, 8, 8), mats.glow, 0.15, 0.48, -0.02);
    av.parts.visor = visor;

    // ── 어깨 · 팔 ─────────────────────────────────────────────────────
    function makeArm(side) {
      const rootArm = new T.Group();
      rootArm.position.set(0.52 * side, 1.82, 0);
      body.add(rootArm);
      part(rootArm, sph(0.2, 16, 12), mats.dark, 0, 0, 0, 0, 0, 0, 1.15, 0.82, 1.12);
      part(rootArm, box(0.28, 0.12, 0.32), mats.mid, 0.05 * side, -0.02, 0, 0, 0, 0.12 * side);
      part(rootArm, box(0.22, 0.06, 0.26), mats.trim, 0.04 * side, 0.12, 0, 0, 0, 0.12 * side);
      part(rootArm, tor(0.1, 0.012, 6, 20), mats.trim, 0, -0.44, 0, Math.PI / 2);
      part(rootArm, tor(0.115, 0.02, 8, 18), mats.trim, 0, -0.07, 0, Math.PI / 2);
      part(rootArm, cyl(0.075, 0.065, 0.36, 10), mats.mid, 0, -0.29, 0);
      part(rootArm, box(0.13, 0.2, 0.14), mats.dark, 0, -0.25, 0.03);
      part(rootArm, sph(0.075, 12, 10), mats.trim, 0, -0.49, 0);
      const fore = new T.Group();
      fore.position.set(0, -0.51, 0);
      rootArm.add(fore);
      part(fore, cyl(0.082, 0.07, 0.34, 10), mats.mid, 0, -0.18, 0);
      part(fore, tor(0.075, 0.014, 8, 18), mats.trim, 0, -0.36, 0, Math.PI / 2);
      part(fore, box(0.15, 0.16, 0.07), mats.dark, 0, -0.46, 0);
      for (let i = 0; i < 3; i += 1) part(fore, box(0.032, 0.12, 0.045), mats.trim, (i - 1) * 0.046, -0.56, 0.01);
      const pad = part(fore, plane(0.3, 0.2), new T.MeshBasicMaterial({
        map: gridTexture(), color: meta.color, transparent: true, opacity: 0.5,
        blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide
      }), 0, -0.52, 0.16, -1.15, 0, 0);
      return { root: rootArm, fore, pad };
    }
    av.armR = makeArm(1);
    av.armL = makeArm(-1);

    // ── 다리 ──────────────────────────────────────────────────────────
    for (const side of [-1, 1]) {
      part(chassis, box(0.18, 0.26, 0.32), mats.dark, 0.23 * side, 0.95, 0);
      part(chassis, box(0.1, 0.22, 0.2), mats.trim, 0.32 * side, 0.9, 0.06, 0, 0, 0.18 * side);
      part(chassis, cyl(0.095, 0.08, 0.42, 10), mats.mid, 0.22 * side, 0.72, 0);
      part(chassis, box(0.12, 0.26, 0.18), mats.dark, 0.27 * side, 0.74, 0.03, 0, 0, 0.08 * side);
      part(chassis, sph(0.075, 10, 8), mats.trim, 0.22 * side, 0.5, 0);
      part(chassis, cyl(0.06, 0.085, 0.36, 8), mats.dark, 0.22 * side, 0.31, 0);
      part(chassis, tor(0.07, 0.012, 5, 16), mats.trim, 0.22 * side, 0.13, 0, Math.PI / 2);
      part(chassis, box(0.15, 0.09, 0.28), mats.mid, 0.22 * side, 0.08, 0.04);
    }

    // ── 부유 베이스 링 ────────────────────────────────────────────────
    const ringMat = new T.MeshBasicMaterial({ color: meta.color, transparent: true, opacity: 0.5, blending: T.AdditiveBlending, depthWrite: false });
    const halo = new T.Mesh(tor(0.66, 0.018, 8, 48), ringMat);
    halo.rotation.x = Math.PI / 2;
    halo.position.y = 0.22;
    group.add(halo);
    av.halo = halo;
    const disc = new T.Mesh(new T.PlaneGeometry(2.1, 2.1), new T.MeshBasicMaterial({
      map: radialTexture(), color: meta.color, transparent: true, opacity: 0.16,
      blending: T.AdditiveBlending, depthWrite: false
    }));
    disc.rotation.x = -Math.PI / 2;
    disc.position.y = 0.03;
    group.add(disc);
    av.disc = disc;

    const statusRing = new T.Mesh(tor(0.86, 0.02, 6, 48), new T.MeshBasicMaterial({
      color: 0x2b6f9c, transparent: true, opacity: 0.38, blending: T.AdditiveBlending, depthWrite: false
    }));
    statusRing.rotation.x = Math.PI / 2;
    statusRing.position.y = 0.05;
    group.add(statusRing);
    av.statusRing = statusRing;

    // ── 캐릭터별 고유 실루엣 ──────────────────────────────────────────
    addVariant(av, meta.variant, mats);

    // 드로우콜 예산: 정적 몸통/머리/팔을 재질별 1메시로 병합
    compact(chassis, true);
    compact(head, false);
    compact(av.armR.root, false);
    compact(av.armR.fore, false);
    compact(av.armL.root, false);
    compact(av.armL.fore, false);
    addOutline(av);

    // ── 좌석 조명 ─────────────────────────────────────────────────────
    const light = new T.PointLight(meta.color, isGuest ? 0.35 : 0.55, 7, 2);
    light.position.set(0, 1.7, 0.5);
    group.add(light);
    av.light = light;

    return av;
  }

  function addVariant(av, variant, mats) {
    const meta = av.meta;
    const body = av.body;
    if (variant === 'mungchi') {
      // 스카이 홀로그램 지휘관 — 등 뒤 3겹 홀로그램 윙 + 커맨더 크라운
      const wingMat = new T.MeshBasicMaterial({
        map: gridTexture(), color: 0x63d9ff, transparent: true, opacity: 0.42,
        blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide
      });
      const wings = new T.Group();
      wings.position.set(0, 1.72, -0.34);
      body.add(wings);
      for (const side of [-1, 1]) {
        for (let k = 0; k < 3; k += 1) {
          const w = new T.Mesh(new T.PlaneGeometry(1.35 - k * 0.22, 0.4 - k * 0.03), wingMat);
          w.position.set(side * (0.55 + k * 0.4), 0.18 - k * 0.3, -0.05 - k * 0.12);
          w.rotation.set(0, side * (0.5 + k * 0.1), side * (-0.3 - k * 0.14));
          wings.add(w);
        }
        const strut = part(body, cyl(0.02, 0.02, 0.9, 5), mats.trim, side * 0.48, 1.5, -0.36, 0, 0, side * -0.18);
        strut.rotation.x = 0.3;
      }
      av.extras.wings = wings;
      const crown = new T.Mesh(tor(0.34, 0.012, 6, 48), new T.MeshBasicMaterial({
        color: 0xa8ecff, transparent: true, opacity: 0.9, blending: T.AdditiveBlending, depthWrite: false
      }));
      crown.position.set(0, 2.62, 0);
      crown.rotation.x = Math.PI / 2;
      body.add(crown);
      av.extras.crown = crown;
      for (let i = 0; i < 5; i += 1) {
        const a = (i / 5) * Math.PI * 2;
        const tick = new T.Mesh(box(0.03, 0.1, 0.03), mats.glow);
        tick.position.set(Math.cos(a) * 0.34, 2.62, Math.sin(a) * 0.34);
        body.add(tick);
      }
    } else if (variant === 'codex') {
      // 에메랄드 사이버 아키텍트 — 듀얼 코드 링 + 각진 크레스트
      const crest = new T.Mesh(octa(0.16, 0), mats.glow);
      crest.scale.set(0.7, 1.2, 0.7);
      crest.position.set(0, 2.48, -0.02);
      body.add(crest);
      av.extras.crest = crest;
      const rings = new T.Group();
      rings.position.set(0, 2.14, 0);
      body.add(rings);
      for (let k = 0; k < 2; k += 1) {
        const r = new T.Mesh(tor(0.5 + k * 0.13, 0.008, 6, 64), new T.MeshBasicMaterial({
          color: 0x4bffc8, transparent: true, opacity: 0.75 - k * 0.2, blending: T.AdditiveBlending, depthWrite: false
        }));
        r.rotation.set(1.15 + k * 0.22, 0.3 * k, 0.2 * k);
        rings.add(r);
        for (let i = 0; i < 10; i += 1) {
          const a = (i / 10) * Math.PI * 2;
          const bit = new T.Mesh(box(0.05, 0.012, 0.012), mats.glow);
          bit.position.set(Math.cos(a) * (0.5 + k * 0.13), Math.sin(a) * (0.5 + k * 0.13), 0);
          r.add(bit);
        }
      }
      av.extras.rings = rings;
    } else if (variant === 'claude') {
      // 오렌지 전략가 — 코어 망토 + 왼팔 실드
      const capeMat = new T.MeshStandardMaterial({
        color: 0x1a0d05, metalness: 0.5, roughness: 0.5, emissive: 0xff7a2f, emissiveIntensity: 0.22,
        transparent: true, opacity: 0.92, side: T.DoubleSide
      });
      const cape = new T.Group();
      cape.position.set(0, 1.72, -0.36);
      body.add(cape);
      for (let i = 0; i < 3; i += 1) {
        const seg = new T.Mesh(new T.PlaneGeometry(0.26, 0.9 + i * 0.14, 1, 4), capeMat);
        seg.position.set((i - 1) * 0.2, -0.5 - i * 0.05, -i * 0.03);
        seg.rotation.set(0.22, (i - 1) * 0.3, (i - 1) * 0.08);
        cape.add(seg);
      }
      av.extras.cape = cape;
      const shield = new T.Mesh(new T.CylinderGeometry(0.23, 0.23, 0.045, 24, 1, false, -1.0, 2.0), new T.MeshPhysicalMaterial({
        color: 0x3a2410, metalness: 0.85, roughness: 0.2, emissive: 0xff9a3d, emissiveIntensity: 0.5, clearcoat: 1
      }));
      shield.rotation.set(Math.PI / 2, 0, 0.2);
      shield.position.set(0, -0.52, 0.1);
      av.armL.fore.add(shield);
      av.extras.shield = shield;
    } else if (variant === 'gemini') {
      // 인디고 비전 — 떠다니는 다면체 프리즘 위성 2기
      const sats = new T.Group();
      sats.position.set(0, 2.1, 0);
      body.add(sats);
      const satMat = new T.MeshStandardMaterial({ color: 0x1a1f45, metalness: 1, roughness: 0.15, emissive: 0x7c9dff, emissiveIntensity: 0.9 });
      for (let i = 0; i < 2; i += 1) {
        const s = new T.Mesh(octa(0.11, 0), satMat);
        sats.add(s);
      }
      av.extras.sats = sats;
      const prism = new T.Mesh(octa(0.13, 0), mats.glow);
      prism.position.set(0, 1.55, 0.5);
      body.add(prism);
      av.extras.prism = prism;
      for (const side of [-1, 1]) {
        const ant = part(body, cyl(0.012, 0.012, 0.34, 5), mats.trim, side * 0.2, 2.52, -0.02, 0, 0, side * 0.35);
        ant.rotation.z = side * 0.35;
      }
    } else if (variant === 'grok') {
      // 퍼플 터보 — 쌍날개 에너지 핀 + 어깨 스파이크
      const fins = new T.Group();
      fins.position.set(0, 1.78, -0.3);
      body.add(fins);
      for (const side of [-1, 1]) {
        const blade = new T.Mesh(box(0.05, 1.45, 0.36), new T.MeshStandardMaterial({
          color: 0x1b1030, metalness: 0.95, roughness: 0.18, emissive: 0xb45cff, emissiveIntensity: 1.1
        }));
        blade.position.set(side * 0.34, 0.4, -0.05);
        blade.rotation.z = side * 0.32;
        blade.rotation.x = -0.18;
        fins.add(blade);
        const edge = new T.Mesh(box(0.02, 1.1, 0.02), mats.glow);
        edge.position.set(side * (0.3 + Math.sin(side * 0.32) * 0.1), 0.32, 0.08);
        edge.rotation.z = side * 0.32;
        fins.add(edge);
        part(body, new T.ConeGeometry(0.07, 0.26, 5), mats.mid, side * 0.6, 2.0, 0);
      }
      av.extras.fins = fins;
    } else if (variant === 'muse') {
      // 뮤즈 — 부유 파편 고리
      const ring = new T.Group();
      ring.position.set(0, 1.9, 0);
      body.add(ring);
      for (let i = 0; i < 7; i += 1) {
        const shard = new T.Mesh(new T.TetrahedronGeometry(0.07), new T.MeshBasicMaterial({
          color: i % 2 ? 0xff9ad8 : 0xffe1a8, transparent: true, opacity: 0.95,
          blending: T.AdditiveBlending, depthWrite: false
        }));
        const a = (i / 7) * Math.PI * 2;
        shard.position.set(Math.cos(a) * 0.78, Math.sin(a * 2) * 0.2, Math.sin(a) * 0.78);
        ring.add(shard);
      }
      av.extras.museRing = ring;
      const halo = new T.Mesh(tor(0.3, 0.01, 6, 40), new T.MeshBasicMaterial({ color: 0xffc6ec, transparent: true, opacity: 0.9, blending: T.AdditiveBlending, depthWrite: false }));
      halo.position.set(0, 2.6, 0);
      halo.rotation.x = Math.PI / 2;
      body.add(halo);
      av.extras.museHalo = halo;
    } else if (variant === 'keyring') {
      // 키링 — 허리 열쇠 고리
      const ring = new T.Group();
      ring.position.set(0.42, 1.05, 0.12);
      body.add(ring);
      const ringMat = new T.MeshStandardMaterial({ color: 0xffd166, metalness: 1, roughness: 0.18, emissive: 0xffa62f, emissiveIntensity: 0.55 });
      const hoop = new T.Mesh(tor(0.14, 0.022, 8, 28), ringMat);
      hoop.rotation.y = Math.PI / 2;
      ring.add(hoop);
      for (let i = 0; i < 4; i += 1) {
        const key = new T.Group();
        key.position.set(0, -0.16 - i * 0.09, 0.02 + (i % 2) * 0.06);
        key.rotation.z = (i - 1.5) * 0.12;
        const stem = new T.Mesh(box(0.02, 0.16, 0.02), ringMat);
        key.add(stem);
        const bow = new T.Mesh(tor(0.045, 0.012, 6, 16), ringMat);
        bow.position.y = 0.09;
        key.add(bow);
        ring.add(key);
      }
      av.extras.keys = ring;
    }
  }

  function buildCast() {
    for (const meta of CAST) {
      const a = rad(meta.angle);
      const pos = new T.Vector3(Math.sin(a) * SEAT_R, 0, Math.cos(a) * SEAT_R);
      const av = buildAvatar(meta, pos, a + Math.PI, 1.22, false);
      state.avatars.set(meta.id, av);
      buildSeatPad(av, meta, 0.92);
    }
  }

  function buildGuests() {
    for (const meta of GUESTS) {
      const a = rad(meta.angle);
      const pos = new T.Vector3(Math.sin(a) * meta.radius, meta.y, Math.cos(a) * meta.radius);
      const av = buildAvatar(meta, pos, a + Math.PI, 1.0, true);
      state.guests.set(meta.id, av);
      // 게스트 부유 플랫폼
      const padMat = new T.MeshStandardMaterial({ color: 0x111a2b, metalness: 0.9, roughness: 0.3 });
      const pad = new T.Mesh(new T.CylinderGeometry(1.15, 1.0, 0.16, 40), padMat);
      pad.position.set(pos.x, meta.y - 0.25, pos.z);
      state.scene.add(pad);
      const ring = new T.Mesh(tor(1.15, 0.02, 6, 64), new T.MeshBasicMaterial({ color: meta.color, transparent: true, opacity: 0.75, blending: T.AdditiveBlending, depthWrite: false }));
      ring.rotation.x = Math.PI / 2;
      ring.position.set(pos.x, meta.y - 0.16, pos.z);
      state.scene.add(ring);
      // 이름표(씬 루트에 두고 매 프레임 카메라를 바라보게 한다)
      const tex = nameTexture(meta.label, '#' + new T.Color(meta.color).getHexString());
      const label = new T.Mesh(new T.PlaneGeometry(2.1, 0.4), new T.MeshBasicMaterial({
        map: tex, transparent: true, opacity: 0.95, depthWrite: false, toneMapped: false, blending: T.AdditiveBlending
      }));
      label.position.set(pos.x, meta.y + 3.05, pos.z);
      state.scene.add(label);
      av.extras.label = label;
    }
    // 세 번째 게스트 슬롯(열린 자리)
    const a = rad(EMPTY_GUEST.angle);
    const pos = new T.Vector3(Math.sin(a) * EMPTY_GUEST.radius, 0, Math.cos(a) * EMPTY_GUEST.radius);
    const pad = new T.Mesh(new T.CylinderGeometry(1.0, 0.9, 0.14, 32), new T.MeshStandardMaterial({ color: 0x0b1220, metalness: 0.85, roughness: 0.4 }));
    pad.position.set(pos.x, 2.1, pos.z);
    state.scene.add(pad);
    const ring = new T.Mesh(tor(1.0, 0.015, 6, 56), new T.MeshBasicMaterial({ color: 0x3d6f99, transparent: true, opacity: 0.5, blending: T.AdditiveBlending, depthWrite: false }));
    ring.rotation.x = Math.PI / 2;
    ring.position.set(pos.x, 2.18, pos.z);
    state.scene.add(ring);
    const tex = nameTexture('GUEST · 대기석', '#7fa8cc');
    const label = new T.Mesh(new T.PlaneGeometry(1.8, 0.34), new T.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.75, depthWrite: false, toneMapped: false, blending: T.AdditiveBlending }));
    label.position.set(pos.x, 3.35, pos.z);
    state.scene.add(label);
    state.emptyGuestLabel = label;
  }

  function buildSeatPad(av, meta, scale) {
    const g = av.group;
    const padMat = new T.MeshStandardMaterial({ color: 0x0d1522, metalness: 0.92, roughness: 0.3 });
    const pad = new T.Mesh(new T.CylinderGeometry(1.02, 0.88, 0.14, 40), padMat);
    pad.position.y = 0.07;
    pad.receiveShadow = true;
    g.add(pad);
    const ring = new T.Mesh(tor(1.02, 0.022, 6, 64), new T.MeshBasicMaterial({
      color: meta.color, transparent: true, opacity: 0.7, blending: T.AdditiveBlending, depthWrite: false
    }));
    ring.rotation.x = Math.PI / 2;
    ring.position.y = 0.15;
    g.add(ring);
    av.padRing = ring;
  }

  /* ── 이펙트 ───────────────────────────────────────────────────────────── */
  function buildParticles() {
    // 데이터 먼지
    const N = state.lite ? 900 : 3600;
    const geo = new T.BufferGeometry();
    const pos = new Float32Array(N * 3);
    const size = new Float32Array(N);
    const phase = new Float32Array(N);
    for (let i = 0; i < N; i += 1) {
      const a = Math.random() * Math.PI * 2;
      const r = Math.sqrt(Math.random()) * 26;
      pos[i * 3] = Math.sin(a) * r;
      pos[i * 3 + 1] = Math.random() * 12;
      pos[i * 3 + 2] = Math.cos(a) * r;
      size[i] = 0.35 + Math.random() * 1.15;
      phase[i] = Math.random() * 6.28;
    }
    geo.setAttribute('position', new T.BufferAttribute(pos, 3));
    geo.setAttribute('aSize', new T.BufferAttribute(size, 1));
    geo.setAttribute('aPhase', new T.BufferAttribute(phase, 1));
    const mat = new T.ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uColor: { value: new T.Color(0x8fd8ff) }, uOpacity: { value: 0.3 }, uMap: { value: radialTexture() } },
      vertexShader: `
        attribute float aSize; attribute float aPhase;
        uniform float uTime; varying float vA;
        void main(){
          vec3 p = position;
          p.y = mod(p.y + uTime * 0.11 + aPhase * 0.4, 13.0);
          p.x += sin(uTime * 0.18 + aPhase) * 0.55;
          p.z += cos(uTime * 0.14 + aPhase * 1.3) * 0.45;
          vec4 mv = modelViewMatrix * vec4(p, 1.0);
          gl_PointSize = aSize * (190.0 / max(0.001, -mv.z));
          vA = 0.35 + 0.65 * (0.5 + 0.5 * sin(uTime * 0.9 + aPhase * 3.0));
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform vec3 uColor; uniform float uOpacity; uniform sampler2D uMap; varying float vA;
        void main(){
          vec4 t = texture2D(uMap, gl_PointCoord);
          gl_FragColor = vec4(uColor, t.a * vA * uOpacity);
        }`,
      transparent: true, depthWrite: false, blending: T.AdditiveBlending
    });
    const points = new T.Points(geo, mat);
    points.frustumCulled = false;
    state.scene.add(points);
    state.dust = points;
    state.dustMat = mat;

    // 에너지 스트림(좌석 → 코어)
    for (const meta of CAST) {
      const av = state.avatars.get(meta.id);
      if (!av) continue;
      const start = new T.Vector3(av.group.position.x, 1.6, av.group.position.z);
      const end = new T.Vector3(0, TABLE_Y + 0.55, 0);
      const mid = start.clone().lerp(end, 0.5);
      mid.y += 1.6 + Math.random() * 0.5;
      const curve = new T.CatmullRomCurve3([start, mid, end]);
      const geo2 = new T.TubeGeometry(curve, 48, 0.026, 6, false);
      const mat2 = new T.ShaderMaterial({
        uniforms: {
          uTime: { value: 0 }, uOpacity: { value: 0 },
          uColor: { value: new T.Color(meta.color) }
        },
        vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
        fragmentShader: `
          uniform float uTime; uniform float uOpacity; uniform vec3 uColor; varying vec2 vUv;
          void main(){
            float dash = smoothstep(0.42, 0.5, fract(vUv.x * 7.0 - uTime * 1.1));
            float head = smoothstep(0.9, 1.0, vUv.x);
            float a = uOpacity * (0.18 + dash * 0.85 + head * 0.5);
            gl_FragColor = vec4(mix(uColor, vec3(1.0), head * 0.7), a);
          }`,
        transparent: true, depthWrite: false, blending: T.AdditiveBlending
      });
      const tube = new T.Mesh(geo2, mat2);
      tube.frustumCulled = false;
      state.scene.add(tube);

      // 스트림 스파크(40점)
      const M = 36;
      const sp = new Float32Array(M * 3);
      const st = new Float32Array(M);
      for (let i = 0; i < M; i += 1) {
        st[i] = i / M;
        const p = curve.getPoint(st[i]);
        sp[i * 3] = p.x; sp[i * 3 + 1] = p.y; sp[i * 3 + 2] = p.z;
      }
      const sgeo = new T.BufferGeometry();
      sgeo.setAttribute('position', new T.BufferAttribute(sp, 3));
      sgeo.setAttribute('aT', new T.BufferAttribute(st, 1));
      const smat = new T.PointsMaterial({
        color: meta.color, size: 0.08, transparent: true, opacity: 0,
        blending: T.AdditiveBlending, depthWrite: false, map: radialTexture(), sizeAttenuation: true
      });
      const sparks = new T.Points(sgeo, smat);
      sparks.frustumCulled = false;
      state.scene.add(sparks);
      state.streams.set(meta.id, { tube, mat: mat2, sparks, smat, curve, t: 0, active: 0 });
    }

    // FINALE 섬광
    const flash = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial({
      map: radialTexture(), color: 0xffd08a, transparent: true, opacity: 0,
      blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide, toneMapped: false
    }));
    flash.position.set(0, TABLE_Y + 1.15, 0.4);
    flash.scale.set(0.1, 0.1, 1);
    flash.renderOrder = 5;
    state.scene.add(flash);
    state.flash = flash;

    // FINALE 쇼크웨이브 2겹
    state.shock = [];
    for (let i = 0; i < 2; i += 1) {
      const m = new T.Mesh(new T.RingGeometry(0.96, 1.0, 160), new T.MeshBasicMaterial({
        color: 0xffc86a, transparent: true, opacity: 0, blending: T.AdditiveBlending,
        side: T.DoubleSide, depthWrite: false, toneMapped: false
      }));
      m.rotation.x = -Math.PI / 2;
      m.position.y = 0.06 + i * 0.02;
      state.scene.add(m);
      state.shock.push({ mesh: m, t: -1, delay: i * 0.22 });
    }

    // FINALE 황금 버스트
    const BN = 1100;
    const bgeo = new T.BufferGeometry();
    const bpos = new Float32Array(BN * 3);
    const bvel = new Float32Array(BN * 3);
    bgeo.setAttribute('position', new T.BufferAttribute(bpos, 3));
    const bmat = new T.PointsMaterial({
      color: 0xffe1a8, size: 0.45, transparent: true, opacity: 0,
      blending: T.AdditiveBlending, depthWrite: false, map: radialTexture(), sizeAttenuation: true
    });
    const burst = new T.Points(bgeo, bmat);
    burst.frustumCulled = false;
    state.scene.add(burst);
    state.burst = { points: burst, mat: bmat, pos: bpos, vel: bvel, n: BN, t: -1 };

    // BLOCKED 스파크
    const SN = 160;
    const sgeo2 = new T.BufferGeometry();
    const spos = new Float32Array(SN * 3);
    for (let i = 0; i < SN; i += 1) {
      const a = Math.random() * Math.PI * 2;
      const r = 2.6 + Math.random() * 0.8;
      spos[i * 3] = Math.sin(a) * r;
      spos[i * 3 + 1] = 1.1 + Math.random() * 0.6;
      spos[i * 3 + 2] = Math.cos(a) * r;
    }
    sgeo2.setAttribute('position', new T.BufferAttribute(spos, 3));
    const smat2 = new T.PointsMaterial({
      color: 0xff6a4e, size: 0.1, transparent: true, opacity: 0,
      blending: T.AdditiveBlending, depthWrite: false, map: radialTexture(), sizeAttenuation: true
    });
    const sparks = new T.Points(sgeo2, smat2);
    sparks.frustumCulled = false;
    state.scene.add(sparks);
    state.sparks = { points: sparks, mat: smat2, pos: spos, n: SN };
    state.scene.userData.seed = 1;
  }

  /* ── 포스트프로세싱 ───────────────────────────────────────────────────── */
  function buildPost() {
    const composer = new T.EffectComposer(state.renderer);
    composer.addPass(new T.RenderPass(state.scene, state.camera));

    const bloom = new T.UnrealBloomPass(new T.Vector2(1280, 720), state.bloomV, 0.7, 0.9);
    bloom.renderToScreen = false;
    composer.addPass(bloom);

    const cinema = new T.ShaderPass({
      uniforms: {
        tDiffuse: { value: null }, uTime: { value: 0 },
        uAlert: { value: 0 }, uWarm: { value: 0 }, uVignette: { value: 0.5 }, uGrain: { value: 0.018 },
        uAberr: { value: 0.0016 }
      },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: `
        uniform sampler2D tDiffuse; uniform float uTime; uniform float uAlert;
        uniform float uVignette; uniform float uGrain; uniform float uAberr; uniform float uWarm;
        varying vec2 vUv;
        float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
        void main(){
          vec2 uv = vUv;
          vec2 d = uv - 0.5;
          float r2 = dot(d, d);
          float ab = uAberr * (0.35 + r2 * 2.2);
          vec3 col;
          col.r = texture2D(tDiffuse, uv + d * ab).r;
          col.g = texture2D(tDiffuse, uv).g;
          col.b = texture2D(tDiffuse, uv - d * ab).b;
          float scan = 0.978 + 0.022 * sin(uv.y * 1400.0 + uTime * 22.0);
          col *= scan;
          float vig = smoothstep(1.05, 0.24, r2 * 1.5);
          col *= mix(1.0, vig, uVignette);
          vec3 alertCol = col * vec3(1.28, 0.55, 0.48) + vec3(0.05, 0.0, 0.0);
          col = mix(col, alertCol, uAlert * 0.4);
          vec3 warmCol = col * vec3(1.22, 0.98, 0.72) + vec3(0.03, 0.018, 0.0);
          col = mix(col, warmCol, uWarm * 0.55);
          float n = hash(uv * vec2(1920.0, 1080.0) + uTime * 0.7);
          col += (n - 0.5) * uGrain;
          col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
          gl_FragColor = vec4(col, 1.0);
        }`
    });
    cinema.renderToScreen = true;
    composer.addPass(cinema);

    state.composer = composer;
    state.bloom = bloom;
    state.cinema = cinema;
  }

  /* ── 카메라 입력 ─────────────────────────────────────────────────────── */
  function bindInput() {
    const c = state.canvas;
    if (!c) return;
    c.addEventListener('pointerdown', (e) => {
      state.dragging = true;
      state.pointer.x = e.clientX; state.pointer.y = e.clientY;
      state.manualUntil = performance.now() + 9000;
      try { c.setPointerCapture(e.pointerId); } catch (_) {}
    });
    c.addEventListener('pointermove', (e) => {
      if (!state.dragging) return;
      const dx = e.clientX - state.pointer.x;
      const dy = e.clientY - state.pointer.y;
      state.pointer.x = e.clientX; state.pointer.y = e.clientY;
      state.cam.thetaT = clamp(state.cam.thetaT - dx * 0.0055, -1.05, 1.05);
      state.cam.phiT = clamp(state.cam.phiT - dy * 0.0042, 0.42, 1.42);
      state.manualUntil = performance.now() + 9000;
    });
    const stop = () => { state.dragging = false; };
    c.addEventListener('pointerup', stop);
    c.addEventListener('pointercancel', stop);
    c.addEventListener('pointerleave', stop);
    c.addEventListener('wheel', (e) => {
      e.preventDefault();
      const k = Math.exp(e.deltaY * 0.0011);
      state.cam.radiusT = clamp(state.cam.radiusT * k, 8.2, 30);
      state.manualUntil = performance.now() + 9000;
    }, { passive: false });
    c.addEventListener('dblclick', () => setCamera('reset'));

    const bar = root.document.getElementById('cam-presets');
    if (bar) {
      bar.addEventListener('click', (e) => {
        const btn = e.target && e.target.closest ? e.target.closest('.cam-btn') : null;
        if (!btn) return;
        setCamera(btn.getAttribute('data-cam'));
      });
    }
  }

  function setCamera(name) {
    const c = state.cam;
    if (name === 'table') {
      c.thetaT = -0.3; c.phiT = 1.28; c.radiusT = 10.2;
    } else if (name === 'wide') {
      c.thetaT = 0.42; c.phiT = 0.99; c.radiusT = 19.2;
    } else {
      c.thetaT = 0.4; c.phiT = 1.02; c.radiusT = 18.4;
    }
    state.manualUntil = performance.now() + 9000;
    const bar = root.document.getElementById('cam-presets');
    if (bar) {
      const btns = bar.querySelectorAll('.cam-btn');
      for (let i = 0; i < btns.length; i += 1) {
        btns[i].setAttribute('data-active', btns[i].getAttribute('data-cam') === (name === 'reset' ? 'wide' : name) ? '1' : '0');
      }
    }
  }

  /* ── 리사이즈 · 정중앙 ────────────────────────────────────────────────── */
  function observe() {
    const o = state.opts;
    const ro = root.ResizeObserver ? new root.ResizeObserver(() => resize()) : null;
    for (const el of [o.viewport, o.stage, o.inspector, o.dock, state.host]) {
      if (el && ro) ro.observe(el);
    }
    root.addEventListener('resize', resize, { passive: true });
    if (o.stage && root.MutationObserver) {
      const mo = new root.MutationObserver(() => resize());
      mo.observe(o.stage, { attributes: true, attributeFilter: ['data-inspector', 'data-dock'] });
    }
  }

  function resize() {
    if (!state.renderer || !state.opts.viewport) return;
    const vp = state.opts.viewport.getBoundingClientRect();
    const stage = state.opts.stage;
    const inspOpen = stage && stage.getAttribute('data-inspector') === 'open';
    let inspW = 0;
    if (inspOpen && state.opts.inspector) {
      const ir = state.opts.inspector.getBoundingClientRect();
      inspW = ir.width + 24;
    }
    const w = Math.max(320, Math.round(vp.width - inspW));
    const h = Math.max(240, Math.round(vp.height));
    if (w === state.width && h === state.height) return;
    state.width = w; state.height = h;
    state.host.style.width = `${w}px`;
    state.host.style.height = `${h}px`;

    state.fit = clamp(1.58 / (w / h), 1, 1.28);
    const dpr = Math.min(root.devicePixelRatio || 1, state.lite ? 1 : 1.6);
    state.dpr = dpr;
    state.renderer.setPixelRatio(dpr);
    state.renderer.setSize(w, h, false);
    state.camera.aspect = w / h;
    state.camera.updateProjectionMatrix();
    if (state.composer) state.composer.setSize(w, h);
    if (state.bloom) state.bloom.setSize(Math.round(w * 0.5), Math.round(h * 0.5));
    if (state.opts.stage) state.opts.stage.style.setProperty('--stage-w', `${w}px`);
    if (root.StageBubbles) {
      root.StageBubbles.layout();
      root.setTimeout(() => root.StageBubbles && root.StageBubbles.layout(), 90);
      root.setTimeout(() => root.StageBubbles && root.StageBubbles.layout(), 260);
    }
  }

  /* ── 5막 팔레트 ──────────────────────────────────────────────────────── */
  function applyPalette(dt, instant) {
    const p = PALETTES[state.act] || PALETTES.idle;
    const k = instant ? 1 : 1 - Math.exp(-3.2 * dt);
    for (const key of ['key', 'rim', 'accent', 'accent2']) {
      state.palT[key].setHex(p[key]);
      state.pal[key].lerp(state.palT[key], k);
    }
    state.bloomV = lerp(state.bloomV, p.bloom, k);
    state.exposureV = lerp(state.exposureV, p.exposure, k);
    state.ambientV = lerp(state.ambientV, p.ambient, k);

    if (state.hemi) state.hemi.intensity = state.ambientV;
    const bg = new T.Color(p.bg);
    const fog = new T.Color(p.fog);
    if (state.scene) {
      state.scene.background.lerp(bg, instant ? 1 : k);
      state.scene.fog.color.lerp(fog, instant ? 1 : k);
    }
    if (state.keyLight) { state.keyLight.color.copy(state.pal.key); state.keyLight.intensity = lerp(state.keyLight.intensity, state.act === 'blocked' ? 0.9 : 1.15, k); }
    if (state.rimL) state.rimL.color.copy(state.pal.rim);
    if (state.rimR) state.rimR.color.copy(state.pal.accent2);
    if (state.frontLight) state.frontLight.color.copy(state.pal.accent);
    if (state.renderer) state.renderer.toneMappingExposure = state.exposureV;
    if (state.bloom) state.bloom.strength = state.bloomV;
    if (state.floorMat) {
      state.floorMat.uniforms.uColor.value.setHex(0x03101e);
      state.floorMat.uniforms.uAccent.value.setHex(0x2bb8ff);
      state.floorMat.uniforms.uAlert.value = lerp(state.floorMat.uniforms.uAlert.value, state.act === 'blocked' ? 1 : 0, k);
    }
    if (state.holoMat) {
      state.holoMat.uniforms.uColor.value.copy(state.pal.accent);
      state.holoMat.uniforms.uColor2.value.copy(state.pal.accent2);
      state.holoMat.uniforms.uAlert.value = lerp(state.holoMat.uniforms.uAlert.value, state.act === 'blocked' ? 1 : 0, k);
    }
    if (state.trimMat) { state.trimMat.emissive.copy(state.pal.accent); }
    if (state.tableLight) state.tableLight.color.copy(state.pal.accent);
    if (state.underGlowMat) state.underGlowMat.color.copy(state.pal.accent);
    if (state.corePillarMat) state.corePillarMat.color.copy(state.pal.accent);

    if (state.topRingMat) state.topRingMat.color.copy(state.pal.accent);
    if (state.seamMat) state.seamMat.color.copy(state.pal.accent);
    for (const rm of state.ringMats) rm.color.copy(state.pal.accent);
  }

  /* ── 상태 업데이트 ───────────────────────────────────────────────────── */
  function setAct(act) {
    if (!PALETTES[act] || state.act === act) return;
    state.act = act;
    state.lastActAt = state.time;
    applyPalette(0, true);   // 막 전환은 '컷' — 색이 서서히 떠돌지 않는다
    if (act === 'council') {
      state.cam.radiusT = Math.max(14.6, state.cam.radiusT);
      state.cam.phiT = clamp(state.cam.phiT, 1.0, 1.3);
      state.cam.thetaT = clamp(state.cam.thetaT + 0.28, -0.75, 0.75);
    } else if (act === 'finale') {
      state.shockT = 0;
      state.finaleFired = true;
      triggerBurst();
      if (state.flash) { state.flash.material.opacity = 1; state.flash.scale.set(0.5, 0.5, 1); }
      if (state.bloom) state.bloom.strength = Math.max(state.bloom.strength, 2.1);
      state.cam.radiusT = Math.max(state.cam.radiusT, 19.5);
    } else if (act === 'blocked') {
      state.cam.radiusT = Math.max(state.cam.radiusT, 16.4);
    } else if (act === 'idle') {
      state.shockT = -1;
      state.alertT = 0;
    }
    // 팔레트 다이내믹은 update 에서 매 프레임 lerp
    state.palT.key.setHex(PALETTES[act].key);
  }

  function triggerBurst() {
    const b = state.burst;
    if (!b) return;
    b.t = 0;
    for (let i = 0; i < b.n; i += 1) {
      const a = Math.random() * Math.PI * 2;
      const up = Math.random();
      const speed = 2.2 + Math.random() * 7.5;
      const r = Math.random() * 0.8;
      b.pos[i * 3] = Math.sin(a) * r;
      b.pos[i * 3 + 1] = TABLE_Y + 0.7;
      b.pos[i * 3 + 2] = Math.cos(a) * r;
      b.vel[i * 3] = Math.sin(a) * speed * (0.4 + Math.random() * 0.8);
      b.vel[i * 3 + 1] = up * speed * 1.15 + 1.2;
      b.vel[i * 3 + 2] = Math.cos(a) * speed * (0.4 + Math.random() * 0.8);
    }
    b.points.geometry.attributes.position.needsUpdate = true;
  }

  function setPerfMode(mode) {
    const lite = mode === 'lite';
    if (state.lite === lite) return;
    state.lite = lite;
    if (state.dust) state.dust.visible = !lite || true;
    if (state.dustMat) {
      state.dust.geometry.setDrawRange(0, lite ? 900 : 3600);
      state.dustMat.uniforms.uOpacity.value = lite ? 0.22 : 0.3;
    }
    if (state.composer) {
      state.bloom.enabled = !lite;
    }
    if (state.cones) {
      for (const c of state.cones) c.mat.uniforms.uIntensity.value = lite ? 0.15 : 0.5;
    }
    resize();
  }

  function setSpeaker(id) {
    if (state.focusSeat === id) return;
    state.focusSeat = id || null;
    for (const [aid, av] of state.avatars) av.speaking = aid === id;
    const av = id && state.avatars.get(id);
    if (av && state.frontLight) {
      state.frontLight.color.setHex(av.meta.color);
      state.frontLight.intensity = 1.35;
      state.frontLight.target.position.set(av.group.position.x, av.group.position.y + 1.8, av.group.position.z);
    } else if (state.frontLight) {
      state.frontLight.color.setHex(0x8fd0ff);
      state.frontLight.intensity = 0.9;
      state.frontLight.target.position.set(0, 1.2, 0);
    }
    if (state.cones && state.cones[0]) {
      const c0 = state.cones[0];
      if (av) {
        c0.mesh.position.x = av.group.position.x * 0.55;
        c0.mesh.position.z = av.group.position.z * 0.55;
        c0.mat.uniforms.uIntensity.value = 0.72;
      } else {
        c0.mesh.position.x = c0.baseX;
        c0.mesh.position.z = c0.baseZ;
        c0.mat.uniforms.uIntensity.value = 0.5;
      }
    }
  }

  function setCast(cast) {
    state.cast = cast;
    if (root.StageBubbles) root.StageBubbles.setCast(cast);
  }

  function updateBubbles() {
    if (!root.StageBubbles) return;
    const anchors = {};
    const w = state.width, h = state.height;
    for (const [id, av] of state.avatars) {
      anchors[id] = anchorFor(av);
    }
    for (const [id, av] of state.guests) {
      anchors[id] = anchorFor(av);
    }
    root.StageBubbles.setAnchors(anchors);
  }

  const anchorV = new T.Vector3();
  function anchorFor(av) {
    av.head.getWorldPosition(anchorV);
    anchorV.y += 0.55;
    anchorV.project(state.camera);
    const w = state.width, h = state.height;
    return {
      x: (anchorV.x * 0.5 + 0.5) * w,
      y: (-anchorV.y * 0.5 + 0.5) * h,
      visible: anchorV.z < 1 && anchorV.z > -1
    };
  }

  /* ── 프레임 루프 ─────────────────────────────────────────────────────── */
  function animate() {
    state.raf = root.requestAnimationFrame(animate);
    if (state.paused || state.lost) return;
    const dt = Math.min(0.05, state.clock.getDelta());
    state.time += dt;
    const t = state.time;

    applyPalette(dt, false);
    updateCamera(dt, t);
    updateAvatars(dt, t);
    updateTable(dt, t);
    updateEffects(dt, t);
    updateBubbles();

    if (state.cinema) state.cinema.uniforms.uTime.value = t;
    if (state.cinema) state.cinema.uniforms.uAlert.value = lerp(state.cinema.uniforms.uAlert.value, state.act === 'blocked' ? 1 : 0, 1 - Math.exp(-4 * dt));
    if (state.cinema) state.cinema.uniforms.uWarm.value = lerp(state.cinema.uniforms.uWarm.value, state.act === 'finale' ? 1 : 0, 1 - Math.exp(-3 * dt));
    if (state.floorMat) state.floorMat.uniforms.uTime.value = t;
    if (state.holoMat) state.holoMat.uniforms.uTime.value = t;
    if (state.dustMat) state.dustMat.uniforms.uTime.value = t;
    for (const cm of state.cones || []) cm.mat.uniforms.uTime.value = t;
    for (const [, s] of state.streams) s.mat.uniforms.uTime.value = t;
    if (root.StageBubbles) root.StageBubbles.setVisible(true);

    // 토픽 패널은 카메라를 바라본다
    if (state.emptyGuestLabel) state.emptyGuestLabel.quaternion.copy(state.camera.quaternion);
    for (const [, av] of state.guests) {
      if (av.extras.label) av.extras.label.quaternion.copy(state.camera.quaternion);
    }

    state.renderer.info.reset();
    if (state.composer) state.composer.render(dt);
  }

  function updateCamera(dt, t) {
    const c = state.cam;
    const auto = performance.now() > state.manualUntil;
    if (state.act === 'council' && auto) c.thetaT = clamp(c.thetaT + dt * 0.012, -0.75, 0.75);
    // idle 에서는 카메라를 세워 둔다 — 계속 흔들리면 작전실이 아니라 스크린세이버가 된다.

    c.theta = damp(c.theta, c.thetaT, 2.6, dt);
    c.phi = damp(c.phi, c.phiT, 2.6, dt);
    c.radius = damp(c.radius, c.radiusT, 2.4, dt);

    const shake = state.act === 'blocked' ? 0.006 : 0;
    const sx = shake * Math.sin(t * 41.0);
    const sy = shake * Math.sin(t * 37.0 + 1.2);
    const rr = c.radius * state.fit;
    const sinPhi = Math.sin(c.phi);
    state.camera.position.set(
      EYE.x + rr * sinPhi * Math.sin(c.theta) + sx,
      EYE.y + rr * Math.cos(c.phi) + sy,
      EYE.z + rr * sinPhi * Math.cos(c.theta)
    );
    state.camera.lookAt(EYE);
  }

  function updateAvatars(dt, t) {
    for (const [id, av] of state.avatars) {
      const agent = findAgent(id);
      const status = agent ? agent.status : 'idle';
      const running = status === 'running';
      const isFocus = state.focusSeat === id;
      const dimmed = Boolean(state.focusSeat) && !isFocus && (state.act === 'exec' || state.act === 'council');
      const phase = av.phase;

      av.body.position.y = av.hoverBase + Math.sin(t * 1.05 + phase) * 0.055;
      av.body.rotation.z = Math.sin(t * 0.7 + phase) * 0.014;
      av.head.rotation.y = Math.sin(t * 0.5 + phase) * (running ? 0.05 : 0.12);
      av.head.rotation.x = (running ? Math.sin(t * 7.5) * 0.055 : 0) + Math.sin(t * 0.9 + phase) * 0.015;

      // 타이핑/발표 모션
      const tap = running ? Math.sin(t * 9 + phase) * 0.55 : Math.sin(t * 1.2 + phase) * 0.06;
      av.armR.fore.rotation.x = -0.35 + tap * 0.5;
      av.armL.fore.rotation.x = -0.28 + Math.sin(t * 9 + phase + 1.7) * (running ? 0.4 : 0.04);
      av.armR.root.rotation.z = -0.06 + (isFocus ? -0.05 : 0);
      av.armL.root.rotation.z = 0.06 + (isFocus ? 0.05 : 0);

      // 코어 발광: 상태/발언
      const accent = new T.Color(av.meta.color);
      const statusColor = status === 'error' ? new T.Color(0xff5a4e)
        : status === 'ok' ? new T.Color(0x3ee8b0) : accent;
      av.mats.glow.emissive.copy(statusColor);
      av.mats.visor.emissive.copy(statusColor);
      const pulse = running ? 2.6 + Math.sin(t * 8 + phase) * 1.4 : (isFocus ? 2.6 : 1.7);
      av.mats.glow.emissiveIntensity = dimmed ? pulse * 0.62 : pulse;
      av.mats.visor.emissiveIntensity = (running ? 3.4 + Math.sin(t * 9 + phase) * 1.0 : 2.6) * (dimmed ? 0.6 : 1);
      av.mats.trim.emissiveIntensity = lerp(av.mats.trim.emissiveIntensity, dimmed ? 0.34 : (running ? 1.1 : 0.5), 1 - Math.exp(-4 * dt));
      if (av.light) av.light.intensity = lerp(av.light.intensity, dimmed ? 0.18 : (isFocus ? 1.6 : (running ? 1.0 : 0.5)), 1 - Math.exp(-4 * dt));
      if (av.padRing) av.padRing.material.opacity = status === 'error' ? 0.95 : (isFocus ? 0.95 : 0.62);
      if (av.statusRing) av.statusRing.material.color.copy(statusColor);

      // 고유 파츠 애니메이션
      const ex = av.extras;
      if (ex.wings) {
        ex.wings.children.forEach((w, i) => {
          w.rotation.z += Math.sin(t * 1.4 + phase + i) * 0.0006;
          w.material.opacity = 0.34 + Math.sin(t * 1.8 + i) * 0.09;
        });
      }
      if (ex.crown) ex.crown.rotation.z = t * 0.4;
      if (ex.crest) ex.crest.rotation.y = t * 0.8;
      if (ex.rings) ex.rings.rotation.y = t * 0.35;
      if (ex.cape) ex.cape.children.forEach((seg, i) => { seg.rotation.x = 0.16 + Math.sin(t * 1.2 + i * 0.4) * 0.05; });
      if (ex.sats) {
        ex.sats.children.forEach((s, i) => {
          const a = t * 0.9 + i * Math.PI;
          s.position.set(Math.cos(a) * 0.72, Math.sin(a * 2) * 0.16, Math.sin(a) * 0.72);
          s.rotation.y = t * 1.4;
        });
      }
      if (ex.prism) { ex.prism.rotation.y = t * 0.9; ex.prism.rotation.x = t * 0.5; }
      if (ex.fins) {
        ex.fins.children.forEach((f, i) => {
          if (f.material && f.material.emissiveIntensity !== undefined) {
            f.material.emissiveIntensity = 0.8 + Math.sin(t * 3.2 + i) * 0.4;
          }
        });
      }
      if (ex.museRing) ex.museRing.rotation.y = t * 0.55;
      if (ex.museHalo) ex.museHalo.rotation.z = t * 0.7;
      if (ex.keys) ex.keys.rotation.z = Math.sin(t * 1.1 + phase) * 0.12;

      // 스트림
      const s = state.streams.get(id);
      if (s) {
        s.active = damp(s.active, running ? 1 : 0, 3.2, dt);
        s.mat.uniforms.uOpacity.value = s.active * 0.95;
        s.smat.opacity = s.active * 0.9;
        s.tube.visible = s.active > 0.02;
        s.sparks.visible = s.active > 0.02;
        if (s.active > 0.02) {
          const posAttr = s.sparks.geometry.attributes.position;
          for (let i = 0; i < posAttr.count; i += 1) {
            const tt = (i / posAttr.count + t * 0.35) % 1;
            const p = s.curve.getPoint(tt);
            posAttr.setXYZ(i, p.x, p.y, p.z);
          }
          posAttr.needsUpdate = true;
        }
      }
    }

    // 게스트
    for (const [id, av] of state.guests) {
      const online = state.guestOnline[id];
      av.body.position.y = av.hoverBase + Math.sin(t * 0.85 + av.phase) * 0.07;
      av.mats.glow.emissiveIntensity = online ? 2.2 + Math.sin(t * 2.2) * 0.6 : 0.7;
      av.mats.visor.emissiveIntensity = online ? 2.6 : 1.0;
      if (av.extras.museRing) av.extras.museRing.rotation.y = t * 0.5;
      if (av.extras.keys) av.extras.keys.rotation.z = Math.sin(t * 0.9) * 0.1;
      if (av.light) av.light.intensity = online ? 0.8 : 0.25;
    }
  }

  function findAgent(id) {
    if (!state.snap || !Array.isArray(state.snap.agents)) return null;
    return state.snap.agents.find((a) => a.id === id) || null;
  }

  function updateTable(dt, t) {
    if (state.coreGroup) {
      state.coreGroup.rotation.y = t * 0.3;
      state.coreGroup.position.y = TABLE_Y + 0.78 + Math.sin(t * 1.3) * 0.04;
    }
    if (state.globe) { state.globe.rotation.y = t * 0.25; state.globe.rotation.x = Math.sin(t * 0.2) * 0.1; }
    if (state.globeRing) { state.globeRing.rotation.z = t * 0.4; state.globeRing.rotation.y = t * 0.2; }
    if (state.coreWireA) { state.coreWireA.rotation.x = t * 0.55; state.coreWireA.rotation.y = t * 0.8; }
    if (state.coreWireB) { state.coreWireB.rotation.y = -t * 0.35; state.coreWireB.rotation.z = t * 0.2; }
    if (state.coreGlow) {
      const base = state.act === 'finale' ? 4.4 : state.act === 'council' ? 3.6 : 3.1;
      const s = base + Math.sin(t * 3.1) * 0.35;
      state.coreGlow.scale.set(s, s, 1);
    }
    if (state.coreInner) state.coreInner.scale.setScalar(1 + Math.sin(t * 5) * 0.12);
    for (const s of state.shards) {
      s.a += dt * s.sp;
      s.mesh.position.set(Math.cos(s.a) * s.r, Math.sin(s.a * 2.2) * 0.42, Math.sin(s.a) * s.r);
      s.mesh.rotation.x += dt * 1.4;
      s.mesh.rotation.y += dt * 1.1;
    }
    for (const r of state.rings) {
      r.mesh.rotation.z += dt * r.speed;
    }
    if (state.padRing) { /* noop */ }
    if (state.act === 'blocked') {
      if (state.alertLight) state.alertLight.intensity = 2.2 + Math.sin(t * 9) * 1.7;
    } else {
      if (state.alertLight) state.alertLight.intensity = damp(state.alertLight.intensity, 0, 4, dt);
    }
  }

  function updateEffects(dt, t) {
    // FINALE 진입 1회 보장 — 상태머신이 setAct 를 건너뛰어도 버스트가 터진다.
    if (state.act === 'finale' && !state.finaleFired) {
      state.finaleFired = true;
      state.shockT = 0;
      triggerBurst();
      if (state.flash) { state.flash.material.opacity = 1; state.flash.scale.set(0.5, 0.5, 1); }
    } else if (state.act !== 'finale') {
      state.finaleFired = false;
    }

    // 바닥 파동
    if (state.rippleT < 1) {
      state.rippleT = Math.min(1, state.rippleT + dt * 0.32);
      if (state.floorMat) state.floorMat.uniforms.uPulse.value = state.rippleT;
    } else if (state.floorMat) state.floorMat.uniforms.uPulse.value = 1;

    // FINALE 섬광
    if (state.flash && state.flash.material.opacity > 0.001) {
      const f = Math.min(1, (state.shockT >= 0 ? state.shockT : 2) / 0.7);
      const sc = 0.5 + f * 9.5;
      state.flash.scale.set(sc, sc, 1);
      state.flash.quaternion.copy(state.camera.quaternion);
      state.flash.material.opacity = Math.max(0, 1 - f) * 0.95;
    }

    // 쇼크웨이브
    if (state.shockT >= 0) {
      state.shockT += dt;
      for (const s of state.shock) {
        const lt = state.shockT - s.delay;
        if (lt < 0) { s.mesh.material.opacity = 0; continue; }
        const k = Math.min(1, lt / 1.5);
        const sc = 0.4 + k * 14.5;
        s.mesh.scale.set(sc, sc, sc);
        s.mesh.material.opacity = (1 - k) * 0.9;
      }
      if (state.shockT > 2.2) state.shockT = -1;
    } else {
      for (const s of state.shock) s.mesh.material.opacity = 0;
    }

    // 버스트
    const b = state.burst;
    if (b && b.t >= 0) {
      b.t += dt;
      for (let i = 0; i < b.n; i += 1) {
        b.vel[i * 3 + 1] -= 9.2 * dt;
        b.pos[i * 3] += b.vel[i * 3] * dt;
        b.pos[i * 3 + 1] += b.vel[i * 3 + 1] * dt;
        b.pos[i * 3 + 2] += b.vel[i * 3 + 2] * dt;
      }
      b.points.geometry.attributes.position.needsUpdate = true;
      b.mat.opacity = Math.max(0, 1 - b.t / 2.4) * 0.95;
      if (b.t > 2.6) { b.t = -1; b.mat.opacity = 0; }
    }

    // BLOCKED 스파크
    if (state.sparks) {
      const on = state.act === 'blocked';
      state.sparks.mat.opacity = damp(state.sparks.mat.opacity, on ? 0.85 : 0, 4, dt);
      if (on) {
        const p = state.sparks.pos;
        for (let i = 0; i < state.sparks.n; i += 1) {
          p[i * 3 + 1] += dt * (0.4 + (i % 5) * 0.1);
          if (p[i * 3 + 1] > 2.6) p[i * 3 + 1] = 1.0;
        }
        state.sparks.points.geometry.attributes.position.needsUpdate = true;
      }
    }

    // ALERT 감쇠
    if (state.act !== 'blocked') state.alertT = damp(state.alertT, 0, 4, dt);
    else state.alertT = damp(state.alertT, 1, 3, dt);
  }

  /* ── 데이터 주입 ─────────────────────────────────────────────────────── */
  function update(snapshot, act, extra) {
    if (!state.ready) return;
    state.snap = snapshot;
    if (act && act !== state.act) {
      state.act = act;
      state.rippleT = 0;
      applyPalette(0, true);
      if (act === 'finale') {
        state.shockT = 0;
        triggerBurst();
        if (state.flash) { state.flash.material.opacity = 1; state.flash.scale.set(0.5, 0.5, 1); }
        if (state.bloom) state.bloom.strength = Math.max(state.bloom.strength, 2.2);
      }
    }
    if (extra && extra.cast) setCast(extra.cast);
    // 게스트 온라인 표시
    const callers = extra && Array.isArray(extra.callers) ? extra.callers : [];
    for (const c of callers) {
      if (c && (c.id === 'muse' || c.id === 'ai-a30f')) {
        state.guestOnline[c.id] = c.online === true || c.state === 'online';
      }
    }
    if (snapshot && snapshot.topic !== undefined) drawTopic(snapshot.topic || 'STANDBY · 다음 지시를 기다리는 중');
    if (root.StageBubbles) {
      root.StageBubbles.update({ agents: snapshot ? snapshot.agents : [], act: act || state.act });
    }
    // 발표자(달리는 좌석) 하이라이트
    let speaker = null;
    if (snapshot && Array.isArray(snapshot.agents)) {
      const run = snapshot.agents.find((a) => a.status === 'running');
      if (run) speaker = run.id;
    }
    if (speaker) setSpeaker(speaker);
  }

  function setPaused(v) {
    state.paused = !!v;
    if (!state.paused && state.clock) state.clock.getDelta(); // 재개 시 dt 튐 방지
  }

  root.StageWorld = {
    init, update, setCamera, setPerfMode, setSpeaker, setCast, resize, setAct, setPaused,
    get ready() { return state.ready; },
    get _state() { return state; },
    debugAdvance(seconds, step) {
      const h = step || 0.033;
      const n = Math.min(900, Math.max(1, Math.ceil((seconds || 0.1) / h)));
      for (let i = 0; i < n; i += 1) {
        state.time += h;
        applyPalette(h, false);
        updateCamera(h, state.time);
        updateAvatars(h, state.time);
        updateTable(h, state.time);
        updateEffects(h, state.time);
        updateBubbles();
      }
      if (state.cinema) state.cinema.uniforms.uTime.value = state.time;
      if (state.composer) { state.renderer.info.reset(); state.composer.render(h); }
      return { time: state.time, shock: state.shockT, burst: state.burst && state.burst.t };
    },
    debugCenter() {
      const v = new T.Vector3(0, TABLE_Y, 0).project(state.camera);
      return {
        w: state.width, h: state.height,
        px: (v.x * 0.5 + 0.5) * state.width,
        py: (-v.y * 0.5 + 0.5) * state.height,
        cx: state.width / 2, cy: state.height / 2,
        calls: state.renderer ? state.renderer.info.render.calls : -1,
        tris: state.renderer ? state.renderer.info.render.triangles : -1,
        webgl: Boolean(state.renderer && state.renderer.getContext())
      };
    }
  };
})(typeof window !== 'undefined' ? window : globalThis);
