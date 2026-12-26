# -*- coding: utf-8 -*-
"""3X 레이더 설정. 종목·기준값·점수표·일정은 이 파일만 고치면 됩니다."""

# ── 종목 ──────────────────────────────────────────────────────────
# base : 추세 판단에 쓰는 기초지수 ETF      lev : 레버리지 배수
# kind : growth(주식형) / gold(금광)       → 거시 바람 계산 방식이 다름
# vol  : 종목 공포지수에 쓰는 변동성지수     iv : 하루 예상 변동폭에 쓰는 변동성지수
# live : 바이낸스 선물 심볼(24시간 시세)     live_x : 선물 등락률에 곱할 배수
CORE = ["SOXL", "TQQQ", "GDXU"]

TICKERS = {
    "SOXL": dict(name="반도체 3배", base="SOXX", lev=3, group="레버리지", vol="VXN", iv="VXSMH", live="SOXLUSDT"),
    "TQQQ": dict(name="나스닥100 3배", base="QQQ", lev=3, group="레버리지", vol="VXN", iv="VXN", live="TQQQUSDT"),
    "GDXU": dict(name="금광주 3배", base="GDX", lev=3, group="레버리지", kind="gold", vol="GVZ", live="GDXUSDT", live_x=3),
    "UPRO": dict(name="S&P500 3배", base="SPY", lev=3, group="레버리지", iv="VIX", live="SPYUSDT", live_x=3),
    "TECL": dict(name="기술주 3배", base="XLK", lev=3, group="레버리지", vol="VXN"),
    "FNGU": dict(name="빅테크10 3배", base="FNGS", lev=3, group="레버리지", vol="VXN"),
    "KORU": dict(name="한국 3배", base="EWY", lev=3, group="레버리지", live="KORUUSDT"),
    "TNA": dict(name="러셀2000 3배", base="IWM", lev=3, group="레버리지", live="IWMUSDT", live_x=3),
    "LABU": dict(name="바이오 3배", base="XBI", lev=3, group="레버리지", live="XBIUSDT", live_x=3),
    "FAS": dict(name="금융 3배", base="XLF", lev=3, group="레버리지"),
    "BITX": dict(name="비트코인 2배", base="BTC-USD", lev=2, group="레버리지"),
    "NVDA": dict(name="엔비디아", group="반도체", vol="VXN", live="NVDAUSDT"),
    "AVGO": dict(name="브로드컴", group="반도체", vol="VXN", live="AVGOUSDT"),
    "TSM": dict(name="TSMC", group="반도체", vol="VXN", live="TSMUSDT"),
    "AMD": dict(name="AMD", group="반도체", vol="VXN", live="AMDUSDT"),
    "MU": dict(name="마이크론", group="반도체", vol="VXN", live="MUUSDT"),
    "ASML": dict(name="ASML", group="반도체", vol="VXN", live="ASMLUSDT"),
    "LRCX": dict(name="램리서치", group="반도체", vol="VXN", live="LRCXUSDT"),
    "INTC": dict(name="인텔", group="반도체", vol="VXN", live="INTCUSDT"),
    "AAPL": dict(name="애플", group="빅테크", vol="VXN", live="AAPLUSDT"),
    "MSFT": dict(name="마이크로소프트", group="빅테크", vol="VXN", live="MSFTUSDT"),
    "GOOGL": dict(name="알파벳", group="빅테크", vol="VXN", live="GOOGLUSDT"),
    "AMZN": dict(name="아마존", group="빅테크", vol="VXN", live="AMZNUSDT"),
    "META": dict(name="메타", group="빅테크", vol="VXN", live="METAUSDT"),
    "TSLA": dict(name="테슬라", group="빅테크", vol="VXN", live="TSLAUSDT"),
    "PLTR": dict(name="팔란티어", group="빅테크", vol="VXN", live="PLTRUSDT"),
    "NEM": dict(name="뉴몬트", group="금광", kind="gold", vol="GVZ"),
    "AEM": dict(name="애그니코이글", group="금광", kind="gold", vol="GVZ"),
    "B": dict(name="배릭", group="금광", kind="gold", vol="GVZ"),
    "WPM": dict(name="휘턴", group="금광", kind="gold", vol="GVZ"),
    "KGC": dict(name="킨로스", group="금광", kind="gold", vol="GVZ"),
    "BTC-USD": dict(id="BTC", name="비트코인", group="코인", live="BTCUSDT"),
}

# ── 심리지표 기준 (극단 공포, 공포, 과열, 극단 과열) ─────────────────────
# 극단값은 기존에 쓰던 심리지표 알림의 기준을 그대로 씀
SENT = {
    "fg": dict(name="CNN 공포탐욕", cut=(25, 45, 55, 75), low_is_fear=True, unit=""),
    "pc": dict(name="풋콜 비율", cut=(80, 65, 35, 20), low_is_fear=False, unit=""),       # 1년 백분위 기준
    "vix": dict(name="VIX", cut=(25, 20, 15, 13), low_is_fear=False, unit=""),
    "vxn": dict(name="VXN 나스닥", cut=(30, 25, 19, 16), low_is_fear=False, unit=""),
    "aaii": dict(name="AAII 개인심리", bear=(45, 40), bull=(45, 50), unit="%"),
    "rsi": dict(name="S&P500 RSI", cut=(35, 42, 60, 70), low_is_fear=True, unit=""),
}

# ── 점수표 (기본 40점) ───────────────────────────────────────────────
SCORE_BASE = 40
W = dict(
    backw=10,   # VIX > 3개월 VIX (백워데이션)
    calm=10,    # VIX가 20일 평균의 85% 이하로 급히 내려옴
    spike=5,    # VIX가 20일 평균의 120% 이상
    v30=5,      # VIX 30 이상
    steep=-5,   # VIX가 3개월 VIX의 85% 미만 (과도한 안심)
    fear=5,     # 극단 공포 지표 1개당 (최대 4개)
    greed=-5,   # 극단 과열 지표 1개당 (최대 3개)
    trend=10,   # 기초지수가 200일선 위
    ma20up=5,   # 종목의 20일선이 오르는 중
    os=10,      # RSI 30 미만
    ob=-5,      # RSI 70 초과
    wind=4,     # 거시 바람: (순풍 개수 - 1.5) × 4
)
BUY, WAIT = 65, 45      # 65점 이상 분할 매수, 45~64점 눌림 대기, 45점 미만 쉬기

# ── 매매 규칙 (기존에 쓰던 매수 신호 규칙) ─────────────────────────────
RULE = dict(
    zone_down=0.02, zone_up=0.03,     # 지지선 부근 범위
    chase=0.06,                       # 지지1에서 이만큼 오르면 추격 금지
    s2_gap=0.04,                      # 지지2는 지지1보다 최소 4% 아래
    box_days=60, tp_hi=0.98, tp_lo=0.935,
    b_drop_atr=2.5, stop=0.10,
    w_main=30, w_light=15,            # 옵션 A·B 비중, C·소액 비중(%)
)

# ── 일정 (미 동부시간) ────────────────────────────────────────────────
# 연준 2026-11-12 발표 2027년 수정 일정, 미 노동통계국 2027년 발표 일정
EVENTS = [
    ("2027-01-08 08:30", "고용보고서"), ("2027-01-13 08:30", "CPI"), ("2027-01-14 08:30", "PPI"), ("2027-01-27 14:00", "FOMC 금리결정"),
    ("2027-02-05 08:30", "고용보고서"), ("2027-02-11 08:30", "CPI"), ("2027-02-12 08:30", "PPI"),
    ("2027-03-05 08:30", "고용보고서"), ("2027-03-10 08:30", "CPI"), ("2027-03-12 08:30", "PPI"), ("2027-03-17 14:00", "FOMC 금리결정"),
    ("2027-04-02 08:30", "고용보고서"), ("2027-04-13 08:30", "CPI"), ("2027-04-14 08:30", "PPI"), ("2027-04-28 14:00", "FOMC 금리결정"),
    ("2027-05-07 08:30", "고용보고서"), ("2027-05-12 08:30", "CPI"), ("2027-05-13 08:30", "PPI"),
    ("2027-06-04 08:30", "고용보고서"), ("2027-06-09 14:00", "FOMC 금리결정"), ("2027-06-10 08:30", "CPI"), ("2027-06-11 08:30", "PPI"),
    ("2027-07-02 08:30", "고용보고서"), ("2027-07-14 08:30", "CPI"), ("2027-07-15 08:30", "PPI"), ("2027-07-28 14:00", "FOMC 금리결정"),
    ("2027-08-06 08:30", "고용보고서"), ("2027-08-10 08:30", "PPI"), ("2027-08-11 08:30", "CPI"),
    ("2027-09-03 08:30", "고용보고서"), ("2027-09-10 08:30", "PPI"), ("2027-09-14 08:30", "CPI"), ("2027-09-15 14:00", "FOMC 금리결정"),
    ("2027-10-08 08:30", "고용보고서"), ("2027-10-14 08:30", "CPI"), ("2027-10-15 08:30", "PPI"),
    ("2027-11-05 08:30", "고용보고서"), ("2027-11-10 08:30", "CPI"), ("2027-11-12 08:30", "PPI"), ("2027-11-17 14:00", "FOMC 금리결정"),
    ("2027-12-03 08:30", "고용보고서"), ("2027-12-10 08:30", "CPI"), ("2027-12-15 08:30", "PPI"),
]

# 미국 증시 휴장일과 조기 마감일(13:00). 뉴욕증권거래소 발표 일정
HOLIDAYS = ["2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06",
            "2027-11-25", "2027-12-24"]
HALF_DAYS = ["2026-12-24", "2027-11-26"]
