// 종목 차트: 가격 + VIX + 지표 띠 + 공포지수 + RSI + 추천 점수를 한 시간축에 겹쳐 보여준다.
import * as L from './lib/lightweight-charts.mjs';

export const ROWS = [['fg', '공포탐욕'], ['pc', '풋콜'], ['vix', 'VIX'], ['vxn', 'VXN'], ['aaii', 'AAII'], ['rsi', 'S&P RSI']];
const WIND = { 3: -2, 2: -1, 1: 1, 0: 2 };   // 거시 순풍 개수 → 띠 색 (순풍 초록, 역풍 주황)
export const PANES = [
  ['price', '가격', 300], ['vix', 'VIX', 96], ['strip', '지표 띠', 118], ['fear', '공포지수', 88], ['rsi', 'RSI', 74], ['score', '점수', 78],
];
const KST = 9 * 3600;

const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
export function alpha(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
}
function theme() {
  const t = {};
  for (const k of ['panel', 'line', 'ink', 'ink2', 'ink3', 'up', 'down', 'go', 'hot', 'vix', 'ma5', 'ma20']) t[k] = css('--' + k);
  return t;
}

/* ── 가격 칸 배경: VIX가 높을수록 짙은 보라 ── */
class VixTint {
  constructor() { this.v = []; }
  attached({ chart, requestUpdate }) { this.chart = chart; this.req = requestUpdate; }
  set(v, color, on) { this.v = v; this.color = color; this.on = on; this.req?.(); }
  paneViews() { return [{ zOrder: () => 'bottom', renderer: () => ({ draw: (t) => this.draw(t) }) }]; }
  draw(target) {
    if (!this.on) return;
    target.useBitmapCoordinateSpace(({ context: c, bitmapSize: b, horizontalPixelRatio: h }) => {
      const ts = this.chart.timeScale(), r = ts.getVisibleLogicalRange();
      if (!r) return;
      const from = Math.max(0, Math.floor(r.from)), to = Math.min(this.v.length - 1, Math.ceil(r.to));
      const half = Math.abs((ts.logicalToCoordinate(1) ?? 0) - (ts.logicalToCoordinate(0) ?? 0)) / 2;
      const lv = (x) => (x == null || x < 20 ? 0 : x < 25 ? 0.09 : x < 30 ? 0.16 : x < 40 ? 0.26 : 0.38);
      let s = from;
      for (let i = from; i <= to; i++) {
        const a = lv(this.v[i]);
        if (i === to || lv(this.v[i + 1]) !== a) {
          if (a) {
            const x0 = Math.round((ts.logicalToCoordinate(s) - half) * h), x1 = Math.round((ts.logicalToCoordinate(i) + half) * h);
            c.fillStyle = alpha(this.color, a);
            c.fillRect(x0, 0, x1 - x0, b.height);
          }
          s = i + 1;
        }
      }
    });
  }
}

/* ── 매수·익절 구간 띠와 가격선 이름표 ── */
class Zones {
  constructor() { this.z = []; this.names = []; }
  attached({ chart, series, requestUpdate }) { this.chart = chart; this.series = series; this.req = requestUpdate; }
  set(z, names, n, back) { this.z = z; this.names = names; this.n = n; this.back = back; this.req?.(); }
  paneViews() {
    return [
      { zOrder: () => 'bottom', renderer: () => ({ draw: (t) => this.fill(t) }) },
      { zOrder: () => 'top', renderer: () => ({ draw: (t) => this.text(t) }) },
    ];
  }
  fill(target) {
    if (!this.z.length) return;
    target.useMediaCoordinateSpace(({ context: c, mediaSize: m }) => {
      const x0 = Math.max(0, this.chart.timeScale().logicalToCoordinate(Math.max(0, this.n - 46)) ?? 0);
      for (const z of this.z) {
        const a = this.series.priceToCoordinate(z.hi), b = this.series.priceToCoordinate(z.lo);
        if (a == null || b == null) continue;
        const g = c.createLinearGradient(x0, 0, Math.min(x0 + 60, m.width), 0);
        g.addColorStop(0, alpha(z.color, 0));
        g.addColorStop(1, alpha(z.color, 0.24));
        c.fillStyle = g;
        c.fillRect(x0, a, m.width - x0, Math.max(2, b - a));
      }
    });
  }
  text(target) {
    if (!this.names.length) return;
    target.useMediaCoordinateSpace(({ context: c, mediaSize: m }) => {
      const last = this.chart.timeScale().logicalToCoordinate(this.n - 1);
      if (last == null || last > m.width - 26) return;
      c.font = '11px "Plex KR", sans-serif';
      c.textBaseline = 'middle';
      c.textAlign = 'right';
      const L = this.names.map((o) => ({ ...o, y: this.series.priceToCoordinate(o.price) })).filter((o) => o.y != null && o.y > 0 && o.y < m.height).sort((a, b) => a.y - b.y);
      let prev = -99;
      for (const o of L) { o.ly = Math.max(o.y, prev + 13); prev = o.ly; }
      for (const o of L) {
        const w = c.measureText(o.name).width;
        c.fillStyle = alpha(this.back, 0.85);
        c.fillRect(m.width - w - 7, o.ly - 7, w + 6, 13);
        c.fillStyle = o.color;
        c.fillText(o.name, m.width - 4, o.ly);
      }
    });
  }
}

/* ── VIX가 3개월 VIX보다 높은 구간(백워데이션) 채우기 ── */
class Invert {
  constructor() { this.a = []; this.b = []; }
  attached({ chart, series, requestUpdate }) { this.chart = chart; this.series = series; this.req = requestUpdate; }
  set(a, b, color) { this.a = a; this.b = b; this.color = color; this.req?.(); }
  paneViews() { return [{ zOrder: () => 'bottom', renderer: () => ({ draw: (t) => this.draw(t) }) }]; }
  draw(target) {
    target.useMediaCoordinateSpace(({ context: c }) => {
      const ts = this.chart.timeScale(), r = ts.getVisibleLogicalRange();
      if (!r) return;
      const from = Math.max(0, Math.floor(r.from)), to = Math.min(this.a.length - 1, Math.ceil(r.to));
      c.fillStyle = alpha(this.color, 0.45);
      const y = (v) => this.series.priceToCoordinate(v), x = (i) => ts.logicalToCoordinate(i);
      let run = [];
      const flush = () => {
        if (run.length > 1) {
          c.beginPath();
          run.forEach((i, k) => c[k ? 'lineTo' : 'moveTo'](x(i), y(Math.max(this.a[i], this.b[i]))));
          for (const i of run.slice().reverse()) c.lineTo(x(i), y(this.b[i]));
          c.fill();
        }
        run = [];
      };
      for (let i = from; i <= to; i++) {
        const ok = this.a[i] != null && this.b[i] != null, up = ok && this.a[i] > this.b[i];
        const near = ok && ((this.a[i - 1] ?? 0) > (this.b[i - 1] ?? 1e9) || (this.a[i + 1] ?? 0) > (this.b[i + 1] ?? 1e9));
        if (up || near) { run.push(i); if (!up && run.length > 1) { flush(); run = [i]; } } else flush();
      }
      flush();
    });
  }
}

/* ── 지표 띠: 심리지표 여섯 개와 거시 바람을 날짜별 칸으로 ── */
class Strip {
  constructor(t, rows) { this.t = t; this.rows = rows; }
  priceValueBuilder() { return [0, 1]; }
  isWhitespace(d) { return d.s === undefined; }
  defaultOptions() { return { ...L.customSeriesDefaultOptions, lastValueVisible: false, priceLineVisible: false }; }
  update(d) { this.d = d; }
  renderer() { return { draw: (t) => this.draw(t) }; }
  draw(target) {
    const d = this.d, T = this.t;
    if (!d?.visibleRange) return;
    target.useBitmapCoordinateSpace(({ context: c, bitmapSize: b, horizontalPixelRatio: h, verticalPixelRatio: v }) => {
      const top = 8 * v, gap = Math.max(1, Math.round(2 * v)), rh = (b.height - top - 2 * v) / this.rows.length;
      const w = d.barSpacing * h, inset = d.barSpacing > 7 ? Math.max(1, Math.round(h)) : 0;
      const fill = { '-2': T.go, '-1': alpha(T.go, 0.26), 0: alpha(T.ink3, 0.13), 1: alpha(T.hot, 0.28), 2: T.hot };
      for (let i = d.visibleRange.from; i < d.visibleRange.to; i++) {
        const bar = d.bars[i], o = bar.originalData;
        const x0 = Math.round(bar.x * h - w / 2), x1 = Math.round(bar.x * h + w / 2) - inset;
        if (o.f >= 3 || o.g >= 3) {
          c.fillStyle = o.f >= 3 ? T.go : T.hot;
          c.fillRect(x0, Math.round(2 * v), x1 - x0, Math.round(4 * v));
        }
        o.s.forEach((s, r) => {
          if (s == null) return;
          c.fillStyle = fill[s];
          c.fillRect(x0, Math.round(top + r * rh), x1 - x0, Math.round(rh - gap));
        });
      }
      c.font = `${Math.round(10 * v)}px "Plex KR", sans-serif`;
      c.textBaseline = 'middle';
      this.rows.forEach(([, name], r) => {
        const y = top + r * rh + (rh - gap) / 2, tw = c.measureText(name).width;
        c.fillStyle = alpha(T.panel, 0.86);
        c.fillRect(0, Math.round(top + r * rh), tw + 10 * h, Math.round(rh - gap));
        c.fillStyle = T.ink2;
        c.fillText(name, 5 * h, y);
      });
    });
  }
}

function tick(t, type) {
  const d = typeof t === 'number' ? new Date(t * 1000) : typeof t === 'string' ? new Date(t + 'T00:00:00Z') : new Date(Date.UTC(t.year, t.month - 1, t.day));
  const M = d.getUTCMonth() + 1, D = d.getUTCDate();
  if (type === L.TickMarkType.Year) return d.getUTCFullYear() + '년';
  if (type === L.TickMarkType.Month) return M + '월';
  if (type === L.TickMarkType.DayOfMonth) return `${M}/${D}`;
  return `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
}
const f2 = (x) => (x == null ? '–' : x >= 1000 ? Math.round(x).toLocaleString('en-US') : x.toFixed(2));

export class RadarChart {
  constructor(host, onHover) {
    this.host = host;
    this.onHover = onHover;
    this.hidden = new Set();
    this.over = { ma: true, bb: true, zone: true, tint: true };
    this.log = true;
    this.legends = {};
    this.ro = new ResizeObserver(() => this.settle());
    this.ro.observe(host);
    this.wheel = (e) => this.onWheel(e);
    host.addEventListener('wheel', this.wheel, { passive: false });
  }

  /** 세로 휠은 화면 스크롤, 가로 휠은 차트 이동, Ctrl+휠은 확대·축소 */
  onWheel(e) {
    const ts = this.chart?.timeScale(), r = ts?.getVisibleLogicalRange();
    if (!r) return;
    if (e.ctrlKey || e.metaKey) { e.preventDefault(); this.zoom(Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * 0.004)); }
    else if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      e.preventDefault();
      const d = e.deltaX / ts.options().barSpacing;
      ts.setVisibleLogicalRange({ from: r.from + d, to: r.to + d });
    }
  }
  zoom(f) {
    const ts = this.chart?.timeScale(), r = ts?.getVisibleLogicalRange();
    if (!r) return;
    const w = Math.max(20, Math.min(this.n * 1.1, (r.to - r.from) * f));
    ts.setVisibleLogicalRange({ from: r.to - w, to: r.to });
  }

  /** 칸 높이는 차트가 다시 그려진 뒤에 정해지므로 두 프레임 뒤에 이름표를 맞춘다 */
  settle() { requestAnimationFrame(() => requestAnimationFrame(() => this.place())); clearTimeout(this.tm); this.tm = setTimeout(() => this.place(), 160); }

  clear() { this.chart?.remove(); this.chart = null; this.host.querySelectorAll('.lg').forEach((e) => e.remove()); }
  destroy() { this.ro.disconnect(); clearTimeout(this.tm); this.host.removeEventListener('wheel', this.wheel); this.clear(); }

  build() {
    this.clear();
    const T = (this.T = theme());
    const chart = (this.chart = L.createChart(this.host, {
      autoSize: true,
      layout: {
        background: { type: 'solid', color: 'transparent' }, textColor: T.ink2, fontSize: 11, fontFamily: 'B612, "Plex KR", sans-serif',
        attributionLogo: false, panes: { separatorColor: T.line, separatorHoverColor: T.line, enableResize: false },
      },
      grid: { vertLines: { color: alpha(T.line, 0.45) }, horzLines: { color: alpha(T.line, 0.45) } },
      rightPriceScale: { borderVisible: false, minimumWidth: 54, entireTextOnly: true },
      timeScale: { borderVisible: false, rightOffset: 4, minBarSpacing: 1.2, lockVisibleTimeRangeOnResize: true, tickMarkFormatter: tick },
      crosshair: { mode: L.CrosshairMode.Normal, vertLine: { color: T.ink3, labelBackgroundColor: T.ink3 }, horzLine: { color: T.ink3, labelBackgroundColor: T.ink3 } },
      handleScroll: { vertTouchDrag: false, mouseWheel: false }, handleScale: { mouseWheel: false },
      localization: { locale: 'ko-KR' },
    }));
    const line = (color, pane, o = {}) => chart.addSeries(L.LineSeries, { color, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...o }, pane);
    const S = (this.S = {});
    S.vol = chart.addSeries(L.HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false }, 0);
    chart.priceScale('vol', 0).applyOptions({ scaleMargins: { top: 0.86, bottom: 0 }, visible: false });
    S.bu = line(alpha(T.ink3, 0.75), 0, { lineWidth: 1, autoscaleInfoProvider: () => null });
    S.bl = line(alpha(T.ink3, 0.75), 0, { lineWidth: 1, autoscaleInfoProvider: () => null });
    S.m200 = line(T.ink, 0, { lineWidth: 2, autoscaleInfoProvider: () => null });
    S.m60 = line(alpha(T.ink2, 0.9), 0, { lineWidth: 1.5, autoscaleInfoProvider: () => null });
    S.m20 = line(T.ma20, 0, { lineWidth: 1.5 });
    S.m5 = line(T.ma5, 0, { lineWidth: 1.5 });
    S.k = chart.addSeries(L.CandlestickSeries, {
      upColor: T.up, downColor: T.down, borderVisible: false, wickUpColor: T.up, wickDownColor: T.down, priceLineColor: T.ink3,
    }, 0);
    this.tint = new VixTint(); this.zones = new Zones(); this.inv = new Invert();
    S.k.attachPrimitive(this.tint); S.k.attachPrimitive(this.zones);
    this.marks = L.createSeriesMarkers(S.k, []);

    const ref = (s, v, title = '') => s.createPriceLine({ price: v, color: alpha(T.ink3, 0.8), lineWidth: 1, lineStyle: L.LineStyle.Dashed, axisLabelVisible: false, title });
    const range = (a, b) => ({ autoscaleInfoProvider: () => ({ priceRange: { minValue: a, maxValue: b } }) });
    S.vix3 = line(alpha(T.vix, 0.6), 1, { lineWidth: 1, priceFormat: { type: 'price', precision: 1, minMove: 0.1 } });
    S.vix = line(T.vix, 1, { lineWidth: 2, lastValueVisible: true, priceFormat: { type: 'price', precision: 1, minMove: 0.1 } });
    S.vix.attachPrimitive(this.inv);
    ref(S.vix, 20); ref(S.vix, 30);
    S.strip = chart.addCustomSeries(new Strip(T, this.rows), { priceScaleId: 'strip' }, 2);
    chart.priceScale('strip', 2).applyOptions({ visible: false });
    const whole = { type: 'custom', formatter: (x) => x.toFixed(0), minMove: 1 };
    S.fg = line(T.ink2, 3, { lineWidth: 1, priceFormat: whole, ...range(0, 100) });
    S.fear = line(T.ink, 3, { lineWidth: 2, lastValueVisible: true, priceFormat: whole, ...range(0, 100) });
    ref(S.fear, 25); ref(S.fear, 75);
    S.rsi = line(T.ink, 4, { lineWidth: 1.5, lastValueVisible: true, priceFormat: whole, ...range(10, 90) });
    ref(S.rsi, 30); ref(S.rsi, 70);
    S.score = chart.addSeries(L.BaselineSeries, {
      baseValue: { type: 'price', price: 65 }, topLineColor: T.go, topFillColor1: alpha(T.go, 0.55), topFillColor2: alpha(T.go, 0.25),
      bottomLineColor: T.ink2, bottomFillColor1: 'transparent', bottomFillColor2: 'transparent', lineWidth: 1.5, priceLineVisible: false,
      priceFormat: whole, crosshairMarkerVisible: false, lineType: L.LineType.WithSteps, ...range(10, 95),
    }, 5);
    ref(S.score, 65); ref(S.score, 45);

    chart.subscribeCrosshairMove((p) => {
      const i = p.logical == null || !p.point ? this.n - 1 : Math.max(0, Math.min(this.n - 1, p.logical));
      this.read(i);
    });
    this.applyPanes();
  }

  /** d: 종목 자료, mk: 같은 길이로 맞춘 시장 자료, info: 지지·저항과 표시 정보 */
  load(d, mk, info) {
    this.d = d; this.mk = mk; this.info = info;
    this.rows = d.wd ? [...ROWS, ['wind', '거시 바람']] : ROWS;
    this.build();
    const { S, T } = this, n = (this.n = d.t.length), intra = typeof d.t[0] === 'number';
    const t = d.t.map((x) => (intra ? x + KST : x));
    this.time = t;
    const ser = (a) => t.map((time, i) => (a[i] == null ? { time } : { time, value: a[i] }));
    this.chart.timeScale().applyOptions({ timeVisible: intra, secondsVisible: false });
    const priceFormat = { type: 'custom', formatter: f2, minMove: d.c[n - 1] >= 1000 ? 1 : 0.01 };
    for (const k of ['k', 'm5', 'm20', 'm60', 'm200', 'bu', 'bl']) S[k].applyOptions({ priceFormat });
    S.k.setData(t.map((time, i) => ({ time, open: d.o[i], high: d.h[i], low: d.l[i], close: d.c[i] })));
    S.vol.setData(t.map((time, i) => ({ time, value: d.v[i] ?? 0, color: alpha(d.c[i] >= d.o[i] ? T.up : T.down, 0.3) })));
    for (const k of ['m5', 'm20', 'm60', 'm200', 'bu', 'bl']) S[k].setData(ser(d[k]));
    S.vix.setData(ser(mk.vix)); S.vix3.setData(ser(mk.vix3));
    this.inv.set(mk.vix, mk.vix3, T.vix);
    const cnt = (i, v) => ROWS.reduce((a, [k]) => a + (mk.st[k][i] === v), 0);
    S.strip.setData(t.map((time, i) => ({ time, s: this.rows.map(([k]) => (k === 'wind' ? WIND[d.wd[i]] ?? null : mk.st[k][i])), f: cnt(i, -2), g: cnt(i, 2) })));
    S.fear.setData(ser(d.fear)); S.fg.setData(ser(mk.fg));
    S.rsi.setData(ser(d.rsi)); S.score.setData(ser(d.score));
    this.lines = [];
    this.overlay();
    // 점수가 65점을 새로 넘은 날
    const m = [];
    let last = -99;
    if (!intra) d.score.forEach((s, i) => {
      if (s >= 65) { if (i - last > 10) m.push({ time: t[i], position: 'belowBar', shape: 'arrowUp', color: T.go, size: 1 }); last = i; }
    });
    this.marks.setMarkers(m);
    const show = this.host.clientWidth < 560 ? 78 : this.host.clientWidth < 900 ? 130 : 180;
    this.chart.timeScale().setVisibleLogicalRange({ from: n - show, to: n + Math.round(show * 0.13) });
    this.makeLegends();
    this.read(n - 1);
    this.settle();
  }

  overlay() {
    const { S, T, over, info } = this;
    for (const k of ['m5', 'm20', 'm60', 'm200']) S[k].applyOptions({ visible: over.ma });
    for (const k of ['bu', 'bl']) S[k].applyOptions({ visible: over.bb });
    this.tint.set(this.mk.vix, T.vix, over.tint);
    this.lines.forEach((l) => S.k.removePriceLine(l));
    this.lines = [];
    const lv = info?.lv;
    this.zones.set([], [], this.n, T.panel);
    if (lv && over.zone) {
      const add = (price, color, style, axis = false) => this.lines.push(S.k.createPriceLine({
        price, color, lineWidth: 1, lineStyle: style, axisLabelVisible: axis, axisLabelColor: color, axisLabelTextColor: '#fff' }));
      add(lv.s1, T.go, L.LineStyle.Solid, true);
      add(lv.s2, alpha(T.go, 0.9), L.LineStyle.Dashed);
      add(lv.r1, T.ink3, L.LineStyle.Dotted);
      add(lv.tp_lo, T.hot, L.LineStyle.Solid, true);
      add(lv.stop, T.ink2, L.LineStyle.Dashed);
      this.zones.set([{ lo: lv.s1 * 0.98, hi: lv.s1 * 1.03, color: T.go }, { lo: lv.tp_lo, hi: lv.tp_hi, color: T.hot }],
        [['익절', lv.tp_lo], ['저항', lv.r1], ['지지1', lv.s1], ['지지2', lv.s2], ['손절', lv.stop]].map(([name, price]) => ({ name, price, color: T.ink2 })), this.n, T.panel);
    }
    S.k.priceScale().applyOptions({ mode: this.log ? L.PriceScaleMode.Logarithmic : L.PriceScaleMode.Normal, scaleMargins: { top: 0.09, bottom: 0.14 } });
    this.live(this.livePrice);
  }

  /** 24시간 시세 선. 체결마다 불리므로 선을 새로 만들지 않고 값만 옮긴다 */
  live(p) {
    this.livePrice = p;
    const k = this.S?.k;
    if (!k) return;
    if (this.liveLine && this.liveOn === k && p) { this.liveLine.applyOptions({ price: p }); return; }
    if (this.liveLine && this.liveOn === k) k.removePriceLine(this.liveLine);
    this.liveOn = k;
    this.liveLine = p ? k.createPriceLine({ price: p, color: this.T.vix, lineWidth: 1, lineStyle: L.LineStyle.Dotted, axisLabelVisible: true, axisLabelColor: this.T.vix, axisLabelTextColor: '#fff' }) : null;
  }

  applyPanes() {
    const P = this.chart.panes();
    let h = 28;
    PANES.forEach(([id, , px], i) => {
      const on = !this.hidden.has(id);
      const want = id === 'price' && this.host.clientWidth >= 900 ? 380 : px;
      P[i].setStretchFactor(want);
      P[i].setVisible(on);
      if (on) h += want + 1;
    });
    this.host.style.height = h + 'px';
  }

  toggle(id) {
    if (id in this.over) { this.over[id] = !this.over[id]; this.overlay(); this.read(this.n - 1); return this.over[id]; }
    if (id === 'log') { this.log = !this.log; this.overlay(); return this.log; }
    this.hidden.has(id) ? this.hidden.delete(id) : this.hidden.add(id);
    this.applyPanes();
    this.settle();
    return !this.hidden.has(id);
  }

  makeLegends() {
    this.host.querySelectorAll('.lg').forEach((e) => e.remove());
    this.legends = {};
    for (const [id] of PANES) {
      const e = document.createElement('div');
      e.className = 'lg';
      this.host.append(e);
      this.legends[id] = e;
    }
  }

  place() {
    if (!this.chart) return;
    const P = this.chart.panes(), top = this.host.getBoundingClientRect().top;
    PANES.forEach(([id], i) => {
      const el = P[i]?.getHTMLElement(), lg = this.legends[id];
      if (!lg) return;
      const r = el?.getBoundingClientRect();
      const on = !this.hidden.has(id) && r && r.height > 10 && id !== 'strip';
      lg.style.display = on ? '' : 'none';
      if (on) lg.style.top = Math.round(r.top - top + 3) + 'px';
    });
  }

  read(i) {
    const { d, mk, T, legends: G } = this;
    if (!G.price) return;
    const put = (el, items) => {
      el.replaceChildren(...items.filter(Boolean).map(([label, val, color, dash]) => {
        const s = document.createElement('span');
        if (color) { const k = document.createElement('i'); k.style.background = color; if (dash) k.className = 'thin'; s.append(k); }
        if (label) s.append(label + ' ');
        if (val != null) { const b = document.createElement('b'); b.textContent = val; s.append(b); }
        return s;
      }));
    };
    const ch = i ? (d.c[i] / d.c[i - 1] - 1) * 100 : 0;
    put(G.price, [
      ['', f2(d.c[i])], ['', (ch >= 0 ? '+' : '−') + Math.abs(ch).toFixed(2) + '%'],
      this.over.ma && ['5', f2(d.m5[i]), T.ma5], this.over.ma && ['20', f2(d.m20[i]), T.ma20], this.over.ma && ['60', f2(d.m60[i]), alpha(T.ink2, 0.9)], this.over.ma && d.m200[i] != null && ['200', f2(d.m200[i]), T.ink],
    ]);
    put(G.vix, [['VIX', mk.vix[i]?.toFixed(1) ?? '–', T.vix], ['3개월', mk.vix3[i]?.toFixed(1) ?? '–', alpha(T.vix, 0.6), 1], mk.vix[i] > mk.vix3[i] && ['백워데이션']]);
    put(G.fear, [[this.info?.id === 'VIX' ? 'VIX로 본 심리' : '종목 공포지수', d.fear[i]?.toFixed(0) ?? '–', T.ink], ['CNN', mk.fg[i]?.toFixed(0) ?? '–', T.ink2, 1]]);
    put(G.rsi, [['RSI', d.rsi[i]?.toFixed(0) ?? '–', T.ink]]);
    put(G.score, [['추천 점수', d.score[i]?.toFixed(0) ?? '–', d.score[i] >= 65 ? T.go : T.ink2], ['65 넘으면 매수 구간']]);
    this.onHover?.(i, d, mk);
  }
}
