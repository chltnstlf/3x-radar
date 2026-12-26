#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
3X 레이더 갱신: 수집 → 계산 → site/data/*.json 저장
GitHub Actions가 장중 15분마다 실행한다. 직접 실행: python update.py
개발용: python update.py --raw <폴더> <폴더2>  (저장해 둔 원자료로 계산만)
"""
import csv
import json
import math
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import config as C
from radar import engine as E, fetch, ind, vix as V

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "site", "data")
LOG = os.path.join(ROOT, "log", "signals.csv")
NY, KST = ZoneInfo("America/New_York"), ZoneInfo("Asia/Seoul")
ACT = dict(buy="분할 매수", small="소액 매수", wait="눌림 대기", rest="쉬기", none="자료 부족")


# ── 저장 도우미 ─────────────────────────────────────────────────────
def num(x, d=None):
    if x is None:
        return None
    x = float(x)
    if math.isnan(x) or math.isinf(x):
        return None
    if d is not None:
        return round(x, d)
    return float(f"{x:.5g}")


def arr(s, d=None):
    return [num(v, d) for v in np.asarray(s, dtype=float)]


def conv(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return None if np.isnan(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    raise TypeError(type(o))


def save(name, obj):
    p = os.path.join(OUT, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"), default=conv, allow_nan=False)


def tid(k):
    return C.TICKERS[k].get("id", k)


# ── 차트 자료 ───────────────────────────────────────────────────────
def days(idx):
    return [d.strftime("%Y-%m-%d") for d in idx]


def chart_daily(d, n=760):
    x = d.tail(n)
    return dict(t=days(x.index), o=arr(x["Open"]), h=arr(x["High"]), l=arr(x["Low"]), c=arr(x["Close"]), v=arr(x["Volume"], 0),
                m5=arr(x["m5"]), m20=arr(x["m20"]), m60=arr(x["m60"]), m200=arr(x["m200"]), bu=arr(x["bu"]), bl=arr(x["bl"]),
                rsi=arr(x["rsi"], 1), fear=arr(x["fear"], 1), score=arr(x["score"], 0) if "score" in x else [None] * len(x),
                wd=arr(x["wind"], 0) if "wind" in x else None)


def weekly(d):
    g = d.groupby(d.index.to_period("W-FRI"))
    w = g.agg(Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"), Volume=("Volume", "sum"))
    w.index = pd.DatetimeIndex(g.apply(lambda x: x.index[-1]).to_numpy())
    for c in ("fear", "score", "wind"):
        if c in d:
            w[c] = d[c].reindex(w.index)
    return w


def mas(w):
    c = w["Close"]
    for n in (5, 20, 60, 200):
        w[f"m{n}"] = ind.sma(c, n)
    sd = c.rolling(20).std(ddof=0)
    w["bu"], w["bl"], w["rsi"] = w["m20"] + 2 * sd, w["m20"] - 2 * sd, ind.rsi(c)
    return w


MK = ("vix", "vix3", "vxn", "gvz", "fg")
ST = tuple("s_" + k for k in C.SENT)


def market_cols(m):
    out = {k: arr(m[k], 1 if k == "fg" else 2) for k in MK}
    out["st"] = {k[2:]: [None if np.isnan(v) else int(v) for v in m[k].astype(float)] for k in ST}
    return out


def chart_intraday(bars, vix_bars, d, m, minutes):
    """1시간봉·15분봉. 점수와 심리지표는 그날 알 수 있던 값(전날 종가 기준)을 쓴다"""
    x = mas(bars.copy())
    x["fear"], _ = E.fear_index(x, vix_bars.reindex(x.index, method="ffill") if vix_bars is not None else pd.Series(np.nan, index=x.index))
    x = x.tail(420 if minutes == 60 else 520)
    day = pd.DatetimeIndex(x.index.tz_localize(None).normalize())
    prev = E.align_df(m, d.index).shift(1).reindex(day, method="ffill")
    sc, wd = (d[k].shift(1).reindex(day, method="ffill") for k in ("score", "wind"))
    t = [int(v.timestamp()) for v in x.index]
    v = vix_bars.reindex(x.index, method="ffill") if vix_bars is not None else prev["vix"].set_axis(x.index)
    prev = prev.set_axis(x.index)
    col = market_cols(prev)
    col["vix"] = arr(v, 2)
    return dict(t=t, o=arr(x["Open"]), h=arr(x["High"]), l=arr(x["Low"]), c=arr(x["Close"]), v=arr(x["Volume"], 0),
                m5=arr(x["m5"]), m20=arr(x["m20"]), m60=arr(x["m60"]), m200=arr(x["m200"]), bu=arr(x["bu"]), bl=arr(x["bl"]),
                rsi=arr(x["rsi"], 1), fear=arr(x["fear"], 1), score=arr(sc, 0), wd=arr(wd, 0), mk=col)


# ── 화면에 쓰는 문장·숫자 ──────────────────────────────────────────────
def gauge(v, cut, low_is_fear, ends):
    """값을 공포(0)~과열(100) 눈금 위치로. 다섯 구간의 폭을 같게 둔다"""
    pts = [ends[0], cut[0], cut[1], cut[2], cut[3], ends[1]]
    if not low_is_fear:
        v, pts = -v, [-p for p in pts]
    return round(float(np.interp(v, pts, [0, 20, 40, 60, 80, 100])), 1)


def sentiment(m, aaii, cnn):
    r, S = m.iloc[-1], C.SENT
    last = lambda s: str(s.dropna().index[-1].date()) if s.notna().any() else None
    st = {k: None if np.isnan(r["s_" + k]) else int(r["s_" + k]) for k in S}

    def item(k, name, val, pos, rule, date, col, d=1):
        if st[k] is None:
            return dict(id=k, name=name, val="–", st=0, pos=50, rule="이번에는 자료를 받지 못했습니다", date=None, spark=[])
        return dict(id=k, name=name, val=val, st=st[k], pos=round(float(pos), 1), rule=rule, date=date, spark=arr(m[col].tail(90), d))
    g = lambda col, k, low, ends: gauge(r[col], S[k]["cut"], low, ends)
    aa = 50 + (r["bull"] - r["bear"]) * 0.8
    aa = {None: 50, -2: min(aa, 18), -1: min(max(aa, 21), 39), 0: min(max(aa, 41), 59), 1: min(max(aa, 61), 79), 2: max(aa, 82)}[st["aaii"]]
    return [
        item("fg", "CNN 공포탐욕", f"{r['fg']:.0f}", g("fg", "fg", True, (0, 100)), "25 이하 극단 공포, 75 이상 극단 과열", last(cnn["fg"]), "fg"),
        item("pc", "풋콜 비율", f"{r['pc']:.2f}", g("pcp", "pc", False, (100, 0)),
             f"최근 1년 중 아래에서 {r['pcp']:.0f}% 자리. 상위 20% 극단 공포, 하위 20% 극단 과열", last(cnn["pc"]), "pc", 3),
        item("vix", "VIX", f"{r['vix']:.1f}", g("vix", "vix", False, (45, 9)), "25 이상 극단 공포, 13 이하 극단 과열", last(m["vix"]), "vix", 2),
        item("vxn", "VXN 나스닥", f"{r['vxn']:.1f}", g("vxn", "vxn", False, (50, 11)), "30 이상 극단 공포, 16 이하 극단 과열", last(m["vxn"]), "vxn", 2),
        item("aaii", "AAII 개인심리", f"비관 {r['bear']:.0f}%", aa,
             f"낙관 {r['bull']:.1f}%, 비관 {r['bear']:.1f}%. 비관 45% 이상 극단 공포, 낙관 50% 이상 극단 과열", last(aaii["bear"]), "bear"),
        item("rsi", "S&P500 RSI", f"{r['rsi']:.0f}", g("rsi", "rsi", True, (10, 90)), "35 이하 극단 공포, 70 이상 극단 과열", last(m["rsi"]), "rsi"),
    ]


def macro(m):
    r = m.iloc[-1]
    spec = [
        ("tnx", "미국 10년 금리", "{:.2f}%", "diff", "w_rate", None), ("real10", "10년 실질금리", "{:.2f}%", "diff", None, "w_real"),
        ("dxy", "달러지수", "{:.1f}", "pct", "w_dollar", "w_dollar"), ("credit", "하이일드/투자등급 비율", "{:.3f}", "pct", "w_credit", None),
        ("hy", "하이일드 스프레드", "{:.2f}%p", "diff", None, None), ("curve", "장단기 금리차 10-2년", "{:.2f}%p", "diff", None, None),
        ("gold", "금", "${:,.0f}", "pct", None, "w_gold"), ("wti", "WTI 유가", "${:.1f}", "pct", None, None),
        ("krw", "달러/원", "{:,.0f}원", "pct", None, None), ("btc", "비트코인", "${:,.0f}", "pct", None, None), ("move", "채권 변동성 MOVE", "{:.0f}", "pct", None, None),
    ]
    out = []
    for k, name, f, how, g, au in spec:
        s = m[k].dropna()
        if len(s) < 25:
            continue
        a, b = float(s.iloc[-1]), float(s.iloc[-21])
        ch = a - b if how == "diff" else (a / b - 1) * 100
        out.append(dict(id=k, name=name, val=f.format(a), chg=round(ch, 2), unit="%p" if how == "diff" else "%",
                        growth=None if g is None else bool(r[g]), gold=None if au is None else bool(r[au]), spark=arr(s.tail(60))))
    return out


def events(now):
    out = []
    for s, name in C.EVENTS:
        t = datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=NY)
        if now < t < now + timedelta(days=75):
            k = t.astimezone(KST)
            out.append(dict(t=t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:00Z"), name=name,
                            kst=f"{k.month}월 {k.day}일 ({'월화수목금토일'[k.weekday()]}) {k:%H:%M}", h=round((t - now).total_seconds() / 3600, 1)))
    return out[:8]


def headline(core, st):
    by = {}
    for c in core:
        by.setdefault(c["act"], []).append(c["id"])
    j = lambda x: "·".join(x)
    if by.get("buy"):
        t = f"{j(by['buy'])} 분할 매수 구간"
    elif by.get("small"):
        t = f"{j(by['small'])} 소액 매수 신호"
    elif len(by.get("rest", [])) == len(core):
        t = "지금은 세 종목 모두 쉬는 자리"
    elif by.get("rest"):
        t = f"{j(by.get('wait', []))}만 눌림 대기, {j(by['rest'])} 쉬기"
    else:
        t = "세 종목 모두 눌림을 기다리는 자리"
    return dict(title=t, sub=st["text"])


def sources(m15, cb, cn, aa, fr):
    """화면의 연동 상태에 쓰는 시각과 날짜. 시세는 마지막 체결 시각, 나머지는 자료의 기준일"""
    iso = lambda k: datetime.fromtimestamp(fetch.QUOTE[k], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if fetch.QUOTE.get(k) else None
    day = lambda s: str(s.dropna().index[-1].date()) if s is not None and s.notna().any() else None
    fd = [d for d in (day(v) for v in fr.values()) if d]
    return dict(quote=iso(C.CORE[0]), vix=iso("^VIX"), cboe=day(cb["VIX"]["Close"]) if "VIX" in cb else None,
                cnn=day(cn["fg"]), aaii=day(aa["bear"]), fred=max(fd) if fd else None)


def schedule():
    """예약 시각은 GitHub 설정 파일에만 적고 여기서 읽는다"""
    try:
        with open(os.path.join(ROOT, ".github", "workflows", "update.yml"), encoding="utf-8") as f:
            return re.findall(r"cron:\s*'([^']+)'", f.read())
    except OSError:
        return []


# ── 실제 추천 기록 ───────────────────────────────────────────────────
FIELDS = ["date", "id", "close", "score", "act", "s1", "s2", "tp_lo", "tp_hi", "stop"]


def write_log(rows, asof):
    old = []
    if os.path.exists(LOG):
        with open(LOG, encoding="utf-8") as f:
            old = list(csv.DictReader(f))
    if any(r["date"] == asof for r in old):
        return old
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    old += rows
    with open(LOG, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(old)
    return old


def read_log(frames):
    if not os.path.exists(LOG):
        return []
    out = []
    with open(LOG, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = frames.get(r["id"])
            if d is None or pd.Timestamp(r["date"]) not in d.index:
                continue
            i, c = d.index.get_loc(pd.Timestamp(r["date"])), d["Close"]
            g = lambda n: num((c.iloc[i + n] / c.iloc[i] - 1) * 100, 1) if i + n < len(c) else None
            out.append(dict(date=r["date"], id=r["id"], close=num(r["close"]), score=int(float(r["score"])), act=r["act"],
                            d5=g(5), d20=g(20), now=num((c.iloc[-1] / c.iloc[i] - 1) * 100, 1)))
    return out[::-1][:300]


# ══ 실행 ═══════════════════════════════════════════════════════════
def collect(argv):
    if "--raw" in argv:
        i = argv.index("--raw")
        d, m15, cb, cn, aa, fr = fetch.from_disk(argv[i + 1], argv[i + 2])
        if "FNGS" not in d:
            d["FNGS"] = d["QQQ"]
        return d, m15, cb, cn, aa, fr, []
    notes = []
    need = sorted({x for k, v in C.TICKERS.items() for x in (k, v.get("base", k))} | {
        "SPY", "HYG", "LQD", "^VIX", "^VIX9D", "^VIX3M", "^VIX6M", "^VVIX", "^VXN", "^GVZ", "^MOVE", "^TNX", "DX-Y.NYB", "GC=F", "CL=F", "KRW=X", "BTC-USD"})
    daily = fetch.yahoo_daily(need)
    miss = [k for k in {"SPY", "^VIX", "HYG", "LQD", *C.CORE, *(C.TICKERS[k]["base"] for k in C.CORE)} if k not in daily]
    if miss:
        raise SystemExit(f"핵심 시세 누락 {miss}. 기존 화면을 그대로 둡니다.")
    notes += [tid(k) for k in C.TICKERS if k not in daily]
    m15 = fetch.yahoo_15m([*C.CORE, "^VIX"])
    cb = fetch.cboe()                         # 빠진 지수는 야후 값으로 대신함
    cn, aa, fr = fetch.side_sources(notes)
    return daily, m15, cb, cn, aa, fr, notes


def main(argv):
    now = datetime.now(NY)
    daily, m15, cb, cn, aa, fr, notes = collect(argv)
    m = E.market(daily, cb, cn, aa, fr)
    asof = m.index[-1]
    newest = max((x.index[-1] for x in m15.values()), default=None)     # 조기 폐장일과 휴장일을 15분봉으로 확인
    is_open = newest is not None and now.date() == asof.date() and (9, 30) <= (now.hour, now.minute) < (16, 15) \
        and now - newest < timedelta(minutes=45)
    for k in C.TICKERS:
        if k in daily and daily[k].index[-1] < asof:
            notes.append(f"{tid(k)} {daily[k].index[-1]:%m/%d}까지")
    st = V.state(m)
    ev = events(now)
    soon = next((e["name"] for e in ev if e["h"] <= 24), None)
    r = m.iloc[-1]
    vix15 = m15["^VIX"]["Close"] if "^VIX" in m15 else None

    rows, frames, feats, stats, logs = [], {}, {}, {}, []
    use = {k: t for k, t in C.TICKERS.items() if k in daily and t.get("base", k) in daily}
    for k, t in use.items():
        frames[tid(k)], feats[tid(k)] = E.frame(daily[k], daily[t.get("base", k)]["Close"], m, t.get("kind", "growth"), t.get("vol", "VIX").lower())
    with ProcessPoolExecutor() as ex:         # 32종목 × 12년치라 나눠서 계산
        trig = dict(zip(frames, ex.map(E.trigger_stats, frames.values())))
    for k, t in use.items():
        base, kind, i = t.get("base", k), t.get("kind", "growth"), tid(k)
        d, f = frames[i], feats[i]
        core = k in C.CORE
        price, prev_c = float(d["Close"].iloc[-1]), float(d["Close"].iloc[-2])
        h1 = q = None
        if core and k in m15 and len(m15[k]) > 300:
            q = E.add_intraday(E.completed(m15[k], 15, now))
            h1 = E.add_intraday(E.completed(E.to_hourly(m15[k]), 60, now))
        lv = E.levels(price, d, h1)
        opts = E.options(price, lv, d, h1, q) if h1 is not None else [E.daily_trigger(price, lv, d)]
        score, rs = float(d["score"].iloc[-1]), float(d["rsi"].iloc[-1])
        act, w, cuts, tags = E.decide(score, opts, price, lv, rs, r, kind, soon, trig[i]["ok"])
        sc = E.score_stats(d)
        stats[i] = sc
        band = "buy" if score >= C.BUY else "wait" if score >= C.WAIT else "rest"
        rv = float(ind.realized_vol(d["Close"], 20).iloc[-1])
        iv = r[t["iv"].lower()] if t.get("iv") and not np.isnan(r[t["iv"].lower()]) else None
        rng = iv * t.get("lev", 1) / math.sqrt(252) if iv else rv / math.sqrt(252)
        lvo = {a: (b if isinstance(b, str) else num(b)) for a, b in lv.items()}
        row = dict(id=i, name=t["name"], g=t["group"], price=num(price), chg=num((price / prev_c - 1) * 100, 2), score=None if np.isnan(score) else int(score),
                   act=act, tags=tags, rsi=num(rs, 0), fear=num(d["fear"].iloc[-1], 0), trend=E.trend_name(d), near=num((lv["s1"] / price - 1) * 100, 1),
                   fire=[o["id"] for o in opts if o["st"] == "fire"], live=t.get("live"), lx=t.get("live_x", 1),
                   lb=num(daily[base]["Close"].iloc[-1] if t.get("live_x", 1) != 1 else price), core=core, intra=h1 is not None,
                   lv=lvo, rng=num(rng, 1), trig=trig[i], w=w, cuts=cuts, why=E.reasons(f.iloc[-1], C.W, "주가가" if base == k else f"{base}가"), opts=opts,
                   parts={a: int(d["p_" + a].iloc[-1]) for a in ("vix", "sent", "trend", "osc", "wind")},
                   past=None if not sc else dict(band=band, d20=sc["bands"][band]["d20"], all=sc["all"]["d20"]),
                   hi=num((price / float(d["High"].tail(252).max()) - 1) * 100, 0))
        rows.append(row)
        save(f"t/{i}.d.json", chart_daily(d))
        wk = mas(weekly(d)).tail(520)
        save(f"t/{i}.w.json", chart_daily(wk, 520))
        if h1 is not None:
            save(f"t/{i}.h.json", chart_intraday(E.to_hourly(m15[k]), None if vix15 is None else vix15.resample("60min", offset="30min").last().dropna(), d, m, 60))
            save(f"t/{i}.m.json", chart_intraday(m15[k], vix15, d, m, 15))
        if core or act in ("buy", "small"):
            logs.append(dict(date=str(d.index[-1].date()), id=i, close=num(price), score=row["score"], act=act,
                             **{a: num(lv[a]) for a in ("s1", "s2", "tp_lo", "tp_hi", "stop")}))

    # VIX도 종목처럼 차트로 볼 수 있게
    vx = mas(E.vix_ohlc(daily, cb).copy())
    vx["fear"] = 100 - ind.pct_rank(vx["Close"], 252)
    save("t/VIX.d.json", chart_daily(vx))
    save("t/VIX.w.json", chart_daily(mas(weekly(vx)).tail(520), 520))
    save("mkt.d.json", dict(t=days(m.tail(780).index), **market_cols(m.tail(780))))
    wm = m.groupby(m.index.to_period("W-FRI")).tail(1).tail(530)
    save("mkt.w.json", dict(t=days(wm.index), **market_cols(wm)))

    cards = [x for x in rows if x["core"]]
    order = dict(buy=0, small=1, wait=2, rest=3, none=4)
    rank = sorted(rows, key=lambda x: (order[x["act"]], -(x["score"] or 0), abs(x["near"] or 99)))
    core_f = {i: frames[i] for i in (tid(k) for k in C.CORE)}
    core_x = {i: feats[i] for i in core_f}
    save("home.json", dict(updated=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), asof=str(asof.date()), open=bool(is_open), notes=notes,
                           src=sources(m15, cb, cn, aa, fr), cron=schedule(), cal=dict(off=C.HOLIDAYS, half=C.HALF_DAYS),
                           head=headline(cards, st), vix=st, sent=sentiment(m, aa, cn), fear_n=int(r["fear_n"]), greed_n=int(r["greed_n"]),
                           cnn=dict(now=num(cn["now"], 0), week=num(cn["week"], 0), month=num(cn["month"], 0), parts=cn["parts"]),
                           macro=macro(m), core=cards, rank=rank, events=ev, rule=dict(buy=C.BUY, wait=C.WAIT, base=C.SCORE_BASE, stop=C.RULE["stop"]), act=ACT))
    save("vix.json", dict(state=st, curve=V.curve(m), over40=V.over40(m), zones=V.zone_table(m, core_f), conds=V.cond_table(m, core_f, core_x),
                          path=V.spike_path(m, {**{k: v["Close"] for k, v in core_f.items()}, "SPY": daily["SPY"]["Close"]})))
    if "--raw" not in argv or "--log" in argv:
        closed = now.date() > asof.date() or (now.hour, now.minute) >= (16, 15)
        if closed:
            write_log(logs, str(asof.date()))
    save("stats.json", dict(stats=stats, log=read_log(frames), base=C.SCORE_BASE, w=C.W, buy=C.BUY, wait=C.WAIT))
    print(f"완료 {asof.date()} · {'장중' if is_open else '마감'} · 종목 {len(rows)}개 · 누락 {notes or '없음'}")
    print(headline(cards, st)["title"], "|", " ".join(f"{x['id']} {x['score']}" for x in cards))


if __name__ == "__main__":
    main(sys.argv[1:])
