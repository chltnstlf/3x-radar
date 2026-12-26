"""데이터 출처 점검용: GitHub Actions 러너에서 어떤 출처가 열리는지 확인하고 원자료를 저장한다."""
import json, os, time, traceback
import pandas as pd, requests, yfinance as yf

OUT = "raw"
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/json,text/csv,*/*", "Accept-Language": "en-US,en;q=0.9"}
rep = {}

DAILY = """SOXL TQQQ GDXU SOXX QQQ GDX SPY SMH GLD
UPRO TECL FNGU BULZ KORU TNA LABU FAS TMF BITX BITU NUGT SOXS SQQQ GDXD
XLK EWY IWM XBI XLF TLT NVDA AVGO TSM AMD MU ASML AMAT LRCX KLAC INTC ARM MRVL
AAPL MSFT GOOGL AMZN META TSLA PLTR NFLX NEM AEM B WPM KGC GFI AU
^VIX ^VIX9D ^VIX3M ^VIX6M ^VVIX ^SKEW ^VXN ^GVZ ^VIX1D ^MOVE ^TNX ^IRX ^FVX ^TYX DX-Y.NYB GC=F SI=F CL=F HG=F BTC-USD KRW=X JPY=X ^GSPC ^IXIC ^SOX ^KS11 HYG LQD RSP""".split()

def step(name, fn):
    t = time.time()
    try:
        r = fn()
        rep[name] = {"ok": True, "sec": round(time.time() - t, 1), "info": r}
    except Exception as e:
        rep[name] = {"ok": False, "sec": round(time.time() - t, 1), "err": f"{type(e).__name__}: {e}"[:300]}
        traceback.print_exc()
    print(name, rep[name], flush=True)

def yd():
    df = yf.download(DAILY, period="max", interval="1d", auto_adjust=False, group_by="ticker", threads=4, progress=False)
    info = {}
    for s in DAILY:
        try:
            d = df[s].dropna(subset=["Close"])
            d.to_csv(f"{OUT}/d_{s.replace('^','_').replace('=','-')}.csv")
            info[s] = [len(d), str(d.index[0])[:10], str(d.index[-1])[:10], round(float(d['Close'].iloc[-1]), 3)] if len(d) else 0
        except Exception as e:
            info[s] = str(e)[:80]
    return info
step("yahoo_daily", yd)

def yi(interval, period, syms):
    info = {}
    for s in syms:
        d = yf.Ticker(s).history(period=period, interval=interval, prepost=False, auto_adjust=False, actions=False)
        d.to_csv(f"{OUT}/i{interval}_{s.replace('^','_').replace('=','-')}.csv")
        info[s] = [len(d), str(d.index[0]), str(d.index[-1])] if len(d) else 0
    return info
I = ["SOXL", "TQQQ", "GDXU", "SOXX", "QQQ", "GDX", "SPY", "^VIX", "^VXN", "^GVZ", "GC=F", "BTC-USD"]
step("yahoo_1h", lambda: yi("1h", "730d", I))
step("yahoo_15m", lambda: yi("15m", "60d", I))

def splits():
    return {s: {str(k)[:10]: float(v) for k, v in yf.Ticker(s).splits.items()} for s in ["SOXL", "TQQQ", "GDXU", "FNGU", "BULZ"]}
step("splits", splits)

def cboe(n):
    r = requests.get(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{n}_History.csv", headers=UA, timeout=30)
    r.raise_for_status()
    open(f"{OUT}/cboe_{n}.csv", "w").write(r.text)
    L = r.text.strip().splitlines()
    return [len(L), L[0][:80], L[1][:80], L[-1][:80]]
for n in ["VIX", "VIX9D", "VIX3M", "VIX6M", "VVIX", "SKEW", "VXN", "GVZ", "VIX1D", "OVX", "RVX", "VXTH", "COR3M", "COR1M", "DSPX", "VXSMH", "VIXEQ"]:
    step(f"cboe_{n}", lambda n=n: cboe(n))

def cnn(u):
    r = requests.get(u, headers={**UA, "Referer": "https://edition.cnn.com/", "Origin": "https://edition.cnn.com"}, timeout=30)
    r.raise_for_status()
    j = r.json()
    open(f"{OUT}/cnn_{u.rstrip('/').split('/')[-1]}.json", "w").write(json.dumps(j))
    return {k: (len(v.get("data", [])) if isinstance(v, dict) else None, v.get("score") if isinstance(v, dict) else None) for k, v in j.items()}
step("cnn", lambda: cnn("https://production.dataviz.cnn.io/index/fearandgreed/graphdata"))
step("cnn_2020", lambda: cnn("https://production.dataviz.cnn.io/index/fearandgreed/graphdata/2020-09-19"))

def get(u, f, **k):
    r = requests.get(u, headers=UA, timeout=40, **k)
    open(f"{OUT}/{f}", "wb").write(r.content)
    r.raise_for_status()
    return [r.status_code, len(r.content), r.headers.get("content-type"), r.content[:120].decode("utf8", "replace")]
step("aaii_xls", lambda: get("https://www.aaii.com/files/surveys/sentiment.xls", "aaii.xls"))
step("aaii_html", lambda: get("https://www.aaii.com/sentimentsurvey/sent_results", "aaii.html"))
step("aaii_main", lambda: get("https://www.aaii.com/sentimentsurvey", "aaii_main.html"))
def aaii_cffi():
    from curl_cffi import requests as cr
    out = {}
    for u in ["https://www.aaii.com/sentimentsurvey/sent_results", "https://www.aaii.com/files/surveys/sentiment.xls"]:
        r = cr.get(u, impersonate="chrome", timeout=40)
        open(f"{OUT}/aaii_cffi_{u.split('/')[-1]}", "wb").write(r.content)
        out[u] = [r.status_code, len(r.content), r.content[:100].decode("utf8", "replace")]
    return out
step("aaii_cffi", aaii_cffi)

for s in ["BAMLH0A0HYM2", "T10Y2Y", "DFII10", "WALCL", "RRPONTSYD", "WTREGEN", "DGS10", "T10YIE", "NFCI"]:
    step(f"fred_{s}", lambda s=s: get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", f"fred_{s}.csv"))

json.dump(rep, open(f"{OUT}/report.json", "w"), ensure_ascii=False, indent=1)
