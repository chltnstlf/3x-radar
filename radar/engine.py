# -*- coding: utf-8 -*-
"""시장 상태 · 종목 점수 · 지지/저항 · 매수 옵션 · 과거 성적"""
import numpy as np
import pandas as pd

import config as C
from . import ind

START = pd.Timestamp("2010-06-01")   # 레버리지 ETF가 상장된 뒤부터 성적을 센다


def align(s, idx):
    """다른 달력의 값을 idx 날짜에 맞춤 (그날까지 나온 가장 최근 값)"""
    return s.reindex(s.index.union(idx)).ffill().reindex(idx)


# ══ 시장 공통 ═══════════════════════════════════════════════════════
def _status(s, cut, low_is_fear):
    """-2 극단 공포 · -1 공포 · 0 중립 · 1 과열 · 2 극단 과열"""
    a, b, c, d = cut
    if low_is_fear:
        r = np.select([s <= a, s < b, s >= d, s > c], [-2, -1, 2, 1], 0)
    else:
        r = np.select([s >= a, s >= b, s <= d, s < c], [-2, -1, 2, 1], 0)
    return pd.Series(np.where(s.isna(), np.nan, r), index=s.index)


def vix_ohlc(daily, cb):
    """CBOE 공식 값이 기준. 오늘처럼 CBOE 파일에 아직 없는 날은 야후 값으로 채운다"""
    y = daily["^VIX"]
    if "VIX" not in cb:
        return y
    return pd.concat([y[~y.index.isin(cb["VIX"].index)], cb["VIX"]]).sort_index()


def market(daily, cb, cnn, aaii, fred):
    """날짜별 VIX 구조 · 심리지표 · 거시. 모든 종목이 같이 쓴다."""
    spy = daily["SPY"]["Close"]
    idx = spy.index
    m = pd.DataFrame(index=idx)
    for k, n in dict(vix="VIX", vix9="VIX9D", vix3="VIX3M", vix6="VIX6M", vvix="VVIX", vxn="VXN", gvz="GVZ", vxsmh="VXSMH").items():
        src = cb[n]["Close"] if n in cb else pd.Series(dtype=float)
        y = daily.get("^" + n)
        if y is not None:                      # 장중 값과 CBOE 파일에 없는 옛 값은 야후로 채움
            src = pd.concat([y["Close"][~y.index.isin(src.index)], src]).sort_index()
        m[k] = align(src, idx) if len(src) else np.nan

    vix_full = vix_ohlc(daily, cb)["Close"]
    m["vma"] = align(ind.sma(vix_full, 20), idx)
    m["gap"] = m["vix"] / m["vma"]
    m["term"] = m["vix"] / m["vix3"]
    m["vix_p1"] = align(ind.pct_rank(vix_full, 252), idx)

    m["backw"] = m["term"] > 1
    m["calm"] = m["gap"] <= 0.85
    m["spike"] = m["gap"] >= 1.2
    m["v30"] = m["vix"] >= 30
    m["steep"] = m["term"] < 0.85

    m["fg"] = align(cnn["fg"], idx)
    m["pc"] = align(cnn["pc"], idx)
    m["pcp"] = align(ind.pct_rank(cnn["pc"], 252), idx)
    m["bull"], m["bear"] = align(aaii["bull"], idx), align(aaii["bear"], idx)
    m["rsi"] = ind.rsi(spy)

    S = C.SENT
    m["s_fg"] = _status(m["fg"], S["fg"]["cut"], True)
    m["s_pc"] = _status(m["pcp"], S["pc"]["cut"], False)
    m["s_vix"] = _status(m["vix"], S["vix"]["cut"], False)
    m["s_vxn"] = _status(m["vxn"], S["vxn"]["cut"], False)
    (b2, b1), (u1, u2) = S["aaii"]["bear"], S["aaii"]["bull"]
    m["s_aaii"] = np.where(m["bear"].isna(), np.nan, np.select(
        [m["bear"] >= b2, m["bull"] >= u2, m["bear"] >= b1, m["bull"] >= u1], [-2, 2, -1, 1], 0))
    m["s_rsi"] = _status(m["rsi"], S["rsi"]["cut"], True)
    st = m[["s_" + k for k in S]]
    m["fear_n"], m["greed_n"] = (st == -2).sum(axis=1), (st == 2).sum(axis=1)

    # 거시 바람: 20일선(금은 60일선) 기준 방향
    def px(s):
        return align(daily[s]["Close"], idx) if s in daily else pd.Series(np.nan, index=idx)
    m["tnx"], m["dxy"], m["gold"], m["wti"], m["krw"], m["btc"] = (px(s) for s in ("^TNX", "DX-Y.NYB", "GC=F", "CL=F", "KRW=X", "BTC-USD"))
    m["credit"] = px("HYG") / px("LQD")
    m["move"] = px("^MOVE")
    for k in ("hy", "real10", "curve"):
        m[k] = align(fred[k], idx) if k in fred and len(fred[k]) else np.nan
    m["w_rate"] = m["tnx"] < ind.sma(m["tnx"], 20)
    m["w_dollar"] = m["dxy"] < ind.sma(m["dxy"], 20)
    m["w_credit"] = m["credit"] > ind.sma(m["credit"], 20)
    m["w_gold"] = m["gold"] > ind.sma(m["gold"], 60)
    m["w_real"] = m["real10"] < ind.sma(m["real10"], 20)
    m["wind_growth"] = m[["w_rate", "w_dollar", "w_credit"]].sum(axis=1)
    m["wind_gold"] = m[["w_gold", "w_dollar", "w_real"]].sum(axis=1)
    return m


# ══ 종목 ═══════════════════════════════════════════════════════════
def fear_index(df, vol):
    """종목 공포지수 0(극단 공포)~100(극단 탐욕). 여섯 항목의 단순 평균"""
    c = df["Close"]
    parts = pd.DataFrame({
        "rsi": ((ind.rsi(c) - 20) / 60 * 100).clip(0, 100),
        "gap": ind.pct_rank(c / ind.sma(c, 50) - 1),
        "pos": (c - df["Low"].rolling(60).min()) / (df["High"].rolling(60).max() - df["Low"].rolling(60).min()) * 100,
        "rv": 100 - ind.pct_rank(ind.realized_vol(c, 20)),
        "flow": ind.pct_rank((df["Volume"] * (c.diff() > 0)).rolling(20).sum() / df["Volume"].rolling(20).sum().replace(0, np.nan)),
        "vol": 100 - ind.pct_rank(vol),
    })
    return parts.mean(axis=1).where(parts.notna().sum(axis=1) >= 5), parts


def frame(df, base, m, kind="growth", vol="vix"):
    """일봉에 지표와 점수를 붙인다. base: 기초지수 종가"""
    W, d = C.W, df.copy()
    c, idx = d["Close"], d.index
    M = align_df(m, idx)
    for n in (5, 20, 60, 120, 200):
        d[f"m{n}"] = ind.sma(c, n)
    sd = c.rolling(20).std(ddof=0)
    d["bu"], d["bl"] = d["m20"] + 2 * sd, d["m20"] - 2 * sd
    d["rsi"], d["atr"] = ind.rsi(c), ind.atr(d)
    d["fear"], _ = fear_index(d, M[vol])

    b = align(base, idx)
    b200 = align(ind.sma(base, 200), idx)
    f = pd.DataFrame(index=idx)
    for k in ("backw", "calm", "spike", "v30", "steep"):
        f[k] = M[k].fillna(False).astype(bool)
    f["fear_n"], f["greed_n"] = M["fear_n"].fillna(0).clip(upper=4), M["greed_n"].fillna(0).clip(upper=3)
    f["trend"], f["ma20up"] = b > b200, d["m20"] > d["m20"].shift(5)
    f["os"], f["ob"] = d["rsi"] < 30, d["rsi"] > 70
    f["wind"] = M["wind_gold" if kind == "gold" else "wind_growth"]
    d["p_vix"] = sum(f[k] * W[k] for k in ("backw", "calm", "spike", "v30", "steep"))
    d["p_sent"] = f["fear_n"] * W["fear"] + f["greed_n"] * W["greed"]
    d["p_trend"] = f["trend"] * W["trend"] + f["ma20up"] * W["ma20up"]
    d["p_osc"] = f["os"] * W["os"] + f["ob"] * W["ob"]
    d["p_wind"] = (f["wind"] - 1.5) * W["wind"]
    raw = C.SCORE_BASE + d[["p_vix", "p_sent", "p_trend", "p_osc", "p_wind"]].sum(axis=1)
    d["score"] = raw.clip(0, 100).where(b200.notna())
    d["base"], d["base200"], d["wind"] = b, b200, f["wind"]
    return d, f


def align_df(m, idx):
    return m.reindex(m.index.union(idx)).ffill().reindex(idx)


# ══ 과거 성적 ════════════════════════════════════════════════════════
def fwd(c, n):
    return c.shift(-n) / c - 1


def perf(r):
    r = r.dropna()
    if len(r) < 10:
        return None
    return dict(n=len(r), med=round(float(r.median()) * 100, 1), win=round(float((r > 0).mean()) * 100), low=round(float(r.quantile(.1)) * 100, 1))


def episodes(mask, gap=20):
    """조건을 만족한 날들을 20거래일 이상 떨어진 묶음(독립 사건)으로 나눈다"""
    out, cur, last = [], [], -9999
    for i in np.flatnonzero(mask.to_numpy()):
        if i - last > gap and cur:
            out.append(cur)
            cur = []
        cur.append(i)
        last = i
    return out + [cur] if cur else out


def score_stats(d):
    x = d[d.index >= START]
    x = x[x["score"].notna()]
    if len(x) < 260:
        return None
    s, r5, r20 = x["score"], fwd(x["Close"], 5), fwd(x["Close"], 20)
    bands = {}
    for k, mk in dict(rest=s < C.WAIT, wait=(s >= C.WAIT) & (s < C.BUY), buy=s >= C.BUY).items():
        bands[k] = dict(d5=perf(r5[mk]), d20=perf(r20[mk]))
    ep = episodes(s >= C.BUY)
    first = pd.Series([r20.iloc[e[0]] for e in ep], dtype=float).dropna()
    split = pd.Series([r20.iloc[e].mean() for e in ep], dtype=float).dropna()
    ev = dict(n=len(split)) if len(split) else None
    if ev and len(split) >= 5:
        ev.update(first_med=round(first.median() * 100, 1), first_win=round((first > 0).mean() * 100),
                  split_med=round(split.median() * 100, 1), split_win=round((split > 0).mean() * 100))
    return dict(since=str(x.index[0].date()), all=dict(d5=perf(r5), d20=perf(r20)), bands=bands, events=ev,
                starts=[str(x.index[e[0]].date()) for e in ep])


# ══ 지지·저항 (기존 매수 신호 규칙) ════════════════════════════════════════
def pivots(df, k=3):
    lo, hi = df["Low"].to_numpy(), df["High"].to_numpy()
    L = [float(lo[i]) for i in range(k, len(df) - k) if lo[i] <= lo[i - k:i + k + 1].min()]
    H = [float(hi[i]) for i in range(k, len(df) - k) if hi[i] >= hi[i - k:i + k + 1].max()]
    return L, H


def cluster(vals, tol=0.015):
    g = []
    for x in sorted(vals):
        if g and x <= g[-1][0] * (1 + tol):
            g[-1].append(x)
        else:
            g.append([x])
    return [float(np.mean(v)) for v in g]


def levels(price, d1, h1=None):
    R = C.RULE
    atr = float(d1["atr"].iloc[-1])
    lows, highs = pivots(d1.tail(120))
    if h1 is not None and len(h1) > 40:
        a, b = pivots(h1.tail(105))
        lows, highs = lows + a, highs + b
    sup, res = cluster(lows), cluster(highs)
    gap = max(price * 0.01, atr * 0.25)
    below = [x for x in sup if x <= price - gap]
    if below:
        s1 = max(below)
    else:
        lo = float(d1["Low"].tail(R["box_days"]).min())
        s1 = lo if lo <= price - gap else price - atr
    deeper = [x for x in below if x <= s1 * (1 - R["s2_gap"])]
    s2 = max(deeper) if deeper else min(s1 - atr, s1 * (1 - R["s2_gap"]))
    above = [x for x in res if x >= price + gap]
    w = d1.tail(R["box_days"])
    # 박스는 최근 60일 최저점 이후의 고점으로 잡는다. 폭락 전 고점을 목표로 잡지 않기 위해서다.
    after = w.iloc[int(np.argmin(w["Low"].to_numpy())):]
    box = float(after["High"].max())
    r1 = min(above) if above else max(box, price + atr)
    tp_lo, tp_hi, src = box * R["tp_lo"], box * R["tp_hi"], "box"
    if tp_lo <= price * 1.05:      # 박스 상단에 붙었거나 돌파 → ATR 기준 목표
        tp_lo, tp_hi, src = price + 1.5 * atr, price + 2.5 * atr, "atr"
    q = lambda x: round(float(x), 0 if price >= 1000 else 2)
    return dict(s1=q(s1), s2=q(max(s2, price * 0.05)), r1=q(r1), box=q(box), box_lo=q(w["Low"].min()),
                tp_lo=q(tp_lo), tp_hi=q(tp_hi), tp_src=src, stop=q(s1 * (1 - R["stop"])), atr=atr)


def trend_name(d1):
    c, a, b = d1["Close"].iloc[-1], d1["m20"].iloc[-1], d1["m60"].iloc[-1]
    up = a - d1["m20"].iloc[-6]
    if c > a > b and up > 0:
        return "상승 추세"
    if c < a < b and up < 0:
        return "하락 추세"
    if c > a and a <= b:
        return "하락 뒤 반등"
    if c < a and a > b:
        return "상승 중 조정"
    return "횡보"


# ══ 매수 옵션 A·B·C (기존 매수 신호 규칙) ═══════════════════════════════════
def to_hourly(m15):
    agg = dict(Open="first", High="max", Low="min", Close="last", Volume="sum")
    return m15.resample("60min", offset="30min").agg(agg).dropna(subset=["Close"])


def completed(df, minutes, now):
    """진행 중인 봉 제외"""
    end = df.index + pd.Timedelta(minutes=minutes)
    cap = df.index.normalize() + pd.Timedelta(hours=16)
    return df[np.asarray(end.where(end <= cap, cap) <= now)]


def add_intraday(df):
    d = df.copy()
    d["m5"], d["m20"] = ind.sma(d["Close"], 5), ind.sma(d["Close"], 20)
    d["rsi"], d["atr"] = ind.rsi(d["Close"]), ind.atr(d)
    return d


def _far(level, p):
    return f"{abs(level / p - 1) * 100:.1f}%"


def options(p, lv, d1, h1, m15):
    """st: fire(조건 충족) / wait(대기) / off(해당 없음)"""
    R, s1, s2 = C.RULE, lv["s1"], lv["s2"]
    c, a5 = h1["Close"], h1["m5"]

    def A():
        lo, hi = s1 * (1 - R["zone_down"]), s1 * (1 + R["zone_up"])
        if p < lo:
            return "wait", f"지지1 {s1:.2f}을 깨고 내려옴. 옵션 B를 기다림"
        if not (float(h1["Low"].tail(7).min()) <= hi or p <= hi):
            return "wait", f"지지1 {s1:.2f}까지 {_far(s1, p)} 남음"
        if p > s1 * (1 + R["chase"]):
            return "wait", "지지1에서 이미 반등함. 추격하지 않음"
        if not (c.iloc[-1] > a5.iloc[-1] and c.iloc[-2] > a5.iloc[-2] and a5.iloc[-1] > a5.iloc[-2] > a5.iloc[-3]):
            return "wait", "지지1 부근. 1시간봉 두 개가 5선 위에서 끝나면 매수"
        if p < a5.iloc[-1] * 0.995:
            return "wait", "1시간 5선을 다시 깸. 지지 재확인"
        return "fire", f"지지1 {s1:.2f} 부근에서 1시간 5선을 회복함"

    def B():
        lo, hi = s2 * 0.96, s2 * (1 + R["zone_up"])
        low = min(float(m15["Low"].tail(16).min()), p)
        if low > hi:
            return "wait", f"지지2 {s2:.2f}까지 {_far(s2, p)} 남음"
        if p < lo:
            return "wait", f"지지2 {s2:.2f}도 깨짐. 관망"
        atr = float(h1["atr"].iloc[-1])
        sharp = atr > 0 and float(h1["High"].tail(10).max()) - low >= R["b_drop_atr"] * atr
        under = int((c.tail(6) < a5.tail(6)).sum()) >= 3
        if not (sharp and under):
            return "wait", "지지2 도달. 급락이 아니라 완만한 하락이라 5선 회복까지 대기"
        q, q5 = m15["Close"], m15["m5"]
        turn = q.iloc[-1] > q5.iloc[-1] and q5.iloc[-1] > q5.iloc[-2] and min(q5.iloc[-2] - q5.iloc[-3], q5.iloc[-3] - q5.iloc[-4]) <= 0
        lows = m15["Low"].tail(16).to_numpy()
        if not turn or len(lows) - 1 - int(np.argmin(lows)) < 2:
            return "wait", f"지지2 {s2:.2f} 도달. 15분봉이 돌아서면 매수"
        return "fire", f"급락 뒤 지지2 {s2:.2f}에서 15분봉이 돌아섬"

    def Copt():
        if float(h1["Low"].tail(14).min()) <= s1 * (1 + R["zone_up"]):
            return "off", "지지1 부근에 와서 옵션 A로 판단"
        if p > lv["tp_lo"] * 0.90:
            return "off", "익절 구간이 가까워 새로 살 자리가 아님"
        if trend_name(d1) == "하락 추세":
            return "wait", "일봉이 하락 추세라 지지1까지 기다림"
        if h1["rsi"].iloc[-1] >= 65:
            return "wait", "1시간 RSI가 과열. 눌림을 기다림"
        if not (c.iloc[-1] > a5.iloc[-1] and a5.iloc[-1] > a5.iloc[-2] and a5.iloc[-2] <= a5.iloc[-3]):
            return "wait", "1시간 5선이 위로 돌아서면 매수"
        return "fire", "지지1까지 안 내려오고 1시간 5선이 위로 돌아섬"

    names = (("A", "지지1 분할 매수", R["w_main"], A), ("B", "급락 뒤 지지2 매수", R["w_main"], B), ("C", "5선 전환 소액 매수", R["w_light"], Copt))
    return [dict(id=i, name=n, w=w, st=(r := fn())[0], why=r[1]) for i, n, w, fn in names]


def daily_trigger(p, lv, d1):
    """1시간봉이 없는 종목: 지지1 부근에서 일봉이 5일선을 회복"""
    R, s1 = C.RULE, lv["s1"]
    c, a5 = d1["Close"], d1["m5"]
    near = float(d1["Low"].tail(3).min()) <= s1 * (1 + R["zone_up"]) and s1 * (1 - R["zone_down"]) <= p <= s1 * (1 + R["chase"])
    turn = c.iloc[-1] > a5.iloc[-1] and a5.iloc[-1] > a5.iloc[-2]
    if near and turn:
        return dict(id="D", name="지지1 반등", st="fire", why=f"지지1 {s1:.2f} 부근에서 5일선을 회복함")
    if near:
        return dict(id="D", name="지지1 반등", st="wait", why="지지1 부근. 5일선 위로 올라서면 매수")
    return dict(id="D", name="지지1 반등", st="wait", why=f"지지1 {s1:.2f}까지 {_far(s1, p)} 남음" if p > s1 else f"지지1 {s1:.2f} 아래")


def trigger_stats(d):
    """점수 45~64점에서 '지지1 반등'이 나온 날과 안 나온 날의 20거래일 뒤 수익률 비교.
    신호가 있을 때 뚜렷이 나았던 종목(ok)에서만 소액 매수로 추천한다."""
    x = d[d.index >= pd.Timestamp("2014-01-01")]
    c, s, a = x["Close"].to_numpy(), x["score"].to_numpy(), x["m5"].to_numpy()
    fire, none = [], []
    for i in range(260, len(x) - 20):
        if not C.WAIT <= s[i] < C.BUY:
            continue
        r = c[i + 20] / c[i] - 1
        if c[i] > a[i] > a[i - 1]:            # 5일선 위이고 5일선이 오르는 날만 신호 후보
            w = x.iloc[i - 130:i + 1]
            if daily_trigger(c[i], levels(c[i], w), w)["st"] == "fire":
                fire.append(r)
                continue
        none.append(r)
    f, n = perf(pd.Series(fire, dtype=float)), perf(pd.Series(none, dtype=float))
    ok = bool(f and n and f["n"] >= 60 and f["win"] >= n["win"] + 3 and f["med"] > n["med"])
    return dict(fire=f, none=n, ok=ok)


# ══ 결론 ═══════════════════════════════════════════════════════════
def reasons(f, w, who="기초지수가"):
    """현재 켜진 조건과 점수"""
    out = []
    lab = dict(backw="VIX가 3개월 VIX보다 높음", calm="VIX가 20일 평균보다 15% 넘게 내려옴", spike="VIX가 20일 평균보다 20% 넘게 뜀",
               v30="VIX 30 이상", steep="VIX가 3개월 VIX보다 15% 넘게 낮음", trend=f"{who} 200일선 위", ma20up="20일선 상승 중",
               os="RSI 30 미만", ob="RSI 70 초과")
    for k, t in lab.items():
        if bool(f[k]):
            out.append([t, w[k]])
    if not bool(f["trend"]):
        out.append([f"{who} 200일선 아래", 0])
    if f["fear_n"]:
        out.append([f"극단 공포 지표 {int(f['fear_n'])}개", int(f["fear_n"] * w["fear"])])
    if f["greed_n"]:
        out.append([f"극단 과열 지표 {int(f['greed_n'])}개", int(f["greed_n"] * w["greed"])])
    v = float((f["wind"] - 1.5) * w["wind"])
    out.append([f"거시 3개 중 순풍 {int(f['wind'])}개", int(v)])
    return sorted(out, key=lambda x: -abs(x[1]))


def decide(score, opts, price, lv, rsi, m, kind, event_soon, edge=True):
    """점수와 매수 옵션을 합쳐 행동을 정한다"""
    R = C.RULE
    fired = [o for o in opts if o["st"] == "fire"]
    if score is None or np.isnan(score):
        act = "none"
    elif score >= C.BUY:
        act = "buy"
    elif score >= C.WAIT:
        act = "small" if any(o["id"] in "AB" or (o["id"] == "D" and edge) for o in fired) else "wait"
    else:
        act = "rest"
    weight, cuts = 0, []
    if act in ("buy", "small"):
        weight = R["w_main"] if act == "buy" else R["w_light"]
        if m["greed_n"] >= 2 and kind != "gold":
            weight *= 0.5
            cuts.append("시장 과열로 절반")
        if kind == "gold" and m["wind_gold"] <= 1:
            weight *= 2 / 3
            cuts.append("금·달러·금리 역풍으로 3분의 2")
        if event_soon:
            weight *= 0.5
            cuts.append(f"{event_soon} 앞두고 절반")
    tags = []
    if price >= lv["tp_lo"] and lv["tp_src"] == "box":
        tags.append("익절 구간")
    elif rsi is not None and rsi >= 70:
        tags.append("과매수")
    return act, int(5 * round(weight / 5)) if weight else 0, cuts, tags
