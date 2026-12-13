/* world_ken.js — 검객 무대(석양 도장). world3d.js 와 같은 계약: window.StageKen
   three r128 UMD 전역(THREE) + vendor 후처리(EffectComposer·RenderPass·UnrealBloomPass)가 있으면 블룸.
   5막: idle / exec / council / finale / blocked. 말풍선 앵커는 매 프레임 StageBubbles.setAnchors 로 넘긴다. */
(function (root) {
  'use strict';
  const T = root.THREE;
  if (!T) { root.StageKen = { init: () => false, ready: false }; return; }

  /* ── 상수 ─────────────────────────────────────────────────────────────── */
  const MAX_PIXEL_RATIO = 1.85;
  const SLASH_LIFE = 0.5;          // 검기 수명(초)
  const PETALS = 420, PETALS_LITE = 120, EMBERS = 150, EMBERS_LITE = 50;
  const AGENTS = [                 // 액센트 색 = world3d.js 좌석 색
    { id: 'codex',   color: 0x2dd4a7, weapon: 'twin' },
    { id: 'claude',  color: 0xfb923c, weapon: 'odachi' },
    { id: 'mungchi', color: 0x38bdf8, weapon: 'brush' },
    { id: 'gemini',  color: 0x7c9dff, weapon: 'fan' },
    { id: 'muse',    color: 0xff7ac8, weapon: 'mallet' },
    { id: 'grok',    color: 0xc084fc, weapon: 'kama' }
  ];
  const ACTS = { idle: 1, exec: 1, council: 1, finale: 1, blocked: 1 };
  const LANTERNS = [[6.4, 2.3, -3.6], [10.6, 2.3, -3.6]];

  const state = {
    ready: false, lost: false, paused: false, lite: false, opts: null, host: null, canvas: null,
    renderer: null, scene: null, camera: null, composer: null, bloom: null,
    width: 1, height: 1, time: 0, raf: 0, act: 'idle', actAt: 0,
    avatars: new Map(), focus: null, cast: null, lastBubble: {}, seeded: false,
    camPos: new T.Vector3(0, 4.2, 15), camLook: new T.Vector3(0, 1.5, 0), camOverride: null,
    overlay: null, spot: null, petals: null, embers: null, slashes: [], slashTex: null, clock: null
  };

  const rnd = (a, b) => a + Math.random() * (b - a);
  const std = (color, extra) => new T.MeshStandardMaterial(Object.assign({ color, roughness: 0.85, metalness: 0.05 }, extra || {}));
  function mesh(geo, mat, x, y, z, parent) {
    const m = new T.Mesh(geo, mat);
    m.position.set(x || 0, y || 0, z || 0);
    if (parent) parent.add(m);
    return m;
  }

  /* ── 초기화 ───────────────────────────────────────────────────────────── */
  function init(opts) {
    if (state.ready) return true;
    state.opts = opts || {};
    state.host = state.opts.host || document.body;
    const canvas = document.createElement('canvas');
    canvas.className = 'ken-canvas';
    try {
      state.renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'high-performance' });
    } catch (e) {
      return false;
    }
    if (!state.renderer || !state.renderer.getContext()) return false;
    state.host.appendChild(canvas);
    state.canvas = canvas;
    canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); state.lost = true; });
    canvas.addEventListener('webglcontextrestored', () => { state.lost = false; });

    state.renderer.setPixelRatio(Math.min(root.devicePixelRatio || 1, MAX_PIXEL_RATIO));
    state.renderer.outputEncoding = T.sRGBEncoding;
    state.scene = new T.Scene();
    state.scene.fog = new T.Fog(0x7a2f3c, 26, 110);
    state.camera = new T.PerspectiveCamera(42, 1, 0.1, 500);
    state.camera.position.copy(state.camPos);
    state.clock = new T.Clock();

    buildSky();
    buildLights();
    buildGround();
    buildMountains();
    buildTorii();
    buildDojo();
    buildBamboo();
    AGENTS.forEach(buildSwordsman);
    buildParticles();
    buildSlashes();
    buildOverlay();
    buildComposer();

    resize();
    root.addEventListener('resize', resize);
    state.ready = true;
    animate();
    return true;
  }

  /* ── 석양 하늘: 구면 안쪽 그라데이션(자주→주황) + 낮은 붉은 해·후광 ───── */
  function buildSky() {
    const mat = new T.ShaderMaterial({
      side: T.BackSide, depthWrite: false, fog: false,
      uniforms: { uSun: { value: new T.Vector3(-0.2, 0.055, -1).normalize() } },
      vertexShader: 'varying vec3 vDir; void main(){ vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: [
        'varying vec3 vDir; uniform vec3 uSun;',
        'void main(){',
        '  vec3 d = normalize(vDir);',
        '  float h = clamp(d.y * 1.7 + 0.04, 0.0, 1.0);',
        '  vec3 col = mix(vec3(1.0,0.52,0.2), vec3(0.72,0.2,0.36), smoothstep(0.0,0.35,h));',
        '  col = mix(col, vec3(0.2,0.07,0.3), smoothstep(0.3,1.0,h));',
        '  float s = max(dot(d, uSun), 0.0);',
        '  col += vec3(1.0,0.42,0.16) * (pow(s, 14.0) * 0.55 + pow(s, 90.0) * 0.6);',
        '  col = mix(col, vec3(1.0,0.2,0.1), smoothstep(0.9962, 0.9972, s));',
        '  gl_FragColor = vec4(col, 1.0);',
        '}'
      ].join('\n')
    });
    mesh(new T.SphereGeometry(300, 32, 16), mat, 0, 0, 0, state.scene);
  }

  function buildLights() {
    state.scene.add(new T.HemisphereLight(0xffb37a, 0x2a1530, 0.75));
    const sun = new T.DirectionalLight(0xff7a3c, 1.05);
    sun.position.set(-10, 5, -24);
    state.scene.add(sun);
    const fill = new T.DirectionalLight(0xffd0a8, 0.45);
    fill.position.set(4, 6, 12);
    state.scene.add(fill);
    const spot = new T.SpotLight(0xfff0d0, 0, 40, 0.32, 0.6, 1);
    spot.position.set(0, 11, 6);
    state.scene.add(spot, spot.target);
    state.spot = spot;
    const lamp = new T.PointLight(0xffa24a, 1.1, 16, 2);
    lamp.position.set(8.5, 2.4, -3);
    state.scene.add(lamp);
  }

  function buildGround() {
    const c = document.createElement('canvas');
    c.width = c.height = 256;
    const g = c.getContext('2d');
    g.fillStyle = '#6b5a52';
    g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 2200; i++) {
      const v = Math.floor(rnd(60, 150));
      g.fillStyle = 'rgb(' + v + ',' + Math.floor(v * 0.9) + ',' + Math.floor(v * 0.84) + ')';
      g.beginPath();
      g.arc(rnd(0, 256), rnd(0, 256), rnd(0.6, 2.1), 0, Math.PI * 2);
      g.fill();
    }
    const tex = new T.CanvasTexture(c);
    tex.wrapS = tex.wrapT = T.RepeatWrapping;
    tex.repeat.set(36, 36);
    const ground = mesh(new T.PlaneGeometry(260, 260), std(0xffffff, { map: tex, roughness: 1 }), 0, 0, 0, state.scene);
    ground.rotation.x = -Math.PI / 2;
  }

  function buildMountains() {
    [[-150, 0x3d1736, 26, 0.9], [-105, 0x1f0c24, 17, 2.3]].forEach(([z, color, amp, seed]) => {
      const shape = new T.Shape();
      shape.moveTo(-220, -2);
      for (let x = -220; x <= 220; x += 8) {
        const y = amp * (0.55 + 0.3 * Math.sin(x * 0.021 + seed) + 0.18 * Math.sin(x * 0.057 + seed * 3.1) + 0.08 * Math.sin(x * 0.13 + seed * 7));
        shape.lineTo(x, Math.max(1, y));
      }
      shape.lineTo(220, -2);
      mesh(new T.ShapeGeometry(shape), new T.MeshBasicMaterial({ color, fog: false }), 0, 0, z, state.scene);
    });
  }

  function buildTorii() {
    const g = new T.Group();
    const red = std(0xc23a2b), black = std(0x1c1416);
    [-2.4, 2.4].forEach((x) => {
      mesh(new T.CylinderGeometry(0.24, 0.3, 5.4, 12), red, x, 2.7, 0, g);
      mesh(new T.CylinderGeometry(0.36, 0.4, 0.4, 12), black, x, 0.2, 0, g);
    });
    mesh(new T.BoxGeometry(6.2, 0.3, 0.34), red, 0, 4.2, 0, g);           // 누키
    mesh(new T.BoxGeometry(7.2, 0.34, 0.5), red, 0, 5.3, 0, g);           // 시마기
    const kasagi = mesh(new T.BoxGeometry(8, 0.26, 0.62), black, 0, 5.62, 0, g);
    kasagi.scale.y = 1.2;
    mesh(new T.BoxGeometry(0.5, 0.8, 0.12), black, 0, 4.76, 0.2, g);       // 편액
    g.position.set(-10.5, 0, -7);
    g.rotation.y = 0.5;
    state.scene.add(g);
  }

  function buildDojo() {
    const g = new T.Group();
    const wood = std(0x3a2419), tile = std(0x2b2f3a, { roughness: 0.6 });
    const shoji = new T.MeshBasicMaterial({ color: 0xffd9a0 });
    mesh(new T.BoxGeometry(9.4, 0.5, 6.4), std(0x54463e), 0, 0.25, 0, g);  // 기단
    mesh(new T.BoxGeometry(8.4, 3.2, 5.4), wood, 0, 2.1, 0, g);
    // 쇼지 창(따뜻한 빛) + 격자
    [-2.6, 0, 2.6].forEach((x) => {
      mesh(new T.PlaneGeometry(2, 2.2), shoji, x, 1.9, 2.71, g);
      for (let i = -1; i <= 1; i++) mesh(new T.BoxGeometry(0.04, 2.2, 0.03), wood, x + i * 0.5, 1.9, 2.73, g);
      for (let j = -1; j <= 1; j++) mesh(new T.BoxGeometry(2, 0.04, 0.03), wood, x, 1.9 + j * 0.55, 2.73, g);
    });
    // 기둥
    [-4.3, -1.3, 1.3, 4.3].forEach((x) => mesh(new T.CylinderGeometry(0.16, 0.16, 3.4, 10), std(0x2a1810), x, 2.2, 3.2, g));
    // 기와 지붕(2단)
    const roof = mesh(new T.ConeGeometry(7.4, 2.4, 4), tile, 0, 4.9, 0, g);
    roof.rotation.y = Math.PI / 4;
    roof.scale.z = 0.78;
    const eave = mesh(new T.BoxGeometry(10.6, 0.22, 7.6), tile, 0, 3.78, 0, g);
    eave.receiveShadow = false;
    mesh(new T.BoxGeometry(5.2, 0.24, 0.3), std(0x1a1c24), 0, 6.05, 0, g); // 용마루
    g.position.set(8.5, 0, -7);
    g.rotation.y = -0.38;
    state.scene.add(g);
    // 등롱
    const glow = new T.MeshBasicMaterial({ color: 0xffb060 });
    LANTERNS.forEach(([x, y, z]) => {
      mesh(new T.CylinderGeometry(0.05, 0.05, y, 6), std(0x1c1416), x, y / 2, z, state.scene);
      mesh(new T.BoxGeometry(0.42, 0.56, 0.42), glow, x, y, z, state.scene);
      const cap = mesh(new T.ConeGeometry(0.42, 0.26, 4), std(0x1c1416), x, y + 0.41, z, state.scene);
      cap.rotation.y = Math.PI / 4;
    });
  }

  function buildBamboo() {
    const stalk = std(0x4f7a3a), leaf = std(0x6c9a46);
    const sGeo = new T.CylinderGeometry(0.07, 0.1, 1, 6), lGeo = new T.ConeGeometry(0.55, 1.7, 5);
    for (let i = 0; i < 30; i++) {
      const side = i % 2 ? 1 : -1, h = rnd(6, 11);
      const x = side * rnd(13.5, 20), z = rnd(-16, 5);
      const s = mesh(sGeo, stalk, x, h / 2, z, state.scene);
      s.scale.y = h;
      s.rotation.z = rnd(-0.06, 0.06);
      for (let k = 0; k < 3; k++) {
        const l = mesh(lGeo, leaf, x + rnd(-0.5, 0.5), h - k * 1.1 + 0.3, z + rnd(-0.5, 0.5), state.scene);
        l.rotation.set(rnd(-0.4, 0.4), 0, rnd(-0.5, 0.5));
      }
    }
  }

  /* ── 검객(하카마·기모노·오비·깃·상투·하치마키) + 무기 ───────────────── */
  function buildWeapon(kind, accent, av) {
    const steel = std(0xdfe6ee, { metalness: 0.8, roughness: 0.25 });
    const dark = std(0x1c1416);
    const acc = new T.MeshStandardMaterial({ color: accent, emissive: accent, emissiveIntensity: 0.6, roughness: 0.5 });
    const katana = (len, wide) => {
      const k = new T.Group();
      mesh(new T.CylinderGeometry(0.035, 0.035, 0.34, 8), dark, 0, 0, 0, k);
      mesh(new T.CylinderGeometry(0.1, 0.1, 0.03, 10), acc, 0, 0.18, 0, k);
      mesh(new T.BoxGeometry(wide, len, 0.02), steel, 0, 0.2 + len / 2, 0, k);
      return k;
    };
    const hold = (obj, hand) => { obj.rotation.x = 1.15; hand.add(obj); return obj; };
    if (kind === 'twin') { hold(katana(1.0, 0.06), av.handR); hold(katana(1.0, 0.06), av.handL); }
    if (kind === 'odachi') hold(katana(1.9, 0.13), av.handR);
    if (kind === 'brush') {
      const b = new T.Group();
      mesh(new T.CylinderGeometry(0.05, 0.05, 1.5, 8), std(0x8a5a2b), 0, 0.5, 0, b);
      mesh(new T.CylinderGeometry(0.1, 0.07, 0.14, 8), acc, 0, 1.3, 0, b);
      mesh(new T.ConeGeometry(0.13, 0.5, 10), dark, 0, 1.62, 0, b);
      hold(b, av.handR);
    }
    if (kind === 'fan') {
      const f = new T.Group();
      const fanMat = new T.MeshStandardMaterial({ color: accent, emissive: accent, emissiveIntensity: 0.35, side: T.DoubleSide });
      const leafM = mesh(new T.CircleGeometry(0.75, 14, Math.PI * 0.15, Math.PI * 0.7), fanMat, 0, 0.05, 0, f);
      leafM.position.z = 0.005;
      for (let i = 0; i <= 6; i++) {
        const rib = mesh(new T.BoxGeometry(0.015, 0.78, 0.012), steel, 0, 0.05, 0, f);
        const a = Math.PI * 0.15 + (Math.PI * 0.7 * i) / 6;
        rib.position.set(Math.cos(a) * 0.39, 0.05 + Math.sin(a) * 0.39, 0);
        rib.rotation.z = a - Math.PI / 2;
      }
      hold(f, av.handR);
    }
    if (kind === 'mallet') {
      const m = new T.Group();
      mesh(new T.CylinderGeometry(0.045, 0.045, 1.3, 8), std(0x8a5a2b), 0, 0.5, 0, m);
      const head = mesh(new T.CylinderGeometry(0.2, 0.2, 0.56, 12), std(0xcaa472), 0, 1.15, 0, m);
      head.rotation.z = Math.PI / 2;
      mesh(new T.TorusGeometry(0.2, 0.025, 6, 16), acc, 0.2, 1.15, 0, m).rotation.y = Math.PI / 2;
      mesh(new T.TorusGeometry(0.2, 0.025, 6, 16), acc, -0.2, 1.15, 0, m).rotation.y = Math.PI / 2;
      hold(m, av.handR);
      const shield = new T.Group();
      mesh(new T.CylinderGeometry(0.42, 0.42, 0.06, 20), std(0x4a3426), 0, 0, 0, shield).rotation.x = Math.PI / 2;
      mesh(new T.TorusGeometry(0.42, 0.035, 6, 24), acc, 0, 0, 0, shield);
      mesh(new T.SphereGeometry(0.1, 10, 8), steel, 0, 0, 0.05, shield);
      shield.position.set(0, 0, 0.12);
      av.handL.add(shield);
    }
    if (kind === 'kama') {
      const k = new T.Group();
      mesh(new T.CylinderGeometry(0.035, 0.035, 0.8, 8), dark, 0, 0.3, 0, k);
      const blade = mesh(new T.TorusGeometry(0.3, 0.03, 4, 12, Math.PI * 0.6), steel, -0.3, 0.7, 0, k);
      blade.scale.z = 0.3;
      mesh(new T.CylinderGeometry(0.05, 0.05, 0.05, 8), acc, 0, 0.7, 0, k);
      hold(k, av.handR);
      // 사슬 + 추(왼손)
      for (let i = 1; i <= 7; i++) mesh(new T.SphereGeometry(0.03, 6, 5), steel, 0, -i * 0.07, 0.02 * i, av.handL);
      mesh(new T.SphereGeometry(0.09, 10, 8), acc, 0, -0.58, 0.16, av.handL);
    }
  }

  function buildSwordsman(def, i) {
    const g = new T.Group();
    const accent = new T.Color(def.color);
    const kimono = std(accent.clone().multiplyScalar(0.34).getHex());
    const hakama = std(0x23202c);
    const skin = std(0xf0c9a4, { roughness: 0.7 });
    const hair = std(0x16110f);
    const accMat = new T.MeshStandardMaterial({ color: def.color, emissive: def.color, emissiveIntensity: 0.35, roughness: 0.6 });

    mesh(new T.CylinderGeometry(0.24, 0.56, 1.0, 12), hakama, 0, 0.5, 0, g);          // 하카마(아래로 퍼짐)
    mesh(new T.CylinderGeometry(0.31, 0.25, 0.68, 12), kimono, 0, 1.36, 0, g);        // 기모노 상의
    mesh(new T.CylinderGeometry(0.27, 0.27, 0.15, 12), accMat, 0, 1.02, 0, g);        // 오비
    [-1, 1].forEach((s) => {                                                          // 깃(V)
      const c = mesh(new T.BoxGeometry(0.06, 0.5, 0.03), std(0xf5efe6), s * 0.09, 1.47, 0.27, g);
      c.rotation.z = s * 0.38;
    });
    const head = mesh(new T.SphereGeometry(0.23, 16, 12), skin, 0, 1.93, 0, g);
    const cap = mesh(new T.SphereGeometry(0.24, 16, 8, 0, Math.PI * 2, 0, Math.PI * 0.5), hair, 0, 0.02, -0.02, head);
    cap.rotation.x = -0.25;
    mesh(new T.CylinderGeometry(0.045, 0.06, 0.16, 8), hair, 0, 0.28, -0.04, head);   // 상투
    mesh(new T.SphereGeometry(0.08, 8, 6), hair, 0, 0.38, -0.04, head);
    const band = mesh(new T.TorusGeometry(0.228, 0.028, 6, 20), accMat, 0, 0.07, 0, head); // 하치마키
    band.rotation.x = Math.PI / 2;
    [-1, 1].forEach((s) => {
      const tail = mesh(new T.BoxGeometry(0.05, 0.3, 0.01), accMat, s * 0.05, -0.06, -0.25, head);
      tail.rotation.set(0.5, 0, s * 0.25);
    });
    [-0.08, 0.08].forEach((x) => mesh(new T.SphereGeometry(0.022, 6, 5), hair, x, 0.0, 0.215, head)); // 눈

    const arm = (s) => {
      const a = new T.Group();
      a.position.set(s * 0.33, 1.62, 0);
      mesh(new T.CylinderGeometry(0.08, 0.16, 0.6, 10), kimono, 0, -0.3, 0, a);       // 넓은 소매
      mesh(new T.SphereGeometry(0.07, 8, 6), skin, 0, -0.62, 0, a);
      const hand = new T.Object3D();
      hand.position.set(0, -0.64, 0);
      a.add(hand);
      a.rotation.set(-0.75, 0, s * 0.22);
      g.add(a);
      return { a, hand };
    };
    const R = arm(1), L = arm(-1);
    const av = {
      id: def.id, def, group: g, head, armR: R.a, armL: L.a, handR: R.hand, handL: L.hand, accMat,
      speaking: false, swing: 0, phase: i * 1.7, home: new T.Vector3(), targetRot: 0
    };
    buildWeapon(def.weapon, def.color, av);
    state.scene.add(g);
    state.avatars.set(def.id, av);
  }

  /* ── 파티클: 꽃잎 / 불티 ─────────────────────────────────────────────── */
  function buildParticles() {
    const mk = (n, color, size, additive) => {
      const pos = new Float32Array(n * 3), vel = new Float32Array(n * 3);
      const geo = new T.BufferGeometry();
      geo.setAttribute('position', new T.BufferAttribute(pos, 3));
      const pts = new T.Points(geo, new T.PointsMaterial({
        color, size, transparent: true, opacity: 0.9, depthWrite: false, sizeAttenuation: true,
        blending: additive ? T.AdditiveBlending : T.NormalBlending
      }));
      pts.frustumCulled = false;
      state.scene.add(pts);
      return { pts, pos, vel, n };
    };
    state.petals = mk(PETALS, 0xffb7d0, 0.13, false);
    state.embers = mk(EMBERS, 0xff8a3c, 0.09, true);
    for (let i = 0; i < PETALS; i++) spawnPetal(i, true);
    for (let i = 0; i < EMBERS; i++) spawnEmber(i, true);
  }
  function spawnPetal(i, anywhere) {
    const p = state.petals, k = i * 3;
    p.pos[k] = rnd(-16, 16); p.pos[k + 1] = anywhere ? rnd(0, 11) : rnd(8, 12); p.pos[k + 2] = rnd(-12, 10);
    p.vel[k] = rnd(-0.3, 0.1); p.vel[k + 1] = -rnd(0.4, 0.9); p.vel[k + 2] = rnd(-0.1, 0.1);
  }
  function spawnEmber(i, anywhere) {
    const e = state.embers, k = i * 3, src = LANTERNS[i % LANTERNS.length];
    const near = i % 3 !== 0;
    e.pos[k] = near ? src[0] + rnd(-0.6, 0.6) : rnd(-9, 9);
    e.pos[k + 1] = anywhere ? rnd(0, 5) : rnd(0, 0.4);
    e.pos[k + 2] = near ? src[2] + rnd(-0.6, 0.6) : rnd(-5, 4);
    e.vel[k] = rnd(-0.15, 0.15); e.vel[k + 1] = rnd(0.4, 1.1); e.vel[k + 2] = rnd(-0.15, 0.15);
  }
  function burstPetals() {
    const p = state.petals;
    for (let i = 0; i < p.n; i++) {
      const k = i * 3, a = rnd(0, Math.PI * 2), sp = rnd(2, 7);
      p.pos[k] = rnd(-1, 1); p.pos[k + 1] = rnd(0.6, 2.2); p.pos[k + 2] = rnd(-1, 1);
      p.vel[k] = Math.cos(a) * sp; p.vel[k + 1] = rnd(3, 8); p.vel[k + 2] = Math.sin(a) * sp;
    }
  }
  function updateParticles(dt, t) {
    const p = state.petals, e = state.embers;
    const pn = state.lite ? PETALS_LITE : PETALS, en = state.lite ? EMBERS_LITE : EMBERS;
    for (let i = 0; i < pn; i++) {
      const k = i * 3;
      p.vel[k] += (-0.15 - p.vel[k]) * dt * 0.8;
      p.vel[k + 1] += (-0.65 - p.vel[k + 1]) * dt * 1.4;
      p.vel[k + 2] *= 1 - dt * 0.8;
      p.pos[k] += (p.vel[k] + Math.sin(t * 1.3 + i) * 0.35) * dt;
      p.pos[k + 1] += p.vel[k + 1] * dt;
      p.pos[k + 2] += (p.vel[k + 2] + Math.cos(t * 1.1 + i * 0.7) * 0.25) * dt;
      if (p.pos[k + 1] < 0.02) spawnPetal(i, false);
    }
    for (let i = 0; i < en; i++) {
      const k = i * 3;
      e.pos[k] += (e.vel[k] + Math.sin(t * 2 + i) * 0.2) * dt;
      e.pos[k + 1] += e.vel[k + 1] * dt;
      e.pos[k + 2] += e.vel[k + 2] * dt;
      if (e.pos[k + 1] > 5.5) spawnEmber(i, false);
    }
    p.pts.geometry.setDrawRange(0, pn);
    e.pts.geometry.setDrawRange(0, en);
    p.pts.geometry.attributes.position.needsUpdate = true;
    e.pts.geometry.attributes.position.needsUpdate = true;
  }

  /* ── 검기(초승달 additive 평면, 0.5초) ──────────────────────────────── */
  function buildSlashes() {
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const g = c.getContext('2d');
    const grad = g.createRadialGradient(64, 64, 30, 64, 64, 62);
    grad.addColorStop(0, 'rgba(255,255,255,0)');
    grad.addColorStop(0.75, 'rgba(255,255,255,1)');
    grad.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = grad;
    g.beginPath(); g.arc(64, 64, 62, 0, Math.PI * 2); g.fill();
    g.globalCompositeOperation = 'destination-out';
    g.beginPath(); g.arc(38, 64, 60, 0, Math.PI * 2); g.fill();
    state.slashTex = new T.CanvasTexture(c);
    const geo = new T.PlaneGeometry(1.6, 1.6);
    for (let i = 0; i < 8; i++) {
      const m = new T.Mesh(geo, new T.MeshBasicMaterial({
        map: state.slashTex, transparent: true, opacity: 0, depthWrite: false,
        blending: T.AdditiveBlending, side: T.DoubleSide, fog: false
      }));
      m.visible = false;
      state.scene.add(m);
      state.slashes.push({ m, life: 0, roll: 0, dir: new T.Vector3() });
    }
  }
  function fireSlash(id) {
    const av = state.avatars.get(id);
    if (!av) return;
    const s = state.slashes.find((x) => x.life <= 0) || state.slashes[0];
    av.handR.getWorldPosition(s.m.position);
    const ry = av.group.rotation.y;
    s.dir.set(Math.sin(ry), 0.08, Math.cos(ry)).normalize();
    s.m.material.color.setHex(av.def.color);
    s.roll = rnd(-0.6, 0.6);
    s.life = SLASH_LIFE;
    s.m.visible = true;
    av.swing = 1;
  }
  function updateSlashes(dt) {
    for (const s of state.slashes) {
      if (s.life <= 0) continue;
      s.life -= dt;
      const k = 1 - Math.max(0, s.life) / SLASH_LIFE;
      s.m.position.addScaledVector(s.dir, dt * 14);
      s.m.quaternion.copy(state.camera.quaternion);
      s.m.rotateZ(s.roll);
      s.m.scale.setScalar(1 + k * 1.8);
      s.m.material.opacity = (1 - k) * 0.95;
      if (s.life <= 0) s.m.visible = false;
    }
  }

  /* ── 화면 오버레이: 섬광 · 붉은 비네트 · 속도선(전체화면 쿼드 1장) ───── */
  function buildOverlay() {
    const mat = new T.ShaderMaterial({
      transparent: true, depthTest: false, depthWrite: false, fog: false,
      uniforms: { uFlash: { value: 0 }, uRed: { value: 0 }, uSpeed: { value: 0 }, uTime: { value: 0 } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: [
        'varying vec2 vUv; uniform float uFlash, uRed, uSpeed, uTime;',
        'float hash(float n){ return fract(sin(n) * 43758.5453); }',
        'void main(){',
        '  vec2 p = vUv - 0.5; float d = length(p) * 1.414;',
        '  float vig = smoothstep(0.35, 1.0, d) * uRed * 0.85;',
        '  float ang = atan(p.y, p.x);',
        '  float line = step(0.9, hash(floor(ang * 34.0) + floor(uTime * 14.0) * 7.0)) * smoothstep(0.5, 0.95, d) * uSpeed * 0.55;',
        '  float a = max(max(vig, uFlash), line);',
        '  vec3 col = mix(vec3(0.72,0.04,0.05), vec3(1.0,0.96,0.86), clamp(max(uFlash, line) / max(a, 0.0001), 0.0, 1.0));',
        '  gl_FragColor = vec4(col, a);',
        '}'
      ].join('\n')
    });
    const quad = new T.Mesh(new T.PlaneGeometry(2, 2), mat);
    quad.frustumCulled = false;
    quad.renderOrder = 999;
    state.scene.add(quad);
    state.overlay = mat.uniforms;
  }

  function buildComposer() {
    if (!T.EffectComposer || !T.RenderPass || !T.UnrealBloomPass) return; // vendor 없으면 직접 렌더
    const composer = new T.EffectComposer(state.renderer);
    composer.addPass(new T.RenderPass(state.scene, state.camera));
    const bloom = new T.UnrealBloomPass(new T.Vector2(1280, 720), 0.75, 0.7, 0.82);
    composer.addPass(bloom);
    state.composer = composer;
    state.bloom = bloom;
  }

  /* ── 5막: 배치 · 카메라 ──────────────────────────────────────────────── */
  const tmpV = new T.Vector3(), tmpLook = new T.Vector3();
  function layout(dt) {
    const council = state.act === 'council';
    let i = 0;
    for (const av of state.avatars.values()) {
      if (council) {
        const a = (i / AGENTS.length) * Math.PI * 2;
        av.home.set(Math.sin(a) * 3.1, 0, Math.cos(a) * 3.1);
        av.targetRot = a + Math.PI;                       // 안쪽을 본다
      } else {
        const o = i - (AGENTS.length - 1) / 2;
        av.home.set(o * 2.1, 0, -Math.abs(o) * 0.45);
        av.targetRot = -o * 0.09;
        if (state.act === 'exec' && state.focus === av.id) av.home.z += 1.6;
      }
      av.group.position.lerp(av.home, Math.min(1, dt * 3));
      let dr = av.targetRot - av.group.rotation.y;
      dr = Math.atan2(Math.sin(dr), Math.cos(dr));
      av.group.rotation.y += dr * Math.min(1, dt * 4);
      i++;
    }
  }

  function animateAvatars(dt, t) {
    for (const av of state.avatars.values()) {
      const active = av.speaking && state.act !== 'blocked';
      av.group.position.y = Math.sin(t * 1.6 + av.phase) * 0.025;
      av.swing = Math.max(0, av.swing - dt * 3.2);
      let armX = -0.75 + Math.sin(t * 1.2 + av.phase) * 0.05;
      if (active) armX = -1.5 + Math.sin(t * 5 + av.phase) * 0.12;
      if (state.act === 'finale') armX = -2.6;
      if (state.act === 'blocked') armX = -0.3;
      armX += Math.sin(av.swing * Math.PI) * 1.5;         // 베기
      av.armR.rotation.x += (armX - av.armR.rotation.x) * Math.min(1, dt * 10);
      const leftX = state.act === 'finale' ? -2.6 : (state.act === 'blocked' ? -0.3 : -0.75);
      av.armL.rotation.x += (leftX - av.armL.rotation.x) * Math.min(1, dt * 6);
      const headX = state.act === 'blocked' ? 0.4 : (active ? -0.08 : 0);
      av.head.rotation.x += (headX - av.head.rotation.x) * Math.min(1, dt * 4);
      const glow = active ? 1.3 + Math.sin(t * 6) * 0.3 : 0.35;
      av.accMat.emissiveIntensity += (glow - av.accMat.emissiveIntensity) * Math.min(1, dt * 6);
    }
  }

  function updateCamera(dt, t) {
    const sinceAct = t - state.actAt;
    const focus = state.focus && state.avatars.get(state.focus);
    if (state.camOverride) {
      tmpV.copy(state.camOverride.pos); tmpLook.copy(state.camOverride.look);
    } else if (state.act === 'exec' && focus) {
      const side = focus.group.position.x >= 0 ? -1 : 1;
      tmpV.copy(focus.group.position).add(new T.Vector3(side * 1.7, 2.0, 4.2 - Math.min(1.2, sinceAct * 0.4)));
      tmpLook.copy(focus.group.position).setY(1.55);
    } else if (state.act === 'council') {
      const a = t * 0.12;
      tmpV.set(Math.sin(a) * 10, 4.6, Math.cos(a) * 10);
      tmpLook.set(0, 1.3, 0);
    } else if (state.act === 'finale') {
      const k = Math.min(1, sinceAct / 4);
      tmpV.set(0, 3 + k * 7.5, 13 + k * 6);
      tmpLook.set(0, 1.6 + k * 1.2, 0);
    } else if (state.act === 'blocked') {
      tmpV.set(Math.sin(t * 0.2) * 0.6, 0.75, 11.5);
      tmpLook.set(0, 1.7, 0);
    } else {
      tmpV.set(Math.sin(t * 0.15) * 1.6, 4.2 + Math.sin(t * 0.22) * 0.25, 15.5);
      tmpLook.set(0, 1.5, 0);
    }
    const k = Math.min(1, dt * 2.2);
    state.camPos.lerp(tmpV, k);
    state.camLook.lerp(tmpLook, k);
    state.camera.position.copy(state.camPos);
    state.camera.lookAt(state.camLook);

    // 스포트라이트(exec) · 오버레이
    const spotOn = state.act === 'exec' && focus;
    state.spot.intensity += ((spotOn ? 2.4 : 0) - state.spot.intensity) * Math.min(1, dt * 4);
    if (focus) {
      state.spot.target.position.lerp(focus.group.position, Math.min(1, dt * 5));
      state.spot.position.set(focus.group.position.x, 11, focus.group.position.z + 5);
    }
    const u = state.overlay;
    u.uTime.value = t;
    u.uFlash.value = Math.max(0, u.uFlash.value - dt * 1.6);
    u.uRed.value += ((state.act === 'blocked' ? 1 : 0) - u.uRed.value) * Math.min(1, dt * 3);
    u.uSpeed.value += ((spotOn && !state.lite ? 1 : 0) - u.uSpeed.value) * Math.min(1, dt * 4);
    if (state.bloom) {
      const target = state.act === 'finale' ? 1.25 : 0.75;
      state.bloom.strength += (target - state.bloom.strength) * Math.min(1, dt * 1.5);
    }
  }

  /* ── 말풍선 앵커(6명 전부) ───────────────────────────────────────────── */
  const anchorV = new T.Vector3();
  function updateBubbles() {
    if (!root.StageBubbles || !root.StageBubbles.setAnchors) return;
    const anchors = {};
    const w = state.width, h = state.height;
    for (const [id, av] of state.avatars) {
      av.head.getWorldPosition(anchorV);
      anchorV.y += 0.62;
      anchorV.project(state.camera);
      anchors[id] = {
        x: (anchorV.x * 0.5 + 0.5) * w,
        y: (-anchorV.y * 0.5 + 0.5) * h,
        visible: anchorV.z < 1 && anchorV.z > -1
      };
    }
    root.StageBubbles.setAnchors(anchors);
  }

  /* ── 프레임 루프 ─────────────────────────────────────────────────────── */
  function animate() {
    state.raf = root.requestAnimationFrame(animate);
    if (state.lost || state.paused || !state.ready) return;
    const dt = Math.min(0.05, state.clock.getDelta());
    state.time += dt;
    const t = state.time;
    layout(dt);
    animateAvatars(dt, t);
    updateParticles(dt, t);
    updateSlashes(dt);
    updateCamera(dt, t);
    if (state.composer && !state.lite) state.composer.render(dt);
    else state.renderer.render(state.scene, state.camera);
    updateBubbles();
  }

  /* ── 공개 API ────────────────────────────────────────────────────────── */
  function resize() {
    if (!state.renderer) return;
    const el = state.host || (state.opts && state.opts.viewport);
    const r = el && el.getBoundingClientRect ? el.getBoundingClientRect() : { width: root.innerWidth, height: root.innerHeight };
    const w = Math.max(1, Math.floor(r.width)), h = Math.max(1, Math.floor(r.height));
    state.width = w; state.height = h;
    state.renderer.setPixelRatio(Math.min(root.devicePixelRatio || 1, state.lite ? 1 : MAX_PIXEL_RATIO));
    state.renderer.setSize(w, h, false);
    state.canvas.style.width = w + 'px';
    state.canvas.style.height = h + 'px';
    if (state.composer) state.composer.setSize(w, h);
    state.camera.aspect = w / h;
    state.camera.updateProjectionMatrix();
  }

  function setAct(act) {
    if (!ACTS[act] || state.act === act) return;
    state.act = act;
    state.actAt = state.time;
    state.camOverride = null;
    if (act === 'finale') {
      burstPetals();
      if (state.overlay) state.overlay.uFlash.value = 1;
    }
  }

  function setSpeaker(id) {
    state.focus = id && state.avatars.has(id) ? id : null;
    for (const [aid, av] of state.avatars) av.speaking = aid === state.focus;
  }

  function setCast(cast) {
    state.cast = cast;
    if (root.StageBubbles && root.StageBubbles.setCast) root.StageBubbles.setCast(cast);
  }

  function setPerfMode(mode) {
    const lite = mode === 'lite';
    if (state.lite === lite) return;
    state.lite = lite;
    if (state.ready) resize();
  }

  function setCamera(name) {
    if (name === 'table') state.camOverride = { pos: new T.Vector3(0, 2.6, 8.5), look: new T.Vector3(0, 1.5, 0) };
    else if (name === 'all') state.camOverride = { pos: new T.Vector3(0, 7, 22), look: new T.Vector3(0, 2, -2) };
    else state.camOverride = null;                         // reset → 막별 카메라
  }

  function setPaused(p) {
    state.paused = !!p;
    if (!state.paused && state.clock) state.clock.getDelta(); // 재개 시 dt 튐 방지
  }

  function bubbleText(a) {
    const b = a && a.bubble;
    if (typeof b === 'string') return b;
    return b && typeof b.text === 'string' ? b.text : '';
  }

  function update(snapshot, act, extra) {
    if (!state.ready) return;
    if (act) setAct(act);
    if (extra && extra.cast) setCast(extra.cast);
    const agents = snapshot && Array.isArray(snapshot.agents) ? snapshot.agents : [];
    if (root.StageBubbles && root.StageBubbles.update) {
      root.StageBubbles.update({ agents, act: act || state.act });
    }
    // bubble 텍스트가 바뀐 에이전트만 검기를 쏜다(첫 스냅샷은 기준값만 기록)
    for (const a of agents) {
      if (!a || !state.avatars.has(a.id)) continue;
      const text = bubbleText(a);
      if (state.seeded && text && text !== state.lastBubble[a.id]) fireSlash(a.id);
      state.lastBubble[a.id] = text;
    }
    if (snapshot) state.seeded = true;
    const run = agents.find((a) => a && a.status === 'running');
    setSpeaker(run ? run.id : null);
  }

  root.StageKen = {
    init, update, setAct, setSpeaker, setCast, resize, setPerfMode, setCamera, setPaused,
    get ready() { return state.ready; },
    get _state() { return state; }
  };
})(window);
