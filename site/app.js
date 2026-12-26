import { RadarChart, PANES } from './chart.js';

/* ── 도우미 ───────────────────────────────────────── */
const NS = 'http://www.w3.org/2000/svg';
const SVG = new Set(['svg', 'path', 'line', 'circle', 'rect', 'text', 'g', 'polyline', 'polygon']);
const $ = (s, r = document) => r.querySelector(s);
function h(spec, attrs, ...kids) {
  const [tag, ...cls] = spec.split('.');
  const e = SVG.has(tag) ? document.createElementNS(NS, tag) : document.createElement(tag);
  if (cls.length) e.setAttribute('class', cls.join(' '));
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.flat(3).filter((x) => x != null && x !== false));
  return e;
}
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* 저장 안 됨 */ } },
};
const price = (x) => (x == null ? '–' : x >= 1000 ? Math.round(x).toLocaleString('en-US') : x.toFixed(2));
const short = (x) => (x == null ? '–' : x >= 1000 ? Math.round(x).toLocaleString('en-US') : x >= 100 ? x.toFixed(0) : x.toFixed(1));
const sgn = (x, d = 2, u = '%') => (x == null ? '–' : (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x).toFixed(d) + u);
const dir = (x) => (x > 0 ? 'up' : x < 0 ? 'down' : 'dim');
const num = (t, c = '') => h('span.n' + (c ? '.' + c : ''), {}, t);
const cache = {};
async function load(path, fresh) {
  if (!cache[path] || fresh) {
    cache[path] = fetch('data/' + path, { cache: 'no-cache' }).then((r) => {
      if (!r.ok) throw new Error(path + ' ' + r.status);
      return r.json();
    }).catch((e) => { delete cache[path]; throw e; });
  }
  return cache[path];
}
function failed(host, retry) {
  host.replaceChildren(h('div.err', {}, h('p', {}, '자료를 불러오지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요.'), h('button', { type: 'button', onclick: retry }, '다시 불러오기')));
}

let H, chart, view = {};
const ACT = () => H.act;
const pill = (a) => h('span.act.' + a, {}, ACT()[a]);

/* ── 추천 ─────────────────────────────────────────── */
const tapePos = (v) => Math.max(0, Math.min(100, ((Math.log(v) - Math.log(9)) / (Math.log(50) - Math.log(9))) * 100));
function vixTape(x) {
  const Z = [[9, 15, '안도', 7], [15, 20, '평온', 17], [20, 30, '경계', 32], [30, 40, '공포', 52], [40, 50, '패닉', 76]];
  const p = tapePos(x.v);
  return h('div', { role: 'img', 'aria-label': `VIX ${x.v}, ${x.zone} 구간` },
    h('div.tape', {},
      h('div.seg', {}, Z.map(([a, b, n, d]) => h('span', { style: `width:${tapePos(b) - tapePos(a)}%;--d:${d}%` }, n))),
      [15, 20, 30, 40].filter((t) => Math.abs(tapePos(t) - p) > 3).map((t) => h('span.tick', { style: `left:${tapePos(t)}%` }, String(t))),
      h('i.path', { style: `left:${Math.min(tapePos(x.m1), tapePos(x.w1), p)}%;width:${Math.max(tapePos(x.m1), tapePos(x.w1), p) - Math.min(tapePos(x.m1), tapePos(x.w1), p)}%` }),
      h('i.was', { style: `left:${tapePos(x.m1)}%` }), h('i.was', { style: `left:${tapePos(x.w1)}%` }),
      h('i.now', { style: `left:${p}%` }, h('b', { style: p < 9 ? '--sx:-12%' : p > 91 ? '--sx:-88%' : '' }, 'VIX ' + x.v.toFixed(1)))),
    h('p.trail', {}, '한 달 전 ', num(x.m1.toFixed(1)), ', 1주 전 ', num(x.w1.toFixed(1)), ', 지금 ', num(x.v.toFixed(1)), '. ', x.chips.length ? h('b', {}, x.chips.join(', ')) : '특이 신호 없음'));
}

function ladder(c) {
  const L = c.lv, lo = Math.min(L.stop, L.s2, c.price) * 0.985, hi = Math.max(L.tp_hi, c.price, L.r1) * 1.015;
  const at = (v) => ((v - lo) / (hi - lo)) * 100, box = (a, b) => `left:${at(a)}%;width:${Math.max(1, at(b) - at(a))}%`;
  return [
    h('div.ladder', { 'aria-hidden': 'true' }, h('i.t', { style: `left:${at(L.stop)}%` }), h('i.buy', { style: box(L.s1 * 0.98, L.s1 * 1.03) }),
      h('i.t', { style: `left:${at(L.r1)}%` }), h('i.tp', { style: box(L.tp_lo, L.tp_hi) }), h('i.cur', { style: `left:${at(c.price)}%` })),
    h('dl.lv', {},
      [['손절', short(L.stop)], ['매수', `${short(L.s1 * 0.98)}~${short(L.s1 * 1.03)}`, '--go'], ['저항', short(L.r1)], ['익절', `${short(L.tp_lo)}~${short(L.tp_hi)}`, '--hot']]
        .map(([k, v, col]) => h('div', {}, h('dt', {}, h('i', { style: col ? `background:var(${col})` : '' }), k), h('dd', {}, v)))),
  ];
}
function meter(s, a) {
  return h('div.meter' + (s >= H.rule.buy ? '.on' : ''), { 'aria-hidden': 'true' }, h('i', { style: `width:${s}%` }), h('u', { style: `left:${H.rule.wait}%` }), h('u', { style: `left:${H.rule.buy}%` }));
}
function pastLine(c) {
  const p = c.past?.d20, a = c.past?.all;
  if (!p || !a) return null;
  const band = { rest: `${H.rule.wait}점 미만`, wait: `${H.rule.wait}~${H.rule.buy - 1}점`, buy: `${H.rule.buy}점 이상` }[c.past.band];
  return h('p.say', {}, `${band}이던 날 20거래일 뒤 중앙값 `, num(sgn(p.med, 1)), `, 오른 비율 `, num(p.win + '%'), `. 평소 `, num(sgn(a.med, 1)), `, `, num(a.win + '%'), '.');
}
const nextLine = (c) => {
  if (c.act === 'buy') return [`비중 ${c.w}%까지 2~3번에 나눠 삽니다. `, c.cuts.length ? c.cuts.join(', ') + '. ' : '', c.opts.filter((o) => o.st === 'fire').map((o) => o.why).join('. ')];
  if (c.act === 'small') return [`비중 ${c.w}%. `, c.opts.find((o) => o.st === 'fire')?.why];
  const on = c.opts.find((x) => x.st === 'fire');
  if (on) return [`${on.why}. `, c.act === 'rest' ? `점수가 ${H.rule.wait}점 아래라 넘깁니다.` : `점수가 ${H.rule.buy}점 아래라 기다립니다.`];
  const o = c.opts.find((x) => x.st === 'wait') || c.opts[0];
  return [c.act === 'rest' ? '새로 사지 않습니다. ' : '', o.why, '.'];
};
function card(c) {
  return h('a.card' + (c.act === 'rest' ? '.idle' : ''), { href: '#/c/' + c.id },
    h('div.row', {}, h('b.tk', {}, c.id), h('span.nm', {}, c.name), c.tags.map((t) => h('span.tag', {}, t)), pill(c.act)),
    h('div.row.pr', {}, h('b.px', {}, price(c.price)), h('span.chg.' + dir(c.chg), {}, sgn(c.chg)), h('span.live', { 'data-live': c.id })),
    ladder(c),
    h('div.sc', {}, h('b', {}, c.score + '점'), meter(c.score), h('small', {}, `${H.rule.buy}점부터 매수`)),
    h('p.say', {}, nextLine(c)), pastLine(c));
}
let group = '전체', more = false;
function rankList() {
  const G = ['전체', ...new Set(H.rank.map((r) => r.g))];
  const rows = H.rank.filter((r) => group === '전체' || r.g === group);
  const list = more || group !== '전체' ? rows : rows.slice(0, 10);
  return [
    h('div.chips', {}, G.map((g) => h('button.chip', { type: 'button', 'aria-pressed': String(g === group), onclick: () => { group = g; drawRank(); } }, g))),
    h('ol.list', {}, list.map((r) => h('li', {}, h('a.rk', { href: '#/c/' + r.id },
      h('span', {}, h('b.tk', {}, r.id), h('span.nm', {}, r.name)),
      h('span.s.' + r.act, {}, h('b', {}, r.score ?? '–'), ' ' + ACT()[r.act], meter(r.score || 0)),
      h('span.p', {}, price(r.price), h('span.' + dir(r.chg), {}, sgn(r.chg))))))),
    list.length < rows.length ? h('button.chip', { type: 'button', style: 'margin-top:8px', onclick: () => { more = true; drawRank(); } }, `${rows.length - list.length}개 더 보기`) : null,
  ];
}
const drawRank = () => $('#rank').replaceChildren(...rankList().filter(Boolean));

/** 예약 실행이 멈추면 알린다: 평소 가장 긴 공백은 주말 58시간, 장중에는 15분 간격 */
function staleNote() {
  const now = new Date(), h0 = (now - new Date(H.updated)) / 36e5, wd = now.getUTCDay(), hr = now.getUTCHours();
  const open = wd >= 1 && wd <= 5 && hr >= 16 && hr < 21;
  return h0 > 62 || (open && h0 > 3) ? h('p.notes', {}, `자동 갱신이 ${Math.round(h0)}시간째 없습니다. 아래 값은 ${+H.asof.slice(5, 7)}월 ${+H.asof.slice(8)}일 기준입니다.`) : null;
}
function drawHome() {
  const e = $('#v-home');
  const top = H.rank.filter((r) => (r.act === 'buy' || r.act === 'small') && !r.core);
  e.replaceChildren(
    h('div.verdict', {}, h('h2', {}, H.head.title), h('p', {}, H.head.sub.join(' ')),
      top.length ? h('p', {}, h('b', {}, top.slice(0, 5).map((r) => r.id).join(', ')), `${top.length > 5 ? ` 등 ${top.length}개` : ''}는 지지선에서 반등해 ${top.every((r) => r.act === 'small') ? '소액 매수' : '매수'} 신호가 나왔습니다.`) : null,
      staleNote(), H.notes.length ? h('p.notes', {}, `이번에 새로 받지 못한 자료: ${H.notes.join(', ')}`) : null,
      vixTape(H.vix)),
    h('div.cards', {}, H.core.map(card)),
    h('section.sec', {}, h('header', {}, h('h2', {}, '전체 추천 순위'), h('p', {}, '같은 점수표를 모든 종목에 적용했습니다. 누르면 차트가 열립니다.')), h('div', { id: 'rank' }, rankList())),
    h('section.sec', {}, h('header', {}, h('h2', {}, '다가오는 발표'), h('p', {}, '발표 24시간 전부터는 권장 비중을 절반으로 줄입니다.')),
      h('div.list', {}, H.events.slice(0, 5).map((v, i) => h('div.ev', { style: i ? 'border-top:1px solid var(--line)' : '' }, h('span.n', {}, v.kst), h('span', {}, v.name), h('small', {}, dday(v.t)))))));
  drawLive();
}
const day0 = (t) => new Date(t).setHours(0, 0, 0, 0);
const dday = (t) => { const d = Math.round((day0(t) - day0(Date.now())) / 864e5); return d <= 0 ? '오늘' : d === 1 ? '내일' : d + '일 뒤'; };

/* ── 24시간 시세 (바이낸스 선물, 브라우저에서 직접) ─────────── */
const live = {};
async function pollLive() {
  const want = [...new Set([...H.core, ...H.rank.filter((r) => r.id === view.id)])].filter((r) => r.live && r.lb);
  await Promise.all(want.map(async (r) => {
    try {
      const j = await (await fetch('https://fapi.binance.com/fapi/v1/ticker/price?symbol=' + r.live, { signal: AbortSignal.timeout(8000) })).json();
      const f = parseFloat(j.price);
      if (f > 0) { const ch = (f / r.lb - 1) * r.lx; live[r.id] = { p: r.price * (1 + ch), ch: ch * 100, est: r.lx !== 1 }; }
    } catch { /* 시세가 없으면 표시하지 않음 */ }
  }));
  drawLive();
}
function drawLive() {
  document.querySelectorAll('[data-live]').forEach((e) => {
    const v = live[e.dataset.live];
    e.replaceChildren(...(v ? [h('i'), v.est ? '24시간 약 ' : '24시간 ', num(price(v.p)), ' ', num(sgn(v.ch, 1), dir(v.ch))] : []));
  });
  if (chart && view.id) chart.live(live[view.id]?.p);
}

/* ── 차트 ─────────────────────────────────────────── */
const TF = [['m', '15분'], ['h', '1시간'], ['d', '일봉'], ['w', '주봉']];
const SW = [['ma', '이동평균'], ['bb', '볼린저'], ['zone', '매수·익절'], ['tint', 'VIX 배경'], ['vix', 'VIX'], ['strip', '지표 띠'], ['fear', '공포지수'], ['rsi', 'RSI'], ['score', '점수'], ['log', '로그']];
function alignMarket(t, m) {
  const at = [];
  let j = -1;
  for (const d of t) { while (j + 1 < m.t.length && m.t[j + 1] <= d) j++; at.push(j); }
  const pick = (a) => at.map((k) => (k < 0 ? null : a[k]));
  const out = { st: {} };
  for (const k of ['vix', 'vix3', 'fg']) out[k] = pick(m[k]);
  for (const k in m.st) out.st[k] = pick(m.st[k]);
  return out;
}
async function drawChart(id, tf) {
  const e = $('#v-chart');
  const r = id === 'VIX' ? { id: 'VIX', name: '변동성지수', price: H.vix.v, chg: H.vix.chg, opts: [], why: [] } : H.rank.find((x) => x.id === id);
  if (!r) { location.hash = '#/c/SOXL'; return; }
  const isVix = id === 'VIX', tfs = TF.filter(([k]) => 'dw'.includes(k) || r.intra);
  const sw = SW.filter(([k]) => !isVix || !['zone', 'tint', 'score'].includes(k));
  if (!tfs.some(([k]) => k === tf)) tf = 'd';
  view = { id, tf };
  const quick = [...H.core.map((c) => c.id), 'VIX'];
  const rest = H.rank.filter((x) => !quick.includes(x.id));
  const groups = [...new Set(rest.map((x) => x.g))];
  const off = new Set(store.get('off', []));
  const plot = h('div.plot.wait', { id: 'plot', role: 'img', 'aria-label': `${id} 가격과 지표 차트` });
  e.replaceChildren(
    h('div.pick', {}, quick.map((q) => h('a.chip', { href: `#/c/${q}/${tf}`, 'aria-current': q === id ? 'page' : null }, q)),
      h('select', { 'aria-label': '다른 종목', onchange: (v) => v.target.value && (location.hash = `#/c/${v.target.value}/${'dw'.includes(tf) ? tf : 'd'}`) },
        h('option', { value: '' }, '다른 종목'), groups.map((g) => h('optgroup', { label: g }, rest.filter((x) => x.g === g).map((x) => h('option', { value: x.id, selected: x.id === id }, `${x.id} ${x.name}`)))))),
    h('div.ch-top', {}, h('b.tk', {}, id), h('span.nm', {}, r.name), h('b.px', {}, price(r.price)), h('span.chg.' + dir(r.chg), {}, sgn(r.chg)), r.act ? pill(r.act) : null, h('span.live', { 'data-live': id })),
    h('div.ctl', {}, h('div.tf', { role: 'group', 'aria-label': '봉 간격' }, tfs.map(([k, n]) => h('button', { type: 'button', 'aria-pressed': String(k === tf), onclick: () => (location.hash = `#/c/${id}/${k}`) }, n))),
      h('div.tf.zoom', { role: 'group', 'aria-label': '확대와 축소' }, [['−', '축소', 1.35], ['+', '확대', 0.74]].map(([s, n, f]) => h('button', { type: 'button', 'aria-label': n, title: n, onclick: () => chart?.zoom(f) }, s))),
      sw.map(([k, n]) => h('button.sw', { type: 'button', 'aria-pressed': String(!off.has(k)), onclick: (v) => {
        const on = chart.toggle(k); v.currentTarget.setAttribute('aria-pressed', String(on));
        on ? off.delete(k) : off.add(k); store.set('off', [...off]);
      } }, n))),
    plot,
    h('div.key', {}, h('span', {}, h('i', { style: 'background:var(--go)' }), isVix ? '극단 공포' : '극단 공포, 거시 순풍'), h('span', {}, h('i', { style: 'background:var(--hot)' }), isVix ? '극단 과열' : '극단 과열, 거시 역풍'),
      isVix ? null : [h('span', {}, h('i', { style: 'background:var(--vix);opacity:.5' }), 'VIX 20 이상 배경'), 'dw'.includes(tf) ? h('span', {}, `초록 화살표는 점수가 ${H.rule.buy}점을 넘은 날`) : null], tf === 'm' || tf === 'h' ? h('span', {}, '한국시간. 점수와 심리지표는 전날 종가 기준') : null,
      r.live ? h('span', {}, h('i', { style: 'background:var(--vix);border-radius:50%' }), r.lx === 1 ? '24시간 선물 시세' : `24시간 추정가. ${r.live.replace('USDT', '')} 선물 등락률의 ${r.lx}배`) : null),
    h('div', { id: 'detail' }, isVix ? h('p.cap', {}, '자세한 해석은 ', h('a', { href: '#/vix', style: 'text-decoration:underline' }, 'VIX 화면'), '에 있습니다.') : detail(r)));
  drawLive();
  try {
    let d, mk;
    if ('dw'.includes(tf)) {
      const [a, b] = await Promise.all([load(`t/${id}.${tf}.json`), load(`mkt.${tf}.json`)]);
      d = a; mk = alignMarket(a.t, b);
    } else { d = await load(`t/${id}.${tf}.json`); mk = d.mk; }
    if (view.id !== id || view.tf !== tf || !plot.isConnected) return;
    chart?.destroy();
    chart = new RadarChart(plot);
    for (const k of off) { if (k in chart.over) chart.over[k] = false; else if (k === 'log') chart.log = false; else chart.hidden.add(k); }
    if (isVix) { chart.hidden.add('score'); chart.over.tint = false; }
    chart.livePrice = live[id]?.p;
    chart.load(d, mk, r);
    plot.classList.remove('wait');
    if (r.live && !live[id]) pollLive();
  } catch (err) { console.error(err); if (plot.isConnected) failed(plot, () => drawChart(id, tf)); }
}
function detail(r) {
  const hand = r.rng ? (H.rule.stop * 100) / r.rng : null;
  const o = r.opts.map((x) => h('div.opt.' + x.st, {}, h('b', {}, x.id), h('b', {}, x.name + (x.w ? ` ${x.w}%` : '')),
    h('span.st', {}, { fire: '신호', wait: '대기', off: '해당 없음' }[x.st]), h('p', {}, x.why, x.id === 'D' && r.trig?.fire ? [`. 이 종목에서 이 신호 뒤 20거래일 중앙값 `, num(sgn(r.trig.fire.med, 1)), ', 오른 비율 ', num(r.trig.fire.win + '%'), `. 신호가 없을 때 `, num(sgn(r.trig.none.med, 1)), ', ', num(r.trig.none.win + '%'), r.trig.ok ? '.' : '. 차이가 뚜렷하지 않아 추천에 넣지 않습니다.'] : null)));
  const w = [[H.rule.base, '기본 점수'], ...r.why.map(([t, p]) => [p, t])];
  return h('div.cols', {},
    h('section.sec', {}, h('header', {}, h('h2', {}, '지금 할 일'), h('p', {}, r.act === 'rest' ? `점수가 ${H.rule.wait}점 아래라 신호가 나와도 새로 사지 않습니다.` : r.act === 'wait' ? (r.opts.length > 1 ? `A나 B가 신호로 바뀌면 소액으로 삽니다. C는 ${H.rule.buy}점부터 씁니다.` : r.trig.ok ? '지지1 반등이 신호로 바뀌면 소액으로 삽니다.' : `점수가 ${H.rule.buy}점을 넘으면 삽니다.`) : `권장 비중 ${r.w}%. ${r.cuts.join(', ')}`)),
      h('div.list', {}, o.map((x, i) => (i && (x.style.borderTop = '1px solid var(--line)'), x))),
      r.rng ? h('p.cap', {}, '하루 예상 변동폭 ', num(`±${r.rng.toFixed(1)}%`), `. 손절 ${H.rule.stop * 100}%는 하루 변동폭의 `, num(hand.toFixed(1) + '배'), hand < 1.6 ? '라 하루 출렁임에도 닿을 수 있습니다.' : '입니다.') : null,
      h('p.cap', {}, `일봉 ${r.trend}, RSI ${r.rsi}, 1년 고점 대비 ${sgn(r.hi, 0)}`)),
    h('section.sec', {}, h('header', {}, h('h2', {}, `점수 ${r.score}점 내역`)), h('div.list.why', {}, w.map(([p, t], i) => [num((i && p > 0 ? '+' : p < 0 ? '−' : '') + Math.abs(p)), h('span' + (p ? '' : '.z'), {}, t)])), pastLine(r)));
}

/* ── 작은 선 그래프 ────────────────────────────────── */
function lineFig({ title, sub, x, series, band, height = 170, fmt = (v) => v.toFixed(1), ticks, zero, xlab, unit = '' }) {
  const fig = h('div.fig'), ro = h('div.ro'), box = h('div');
  const all = [...series.flatMap((s) => s.v), ...(band ? [...band.lo, ...band.hi] : [])].filter((v) => v != null);
  let lo = Math.min(...all), hi = Math.max(...all);
  const step = [1, 2, 5, 10, 20, 25, 50].find((s) => (hi - lo) / s <= 5) || 100;
  lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
  const read = (i) => ro.replaceChildren(xlab(i) + ' ', ...series.flatMap((s) => [' ', s.name + ' ', num(fmt(s.v[i]) + unit)]));
  const paint = () => {
    const W = box.clientWidth || 320, Hh = height, l = 34, r = 10, t = 8, b = 22, n = x.length;
    const X = (i) => l + (i / (n - 1)) * (W - l - r), Y = (v) => t + (1 - (v - lo) / (hi - lo)) * (Hh - t - b);
    const P = (a) => a.map((v, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join('');
    const grid = [];
    for (let v = lo; v <= hi + 1e-9; v += step) grid.push(h('line', { x1: l, x2: W - r, y1: Y(v), y2: Y(v), stroke: 'var(--line)' }), h('text', { x: l - 6, y: Y(v) + 4, 'text-anchor': 'end', 'font-size': 11, fill: 'var(--ink2)', 'font-family': 'B612' }, String(v).replace('-', '−')));
    const cur = h('line', { y1: t, y2: Hh - b, stroke: 'var(--ink3)', visibility: 'hidden' });
    const svg = h('svg', { viewBox: `0 0 ${W} ${Hh}`, height: Hh, role: 'img', 'aria-label': title }, grid,
      zero != null ? h('line', { x1: X(zero), x2: X(zero), y1: t, y2: Hh - b, stroke: 'var(--ink3)', 'stroke-dasharray': '4 3' }) : null,
      band ? h('path', { d: P(band.hi) + band.lo.map((v, i) => [v, i]).reverse().map(([v, i]) => `L${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join('') + 'Z', fill: band.color, opacity: 0.16 }) : null,
      series.map((s) => h('path', { d: P(s.v), fill: 'none', stroke: s.color, 'stroke-width': s.w || 2, 'stroke-linejoin': 'round', 'stroke-dasharray': s.dash, opacity: s.o })),
      series.filter((s) => s.dots).map((s) => s.v.map((v, i) => h('circle', { cx: X(i), cy: Y(v), r: 4.5, fill: s.color, stroke: 'var(--panel)', 'stroke-width': 2 }))),
      ticks.map(([i, lab]) => h('text', { x: X(i), y: Hh - 6, 'text-anchor': i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle', 'font-size': 11, fill: 'var(--ink2)', 'font-family': 'B612, Plex KR' }, lab)), cur);
    const mv = (ev) => {
      const q = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((ev.clientX - q.left - l) / (W - l - r)) * (n - 1))));
      cur.setAttribute('x1', X(i)); cur.setAttribute('x2', X(i)); cur.setAttribute('visibility', 'visible'); read(i);
    };
    svg.addEventListener('pointermove', mv); svg.addEventListener('pointerdown', mv);
    svg.addEventListener('pointerleave', () => { cur.setAttribute('visibility', 'hidden'); rest(); });
    box.replaceChildren(svg);
  };
  const rest = () => ro.replaceChildren(...(sub ? [sub].flat() : []));
  fig.append(h('h3', {}, title), ro, box);
  rest();
  new ResizeObserver(paint).observe(box);
  return fig;
}
const legend = (items) => h('div.key', {}, items.map(([c, t, o]) => h('span', {}, h('i', { style: `background:${c};opacity:${o || 1}` }), t)));

/* ── VIX ──────────────────────────────────────────── */
const cell = (p, base) => {
  if (!p) return h('td', {}, '–');
  const g = p.win >= base.win + 5 && p.med > base.med ? 'td.good' : p.win <= base.win - 5 && p.med < base.med ? 'td.bad' : 'td';
  return h(g, {}, sgn(p.med, 1), h('small', {}, p.win + '%'));
};
const spikeNote = (P, base, ids) => {
  const k = ids.filter((i) => P.series[i]), gain = k.filter((i) => P.series[i].win20 >= base[i].win + 5);
  return gain.length ? `튄 날 바로 산 경우 ${gain.join('·')}는 20일 뒤 승률이 평소보다 높았습니다.` : '튄 날 바로 사면 20일 뒤 승률은 평소와 비슷합니다. 한 번에 사지 않고 나눠 사는 이유입니다.';
};
const midFear = (V, base, ids) => {
  const x = V.conds.find((c) => c.name.includes('어중간한')), bad = ids.filter((k) => x?.[k] && x[k].med < base[k].med && x[k].win < base[k].win);
  return bad.length ? `${bad.join('·')}는 공포탐욕 25~45의 어중간한 공포에서 평소보다 나빴습니다. 극단값만 점수에 넣은 이유입니다.` : '점수에는 극단값만 넣었습니다.';
};
async function drawVix() {
  const e = $('#v-vix');
  const [V, S] = await Promise.all([load('vix.json'), load('stats.json')]);
  const s = V.state, ids = H.core.map((c) => c.id), base = Object.fromEntries(ids.map((k) => [k, S.stats[k].all.d20]));
  const c = V.curve, P = V.path, st = (a, b, n) => h('div', {}, h('dt', {}, a), h('dd', {}, b, n ? h('small', {}, ' ' + n) : null));
  const head = (t) => h('tr', {}, h('th', {}, t), ids.map((k) => h('th', {}, k)));
  const baseRow = h('tr', {}, h('td', {}, '평소'), ids.map((k) => h('td', {}, sgn(base[k].med, 1), h('small', {}, base[k].win + '%'))));
  const on3 = V.conds.filter((x) => x.on.length && x.w).length;
  e.replaceChildren(
    h('div.big', {}, h('b', {}, s.v.toFixed(2)), h('span', {}, h('b', {}, s.zone), ' 구간, 전일 대비 ', num(sgn(s.chg, 1), dir(s.chg)))),
    h('p', { style: 'margin-top:10px;max-width:62ch' }, s.text.join(' ')),
    vixTape(s),
    h('dl.stats', {}, st('1년 중 위치', `아래 ${s.p1}%`), st('9일 VIX', s.vix9.toFixed(1)), st('3개월 VIX', s.vix3.toFixed(1)), st('6개월 VIX', s.vix6.toFixed(1)),
      st('S&P 하루 예상', '±' + (s.v / Math.sqrt(252)).toFixed(1) + '%'), st('VIX의 변동성', s.vvix.toFixed(0), 'VVIX'), st('나스닥', s.vxn.toFixed(1), 'VXN'), s.vxsmh ? st('반도체', s.vxsmh.toFixed(1), 'VXSMH') : null, st('금', s.gvz.toFixed(1), 'GVZ')),
    h('section.sec', {}, h('header', {}, h('h2', {}, '기간별 VIX'), h('p', {}, '오른쪽으로 갈수록 높으면 평상시, 왼쪽이 높으면 당장의 공포가 큰 때입니다.')),
      lineFig({ title: '9일, 30일, 3개월, 6개월', x: [0, 1, 2, 3], ticks: [[0, '9일'], [1, '30일'], [2, '3개월'], [3, '6개월']], xlab: (i) => ['9일', '30일', '3개월', '6개월'][i], height: 190,
        sub: [`3개월 대비 `, num(s.term.toFixed(2) + '배'), s.term > 1 ? ', 공포가 앞쪽에 몰림' : s.term < 0.85 ? ', 과도한 안심' : ', 평상시 모양'],
        series: [{ name: '한 달 전', v: c[2].v, color: 'var(--ink3)', w: 1.5, dash: '3 3' }, { name: '1주 전', v: c[1].v, color: 'var(--ink2)', w: 1.5 }, { name: '지금', v: c[0].v, color: 'var(--vix)', w: 2.5, dots: true }] }),
      legend([['var(--vix)', '지금'], ['var(--ink2)', '1주 전'], ['var(--ink3)', '한 달 전 (점선)']])),
    h('section.sec', {}, h('header', {}, h('h2', {}, 'VIX 구간별 한 달 뒤'), h('p', {}, `그 구간이던 날 사서 20거래일 뒤 수익률의 중앙값과 오른 비율입니다. SOXL·TQQQ는 2010년, GDXU는 2020년 12월부터.`)),
      h('div.wrap', {}, h('table', {}, h('thead', {}, head('VIX')), h('tbody', {}, V.zones.map((z) => h('tr' + (z.on ? '.on' : ''), {}, h('td', {}, z.name, h('small', {}, z.on ? '지금 여기' : `${(z.SOXL?.n ?? 0).toLocaleString()}일`)), ids.map((k) => cell(z[k], base[k])))), baseRow))),
      h('p.cap', {}, '초록은 평소보다 뚜렷이 좋았던 칸, 주황은 나빴던 칸입니다. ', V.over40)),
    h('section.sec', {}, h('header', {}, h('h2', {}, 'VIX가 튄 날 이후'), h('p', {}, `VIX가 20일 평균보다 20% 넘게 처음 튄 날을 0일로 놓은 경로입니다. 2010년 이후 ${P.count}번.`)),
      h('div.figs', {}, ids.filter((k) => P.series[k]).map((k) => {
        const q = P.series[k], n = q.med.length;
        return lineFig({ title: k, x: q.med, zero: P.before, ticks: [[P.before, '튄 날'], [P.before + 20, '20일'], [P.before + 40, '40일'], [n - 1, `${P.after}일`]], xlab: (i) => (i < P.before ? `${P.before - i}일 전` : i === P.before ? '당일' : `${i - P.before}일 뒤`),
          sub: [`${q.n}번 중 20일 뒤 상승 `, num(q.win20 + '%'), ', 60일 뒤 ', num(q.win60 + '%')], fmt: (v) => sgn(v, 1), band: { lo: q.q1, hi: q.q3, color: 'var(--vix)' }, series: [{ name: '중앙값', v: q.med, color: 'var(--vix)' }] });
      })), h('p.cap', {}, '굵은 선은 중앙값, 띠는 가운데 절반입니다. ', spikeNote(P, base, ids))),
    h('section.sec.side', {}, h('header', {}, h('h2', {}, '조건별 성적'), h('p', {}, `점수표에 쓰는 조건이 켜진 날 사서 20거래일 뒤입니다. 지금 켜진 조건은 보라색 줄로 표시했고 ${on3}개입니다.`)),
      h('div.wrap', {}, h('table', {}, h('thead', {}, head('조건')), h('tbody', {}, V.conds.map((x) => h('tr' + (x.on.length ? '.on' : ''), {},
        h('td', {}, x.name, h('small', {}, [x.w ? `점수 ${x.w > 0 ? '+' : '−'}${Math.abs(x.w)}` : '점수에 안 씀', x.on.length && x.on.length < 3 ? `, 지금 ${x.on.join('·')}` : ''].join(''))), ids.map((k) => cell(x[k], base[k])))),
        h('tr', {}, h('td', {}, '평소'), ids.map((k) => h('td', {}, sgn(base[k].med, 1), h('small', {}, base[k].win + '%'))))))),
      h('p.cap', {}, midFear(V, base, ids))));
}

/* ── 지표 ─────────────────────────────────────────── */
function spark(a, color = 'var(--ink2)') {
  const v = a.filter((x) => x != null), lo = Math.min(...v), hi = Math.max(...v), n = a.length;
  const d = a.map((x, i) => (x == null ? '' : `${i && a[i - 1] != null ? 'L' : 'M'}${((i / (n - 1)) * 88 + 2).toFixed(1)} ${(24 - ((x - lo) / (hi - lo || 1)) * 20).toFixed(1)}`)).join('');
  return h('svg.spark', { viewBox: '0 0 92 28', 'aria-hidden': 'true' }, h('path', { d, fill: 'none', stroke: color, 'stroke-width': 1.5 }));
}
const STN = { '-2': '극단 공포', '-1': '공포', 0: '중립', 1: '과열 쪽', 2: '극단 과열' };
function drawInd() {
  const tag = (v, n) => (v == null ? null : h('span.wind.' + (v ? 'y' : 'x'), {}, `${n} ${v ? '순풍' : '역풍'}`));
  const wind = (m) => h('td', {}, m.growth != null && m.growth === m.gold ? tag(m.gold, '둘 다') : [tag(m.growth, '주식'), tag(m.gold, '금')]);
  const n = H.fear_n, g = H.greed_n;
  $('#v-ind').replaceChildren(
    h('div.verdict', {}, h('h2', {}, n >= 3 ? `공포 지표 ${n}개가 동시에 극단입니다` : g >= 3 ? `과열 지표 ${g}개가 동시에 극단입니다` : n || g ? `극단 공포 ${n}개, 극단 과열 ${g}개` : '극단으로 쏠린 지표가 없습니다'),
      h('p', {}, '가이드북 기준으로 여러 지표가 같은 쪽 극단을 함께 찍을 때가 가장 강한 신호입니다. 과거 3개 이상 동시 극단 공포였던 날의 성적은 VIX 화면 표에 있습니다.')),
    h('div.list', {}, H.sent.map((s, i) => h('div.sen', { style: i ? 'border-top:1px solid var(--line)' : '' },
      h('div.row', {}, h('b', {}, s.name), h('span.dim', {}, STN[s.st]), s.spark.length ? spark(s.spark) : h('span.spark'), h('b.v' + (/[가-힣]/.test(s.val) ? '.k' : ''), {}, s.val)),
      h('div.g5', { role: 'img', 'aria-label': `${s.name} ${s.val}, ${STN[s.st]}` }, h('i'), h('i'), h('i'), h('i'), h('i'), h('u', { style: `left:${s.pos}%` })), h('p', {}, s.rule + '.', s.date ? ` ${+s.date.slice(5, 7)}월 ${+s.date.slice(8)}일 기준` : ''))),
      h('div.ends', {}, h('span', {}, '← 공포, 매수 점검'), h('span', {}, '과열, 경계 →'))),
    h('section.sec.side', {}, h('header', {}, h('h2', {}, 'CNN 공포탐욕 속 7개 항목'), h('p', {}, H.cnn.now == null ? '이번에는 자료를 받지 못했습니다.' : `종합 ${H.cnn.now}, 1주 전 ${H.cnn.week}, 한 달 전 ${H.cnn.month}. 0에 가까울수록 공포입니다.`)),
      h('div.list', {}, H.cnn.parts.map((p, i) => h('div.rk', { style: 'grid-template-columns:104px 1fr 40px;min-height:44px;padding:6px 14px' + (i ? ';border-top:1px solid var(--line)' : '') }, h('span', { style: 'font-size:14px' }, p.name),
        h('div.meter', {}, h('i', { style: `width:${p.score}%;background:${p.score <= 25 ? 'var(--go)' : p.score >= 75 ? 'var(--hot)' : 'var(--ink3)'}` })), h('span.p', {}, p.score.toFixed(0)))))),
    h('section.sec.side', {}, h('header', {}, h('h2', {}, '금리·달러·원자재'), h('p', {}, '20거래일 변화와 추천 점수에 주는 영향입니다. 10년 금리·달러가 20일 평균 아래면 순풍, 금은 60일 평균 위면 순풍입니다.')),
      h('div.wrap', {}, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '지표'), h('th', {}, '지금'), h('th', {}, '20일 변화'), h('th', {}, '영향'))),
        h('tbody', {}, H.macro.map((m) => h('tr', {}, h('td', {}, m.name), h('td', {}, m.val), h('td.' + dir(m.chg), {}, sgn(m.chg, m.unit === '%' ? 1 : 2, m.unit)), wind(m))))))));
}

/* ── 성적 ─────────────────────────────────────────── */
async function drawRec() {
  const S = await load('stats.json'), ids = H.core.map((c) => c.id), B = [['buy', `${S.buy}점 이상`, '분할 매수'], ['wait', `${S.wait}~${S.buy - 1}점`, '눌림 대기'], ['rest', `${S.wait}점 미만`, '쉬기']];
  const others = H.rank.filter((r) => !r.core && S.stats[r.id]?.bands.buy.d20).sort((a, b) => S.stats[b.id].bands.buy.d20.win - S.stats[a.id].bands.buy.d20.win);
  const log = S.log.filter((r) => r.act !== 'rest'), days = new Set(S.log.map((r) => r.date)).size;
  $('#v-rec').replaceChildren(
    h('div.verdict', {}, h('h2', {}, '이 점수는 과거에 맞았나'), h('p', {}, '같은 점수표를 과거 모든 날에 적용한 결과입니다. 점수표를 이 자료로 만들었으니 앞으로의 성적은 이보다 낮을 수 있습니다. 실제 기록은 아래에 따로 쌓습니다.')),
    h('div.wrap', {}, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '20거래일 뒤'), ids.map((k) => h('th', {}, k)))), h('tbody', {},
      B.map(([b, r, n]) => h('tr', {}, h('td', {}, n, h('small', {}, r)), ids.map((k) => cell(S.stats[k].bands[b].d20, S.stats[k].all.d20)))),
      h('tr', {}, h('td', {}, '평소'), ids.map((k) => h('td', {}, sgn(S.stats[k].all.d20.med, 1), h('small', {}, S.stats[k].all.d20.win + '%')))),
      h('tr', {}, h('td', {}, '65점 이상일 때 하위 10%', h('small', {}, '나쁜 경우')), ids.map((k) => h('td', {}, sgn(S.stats[k].bands.buy.d20.low, 0))))))),
    h('p.cap', {}, '위 숫자는 중앙값, 아래는 오른 비율입니다.'),
    h('section.sec', {}, h('header', {}, h('h2', {}, '65점을 넘으면 한 번에 살까, 나눠 살까'), h('p', {}, '20거래일 이상 떨어진 사건끼리만 세었습니다.')),
      h('div.wrap', {}, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '방법'), ids.map((k) => h('th', {}, k)))), h('tbody', {},
        h('tr', {}, h('td', {}, '첫날 전액'), ids.map((k) => { const v = S.stats[k].events; return h('td', {}, sgn(v.first_med, 1), h('small', {}, v.first_win + '%')); })),
        h('tr', {}, h('td', {}, '65점인 날마다 똑같이'), ids.map((k) => { const v = S.stats[k].events; return h('td', {}, sgn(v.split_med, 1), h('small', {}, v.split_win + '%')); })),
        h('tr', {}, h('td', {}, '사건 수'), ids.map((k) => h('td', {}, S.stats[k].events.n + '번')))))),
      h('p.cap', {}, splitNote(S, ids))),
    h('section.sec', {}, h('header', {}, h('h2', {}, '실제 추천 기록'), h('p', {}, `${S.log.length ? S.log.at(-1).date : '오늘'}부터 매일 마감 후 자동으로 남깁니다. 지금까지 ${days}일.`)),
      log.length ? h('div.wrap', {}, h('table', {}, h('thead', {}, h('tr', {}, ['종목', '점수', '가격', '5일 뒤', '20일 뒤', '지금'].map((t) => h('th', {}, t)))), h('tbody', {}, log.slice(0, 60).map((r) => h('tr', {}, h('td', {}, r.id, h('small', {}, `${r.date} ${ACT()[r.act]}`)), h('td', {}, r.score), h('td', {}, price(r.close)),
        [r.d5, r.d20, r.now].map((v) => h('td' + (v == null ? '' : '.' + dir(v)), {}, sgn(v, 1)))))))) : h('p.cap', {}, '아직 매수 신호가 기록되지 않았습니다. 쉬기 판단도 함께 저장하고 있습니다.')),
    h('section.sec.side', {}, h('header', {}, h('h2', {}, '다른 종목에서도 통하나'), h('p', {}, '점수표를 만들 때 보지 않은 종목들입니다. 20거래일 뒤 중앙값과 오른 비율.')),
      h('div.wrap', {}, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '종목'), h('th', {}, '65점 이상'), h('th', {}, '평소'), h('th', {}, '일수'))), h('tbody', {}, others.map((r) => { const q = S.stats[r.id]; return h('tr', {}, h('td', {}, r.id, h('small', {}, r.name)), cell(q.bands.buy.d20, q.all.d20), h('td', {}, sgn(q.all.d20.med, 1), h('small', {}, q.all.d20.win + '%')), h('td', {}, q.bands.buy.d20.n)); }))))),
    h('section.sec', {}, h('header', {}, h('h2', {}, '점수표')), h('div.list.why', {}, [[S.base, '기본 점수'], [S.w.backw, 'VIX가 3개월 VIX보다 높음'], [S.w.calm, 'VIX가 20일 평균보다 15% 넘게 내려옴'], [S.w.spike, 'VIX가 20일 평균보다 20% 넘게 뜀'], [S.w.v30, 'VIX 30 이상'], [S.w.steep, 'VIX가 3개월 VIX보다 15% 넘게 낮음'],
      [S.w.fear, '극단 공포 지표 1개마다 (최대 4개)'], [S.w.greed, '극단 과열 지표 1개마다 (최대 3개)'], [S.w.trend, '기초지수가 200일선 위'], [S.w.ma20up, '20일선 상승 중'], [S.w.os, 'RSI 30 미만'], [S.w.ob, 'RSI 70 초과'], ['±' + S.w.wind * 1.5, '거시 순풍 개수에 따라']]
      .map(([p, t], i) => [num(typeof p === 'string' ? p : (i && p > 0 ? '+' : p < 0 ? '−' : '') + Math.abs(p)), h('span', {}, t)]))));
}
const splitNote = (S, ids) => {
  const better = ids.filter((k) => S.stats[k].events.split_win > S.stats[k].events.first_win + 4), worse = ids.filter((k) => !better.includes(k));
  return better.length ? `${better.join('·')}는 65점을 넘은 첫날 전부 사기보다 구간 내내 나눠 산 쪽이 나았습니다.${worse.length ? ` ${worse.join('·')}는 차이가 없거나 반대였습니다.` : ''}` : '나눠 사기와 한 번에 사기의 차이가 크지 않았습니다.';
};

/* ── 이동 ─────────────────────────────────────────── */
const wide = matchMedia('(min-width:1120px)');
async function route() {
  let [, a, b, c] = location.hash.split('/');
  let tab = { c: 'chart', vix: 'vix', ind: 'ind', rec: 'rec' }[a] || 'home';
  document.body.classList.toggle('split', wide.matches && (tab === 'home' || tab === 'chart'));
  if (tab === 'home' && wide.matches) { tab = 'chart'; b = 'SOXL'; }
  if (b) b = decodeURIComponent(b);
  for (const k of ['home', 'chart', 'vix', 'ind', 'rec']) $('#v-' + k).hidden = k !== tab;
  document.querySelectorAll('.tabs a').forEach((x) => (x.dataset.tab === tab ? x.setAttribute('aria-current', 'page') : x.removeAttribute('aria-current')));
  const key = [tab, b, c].join('/'), moved = route.last !== key;
  if (tab !== 'chart') { chart?.destroy(); chart = null; view = {}; }
  try {
    if (tab === 'chart') await drawChart(b || 'SOXL', c || 'd');
    if (tab === 'vix') await drawVix();
    if (tab === 'ind') drawInd();
    if (tab === 'rec') await drawRec();
  } catch (e) { console.error(e); failed($('#v-' + tab), route); }
  if (moved && route.last !== undefined && !(tab === 'chart' && route.last.startsWith('chart'))) scrollTo(0, 0);
  route.last = key;
}
function drawAsof() {
  const u = new Date(H.updated), mm = String(u.getMinutes()).padStart(2, '0');
  $('#asof').textContent = H.open ? `장중 ${u.getHours()}:${mm}` : `${+H.asof.slice(5, 7)}월 ${+H.asof.slice(8)}일 종가`;
  $('#asof').title = '갱신 ' + u.toLocaleString('ko-KR');
}
function barColor() {
  const c = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  document.querySelectorAll('meta[name=theme-color]').forEach((m) => (m.content = c));
}
async function boot() {
  barColor();
  try {
    H = await load('home.json', true);
  } catch (e) { console.error(e); failed($('#v-home'), boot); return; }
  drawAsof(); drawHome(); await route(); pollLive();
}
$('#theme').addEventListener('click', () => {
  const r = document.documentElement, cur = r.dataset.theme || (matchMedia('(prefers-color-scheme:light)').matches ? 'light' : 'dark');
  r.dataset.theme = cur === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('theme', r.dataset.theme); } catch { /* 저장 안 됨 */ }
  barColor();
  if (view.id) drawChart(view.id, view.tf);
});
addEventListener('hashchange', route);
wide.addEventListener('change', () => { drawHome(); route(); });
setInterval(() => document.visibilityState === 'visible' && H && pollLive(), 15000);
setInterval(async () => {
  if (document.visibilityState !== 'visible' || !H) return;
  const old = H.updated, n = await load('home.json', true).catch(() => null);
  if (!n || n.updated === old) return;
  H = n;
  for (const k of Object.keys(cache)) if (k !== 'home.json') delete cache[k];
  drawAsof(); drawHome(); route();
}, 180000);
boot();
