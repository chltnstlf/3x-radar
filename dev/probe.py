"""FRED·재무부 접근 방법 점검"""
import json, os, time, subprocess
OUT="raw"; os.makedirs(OUT, exist_ok=True); rep={}
def step(n, fn):
    t=time.time()
    try: rep[n]={"ok":True,"info":fn()}
    except Exception as e: rep[n]={"ok":False,"err":f"{type(e).__name__}: {e}"[:200]}
    rep[n]["sec"]=round(time.time()-t,1); print(n, rep[n], flush=True)
import requests
U="https://fred.stlouisfed.org/graph/fredgraph.csv?id="
def r1(s, **k):
    r=requests.get(U+s, timeout=20, **k); r.raise_for_status(); open(f"{OUT}/fred_{s}.csv","wb").write(r.content); return [r.status_code,len(r.content),r.text[:60],r.text[-40:]]
step("fred_default_ua", lambda: r1("DFII10"))
step("fred_curl_ua", lambda: r1("T10Y2Y", headers={"User-Agent":"curl/8.5.0","Accept":"*/*"}))
def cffi(s):
    from curl_cffi import requests as cr
    r=cr.get(U+s, impersonate="chrome", timeout=20); open(f"{OUT}/fred_{s}.csv","wb").write(r.content); return [r.status_code,len(r.content),r.text[:60],r.text[-40:]]
step("fred_cffi", lambda: cffi("BAMLH0A0HYM2"))
def curl(s):
    p=subprocess.run(["curl","-sS","-m","20","-o",f"{OUT}/fred_{s}.csv","-w","%{http_code} %{size_download}",U+s],capture_output=True,text=True); return [p.stdout,p.stderr[:100]]
step("fred_curl", lambda: curl("WALCL"))
def tre():
    r=requests.get("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_real_yield_curve&field_tdr_date_value=2026&page&_format=csv",timeout=25,headers={"User-Agent":"Mozilla/5.0"}); open(f"{OUT}/treasury_real.csv","wb").write(r.content); return [r.status_code,len(r.content),r.text[:120]]
step("treasury_real", tre)
for s in ["BAMLH0A0HYM2","WALCL","RRPONTSYD","WTREGEN","DFII10","T10Y2Y"]:
    ok=[k for k in ("fred_cffi","fred_default_ua","fred_curl_ua") if rep.get(k,{}).get("ok")]
    if not ok: break
    fn={"fred_cffi":lambda s=s:cffi(s),"fred_default_ua":lambda s=s:r1(s),"fred_curl_ua":lambda s=s:r1(s,headers={"User-Agent":"curl/8.5.0"})}[ok[0]]
    step("get_"+s, fn)
import yfinance as yf
def au():
    d=yf.Ticker("AU").history(period="max",auto_adjust=False); return [len(d)]
step("AU", au)
json.dump(rep, open(f"{OUT}/report.json","w"), ensure_ascii=False, indent=1)
