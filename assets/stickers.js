/* =====================================================================
   피클 데스크 — 이모티콘 300개 (인라인 SVG · 외부 이미지 0)
   탭1 뭉치 60 · 탭2 카피바라 60 · 탭3 4대장 60 · 탭4 리액션/텍스트콘 120
   설계 톤: 제미나이(agy) 스펙 — 2등신, 둥근 선, 파스텔 하이라이트
   ===================================================================== */
(function (global) {
  'use strict';

  const INK = '#134E4A';
  const DARK = '#1E293B';
  const BLUSH = '#FB7185';

  const ANIMS = ['st-a1', 'st-a2', 'st-a3', 'st-a4', 'st-a5', 'st-a6', 'st-a7', 'st-a8'];

  /* ---------- 작은 부품들 ---------- */
  function eyes(type, cx1, cx2, cy, ink, scale) {
    const s = scale || 1;
    const r = 4.2 * s;
    switch (type) {
      case 'happy':
        return `<path d="M${cx1 - 7 * s} ${cy + 2} q${3.5 * s} ${-6 * s} ${7 * s} 0 M${cx2 - 7 * s} ${cy + 2} q${3.5 * s} ${-6 * s} ${7 * s} 0" fill="none" stroke="${ink}" stroke-width="${3 * s}" stroke-linecap="round"/>`;
      case 'closed':
        return `<path d="M${cx1 - 6.5 * s} ${cy} q${3.2 * s} ${4 * s} ${6.5 * s} 0 M${cx2 - 6.5 * s} ${cy} q${3.2 * s} ${4 * s} ${6.5 * s} 0" fill="none" stroke="${ink}" stroke-width="${2.8 * s}" stroke-linecap="round"/>`;
      case 'heart':
        return `<path d="M${cx1} ${cy + 5} c-7 -6 -9 -10 -5 -12.5 3 -2 5 1 5 2.5 0 -1.5 2 -4.5 5 -2.5 4 2.5 2 6.5 -5 12.5z" fill="${BLUSH}"/>
          <path d="M${cx2} ${cy + 5} c-7 -6 -9 -10 -5 -12.5 3 -2 5 1 5 2.5 0 -1.5 2 -4.5 5 -2.5 4 2.5 2 6.5 -5 12.5z" fill="${BLUSH}"/>`;
      case 'surprise':
        return `<circle cx="${cx1}" cy="${cy}" r="${r * 1.5}" fill="#fff" stroke="${ink}" stroke-width="2.4"/>
          <circle cx="${cx2}" cy="${cy}" r="${r * 1.5}" fill="#fff" stroke="${ink}" stroke-width="2.4"/>
          <circle cx="${cx1 + .6}" cy="${cy + .6}" r="${r * .7}" fill="${ink}"/>
          <circle cx="${cx2 + .6}" cy="${cy + .6}" r="${r * .7}" fill="${ink}"/>`;
      case 'sad':
        return `<path d="M${cx1 - 7 * s} ${cy - 2} q${3.5 * s} ${-4 * s} ${7 * s} 0" fill="none" stroke="${ink}" stroke-width="2.6" stroke-linecap="round"/>
          <path d="M${cx2 - 7 * s} ${cy - 2} q${3.5 * s} ${-4 * s} ${7 * s} 0" fill="none" stroke="${ink}" stroke-width="2.6" stroke-linecap="round"/>
          <circle cx="${cx1}" cy="${cy + 3}" r="${r * .8}" fill="${ink}"/><circle cx="${cx2}" cy="${cy + 3}" r="${r * .8}" fill="${ink}"/>`;
      case 'angry':
        return `<path d="M${cx1 - 8 * s} ${cy - 8} l${8 * s} ${4 * s} M${cx2 + 8 * s} ${cy - 8} l${-8 * s} ${4 * s}" stroke="${ink}" stroke-width="3" stroke-linecap="round"/>
          <circle cx="${cx1}" cy="${cy + 1}" r="${r * .85}" fill="${ink}"/><circle cx="${cx2}" cy="${cy + 1}" r="${r * .85}" fill="${ink}"/>`;
      case 'sleepy':
        return `<path d="M${cx1 - 7 * s} ${cy} h${7 * s} M${cx2 - 7 * s} ${cy} h${7 * s}" stroke="${ink}" stroke-width="3" stroke-linecap="round"/>`;
      case 'wink':
        return `<path d="M${cx1 - 7 * s} ${cy - 1} q${3.5 * s} ${-5 * s} ${7 * s} 0" fill="none" stroke="${ink}" stroke-width="3" stroke-linecap="round"/>
          <circle cx="${cx2}" cy="${cy}" r="${r}" fill="${ink}"/>`;
      case 'star':
        return `<path d="M${cx1} ${cy - 7} l2.2 4.6 5 .6-3.7 3.4 1 5-4.5-2.5-4.5 2.5 1-5-3.7-3.4 5-.6z" fill="#FACC15" stroke="${ink}" stroke-width="1.4"/>
          <path d="M${cx2} ${cy - 7} l2.2 4.6 5 .6-3.7 3.4 1 5-4.5-2.5-4.5 2.5 1-5-3.7-3.4 5-.6z" fill="#FACC15" stroke="${ink}" stroke-width="1.4"/>`;
      default:
        return `<circle cx="${cx1}" cy="${cy}" r="${r}" fill="${ink}"/><circle cx="${cx2}" cy="${cy}" r="${r}" fill="${ink}"/>
          <circle cx="${cx1 - 1.4}" cy="${cy - 1.6}" r="${r * .38}" fill="#fff"/><circle cx="${cx2 - 1.4}" cy="${cy - 1.6}" r="${r * .38}" fill="#fff"/>`;
    }
  }

  function mouth(type, cx, cy, ink, scale) {
    const s = scale || 1;
    switch (type) {
      case 'smile':
        return `<path d="M${cx - 9 * s} ${cy} q${9 * s} ${9 * s} ${18 * s} 0" fill="none" stroke="${ink}" stroke-width="${2.8 * s}" stroke-linecap="round"/>`;
      case 'grin':
        return `<path d="M${cx - 10 * s} ${cy - 1} q${10 * s} ${12 * s} ${20 * s} 0 z" fill="${ink}"/><path d="M${cx - 5 * s} ${cy + 5 * s} q${5 * s} ${4 * s} ${10 * s} 0" fill="${BLUSH}" opacity=".85"/>`;
      case 'o':
        return `<ellipse cx="${cx}" cy="${cy + 2}" rx="${4.2 * s}" ry="${5.4 * s}" fill="${ink}"/>`;
      case 'flat':
        return `<path d="M${cx - 7 * s} ${cy + 1} h${14 * s}" stroke="${ink}" stroke-width="${2.8 * s}" stroke-linecap="round"/>`;
      case 'sad':
        return `<path d="M${cx - 8 * s} ${cy + 4} q${8 * s} ${-8 * s} ${16 * s} 0" fill="none" stroke="${ink}" stroke-width="${2.8 * s}" stroke-linecap="round"/>`;
      case 'wavy':
        return `<path d="M${cx - 9 * s} ${cy + 1} q${4.5 * s} ${-5 * s} ${9 * s} 0 q${4.5 * s} ${5 * s} ${9 * s} 0" fill="none" stroke="${ink}" stroke-width="${2.6 * s}" stroke-linecap="round"/>`;
      case 'tongue':
        return `<path d="M${cx - 9 * s} ${cy} q${9 * s} ${8 * s} ${18 * s} 0" fill="none" stroke="${ink}" stroke-width="${2.8 * s}" stroke-linecap="round"/>
          <path d="M${cx - 3 * s} ${cy + 4 * s} q${3 * s} ${6 * s} ${6 * s} 0z" fill="${BLUSH}"/>`;
      default:
        return `<path d="M${cx - 6 * s} ${cy} q${6 * s} ${5 * s} ${12 * s} 0" fill="none" stroke="${ink}" stroke-width="${2.6 * s}" stroke-linecap="round"/>`;
    }
  }

  function blush(cx1, cx2, cy) {
    return `<ellipse cx="${cx1}" cy="${cy}" rx="6.5" ry="3.6" fill="${BLUSH}" opacity=".55"/>
      <ellipse cx="${cx2}" cy="${cy}" rx="6.5" ry="3.6" fill="${BLUSH}" opacity=".55"/>`;
  }

  const EXPR = {
    smile:    { eyes: 'normal',   mouth: 'smile' },
    happy:    { eyes: 'happy',    mouth: 'grin' },
    love:     { eyes: 'heart',    mouth: 'smile' },
    wow:      { eyes: 'surprise', mouth: 'o' },
    sad:      { eyes: 'sad',      mouth: 'sad' },
    angry:    { eyes: 'angry',    mouth: 'flat' },
    sleepy:   { eyes: 'sleepy',   mouth: 'flat' },
    wink:     { eyes: 'wink',     mouth: 'tongue' },
    sweat:    { eyes: 'normal',   mouth: 'wavy' },
    star:     { eyes: 'star',     mouth: 'grin' },
    think:    { eyes: 'closed',   mouth: 'flat' },
    cool:     { eyes: 'closed',   mouth: 'smile' }
  };
  const EXPR_KO = {
    smile: '미소', happy: '활짝', love: '하트', wow: '놀람', sad: '시무룩', angry: '삐침',
    sleepy: '졸림', wink: '윙크', sweat: '당황', star: '반짝', think: '생각', cool: '흡족'
  };

  /* ---------- 1. 뭉치 (피클 비서) ---------- */
  const MUN_PROPS = [
    '',                                                     // 0 기본
    'glasses',                                              // 1 안경
    'coffee',                                               // 2 커피
    'clipboard',                                            // 3 클립보드
    'sparkle'                                               // 4 반짝
  ];

  function mungProp(kind) {
    if (kind === 'glasses') {
      return `<g><circle cx="48" cy="54" r="11" fill="none" stroke="${INK}" stroke-width="3"/>
        <circle cx="72" cy="54" r="11" fill="none" stroke="${INK}" stroke-width="3"/>
        <path d="M59 54h2" stroke="${INK}" stroke-width="3" stroke-linecap="round"/>
        <path d="M37 51l-5-2M83 51l5-2" stroke="${INK}" stroke-width="2.4" stroke-linecap="round"/></g>`;
    }
    if (kind === 'coffee') {
      return `<g><path d="M84 78h18v16a5 5 0 0 1-5 5H89a5 5 0 0 1-5-5z" fill="#fff" stroke="${INK}" stroke-width="2.6"/>
        <path d="M102 82h4a4 4 0 0 1 0 8h-4" fill="none" stroke="${INK}" stroke-width="2.4"/>
        <path d="M89 72c2-3 0-5 2-8M95 72c2-3 0-5 2-8" stroke="#7DD3FC" stroke-width="2.2" stroke-linecap="round" fill="none"/></g>`;
    }
    if (kind === 'clipboard') {
      return `<g><rect x="12" y="62" width="24" height="30" rx="4" fill="#FDE68A" stroke="${INK}" stroke-width="2.6"/>
        <rect x="19" y="58" width="10" height="6" rx="2" fill="#fff" stroke="${INK}" stroke-width="2"/>
        <path d="M17 72h14M17 78h14M17 84h9" stroke="${INK}" stroke-width="2" stroke-linecap="round"/></g>`;
    }
    if (kind === 'sparkle') {
      return `<g fill="#FACC15"><path d="M99 30l2.4 5 5.4.7-4 3.7 1 5.3-4.8-2.7-4.8 2.7 1-5.3-4-3.7 5.4-.7z"/>
        <path d="M22 34l1.6 3.4 3.6.5-2.6 2.5.7 3.6-3.3-1.8-3.3 1.8.7-3.6-2.6-2.5 3.6-.5z"/></g>`;
    }
    return '';
  }

  function mungchiFace(ex, v) {
    const e = EXPR[ex];
    let extra = '';
    if (ex === 'think') extra = `<g opacity=".9"><circle cx="96" cy="30" r="3.6" fill="#A7F3D0" stroke="${INK}" stroke-width="1.6"/><circle cx="103" cy="21" r="2.2" fill="#A7F3D0" stroke="${INK}" stroke-width="1.4"/></g>`;
    if (ex === 'sweat') extra = `<path d="M94 36c3.4 5.6 4.6 8.8 1.2 11-3.4 2.2-6.8-1.2-4.4-4.6z" fill="#7DD3FC" stroke="${INK}" stroke-width="1.6"/>`;
    if (ex === 'sleepy') extra = `<g fill="none" stroke="${INK}" stroke-width="2" stroke-linecap="round" opacity=".65"><path d="M92 22h8l-8 8h8"/></g>`;
    if (ex === 'love') extra += `<g fill="${BLUSH}" opacity=".9"><path d="M92 30c-4-3.4-5.2-6-2.8-7.4 1.8-1 3 .6 3 1.4 0-.8 1.2-2.4 3-1.4 2.4 1.4 1.2 4-2.8 7.4z"/></g>`;
    return `<g>
      <path d="M62 24c2-9 8-13 14-13-1 8-6 12-12 13z" fill="#34D399" stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"/>
      <path d="M60 24c19 0 30 13 30 33 0 23-12 41-30 41S30 80 30 57c0-20 11-33 30-33z" fill="#34D399" stroke="${INK}" stroke-width="3.4"/>
      <path d="M60 96c13 0 23-13 25-31 1 21-9 35-25 35S35 86 34 65c2 18 12 31 26 31z" fill="#059669" opacity=".32"/>
      <ellipse cx="47" cy="43" rx="7" ry="11" fill="#A7F3D0" opacity=".55" transform="rotate(-20 47 43)"/>
      <g stroke="#0B7A55" stroke-width="2" stroke-linecap="round" opacity=".5">
        <path d="M40 47l-3-1.5"/><path d="M79 55l3-1.5"/><path d="M42 72l-3 1.5"/><path d="M79 70l3 1.5"/><path d="M58 88l-1.5 3"/>
      </g>
      ${eyes(e.eyes, 48, 72, 52, INK, 1.05)}
      ${mouth(e.mouth, 60, 69, INK, 1)}
      ${blush(36, 84, 64)}
      ${extra}
      ${mungProp(MUN_PROPS[v % MUN_PROPS.length])}
    </g>`;
  }

  /* ---------- 2. 카피바라 ---------- */
  const CAPY_PROPS = ['', 'yuzu', 'towel', 'laptop', 'leaf'];

  function capyProp(kind) {
    if (kind === 'yuzu') {
      return `<g><circle cx="60" cy="22" r="9" fill="#FACC15" stroke="#3E2715" stroke-width="2.4"/>
        <path d="M60 13c1-4 4-5 6-4" fill="none" stroke="#3E2715" stroke-width="2.4" stroke-linecap="round"/></g>`;
    }
    if (kind === 'towel') {
      return `<g><path d="M30 34h60c4 0 6 3 6 6H24c0-3 2-6 6-6z" fill="#fff" stroke="#3E2715" stroke-width="2.4"/>
        <path d="M24 40h72v6H24z" fill="#F9A8D4" stroke="#3E2715" stroke-width="2.2"/></g>`;
    }
    if (kind === 'laptop') {
      return `<g><rect x="34" y="88" width="52" height="20" rx="4" fill="#94A3B8" stroke="#3E2715" stroke-width="2.4"/>
        <rect x="39" y="92" width="42" height="12" rx="2" fill="#E2E8F0"/>
        <path d="M46 98h14M46 101h22" stroke="#64748B" stroke-width="1.6" stroke-linecap="round"/></g>`;
    }
    if (kind === 'leaf') {
      return `<g><path d="M96 34c8-10 14-6 12 2-2 6-8 8-12-2z" fill="#4ADE80" stroke="#14532D" stroke-width="2"/></g>`;
    }
    return '';
  }

  function capyFace(ex, v) {
    const e = EXPR[ex];
    let extra = '';
    if (ex === 'think') extra = `<g opacity=".75" fill="none" stroke="#5C3D24" stroke-width="2.6" stroke-linecap="round"><path d="M78 70c6-2 9-6 8-11"/></g>`;
    if (ex === 'star') extra = `<g fill="#FACC15"><path d="M22 30l1.8 3.8 4 .6-2.9 2.8.8 4-3.7-2-3.7 2 .8-4-2.9-2.8 4-.6z"/></g>`;
    if (ex === 'sleepy') extra = `<g fill="none" stroke="#5C3D24" stroke-width="2.2" stroke-linecap="round" opacity=".8"><path d="M90 30h8l-8 9h8"/></g>`;
    if (ex === 'wink') extra = `<path d="M96 62c4 2 6 5 5 8" fill="none" stroke="#3E2715" stroke-width="2.4" stroke-linecap="round"/>`;
    if (ex === 'cool') extra = `<g><rect x="32" y="46" width="56" height="15" rx="7.5" fill="#1E293B" opacity=".9"/>
      <rect x="38" y="50" width="13" height="6" rx="3" fill="#94A3B8"/><rect x="70" y="50" width="13" height="6" rx="3" fill="#94A3B8"/></g>`;
    return `<g>
      <ellipse cx="32" cy="36" rx="10" ry="9" fill="#C89B6E" stroke="#3E2715" stroke-width="3"/>
      <ellipse cx="88" cy="36" rx="10" ry="9" fill="#C89B6E" stroke="#3E2715" stroke-width="3"/>
      <ellipse cx="32" cy="36" rx="4.4" ry="3.8" fill="#A8794E"/>
      <ellipse cx="88" cy="36" rx="4.4" ry="3.8" fill="#A8794E"/>
      <rect x="18" y="36" width="84" height="62" rx="30" fill="#C89B6E" stroke="#3E2715" stroke-width="3.2"/>
      <path d="M38 46c7-7 37-7 44 0 3 3-2 7-9 8H47c-7-1-12-5-9-8z" fill="#DCB68B" opacity=".5"/>
      <ellipse cx="60" cy="78" rx="21" ry="13" fill="#B98A5E" opacity=".45"/>
      ${ex === 'cool' ? '' : eyes(e.eyes, 44, 76, 58, '#3E2715', .95)}
      <ellipse cx="52" cy="70" rx="3.6" ry="2.6" fill="#3E2715"/>
      <ellipse cx="68" cy="70" rx="3.6" ry="2.6" fill="#3E2715"/>
      ${mouth(e.mouth === 'grin' ? 'smile' : e.mouth, 60, 82, '#3E2715', .9)}
      <ellipse cx="33" cy="68" rx="6" ry="3.2" fill="${BLUSH}" opacity=".38"/>
      <ellipse cx="87" cy="68" rx="6" ry="3.2" fill="${BLUSH}" opacity=".38"/>
      ${extra}
      ${capyProp(CAPY_PROPS[v % CAPY_PROPS.length])}
    </g>`;
  }

  /* ---------- 3. 4대장 ---------- */
  const AGENTS = {
    codex:  { color: '#2563EB', light: '#60A5FA', sym: '⌘', ko: '코덱스' },
    claude: { color: '#D95B38', light: '#FBBF24', sym: '✎', ko: '클로드' },
    gemini: { color: '#4F46E5', light: '#C084FC', sym: '✦', ko: '제미나이' },
    grok:   { color: '#BE123C', light: '#FB7185', sym: 'ϟ', ko: '그록' }
  };
  const TEAM_EXPR = ['smile', 'happy', 'love', 'wow', 'sad', 'angry', 'sleepy', 'wink', 'sweat', 'star', 'think', 'cool'];
  const TEAM_KO = { smile: '미소', happy: '활짝', love: '하트', wow: '놀람', sad: '시무룩', angry: '삐침', sleepy: '졸림', wink: '윙크', sweat: '당황', star: '반짝', think: '생각', cool: '선글라스' };

  function teamFace(agent, ex, v) {
    const a = AGENTS[agent];
    const e = EXPR[ex];
    let extra = '';
    if (ex === 'star') extra = `<g fill="#FACC15" opacity=".95"><path d="M20 30l2 4.2 4.4.6-3.2 3 .9 4.4-4.1-2.2-4.1 2.2.9-4.4-3.2-3 4.4-.6z"/></g>`;
    if (ex === 'sweat') extra = `<path d="M94 34c4 6 5 9 1 11-3.6 1.8-6.6-2-4.2-5z" fill="#7DD3FC" stroke="${DARK}" stroke-width="1.4"/>`;
    if (ex === 'sleepy') extra = `<g fill="none" stroke="${DARK}" stroke-width="2.2" stroke-linecap="round" opacity=".65"><path d="M94 28h8l-8 8h8"/></g>`;
    if (ex === 'think') extra = `<g><circle cx="98" cy="26" r="3.4" fill="#fff" stroke="${DARK}" stroke-width="1.4"/><circle cx="106" cy="17" r="2.2" fill="#fff" stroke="${DARK}" stroke-width="1.2"/></g>`;
    if (v === 1) extra += `<g fill="#FDE68A" opacity=".9"><path d="M18 74l1.6 3.3 3.6.5-2.6 2.5.6 3.6-3.2-1.8-3.2 1.8.6-3.6-2.6-2.5 3.6-.5z"/></g>`;
    if (v === 2) extra += `<g fill="${BLUSH}" opacity=".85"><path d="M22 26c-5-4-6.4-7.2-3.4-8.8 2-1 3.4.8 3.4 1.6 0-.8 1.4-2.6 3.4-1.6 3 1.6 1.6 4.8-3.4 8.8z"/></g>`;
    return `<g>
      <path d="M60 66c-9 0-16-5-16-11 0-4 4-7 9-7l4 2 3-2 3 2 4-2c5 0 9 3 9 7 0 6-7 11-16 11z" fill="${a.light}" opacity=".35"/>
      <path d="M60 22c19 0 31 12 31 30 0 17-8 27-19 31l2 9H46l2-9c-11-4-19-14-19-31 0-18 12-30 31-30z" fill="${a.color}" stroke="${DARK}" stroke-width="3"/>
      <path d="M60 28c13 0 22 8 22 22 0 13-6 21-15 25H53c-9-4-15-12-15-25 0-14 9-22 22-22z" fill="${a.light}" opacity=".26"/>
      <rect x="47" y="83" width="26" height="7" rx="3.5" fill="${a.color}" stroke="${DARK}" stroke-width="2"/>
      <circle cx="60" cy="14" r="3" fill="${a.light}" stroke="${DARK}" stroke-width="1.6"/>
      ${eyes(e.eyes, 48, 72, 50, DARK, 1)}
      ${mouth(e.mouth, 60, 66, DARK, .95)}
      ${blush(34, 86, 61)}
      <g>
        <circle cx="94" cy="89" r="13" fill="#fff" stroke="${DARK}" stroke-width="2.4"/>
        <text x="94" y="95" font-size="15" text-anchor="middle" fill="${a.color}" font-weight="700">${a.sym}</text>
      </g>
      ${extra}
    </g>`;
  }

  /* ---------- 4. 리액션 / 텍스트콘 ---------- */
  const TEXT_WORDS = [
    ['ㅇㅋ', '오케이'], ['확인!', '확인'], ['굿', '좋아'], ['최고', '칭찬'], ['대박', '놀람'],
    ['헐', '놀람'], ['고고', '출발'], ['빨리', '재촉'], ['힘내', '응원'], ['축하', '축하'],
    ['사랑해', '하트'], ['고마워', '감사'], ['미안', '사과'], ['배고파', '밥'], ['졸려', '잠'],
    ['화이팅', '응원'], ['멋져', '칭찬'], ['짱', '칭찬'], ['콜', '오케이'], ['놉', '거절'],
    ['예스', '오케이'], ['웰컴', '환영'], ['브라보', '박수'], ['천재', '칭찬'], ['갓', '칭찬'],
    ['땡큐', '감사'], ['러브', '하트'], ['뿌잉', '애교'], ['뽀뽀', '애교'], ['뿅', '등장'],
    ['잠시만', '대기'], ['퇴근', '칼퇴'], ['회의 ㄱ', '회의'], ['커피', '카페인'], ['점심', '밥'],
    ['칼퇴', '퇴근'], ['월요일', '출근'], ['불금', '금요일'], ['집중', '업무'], ['완료', '끝']
  ];
  const TEXT_STYLES = [
    { bg: '#FEE500', fg: '#191600', rot: -4, shape: 'bubble' },
    { bg: '#34D399', fg: '#064E3B', rot: 3, shape: 'splat' },
    { bg: '#FB7185', fg: '#FFFFFF', rot: -2, shape: 'starburst' }
  ];

  function backdrop(style) {
    const { bg, fg } = style;
    if (style.shape === 'splat') {
      return `<path d="M60 10c8 0 10 10 18 9s13-6 17 2-4 12-1 18 9 8 4 16-12 4-15 10-3 13-11 13-10-7-17-9-14 1-17-7 4-11 2-18-8-9-4-17 12-4 16-10 3-13 8-13z" fill="${bg}" opacity=".95"/>`;
    }
    if (style.shape === 'starburst') {
      let d = '';
      const pts = 24;
      for (let i = 0; i < pts * 2; i++) {
        const r = i % 2 === 0 ? 56 : 42;
        const a = (Math.PI / pts) * i - Math.PI / 2;
        d += `${i === 0 ? 'M' : 'L'}${(60 + Math.cos(a) * r).toFixed(1)} ${(60 + Math.sin(a) * r).toFixed(1)}`;
      }
      return `<path d="${d}Z" fill="${bg}" opacity=".95"/>`;
    }
    return `<rect x="5" y="24" width="110" height="72" rx="30" fill="${bg}"/>
      <path d="M30 94l-6 17 21-13z" fill="${bg}"/>`;
  }

  function textSticker(word, style) {
    const len = word.length;
    const size = len <= 2 ? 36 : len <= 3 ? 30 : len <= 5 ? 23 : 17;
    const lines = len > 5 ? word.split(' ') : [word];
    const tspans = lines.map((ln, i) => `<tspan x="60" dy="${i === 0 ? 0 : size * 1.05}">${ln}</tspan>`).join('');
    const y = 60 + (lines.length > 1 ? -size * .5 : 0) + size * .34;
    return `<g>
      ${backdrop(style)}
      <text x="60" y="${y}" font-size="${size}" font-weight="900" text-anchor="middle"
        fill="${style.fg}" transform="rotate(${style.rot} 60 60)"
        paint-order="stroke" stroke="rgba(0,0,0,.10)" stroke-width="1.5">${tspans}</text>
    </g>`;
  }

  /* ---------- 조립 ---------- */
  const families = { mungchi: [], capy: [], team: [], text: [] };
  const byId = new Map();

  function add(family, sticker) {
    families[family].push(sticker);
    byId.set(sticker.id, sticker);
  }

  // 1) 뭉치 60 = 12 표정 × 5 모션
  const EXPR_KEYS = Object.keys(EXPR);
  EXPR_KEYS.forEach((ex, i) => {
    for (let a = 0; a < 5; a++) {
      const anim = ANIMS[(i + a) % ANIMS.length];
      add('mungchi', {
        id: `mc-${ex}-${a}`,
        family: 'mungchi',
        name: `${EXPR_KO[ex]} ${['기본', '안경', '커피', '메모', '반짝'][a]}`,
        keys: `뭉치 피클 ${EXPR_KO[ex]} 비서 ${['기본', '안경', '커피', '메모', '반짝'][a]}`,
        anim,
        svg: mungchiFace(ex, a)
      });
    }
  });

  // 2) 카피바라 60
  EXPR_KEYS.forEach((ex, i) => {
    for (let a = 0; a < 5; a++) {
      const anim = ANIMS[(i + a + 3) % ANIMS.length];
      add('capy', {
        id: `cp-${ex}-${a}`,
        family: 'capy',
        name: `카피 ${EXPR_KO[ex]} ${['기본', '유자', '수건', '노트북', '잎'][a]}`,
        keys: `카피바라 힐링 ${EXPR_KO[ex]} ${['기본', '유자', '수건', '노트북', '잎'][a]}`,
        anim,
        svg: capyFace(ex, a)
      });
    }
  });

  // 3) 4대장 60 = 4 × 12 표정 (모션은 표정별 변주 1~2)
  Object.keys(AGENTS).forEach((agent, ai) => {
    TEAM_EXPR.forEach((ex, i) => {
      if (i < 12) {
        const anim = ANIMS[(ai + i) % ANIMS.length];
        add('team', {
          id: `tm-${agent}-${ex}`,
          family: 'team',
          agent,
          name: `${AGENTS[agent].ko} ${TEAM_KO[ex]}`,
          keys: `${AGENTS[agent].ko} ${TEAM_KO[ex]} AI`,
          anim,
          svg: teamFace(agent, ex, 0)
        });
      }
    });
    // 표정 12개 + 변주 3개 = 15
    ['happy', 'star', 'wink'].forEach((ex, k) => {
      const anim = ANIMS[(ai + k + 5) % ANIMS.length];
      add('team', {
        id: `tm-${agent}-${ex}-b`,
        family: 'team',
        agent,
        name: `${AGENTS[agent].ko} ${TEAM_KO[ex]} ${['반짝', '하트', '샤방'][k]}`,
        keys: `${AGENTS[agent].ko} ${TEAM_KO[ex]} AI ${['반짝', '하트', '샤방'][k]}`,
        anim,
        svg: teamFace(agent, ex, k + 1)
      });
    });
  });

  // 4) 텍스트콘 120 = 40 단어 × 3 스타일
  TEXT_WORDS.forEach(([word, key], i) => {
    TEXT_STYLES.forEach((style, si) => {
      add('text', {
        id: `tx-${i}-${si}`,
        family: 'text',
        name: word,
        keys: `${word} ${key} 텍스트콘 리액션`,
        anim: ANIMS[(i + si * 2) % ANIMS.length],
        svg: textSticker(word, style)
      });
    });
  });

  function render(sticker, opts) {
    const o = opts || {};
    const cls = o.noAnim ? 'st' : `st ${sticker.anim}`;
    return `<svg viewBox="0 0 120 120" role="img" aria-label="${sticker.name}" class="${cls}">${sticker.svg}</svg>`;
  }

  global.Stickers = {
    families,
    tabs: [
      { id: 'mungchi', label: '뭉치', short: 'ㅁ', n: families.mungchi.length },
      { id: 'capy', label: '카피바라', short: '카', n: families.capy.length },
      { id: 'team', label: '4대장', short: '4', n: families.team.length },
      { id: 'text', label: '리액션', short: '리', n: families.text.length }
    ],
    total: byId.size,
    get: (id) => byId.get(id),
    list: (family) => (family === 'recent' ? [] : families[family] || []),
    search: (q) => {
      const k = (q || '').trim();
      if (!k) return [];
      const out = [];
      byId.forEach((s) => { if (s.name.includes(k) || s.keys.includes(k)) out.push(s); });
      return out;
    },
    render
  };
})(window);
