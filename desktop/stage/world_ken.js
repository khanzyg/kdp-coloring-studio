/* world_ken.js — 검객 무대(석양 도장 · 어둡고 붉은 역광 실루엣). world3d.js 와 같은 계약: window.StageKen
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
  const LANTERNS = [[5.0, 2.3, -2.8], [-5.4, 2.3, -3.4]];
  const SUN_DIR = new T.Vector3(0.2, 0.06, -1).normalize();   // 낮은 해: 눈높이, 화면 오른쪽 1/3
  const STEP_H = 0.25;                                        // 후열이 서는 돌단 높이
  const ROW_SCALE = { front: 1.15, back: 0.92 };
  // exec 주인공 구분: 주인공만 키우고 밝히고, 나머지는 죽이고 뒤로 물린다
  const FOCUS = { scale: 1.12, glow: 1.6, dimGlow: 0.25, dimMat: 0.6, back: 0.7, z: 2.2, cone: 0.2, camR: 9.0, lookShift: 0.5 };
  const ACC_GLOW = 0.7, WEAPON_K = 0.85;                      // 무기 길이 15% 축소(오대검 제외)
  const ARM_R = -0.35, ARM_L = -0.25;                         // 어깨 기본 각(오른팔은 밖으로, 왼손은 오비)
  const SPOT_EXEC = 3.2, BLOOM_BASE = 0.85, EXPOSURE = 0.88;
  const FINALE_FLASH_ALPHA = 0.4, FINALE_FLASH_LIFE = 0.35;
  const FINALE_BLOOM_BASE = 1.0, FINALE_BLOOM_GAIN = 0.3;
  const FINALE_BLOOM_RISE = 0.12, FINALE_BLOOM_LIFE = 1.2;
  const PETAL_SIZE = 0.16, FINALE_PETAL_SIZE = 0.22;
  const onStep = (x, z) => (Math.abs(x) < 4.6 && z < -0.7 && z > -2.3 ? STEP_H : 0);

  const state = {
    ready: false, lost: false, paused: false, lite: false, opts: null, host: null, canvas: null,
    renderer: null, scene: null, camera: null, composer: null, bloom: null,
    width: 1, height: 1, time: 0, raf: 0, act: 'idle', actAt: 0, finaleAt: null,
    avatars: new Map(), focus: null, cast: null, lastBubble: {}, seeded: false,
    camPos: new T.Vector3(0, 2.6, 8.2), camLook: new T.Vector3(0, 1.5, 0), camOverride: null,
    overlay: null, finaleFlash: null, spot: null, cone: null, pool: null, reeds: null, petals: null, embers: null, slashes: [], slashTex: null, clock: null
  };

  const rnd = (a, b) => a + Math.random() * (b - a);
  // 색은 전부 sRGB 표기로 적고 여기서 선형으로 바꾼다(안 바꾸면 출력 감마에서 떠서 파스텔이 된다).
  const lin = (hex) => new T.Color(hex).convertSRGBToLinear();
  const std = (color, extra) => new T.MeshStandardMaterial(Object.assign({ color: lin(color), roughness: 0.85, metalness: 0.05 }, extra || {}));
  const basic = (color, extra) => new T.MeshBasicMaterial(Object.assign({ color: lin(color) }, extra || {}));
  // 액센트(오비·하치마키·칼날): 바탕은 어둡게, 색은 발광으로만 → 조명에 하얗게 날아가지 않는다.
  let track = null;                                        // buildSwordsman 동안만: 그 검객의 재질 목록
  const glowMat = (hex, intensity, extra) => {
    const m = new T.MeshStandardMaterial(Object.assign({
      color: lin(hex).multiplyScalar(0.25), emissive: lin(hex), emissiveIntensity: intensity, roughness: 0.6
    }, extra || {}));
    if (track) track.glows.push({ m, base: intensity });
    return m;
  };
  // 실루엣 옷감: 몸은 거의 검정, 해 쪽 가장자리에만 크림색 림(프레넬)을 얹는다.
  const rimDir = { value: new T.Vector3(0, 0, -1) };       // 시점 공간의 해 방향(매 프레임 갱신)
  function cloth(color, extra) {
    const m = std(color, Object.assign({ roughness: 1, metalness: 0 }, extra || {}));
    m.userData.rim = { value: 1 };
    m.userData.base = m.color.clone();
    if (track) track.cloths.push(m);
    m.onBeforeCompile = (sh) => {
      sh.uniforms.uRimDir = rimDir;
      sh.uniforms.uRimGain = m.userData.rim;
      sh.fragmentShader = 'uniform vec3 uRimDir;\nuniform float uRimGain;\n' + sh.fragmentShader.replace('#include <emissivemap_fragment>',
        '#include <emissivemap_fragment>\n' +
        'float rimF = pow(1.0 - saturate(dot(normalize(vViewPosition), normal)), 1.5) * smoothstep(-0.6, 0.4, dot(normal, uRimDir));\n' +
        'totalEmissiveRadiance += vec3(1.0, 0.86, 0.62) * rimF * 1.25 * uRimGain;');
    };
    return m;
  }
  function radialTex(stops) {
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const g = c.getContext('2d'), grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    stops.forEach(([o, col]) => grad.addColorStop(o, col));
    g.fillStyle = grad;
    g.fillRect(0, 0, 128, 128);
    return new T.CanvasTexture(c);
  }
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
    const finaleFlash = document.createElement('div');
    finaleFlash.className = 'ken-finale-flash';
    finaleFlash.setAttribute('aria-hidden', 'true');
    state.host.appendChild(finaleFlash);
    state.finaleFlash = finaleFlash;
    canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); state.lost = true; });
    canvas.addEventListener('webglcontextrestored', () => { state.lost = false; });

    state.renderer.setPixelRatio(Math.min(root.devicePixelRatio || 1, MAX_PIXEL_RATIO));
    state.renderer.outputEncoding = T.sRGBEncoding;
    state.scene = new T.Scene();
    state.renderer.toneMapping = T.ACESFilmicToneMapping;
    state.renderer.toneMappingExposure = EXPOSURE;
    state.scene.fog = new T.FogExp2(lin(0x1d0a12), 0.030);
    state.camera = new T.PerspectiveCamera(42, 1, 0.1, 500);
    state.camera.position.copy(state.camPos);
    state.scene.add(state.camera);                             // 앞 갈대 실루엣이 카메라에 붙는다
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
    buildReeds();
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
      uniforms: { uSun: { value: SUN_DIR.clone() } },
      vertexShader: 'varying vec3 vDir; void main(){ vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: [
        'varying vec3 vDir; uniform vec3 uSun;',
        'void main(){',
        '  vec3 d = normalize(vDir); float h = d.y;',
        '  vec3 col = mix(vec3(0.561,0.184,0.086), vec3(0.165,0.039,0.086), smoothstep(0.0, 0.09, h));', // 지평선 띠 #8f2f16 → #2a0a16
        '  col = mix(col, vec3(0.027,0.012,0.035), smoothstep(0.07, 0.32, h));',                          // → 천정 #070309
        '  col = mix(vec3(0.114,0.039,0.071), col, smoothstep(-0.05, 0.0, h));',                          // 지평선 아래 = 안개색
        '  float s = max(dot(d, uSun), 0.0);',
        '  col += vec3(1.0,0.478,0.165) * (pow(s, 10.0) * 0.32 + pow(s, 60.0) * 0.7);',                   // 해 후광 #ff7a2a
        '  col = mix(col, vec3(1.0,0.66,0.34), smoothstep(0.9968, 0.9976, s));',
        '  gl_FragColor = vec4(pow(col, vec3(2.2)), 1.0);',                                             // 출력 감마 보정(지정 색 그대로 보이게)
        '}'
      ].join('\n')
    });
    mesh(new T.SphereGeometry(300, 32, 16), mat, 0, 0, 0, state.scene);
  }

  function buildLights() {
    state.scene.add(new T.HemisphereLight(0xff9a7a, 0x120609, 0.18));
    const sun = new T.DirectionalLight(0xff7a3a, 1.6);          // 뒤에서 비스듬히 → 실루엣
    sun.position.set(8, 7, -30);
    state.scene.add(sun);
    const fill = new T.DirectionalLight(0xffb080, 0.35);
    fill.position.set(3, 5, 12);
    state.scene.add(fill);
    const rim = new T.DirectionalLight(0xffe2b8, 1.0);
    rim.position.set(-9, 6, -12);
    state.scene.add(rim);
    const spot = new T.SpotLight(0xffe6c0, 0, 40, 0.3, 0.6, 1);
    spot.position.set(0, 11, 6);
    state.scene.add(spot, spot.target);
    state.spot = spot;
    const cc = document.createElement('canvas');                // 위는 밝고 바닥으로 갈수록 사라지는 빛기둥
    cc.width = 4; cc.height = 64;
    const cg = cc.getContext('2d'), grad = cg.createLinearGradient(0, 0, 0, 64);
    grad.addColorStop(0, 'rgba(255,230,190,1)'); grad.addColorStop(1, 'rgba(255,230,190,0.08)');
    cg.fillStyle = grad; cg.fillRect(0, 0, 4, 64);
    state.cone = mesh(new T.ConeGeometry(1.25, 9, 28, 1, true), new T.MeshBasicMaterial({
      map: new T.CanvasTexture(cc), transparent: true, opacity: 0, depthWrite: false,
      blending: T.AdditiveBlending, side: T.DoubleSide, fog: false
    }), 0, 4.5, 0, state.scene);
    LANTERNS.forEach(([x, y, z]) => {
      const lamp = new T.PointLight(0xff4a2a, 1.3, 12, 2);
      lamp.position.set(x, y, z + 0.4);
      state.scene.add(lamp);
    });
  }

  function buildGround() {
    const c = document.createElement('canvas');
    c.width = c.height = 256;
    const g = c.getContext('2d');
    g.fillStyle = '#160b12';
    g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 2200; i++) {
      g.fillStyle = i % 9 ? '#241420' : '#33202a';
      g.beginPath();
      g.arc(rnd(0, 256), rnd(0, 256), rnd(0.6, 2.1), 0, Math.PI * 2);
      g.fill();
    }
    const tex = new T.CanvasTexture(c);
    tex.encoding = T.sRGBEncoding;
    tex.wrapS = tex.wrapT = T.RepeatWrapping;
    tex.repeat.set(36, 36);
    const ground = mesh(new T.PlaneGeometry(260, 260), new T.MeshLambertMaterial({ map: tex, emissive: new T.Color(0xffffff), emissiveMap: tex, emissiveIntensity: 1 }), 0, 0, 0, state.scene);
    ground.rotation.x = -Math.PI / 2;
    mesh(new T.BoxGeometry(9.2, STEP_H, 1.6), new T.MeshLambertMaterial({ color: lin(0x241420), emissive: lin(0x241420), emissiveIntensity: 1 }), 0, STEP_H / 2, -1.5, state.scene); // 후열 돌단
    // 해가 바닥에 깔리는 붉은 반사 — 검은 실루엣의 발과 갈대가 이 위에서 읽힌다
    const sheen = mesh(new T.PlaneGeometry(60, 46), new T.MeshBasicMaterial({
      map: radialTex([[0, 'rgba(255,96,40,0.5)'], [0.4, 'rgba(160,40,22,0.22)'], [1, 'rgba(120,20,16,0)']]),
      transparent: true, depthWrite: false, blending: T.AdditiveBlending, fog: false
    }), 3, 0.008, -9, state.scene);
    sheen.rotation.x = -Math.PI / 2;
    // 주인공 발밑 따뜻한 빛 웅덩이(집행 막에서만 켜진다)
    const pool = mesh(new T.PlaneGeometry(5.2, 5.2), new T.MeshBasicMaterial({
      map: radialTex([[0, 'rgba(255,170,90,0.85)'], [0.45, 'rgba(255,110,40,0.28)'], [1, 'rgba(255,90,30,0)']]),
      transparent: true, opacity: 0, depthWrite: false, blending: T.AdditiveBlending, fog: false
    }), 0, 0.012, 0, state.scene);
    pool.rotation.x = -Math.PI / 2;
    state.pool = pool;
  }

  function buildMountains() {
    [[-150, 0x2a0c18, 12, 0.9], [-105, 0x12060e, 7, 2.3]].forEach(([z, color, amp, seed]) => {
      const shape = new T.Shape();
      shape.moveTo(-220, -2);
      for (let x = -220; x <= 220; x += 8) {
        const y = amp * (0.55 + 0.3 * Math.sin(x * 0.021 + seed) + 0.18 * Math.sin(x * 0.057 + seed * 3.1) + 0.08 * Math.sin(x * 0.13 + seed * 7));
        shape.lineTo(x, Math.max(1, y));
      }
      shape.lineTo(220, -2);
      mesh(new T.ShapeGeometry(shape), basic(color, { fog: false }), 0, 0, z, state.scene);
    });
  }

  function buildTorii() {
    const g = new T.Group();
    const red = std(0xc23a2b, { emissive: lin(0x8a1c10), emissiveIntensity: 0.55 }), black = std(0x1c1416);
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
    const wall = std(0x150b12), tile = std(0x0d070c, { roughness: 0.55 }), post = std(0x0f080c);
    const shoji = basic(0xf0a040);           // 창만 따뜻하게 빛난다
    mesh(new T.BoxGeometry(9.4, 0.5, 6.4), std(0x1c1016), 0, 0.25, 0, g);  // 기단
    mesh(new T.BoxGeometry(8.4, 3.2, 5.4), wall, 0, 2.1, 0, g);
    mesh(new T.BoxGeometry(8.4, 1.0, 2.8), wall, 0, 4.2, 0, g);            // 박공 속
    [-2.6, 0, 2.6].forEach((x) => {
      mesh(new T.PlaneGeometry(2, 2.2), shoji, x, 1.9, 2.71, g);
      for (let i = -1; i <= 1; i++) mesh(new T.BoxGeometry(0.05, 2.2, 0.03), post, x + i * 0.5, 1.9, 2.73, g);
      for (let j = -1; j <= 1; j++) mesh(new T.BoxGeometry(2, 0.05, 0.03), post, x, 1.9 + j * 0.55, 2.73, g);
    });
    [-4.3, -1.3, 1.3, 4.3].forEach((x) => mesh(new T.CylinderGeometry(0.16, 0.16, 3.4, 10), post, x, 2.2, 3.2, g));
    // 맞배지붕: 처마가 벽 밖으로 나오는 두 판 + 용마루
    [1, -1].forEach((s) => {
      const slab = mesh(new T.BoxGeometry(10.8, 0.2, 4.7), tile, 0, 4.5, s * 2.02, g);
      slab.rotation.x = s * 0.5;
      const lip = mesh(new T.BoxGeometry(10.9, 0.14, 0.3), post, 0, 3.4, s * 4.05, g); // 처마 끝선
      lip.rotation.x = s * 0.5;
    });
    mesh(new T.BoxGeometry(11, 0.32, 0.4), tile, 0, 5.72, 0, g);           // 용마루
    [-5.5, 5.5].forEach((x) => mesh(new T.BoxGeometry(0.3, 0.5, 0.5), tile, x, 5.85, 0, g));
    g.position.set(11.2, 0, -8.2);                              // 해(오른쪽 1/3)를 가리지 않게 오른쪽 뒤로
    g.rotation.y = -0.42;
    state.scene.add(g);
    // 붉은 등롱: 붉은 구 + 위아래 검은 캡
    const glow = basic(0xff3a1c), cap = std(0x0a0608);
    const haloTex = radialTex([[0, 'rgba(255,90,40,0.7)'], [0.35, 'rgba(255,50,20,0.22)'], [1, 'rgba(255,40,10,0)']]);
    LANTERNS.forEach(([x, y, z]) => {
      mesh(new T.CylinderGeometry(0.05, 0.06, y + 0.7, 6), cap, x - 0.45, (y + 0.7) / 2, z, state.scene);
      mesh(new T.BoxGeometry(0.6, 0.06, 0.06), cap, x - 0.18, y + 0.66, z, state.scene);
      mesh(new T.CylinderGeometry(0.008, 0.008, 0.26, 4), cap, x, y + 0.5, z, state.scene);
      mesh(new T.SphereGeometry(0.3, 16, 12), glow, x, y, z, state.scene).scale.y = 1.18;
      const halo = new T.Sprite(new T.SpriteMaterial({ map: haloTex, transparent: true, depthWrite: false, blending: T.AdditiveBlending, fog: false }));
      halo.position.set(x, y, z);
      halo.scale.setScalar(2.6);
      state.scene.add(halo);
      mesh(new T.CylinderGeometry(0.15, 0.19, 0.09, 12), cap, x, y + 0.36, z, state.scene);
      mesh(new T.CylinderGeometry(0.19, 0.15, 0.09, 12), cap, x, y - 0.36, z, state.scene);
    });
  }

  function buildBamboo() {
    const STALKS = 30, LEAVES = 16;
    const stalk = std(0x16220f), sGeo = new T.CylinderGeometry(0.06, 0.09, 1, 6);
    const blade = new T.Shape();                                  // 길쭉한 댓잎 한 장
    blade.moveTo(0, 0); blade.quadraticCurveTo(0.11, 0.35, 0, 1); blade.quadraticCurveTo(-0.11, 0.35, 0, 0);
    const leaves = new T.InstancedMesh(new T.ShapeGeometry(blade), std(0x1d3014, { side: T.DoubleSide }), STALKS * LEAVES);
    const d = new T.Object3D();
    for (let i = 0; i < STALKS; i++) {
      const side = i % 2 ? 1 : -1, h = rnd(6, 10.5);
      const x = side * rnd(6.5, 17), z = rnd(-16, -8.5);
      const s = mesh(sGeo, stalk, x, h / 2, z, state.scene);
      s.scale.y = h;
      s.rotation.z = rnd(-0.06, 0.06);
      for (let k = 0; k < LEAVES; k++) {
        d.position.set(x + rnd(-0.25, 0.25), h * rnd(0.5, 1.0), z + rnd(-0.25, 0.25));
        d.rotation.set(rnd(-0.5, 0.5), rnd(0, Math.PI * 2), (Math.random() < 0.5 ? -1 : 1) * rnd(1.3, 2.3)); // 옆·아래로 늘어진다
        d.scale.setScalar(rnd(0.8, 1.5));
        d.updateMatrix();
        leaves.setMatrixAt(i * LEAVES + k, d.matrix);
      }
    }
    leaves.frustumCulled = false;
    state.scene.add(leaves);
  }

  // 화면 하단 앞쪽 갈대 실루엣 8포기(카메라에 붙어 어느 막에서도 프레임을 잡는다)
  function buildReeds() {
    const g = new T.Group(), mat = basic(0x050205, { fog: false });
    const geo = new T.ConeGeometry(0.011, 1, 3);
    [-0.92, -0.74, -0.5, -0.2, 0.26, 0.55, 0.78, 0.95].forEach((x, i) => {
      const edge = Math.abs(x);                                   // 가장자리일수록 키가 크다
      for (let k = 0; k < 4; k++) {
        const h = (0.1 + edge * 0.22) * rnd(0.6, 1.15);
        const b = mesh(geo, mat, x + rnd(-0.05, 0.05), -0.6 + h / 2, 0, g);
        b.scale.y = h;
        b.rotation.z = rnd(-0.28, 0.28);
        b.userData.base = b.rotation.z;
        b.userData.ph = i * 1.3 + k;
      }
    });
    g.position.z = -1.5;
    state.camera.add(g);
    state.reeds = g;
  }

  /* ── 검객(하카마·기모노·오비·깃·상투·하치마키) + 무기 ───────────────── */
  function buildWeapon(kind, accent, av) {
    const steel = glowMat(accent, 0.9, { metalness: 0.7, roughness: 0.3 }); // 칼날 발광
    const dark = cloth(0x120a10), wood = cloth(0x24140f);
    const acc = glowMat(accent, 0.7);
    const katana = (len, wide) => {
      const k = new T.Group();
      mesh(new T.CylinderGeometry(0.035, 0.035, 0.34, 8), dark, 0, 0, 0, k);
      mesh(new T.CylinderGeometry(0.1, 0.1, 0.03, 10), acc, 0, 0.18, 0, k);
      mesh(new T.BoxGeometry(wide, len, 0.02), steel, 0, 0.2 + len / 2, 0, k);
      return k;
    };
    const UP = new T.Vector3(0, 1, 0), hq = new T.Quaternion();
    const hold = (obj, hand, dir, k) => {                       // dir = 몸 기준 무기 방향
      av.group.updateMatrixWorld(true);
      hand.getWorldQuaternion(hq).conjugate();
      obj.quaternion.copy(hq).multiply(new T.Quaternion().setFromUnitVectors(UP, dir.clone().normalize()));
      obj.scale.setScalar(k || WEAPON_K);
      hand.add(obj);
      return obj;
    };
    const OUT = new T.Vector3(0.5, 1, 0.1), LOW = new T.Vector3(-0.8, 0.45, 0.4);
    if (kind === 'twin') { hold(katana(1.0, 0.06), av.handR, OUT); hold(katana(1.0, 0.06), av.handL, LOW); }
    if (kind === 'odachi') hold(katana(1.9, 0.13), av.handR, new T.Vector3(0.6, 1, 0.05), 1);
    if (kind === 'brush') {
      const b = new T.Group();
      mesh(new T.CylinderGeometry(0.05, 0.05, 1.5, 8), wood, 0, 0.5, 0, b);
      mesh(new T.CylinderGeometry(0.1, 0.07, 0.14, 8), acc, 0, 1.3, 0, b);
      mesh(new T.ConeGeometry(0.13, 0.5, 10), dark, 0, 1.62, 0, b);
      hold(b, av.handR, OUT);
    }
    if (kind === 'fan') {
      const f = new T.Group();
      const fanMat = glowMat(accent, 0.3, { side: T.DoubleSide });
      const leafM = mesh(new T.CircleGeometry(0.75, 14, Math.PI * 0.15, Math.PI * 0.7), fanMat, 0, 0.05, 0, f);
      leafM.position.z = 0.005;
      for (let i = 0; i <= 6; i++) {
        const rib = mesh(new T.BoxGeometry(0.015, 0.78, 0.012), steel, 0, 0.05, 0, f);
        const a = Math.PI * 0.15 + (Math.PI * 0.7 * i) / 6;
        rib.position.set(Math.cos(a) * 0.39, 0.05 + Math.sin(a) * 0.39, 0);
        rib.rotation.z = a - Math.PI / 2;
      }
      hold(f, av.handR, OUT);
    }
    if (kind === 'mallet') {
      const m = new T.Group();
      mesh(new T.CylinderGeometry(0.045, 0.045, 1.3, 8), wood, 0, 0.5, 0, m);
      const head = mesh(new T.CylinderGeometry(0.2, 0.2, 0.56, 12), cloth(0x2a1a16), 0, 1.15, 0, m);
      head.rotation.z = Math.PI / 2;
      mesh(new T.TorusGeometry(0.2, 0.025, 6, 16), acc, 0.2, 1.15, 0, m).rotation.y = Math.PI / 2;
      mesh(new T.TorusGeometry(0.2, 0.025, 6, 16), acc, -0.2, 1.15, 0, m).rotation.y = Math.PI / 2;
      hold(m, av.handR, OUT);
      const shield = new T.Group();
      mesh(new T.CylinderGeometry(0.42, 0.42, 0.06, 20), cloth(0x1c1014), 0, 0, 0, shield).rotation.x = Math.PI / 2;
      mesh(new T.TorusGeometry(0.42, 0.035, 6, 24), acc, 0, 0, 0, shield);
      mesh(new T.SphereGeometry(0.1, 10, 8), steel, 0, 0, 0.05, shield);
      hold(shield, av.handL, UP, 0.6).position.set(0, 0, 0.08);  // 방패가 몸을 가리지 않게 0.6배
    }
    if (kind === 'kama') {
      const k = new T.Group();
      mesh(new T.CylinderGeometry(0.035, 0.035, 0.8, 8), dark, 0, 0.3, 0, k);
      const blade = mesh(new T.TorusGeometry(0.3, 0.03, 4, 12, Math.PI * 0.6), steel, -0.3, 0.7, 0, k);
      blade.scale.z = 0.3;
      mesh(new T.CylinderGeometry(0.05, 0.05, 0.05, 8), acc, 0, 0.7, 0, k);
      hold(k, av.handR, OUT);
      // 사슬 + 추(왼손)
      const chain = hold(new T.Group(), av.handL, UP, 1);       // 세계 기준으로 아래로 늘어진다
      for (let i = 1; i <= 7; i++) mesh(new T.SphereGeometry(0.03, 6, 5), steel, 0, -i * 0.07, 0.02 * i, chain);
      mesh(new T.SphereGeometry(0.09, 10, 8), acc, 0, -0.58, 0.16, chain);
    }
  }

  let shadowMap = null;
  const shadowTex = () => shadowMap || (shadowMap = radialTex([[0, 'rgba(0,0,0,0.95)'], [0.55, 'rgba(0,0,0,0.5)'], [1, 'rgba(0,0,0,0)']]));

  function buildSwordsman(def, i) {
    const g = new T.Group();
    track = { cloths: [], glows: [] };
    // 몸은 거의 검정 실루엣. 캐릭터 색은 오비·하치마키·칼날·눈빛에만.
    const kimono = cloth(0x1c0f1a), hakama = cloth(0x120a12), sleeve = cloth(0x221220);
    const skin = cloth(0x6b4034, { roughness: 0.7 });
    const hair = cloth(0x0a0608);
    const accMat = glowMat(def.color, ACC_GLOW);
    const eyeMat = basic(def.color);

    // 8등신: 발목에서 퍼지는 하카마 자락 + 허리~무릎은 몸에 붙는다
    mesh(new T.CylinderGeometry(0.2, 0.43, 0.46, 14), hakama, 0, 0.23, 0, g).scale.z = 0.8;
    mesh(new T.CylinderGeometry(0.185, 0.2, 0.6, 14), hakama, 0, 0.76, 0, g).scale.z = 0.8;
    mesh(new T.CylinderGeometry(0.2, 0.195, 0.13, 14), accMat, 0, 1.1, 0, g).scale.z = 0.82;   // 오비
    mesh(new T.CylinderGeometry(0.27, 0.19, 0.56, 14), kimono, 0, 1.44, 0, g).scale.z = 0.66;  // 상의(어깨가 넓다)
    mesh(new T.SphereGeometry(0.27, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2), kimono, 0, 1.72, 0, g).scale.set(1, 0.3, 0.66); // 어깨선
    [-1, 1].forEach((s) => {                                                          // 깃(V)
      const c = mesh(new T.BoxGeometry(0.04, 0.42, 0.02), cloth(0x3a2a30), s * 0.07, 1.52, 0.165, g);
      c.rotation.z = s * 0.36;
    });
    mesh(new T.CylinderGeometry(0.05, 0.06, 0.14, 8), skin, 0, 1.8, 0, g);            // 목
    const head = mesh(new T.SphereGeometry(0.132, 16, 12), skin, 0, 1.97, 0, g);     // 머리 = 키의 1/8
    head.scale.y = 1.14;
    const cap = mesh(new T.SphereGeometry(0.139, 16, 8, 0, Math.PI * 2, 0, Math.PI * 0.5), hair, 0, 0.012, -0.012, head);
    cap.rotation.x = -0.25;
    mesh(new T.CylinderGeometry(0.026, 0.035, 0.09, 8), hair, 0, 0.16, -0.025, head);  // 상투
    mesh(new T.SphereGeometry(0.046, 8, 6), hair, 0, 0.215, -0.025, head);
    // 얼굴: 카메라 쪽 반구에 저광택 살색 판(그늘에서도 살로 읽히게 약한 자체발광) + 턱 + 해 쪽 옆얼굴 림
    const face = std(0x6b4034, { roughness: 0.95, metalness: 0, emissive: lin(0x6b4034), emissiveIntensity: 0.55 });
    face.userData.base = face.color.clone(); face.userData.emi = 0.55;
    track.cloths.push(face);
    mesh(new T.SphereGeometry(0.1345, 16, 10, Math.PI * 0.12, Math.PI * 0.76, Math.PI * 0.3, Math.PI * 0.62), face, 0, 0, 0, head);
    mesh(new T.SphereGeometry(0.07, 10, 8), face, 0, -0.088, 0.05, head).scale.set(0.95, 0.75, 1);   // 턱
    mesh(new T.SphereGeometry(0.137, 6, 10, Math.PI * 0.8, Math.PI * 0.07, Math.PI * 0.32, Math.PI * 0.56),
      basic(0xffd9b0, { side: T.DoubleSide }), 0, 0, 0, head);                                          // 옆얼굴 림(해 쪽 = +x)
    const band = mesh(new T.TorusGeometry(0.124, 0.015, 6, 20), accMat, 0, 0.058, 0, head); // 하치마키(이마)
    band.rotation.x = Math.PI / 2;
    [-1, 1].forEach((s) => {
      const tail = mesh(new T.BoxGeometry(0.03, 0.26, 0.008), accMat, s * 0.03, -0.07, -0.16, head);
      tail.rotation.set(0.5, 0, s * 0.25);
    });
    [-0.044, 0.044].forEach((x) => mesh(new T.SphereGeometry(0.0055, 6, 5), eyeMat, x, -0.006, 0.133, head)); // 눈빛(액센트 점)
    // 발밑 접지 그림자
    const shadow = mesh(new T.PlaneGeometry(1.5, 1.1), new T.MeshBasicMaterial({
      map: shadowTex(), transparent: true, opacity: 0.9, depthWrite: false, fog: false
    }), 0, 0.02, 0.05, g);
    shadow.rotation.x = -Math.PI / 2;
    shadow.renderOrder = 2;

    const arm = (s) => {
      const a = new T.Group();
      a.position.set(s * 0.29, 1.66, 0);
      mesh(new T.CylinderGeometry(0.07, 0.1, 0.36, 10), sleeve, 0, -0.18, 0, a).scale.z = 0.8;   // 위팔
      const el = new T.Group();                                                                 // 팔꿈치
      el.position.set(0, -0.34, 0);
      a.add(el);
      mesh(new T.CylinderGeometry(0.09, 0.13, 0.3, 10), sleeve, 0, -0.13, 0, el).scale.z = 0.75; // 아래팔(넓은 소매)
      mesh(new T.SphereGeometry(0.062, 10, 8), face, 0, -0.33, 0, el);                           // 손(주먹) = 무기 손잡이 자리
      const hand = new T.Object3D();
      hand.position.set(0, -0.33, 0);
      el.add(hand);
      if (s > 0) { a.rotation.set(ARM_R, 0, 0.7); el.rotation.x = -0.8; }                         // 오른팔: 몸 밖으로 뻗는다
      else { a.rotation.set(ARM_L, 0, -0.12); el.rotation.set(-0.95, 0, 0.55); }                  // 왼손: 오비 근처
      g.add(a);
      return { a, hand };
    };
    const R = arm(1), L = arm(-1);
    const saya = mesh(new T.CylinderGeometry(0.03, 0.024, 0.85, 8), cloth(0x0d070a), -0.24, 1.04, -0.12, g); // 칼집(왼쪽 허리, 비스듬히)
    saya.rotation.set(1.15, 0, 0.12);
    mesh(new T.CylinderGeometry(0.034, 0.034, 0.05, 8), accMat, 0, 0.4, 0, saya);
    const av = {
      id: def.id, def, group: g, head, armR: R.a, armL: L.a, handR: R.hand, handL: L.hand, accMat,
      speaking: false, swing: 0, phase: i * 1.7, home: new T.Vector3(), targetRot: 0, targetScale: 1,
      cloths: track.cloths, glows: track.glows, dim: 1, glowK: 1
    };
    buildWeapon(def.weapon, def.color, av);
    track = null;
    state.scene.add(g);
    state.avatars.set(def.id, av);
  }

  /* ── 파티클: 꽃잎 / 불티 ─────────────────────────────────────────────── */
  function buildParticles() {
    const mk = (n, color, size, additive, map) => {
      const pos = new Float32Array(n * 3), vel = new Float32Array(n * 3);
      const geo = new T.BufferGeometry();
      geo.setAttribute('position', new T.BufferAttribute(pos, 3));
      const pts = new T.Points(geo, new T.PointsMaterial({
        color: lin(color), size, transparent: true, opacity: 0.9, depthWrite: false, sizeAttenuation: true,
        map: map || null, alphaTest: map ? 0.5 : 0,
        blending: additive ? T.AdditiveBlending : T.NormalBlending
      }));
      pts.frustumCulled = false;
      state.scene.add(pts);
      return { pts, pos, vel, n };
    };
    const c = document.createElement('canvas');                 // 꽃잎 한 장(끝이 갈라진 분홍 잎)
    c.width = c.height = 64;
    const g = c.getContext('2d');
    g.translate(32, 32); g.rotate(0.6);
    const grad = g.createLinearGradient(0, -26, 0, 26);
    grad.addColorStop(0, '#ffd3e2'); grad.addColorStop(1, '#e0668f');
    g.fillStyle = grad;
    g.beginPath();
    g.moveTo(0, 27); g.bezierCurveTo(-22, 8, -17, -20, -5, -26); g.lineTo(0, -19); g.lineTo(5, -26);
    g.bezierCurveTo(17, -20, 22, 8, 0, 27); g.fill();
    const petalTex = new T.CanvasTexture(c);
    petalTex.encoding = T.sRGBEncoding;
    state.petals = mk(PETALS, 0xd98aa6, PETAL_SIZE, false, petalTex);
    state.embers = mk(EMBERS, 0xff8a3c, 0.09, true);
    for (let i = 0; i < PETALS; i++) spawnPetal(i, true);
    for (let i = 0; i < EMBERS; i++) spawnEmber(i, true);
  }
  function spawnPetal(i, anywhere) {
    const p = state.petals, k = i * 3;
    p.pos[k] = rnd(-16, 16); p.pos[k + 1] = anywhere ? rnd(0, 11) : rnd(8, 12); p.pos[k + 2] = rnd(-12, 4.5);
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
      const k = i * 3, a = rnd(0, Math.PI * 2), sp = rnd(3, 9);
      p.pos[k] = rnd(-1, 1); p.pos[k + 1] = rnd(0.6, 2.2); p.pos[k + 2] = rnd(-1, 1);
      p.vel[k] = Math.cos(a) * sp; p.vel[k + 1] = rnd(4, 10); p.vel[k + 2] = Math.sin(a) * sp;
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

  /* ── 화면 오버레이: 붉은 비네트 · 속도선(전체화면 쿼드 1장) ───── */
  function buildOverlay() {
    const mat = new T.ShaderMaterial({
      transparent: true, depthTest: false, depthWrite: false, fog: false,
      uniforms: { uRed: { value: 0 }, uSpeed: { value: 0 }, uTime: { value: 0 } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: [
        'varying vec2 vUv; uniform float uRed, uSpeed, uTime;',
        'float hash(float n){ return fract(sin(n) * 43758.5453); }',
        'void main(){',
        '  vec2 p = vUv - 0.5; float d = length(p) * 1.414;',
        '  float vig = smoothstep(0.35, 1.0, d) * uRed * 0.85;',
        '  float ang = atan(p.y, p.x);',
        '  float line = step(0.9, hash(floor(ang * 34.0) + floor(uTime * 14.0) * 7.0)) * smoothstep(0.5, 0.95, d) * uSpeed * 0.3;',
        '  float a = max(vig, line);',
        '  vec3 col = mix(vec3(0.72,0.04,0.05), vec3(1.0,0.96,0.86), clamp(line / max(a, 0.0001), 0.0, 1.0));',
        '  float dark = smoothstep(0.42, 1.02, d) * 0.82;',                 // 상시 비네트(가장자리를 눌러 무대처럼)
        '  float oa = a + dark * (1.0 - a);',
        '  gl_FragColor = vec4(col * a / max(oa, 0.0001), oa);',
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
    const bloom = new T.UnrealBloomPass(new T.Vector2(1280, 720), BLOOM_BASE, 0.7, 0.82);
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
        av.targetScale = 1;
      } else {
        const o = i - (AGENTS.length - 1) / 2, back = i % 2 === 1;
        av.home.set(o * 1.3, 0, back ? -1.5 : 1.0);         // 지그재그 2열 → 깊이
        av.targetRot = -o * 0.07;
        av.targetScale = back ? ROW_SCALE.back : ROW_SCALE.front;
        if (state.act === 'exec' && state.focus) {
          if (state.focus === av.id) { av.home.z = FOCUS.z; av.targetScale *= FOCUS.scale; }
          else av.home.z -= FOCUS.back;                     // 카메라 반대쪽으로 물러난다
        }
      }
      av.home.y = onStep(av.home.x, av.home.z);
      av.group.scale.setScalar(av.group.scale.x + (av.targetScale - av.group.scale.x) * Math.min(1, dt * 3));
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
      av.swing = Math.max(0, av.swing - dt * 3.2);
      let armX = ARM_R + Math.sin(t * 1.2 + av.phase) * 0.05;
      if (active) armX = -0.9 + Math.sin(t * 5 + av.phase) * 0.1;
      if (state.act === 'finale') armX = -2.6;
      if (state.act === 'blocked') armX = 0;
      armX += Math.sin(av.swing * Math.PI) * 1.5;         // 베기
      av.armR.rotation.x += (armX - av.armR.rotation.x) * Math.min(1, dt * 10);
      const leftX = state.act === 'finale' ? -2.6 : (state.act === 'blocked' ? -0.05 : ARM_L);
      av.armL.rotation.x += (leftX - av.armL.rotation.x) * Math.min(1, dt * 6);
      const headX = state.act === 'blocked' ? 0.4 : (active ? -0.08 : 0);
      av.head.rotation.x += (headX - av.head.rotation.x) * Math.min(1, dt * 4);
      const dimmed = state.act === 'exec' && state.focus && !av.speaking;   // 주인공 아닌 5명
      const glow = active ? FOCUS.glow + Math.sin(t * 6) * 0.15 : (dimmed ? FOCUS.dimGlow : ACC_GLOW);
      av.glowK += (glow / ACC_GLOW - av.glowK) * Math.min(1, dt * 6);
      for (const gl of av.glows) gl.m.emissiveIntensity = gl.base * av.glowK;
      av.dim += ((dimmed ? FOCUS.dimMat : 1) - av.dim) * Math.min(1, dt * 4);
      for (const m of av.cloths) {
        m.color.copy(m.userData.base).multiplyScalar(av.dim);
        if (m.userData.rim) m.userData.rim.value = av.dim;
        if (m.userData.emi) m.emissiveIntensity = m.userData.emi * av.dim;
      }
    }
  }

  function updateCamera(dt, t) {
    const sinceAct = t - state.actAt;
    const focus = state.focus && state.avatars.get(state.focus);
    if (state.camOverride) {
      tmpV.copy(state.camOverride.pos); tmpLook.copy(state.camOverride.look);
    } else if (state.act === 'exec' && focus) {
      const side = focus.group.position.x >= 0 ? -1 : 1;
      const fx = focus.home.x, fz = focus.home.z, fd = Math.hypot(fx, fz) || 1;
      tmpLook.set((fx / fd) * FOCUS.lookShift, 1.5, (fz / fd) * FOCUS.lookShift);
      tmpV.set(side * 2.0, 1.3, 8.66).setLength(FOCUS.camR).add(tmpLook);
    } else if (state.act === 'council') {
      const a = t * 0.12;
      tmpV.set(Math.sin(a) * 8.8, 3.8, Math.cos(a) * 8.8);
      tmpLook.set(0, 1.3, 0);
    } else if (state.act === 'finale') {
      const k = Math.min(1, sinceAct / 4);
      tmpV.set(0, 3 + k * 2.8, 13 + k * 6);
      tmpLook.set(0, 1.6 + k * 1.2, 0);
    } else if (state.act === 'blocked') {
      tmpV.set(Math.sin(t * 0.2) * 0.6, 0.75, 11.5);
      tmpLook.set(0, 1.7, 0);
    } else {
      tmpV.set(Math.sin(t * 0.15) * 1.1, 2.6 + Math.sin(t * 0.22) * 0.12, 8.2);
      tmpLook.set(0, 1.5, 0);
    }
    const k = Math.min(1, dt * 2.2);
    state.camPos.lerp(tmpV, k);
    state.camLook.lerp(tmpLook, k);
    state.camera.position.copy(state.camPos);
    state.camera.lookAt(state.camLook);
    state.camera.updateMatrixWorld();
    rimDir.value.copy(SUN_DIR).transformDirection(state.camera.matrixWorldInverse);
    for (const b of state.reeds.children) b.rotation.z = b.userData.base + Math.sin(t * 0.9 + b.userData.ph) * 0.05;

    // 스포트라이트(exec) · 오버레이
    const spotOn = state.act === 'exec' && focus;
    state.spot.intensity += ((spotOn ? SPOT_EXEC : 0) - state.spot.intensity) * Math.min(1, dt * 4);
    state.pool.material.opacity += ((spotOn ? 0.9 : 0) - state.pool.material.opacity) * Math.min(1, dt * 4);
    state.cone.material.opacity += ((spotOn ? FOCUS.cone : 0) - state.cone.material.opacity) * Math.min(1, dt * 4);
    state.cone.visible = state.cone.material.opacity > 0.005;
    if (focus) {
      state.cone.position.set(focus.group.position.x, focus.group.position.y + 4.5, focus.group.position.z);
      state.spot.target.position.lerp(focus.group.position, Math.min(1, dt * 5));
      state.spot.position.set(focus.group.position.x, 11, focus.group.position.z + 5);
      state.pool.position.set(focus.group.position.x, 0.012, focus.group.position.z);
    }
    const u = state.overlay;
    u.uTime.value = t;
    u.uRed.value += ((state.act === 'blocked' ? 1 : 0) - u.uRed.value) * Math.min(1, dt * 3);
    u.uSpeed.value += ((spotOn && !state.lite ? 1 : 0) - u.uSpeed.value) * Math.min(1, dt * 4);
  }

  function updateFinaleEffects() {
    // DOM 합성은 렌더러의 블룸을 거친 뒤에 적용한다. 프레임 지연과 무관하게 수명을 제한한다.
    const elapsed = (root.performance.now() - state.finaleAt) / 1000;
    const flashProgress = Math.min(1, elapsed / FINALE_FLASH_LIFE);
    const tail = Math.exp(-5);
    const alpha = FINALE_FLASH_ALPHA * (Math.exp(-5 * flashProgress) - tail) / (1 - tail);
    state.finaleFlash.style.opacity = alpha;
    const fade = Math.max(0, 1 - elapsed / FINALE_BLOOM_LIFE);
    state.petals.pts.material.size = PETAL_SIZE + (FINALE_PETAL_SIZE - PETAL_SIZE) * fade;
    if (state.bloom) {
      const pulse = elapsed < FINALE_BLOOM_RISE ? elapsed / FINALE_BLOOM_RISE
        : Math.max(0, (FINALE_BLOOM_LIFE - elapsed) / (FINALE_BLOOM_LIFE - FINALE_BLOOM_RISE)) ** 2;
      state.bloom.strength = FINALE_BLOOM_BASE + FINALE_BLOOM_GAIN * pulse;
    }
    if (elapsed >= FINALE_BLOOM_LIFE) state.finaleAt = null;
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
    if (state.finaleAt !== null) updateFinaleEffects();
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
    if (state.act === 'finale') {
      state.finaleAt = null;
      state.finaleFlash.style.opacity = 0;
      state.petals.pts.material.size = PETAL_SIZE;
      if (state.bloom) state.bloom.strength = BLOOM_BASE;
    }
    state.act = act;
    state.actAt = state.time;
    state.camOverride = null;
    if (act === 'finale') {
      state.finaleAt = root.performance.now();
      burstPetals();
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
