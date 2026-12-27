# -*- coding: utf-8 -*-
"""純數學小工具（沒有任何選股門檻）"""
from __future__ import annotations


def mean(v):
    x = [i for i in v if i is not None]
    return sum(x) / len(x) if x else None


def div(a, b):
    return None if a is None or b is None or b == 0 else a / b


def cagr(a, b, n):
    """a 到 b 經過 n 年的年複合成長；起點或終點不是正數就無法計算"""
    return None if a is None or b is None or a <= 0 or b <= 0 or n <= 0 else (b / a) ** (1 / n) - 1


def std(v):
    x = [i for i in v if i is not None]
    if len(x) < 2:
        return None
    m = sum(x) / len(x)
    return (sum((i - m) ** 2 for i in x) / len(x)) ** 0.5


def last(v, n):
    return v[-n:] if len(v) >= n else v


def pct(x, d=1):
    return "資料不足" if x is None else f"{x * 100:.{d}f}%"


def fx(x, d=2):
    return "資料不足" if x is None else f"{x:,.{d}f}"
