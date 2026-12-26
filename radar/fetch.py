# -*- coding: utf-8 -*-
"""데이터 수집. 출처: Yahoo Finance, CBOE, CNN, AAII, FRED (모두 키 없이 접근)"""
import io
import json
import os
import pickle
import re
import time
from datetime import datetime
from html import unescape

import numpy as np
import pandas as pd
import requests

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/json,text/csv,*/*",
    "Accept-Language": "en-US,en;q=0.9",
}
COLS = ["Open", "High", "Low", "Close", "Volume"]
NY = "America/New_York"

CBOE = ["VIX", "VIX9D", "VIX3M", "VIX6M", "VVIX", "VXN", "GVZ", "VXSMH"]
FRED = {"hy": "BAMLH0A0HYM2", "real10": "DFII10", "curve": "T10Y2Y"}
CNN_PARTS = {
    "market_momentum_sp500": "모멘텀", "stock_price_strength": "신고가·신저가", "stock_price_breadth": "거래량 확산",
    "put_call_options": "풋콜", "market_volatility_vix": "변동성", "junk_bond_demand": "정크본드", "safe_haven_demand": "안전자산",
}


def _get(url, tries=3, timeout=30, **kw):
    err = None
    for i in range(tries):
        try:
            r = requests.get(url, timeout=timeout, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            err = e
            time.sleep(2 * (i + 1))
    raise err


def _clean(df):
    df = df[COLS].dropna(subset=["Close"]).copy()
    df = df[df["Close"] > 0]
    for c in ("Open", "High", "Low"):
        df[c] = df[c].where(df[c] > 0, df["Close"])
    df["High"] = df[["Open", "High", "Close"]].max(axis=1)
    df["Low"] = df[["Open", "Low", "Close"]].min(axis=1)
    df["Volume"] = df["Volume"].fillna(0)
    return df[~df.index.duplicated(keep="last")].sort_index()


# ── Yahoo ──────────────────────────────────────────────────────────
def yahoo_daily(symbols):
    """일봉 전체 기간. 빠진 종목은 한 번 더 개별 요청한다."""
    import yfinance as yf
    out = {}
    raw = yf.download(symbols, period="max", interval="1d", auto_adjust=False, group_by="ticker", threads=6, progress=False)
    for s in symbols:
        try:
            d = _clean(raw[s])
            if len(d) > 60:
                out[s] = d
        except KeyError:
            pass
    for s in [s for s in symbols if s not in out]:
        try:
            time.sleep(1)
            d = _clean(yf.Ticker(s).history(period="max", interval="1d", auto_adjust=False, actions=False))
            if len(d) > 60:
                out[s] = d
        except Exception as e:
            print(f"[yahoo] {s} 실패: {e}")
    for d in out.values():
        if d.index.tz is not None:
            d.index = d.index.tz_localize(None)
        d.index = d.index.normalize()
    return out


QUOTE = {}      # 종목별 마지막 체결 시각(UTC 초). 화면의 지연 표시에 쓴다


def _quote_time(tk):
    """야후가 알려주는 마지막 체결 시각. 형식이 바뀌어도 시세 수집은 계속한다"""
    try:
        v = tk.history_metadata.get("regularMarketTime")
        return int(v.timestamp()) if hasattr(v, "timestamp") else int(v)
    except Exception:
        return None


def yahoo_15m(symbols):
    import yfinance as yf
    out = {}
    for s in symbols:
        for i in range(3):
            try:
                tk = yf.Ticker(s)
                d = tk.history(period="60d", interval="15m", prepost=False, auto_adjust=False, actions=False)
                if len(d):
                    QUOTE[s] = _quote_time(tk)
                    d = _clean(d)
                    d.index = d.index.tz_convert(NY)
                    out[s] = d
                    break
            except Exception as e:
                print(f"[yahoo 15m] {s} {i + 1}회 실패: {e}")
            time.sleep(2)
    return out


# ── CBOE 공식 변동성지수 ──────────────────────────────────────────────
def parse_cboe(text):
    d = pd.read_csv(io.StringIO(text))
    d.columns = [c.strip().upper() for c in d.columns]
    d.index = pd.to_datetime(d.pop("DATE"), format="%m/%d/%Y")
    if "CLOSE" not in d:
        c = d.iloc[:, 0].astype(float)
        d = pd.DataFrame({"OPEN": c, "HIGH": c, "LOW": c, "CLOSE": c})
    d = d.rename(columns=str.title).astype(float)
    d["Volume"] = 0.0
    return _clean(d)


def cboe():
    out = {}
    for n in CBOE:
        try:
            out[n] = parse_cboe(_get(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{n}_History.csv", headers=UA).text)
        except Exception as e:
            print(f"[cboe] {n} 실패: {e}")
    return out


# ── CNN 공포탐욕 ─────────────────────────────────────────────────────
def parse_cnn(j):
    def ser(k):
        s = pd.Series({pd.Timestamp(p["x"], unit="ms").normalize(): p["y"] for p in j[k]["data"] if p.get("y") is not None})
        return s[~s.index.duplicated(keep="last")].sort_index().astype(float)
    fg = j["fear_and_greed"]
    parts = [dict(name=n, score=round(float(j[k]["score"]), 1)) for k, n in CNN_PARTS.items() if j.get(k, {}).get("score") is not None]
    return dict(fg=ser("fear_and_greed_historical"), pc=ser("put_call_options"), now=float(fg["score"]),
                week=fg.get("previous_1_week"), month=fg.get("previous_1_month"), parts=parts)


def cnn():
    h = {**UA, "Referer": "https://edition.cnn.com/", "Origin": "https://edition.cnn.com"}
    return parse_cnn(_get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata/2020-09-19", headers=h).json())


# ── AAII 주간 설문 ────────────────────────────────────────────────────
def parse_aaii_xls(content):
    x = pd.read_excel(io.BytesIO(content), header=None).iloc[:, :4]
    x.columns = ["d", "bull", "neu", "bear"]
    num = x[["bull", "neu", "bear"]].apply(pd.to_numeric, errors="coerce")
    ok = x["d"].map(lambda v: isinstance(v, (datetime, pd.Timestamp))) & num.notna().all(axis=1)
    out = num[ok] * 100
    out.index = pd.to_datetime(x.loc[ok, "d"])
    return out[~out.index.duplicated(keep="last")].sort_index()


def parse_aaii_html(text, today=None):
    """결과 표의 'Dec 23 | 41.5% | 25.4% | 33.2%' 줄. 수요일 마감, 목요일 발표라 하루 더해 저장한다."""
    today = pd.Timestamp(today or datetime.now().date())
    s = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
    s = unescape(re.sub(r"\s*\|[\s|]*", "|", re.sub(r"<[^>]+>", "|", s)))
    rows, year, last = [], today.year, None
    for m, d, a, b, c in re.findall(r"\|([A-Z][a-z]{2}) (\d{1,2})\|([\d.]+)%\|([\d.]+)%\|([\d.]+)%", s):
        t = pd.Timestamp(datetime.strptime(f"{m} {d} {year}", "%b %d %Y"))
        while t > (last or today + pd.Timedelta(days=2)):
            year -= 1
            t = pd.Timestamp(datetime.strptime(f"{m} {d} {year}", "%b %d %Y"))
        last = t
        v = [float(a), float(b), float(c)]
        if 98 <= sum(v) <= 102:
            rows.append((t + pd.Timedelta(days=1), *v))
    if not rows:
        raise ValueError("AAII 표를 찾지 못함")
    return pd.DataFrame(rows, columns=["d", "bull", "neu", "bear"]).set_index("d").sort_index()


def aaii():
    parts = []
    try:
        parts.append(parse_aaii_xls(_get("https://www.aaii.com/files/surveys/sentiment.xls", headers=UA).content))
    except Exception as e:
        print(f"[aaii] 엑셀 실패: {e}")
    try:
        parts.append(parse_aaii_html(_get("https://www.aaii.com/sentimentsurvey/sent_results", headers=UA).text))
    except Exception as e:
        print(f"[aaii] 웹페이지 실패: {e}")
    if not parts:
        raise RuntimeError("AAII 수집 실패")
    out = pd.concat(parts)
    return out[~out.index.duplicated(keep="last")].sort_index()


# ── FRED ───────────────────────────────────────────────────────────
def parse_fred(text):
    d = pd.read_csv(io.StringIO(text), index_col=0, parse_dates=True).iloc[:, 0]
    return pd.to_numeric(d, errors="coerce").dropna()


def fred():
    """브라우저처럼 보이는 User-Agent는 막히므로 기본값으로 요청한다."""
    out = {}
    for k, sid in FRED.items():
        try:
            out[k] = parse_fred(_get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", tries=2, timeout=20).text)
        except Exception as e:
            print(f"[fred] {sid} 실패: {e}")
    return out


# ── 자주 바뀌지 않는 자료는 몇 시간 재사용하고, 수집에 실패하면 직전 값을 쓴다 ─────────
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "slow.pkl")
EMPTY = dict(
    CNN=dict(fg=pd.Series(dtype=float, index=pd.DatetimeIndex([])), pc=pd.Series(dtype=float, index=pd.DatetimeIndex([])), now=None, week=None, month=None, parts=[]),
    AAII=pd.DataFrame({k: pd.Series(dtype=float) for k in ("bull", "neu", "bear")}, index=pd.DatetimeIndex([])),
    FRED={})


def side_sources(notes, hours=3):
    """CNN은 매번, AAII·FRED는 3시간마다 새로 받는다"""
    try:
        with open(CACHE, "rb") as f:
            old = pickle.load(f)
    except Exception:
        old = {}
    out = {"at": old.get("at", 0)}
    slow = time.time() - out["at"] > hours * 3600
    for name, fn, due in (("CNN", cnn, True), ("AAII", aaii, slow), ("FRED", fred, slow)):
        have = old.get(name)
        if due or have is None:
            try:
                got = fn()
                if name == "FRED":          # 일부만 받았으면 나머지는 직전 값으로 채움
                    got = {**(have or {}), **got}
                    if not got:
                        raise RuntimeError("빈 결과")
                out[name] = got
                continue
            except Exception as e:
                print(f"[{name}] 수집 실패: {e}")
                notes.append(name)
        out[name] = have if have is not None else EMPTY[name]
    if slow and "AAII" not in notes and "FRED" not in notes:
        out["at"] = time.time()
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "wb") as f:
        pickle.dump(out, f)
    return out["CNN"], out["AAII"], out["FRED"]


# ── 개발용: 저장해 둔 원자료 읽기 ─────────────────────────────────────────
def from_disk(raw, raw2):
    def csv(p):
        d = pd.read_csv(p, index_col=0, parse_dates=True)
        return _clean(d)
    daily, m15 = {}, {}
    for f in os.listdir(raw):
        if f.startswith("d_"):
            s = f[2:-4]
            s = {"DX-Y.NYB": s, "BTC-USD": s, "KRW-X": "KRW=X", "JPY-X": "JPY=X", "GC-F": "GC=F", "CL-F": "CL=F", "SI-F": "SI=F", "HG-F": "HG=F"}.get(s, s)
            s = "^" + s[1:] if s.startswith("_") else s
            d = csv(f"{raw}/{f}")
            if len(d) > 60:
                d.index = pd.DatetimeIndex(d.index).tz_localize(None).normalize()
                daily[s] = d
        elif f.startswith("i15m_"):
            s = f[5:-4]
            s = "^" + s[1:] if s.startswith("_") else s.replace("GC-F", "GC=F")
            d = pd.read_csv(f"{raw}/{f}", index_col=0)
            d.index = pd.to_datetime(d.index, utc=True).tz_convert(NY)
            m15[s] = _clean(d)
    cb = {n: parse_cboe(open(f"{raw}/cboe_{n}.csv").read()) for n in CBOE}
    cn = parse_cnn(json.load(open(f"{raw}/cnn_2020-09-19.json")))
    aa = pd.concat([parse_aaii_xls(open(f"{raw}/aaii.xls", "rb").read()), parse_aaii_html(open(f"{raw}/aaii.html", encoding="utf8").read())])
    aa = aa[~aa.index.duplicated(keep="last")].sort_index()
    fr = {k: parse_fred(open(f"{raw2}/fred_{v}.csv").read()) for k, v in FRED.items()}
    return daily, m15, cb, cn, aa, fr
