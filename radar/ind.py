"""지표 계산. 모든 함수는 pandas Series/DataFrame(Open High Low Close Volume)을 받는다."""
import numpy as np
import pandas as pd


def sma(s, n):
    return s.rolling(n).mean()


def ema(s, n):
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(s, n=14):
    """Wilder RSI"""
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    r = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    return r.where(dn != 0, 100.0).where(up.notna())


def true_range(df):
    pc = df["Close"].shift()
    return pd.concat([df["High"] - df["Low"], (df["High"] - pc).abs(), (df["Low"] - pc).abs()], axis=1).max(axis=1)


def atr(df, n=14):
    return true_range(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def pct_rank(s, n=252, mp=120):
    """최근 n개 안에서 현재 값의 백분위(0~100)"""
    return s.rolling(n, min_periods=mp).rank(pct=True) * 100


def realized_vol(c, n=20):
    return np.log(c).diff().rolling(n).std() * np.sqrt(252) * 100


def macd(c, a=12, b=26, k=9):
    line = ema(c, a) - ema(c, b)
    sig = line.ewm(span=k, adjust=False, min_periods=k).mean()
    return line, sig, line - sig
