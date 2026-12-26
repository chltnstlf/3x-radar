# -*- coding: utf-8 -*-
"""VIX 분석: 지금 상태, 구간별·구조별 이후 수익률, 급등 뒤 경로, 기간 구조"""
import numpy as np
import pandas as pd

import config as C
from . import ind
from .engine import START, episodes, fwd, perf

ZONES = [(0, 13, "13 미만"), (13, 15, "13~15"), (15, 20, "15~20"), (20, 25, "20~25"), (25, 30, "25~30"), (30, 40, "30~40"), (40, 999, "40 이상")]


def zone_name(v):
    """심리지표 가이드북 구간"""
    return "안도" if v < 15 else "평온" if v < 20 else "경계" if v < 30 else "공포" if v < 40 else "패닉"


def zone_table(m, frames):
    rows = []
    for lo, hi, name in ZONES:
        r = dict(name=name, on=bool(lo <= m["vix"].iloc[-1] < hi))
        for k, d in frames.items():
            x = d[d.index >= START]
            v = m["vix"].reindex(x.index)
            r[k] = perf(fwd(x["Close"], 20)[(v >= lo) & (v < hi)])
        rows.append(r)
    return rows


def cond_table(m, frames, feats):
    """조건 하나하나가 켜졌을 때 종목별 20거래일 뒤 수익률"""
    def col(k):
        return lambda d, f: f[k].astype(bool)

    def mk(fn):
        return lambda d, f: fn(m.reindex(d.index)).fillna(False).astype(bool)
    L = [
        ("VIX", "VIX가 3개월 VIX보다 높음 (백워데이션)", col("backw"), "backw"),
        ("VIX", "VIX가 20일 평균보다 20% 넘게 뜀", col("spike"), "spike"),
        ("VIX", "VIX가 20일 평균보다 15% 넘게 내려옴", col("calm"), "calm"),
        ("VIX", "VIX 30 이상", col("v30"), "v30"),
        ("VIX", "VIX가 3개월 VIX보다 15% 넘게 낮음", col("steep"), "steep"),
        ("심리", "CNN 공포탐욕 25 이하", mk(lambda x: x["s_fg"] == -2), "fear"),
        ("심리", "CNN 공포탐욕 25~45 (어중간한 공포)", mk(lambda x: x["s_fg"] == -1), None),
        ("심리", "CNN 공포탐욕 75 이상", mk(lambda x: x["s_fg"] == 2), "greed"),
        ("심리", "풋콜 비율이 1년 상위 20%", mk(lambda x: x["s_pc"] == -2), "fear"),
        ("심리", "풋콜 비율이 1년 하위 20%", mk(lambda x: x["s_pc"] == 2), "greed"),
        ("심리", "AAII 비관 45% 이상", mk(lambda x: x["s_aaii"] == -2), "fear"),
        ("심리", "AAII 낙관 50% 이상", mk(lambda x: x["s_aaii"] == 2), "greed"),
        ("심리", "VXN 30 이상", mk(lambda x: x["s_vxn"] == -2), "fear"),
        ("심리", "S&P500 RSI 35 이하", mk(lambda x: x["s_rsi"] == -2), "fear"),
        ("심리", "S&P500 RSI 70 이상", mk(lambda x: x["s_rsi"] == 2), "greed"),
        ("심리", "극단 공포 지표 3개 이상", mk(lambda x: x["fear_n"] >= 3), None),
        ("종목", "기초지수가 200일선 위", col("trend"), "trend"),
        ("종목", "20일선이 오르는 중", col("ma20up"), "ma20up"),
        ("종목", "RSI 30 미만", col("os"), "os"),
        ("종목", "RSI 70 초과", col("ob"), "ob"),
        ("거시", "순풍 3개 모두", lambda d, f: f["wind"] >= 3, 1.5),
        ("거시", "순풍 없음", lambda d, f: f["wind"] <= 0, -1.5),
    ]
    rows = []
    for grp, name, fn, key in L:
        r = dict(g=grp, name=name, w=int(key * C.W["wind"]) if isinstance(key, float) else C.W.get(key, 0))
        on = []
        for k, d in frames.items():
            mask = fn(d, feats[k])
            x = d.index >= START
            r[k] = perf(fwd(d["Close"], 20)[mask & x])
            on.append(bool(mask.iloc[-1]))
        r["on"] = [k for k, o in zip(frames, on) if o]
        rows.append(r)
    return rows


def spike_path(m, prices, before=10, after=60):
    """VIX가 20일 평균의 120%를 처음 넘은 날(직전 15거래일 없었음)을 0일로 놓은 수익률 경로"""
    v = m[m.index >= START]
    ev = [e[0] for e in episodes(v["spike"], gap=15)]
    days = [v.index[i] for i in ev]
    out = dict(before=before, after=after, last=[str(d.date()) for d in days[-6:]], count=len(days), series={})
    for k, c in prices.items():
        P = []
        for t in days:
            if t in c.index:
                i = c.index.get_loc(t)
                if i >= before and i + after < len(c):
                    P.append(c.iloc[i - before:i + after + 1].to_numpy() / c.iloc[i] - 1)
        if len(P) < 8:
            continue
        P = np.array(P) * 100
        q = np.percentile(P, [25, 50, 75], axis=0).round(2)
        out["series"][k] = dict(n=len(P), q1=q[0].tolist(), med=q[1].tolist(), q3=q[2].tolist(),
                                win20=int(round((P[:, before + 20] > 0).mean() * 100)), win60=int(round((P[:, -1] > 0).mean() * 100)))
    return out


def over40(m):
    """VIX 40 이상이었던 날이 몇 해에 몰려 있는지"""
    v = m.loc[m.index >= START, "vix"]
    y = v[v >= 40].groupby(v[v >= 40].index.year).size().sort_values(ascending=False)
    return f"VIX 40 이상은 {int(y.sum())}일뿐이고 그중 {int(y.iloc[0])}일이 {y.index[0]}년입니다." if len(y) else ""


def curve(m):
    """기간별 VIX: 오늘, 1주 전, 1개월 전"""
    def pt(i):
        r = m.iloc[i]
        return dict(date=str(m.index[i].date()), v=[round(float(r[k]), 2) for k in ("vix9", "vix", "vix3", "vix6")])
    return [pt(-1), pt(-6), pt(-22)]


def state(m):
    r, p = m.iloc[-1], m.iloc[-2]
    v = float(r["vix"])
    chips = []
    if r["backw"]:
        chips.append("백워데이션")
    if r["spike"]:
        chips.append("급등 중")
    if r["calm"]:
        chips.append("급히 진정")
    if r["steep"]:
        chips.append("과도한 안심")
    gap = (r["gap"] - 1) * 100
    s1 = f"VIX {v:.1f}, 20일 평균 {r['vma']:.1f}보다 {abs(gap):.0f}% {'높습니다' if gap >= 0 else '낮습니다'}."
    if r["backw"]:
        s2 = f"단기 불안이 3개월 VIX {r['vix3']:.1f}를 넘었습니다. 과거에는 이때 나눠 산 쪽이 유리했고 손실 폭도 컸습니다."
    elif r["spike"]:
        s2 = "변동성이 막 뛰는 중입니다. 한 번에 사지 말고 나눠 살 준비를 하는 구간입니다."
    elif r["calm"] and r["steep"]:
        s2 = f"공포가 빠르게 풀렸고, 3개월 VIX {r['vix3']:.1f}보다 한참 낮아 시장이 안심한 상태입니다."
    elif r["calm"]:
        s2 = "공포가 빠르게 풀리는 중입니다. 과거에는 이 뒤 한 달 수익률이 좋았습니다."
    elif r["steep"]:
        s2 = f"3개월 VIX {r['vix3']:.1f}보다 한참 낮아 시장이 안심한 상태입니다. 새로 살 이점은 작습니다."
    elif gap > 0:
        s2 = "평균보다 높아 불안이 조금씩 쌓이는 상태입니다."
    else:
        s2 = "특별한 신호가 없는 평소 상태입니다."
    return dict(v=round(v, 2), chg=round((v / float(p["vix"]) - 1) * 100, 2), zone=zone_name(v), chips=chips, text=[s1, s2],
                ma20=round(float(r["vma"]), 2), gap=round(float(gap), 1), term=round(float(r["term"]), 3),
                p1=round(float(r["vix_p1"])), w1=round(float(m["vix"].iloc[-6]), 2), m1=round(float(m["vix"].iloc[-22]), 2),
                vix9=round(float(r["vix9"]), 2), vix3=round(float(r["vix3"]), 2), vix6=round(float(r["vix6"]), 2),
                vvix=round(float(r["vvix"]), 1), vxn=round(float(r["vxn"]), 2), gvz=round(float(r["gvz"]), 2),
                vxsmh=None if np.isnan(r["vxsmh"]) else round(float(r["vxsmh"]), 2))
