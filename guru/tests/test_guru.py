# -*- coding: utf-8 -*-
"""每位大師的規則各測「符合／價格不對／違反紅線／缺資料」，另外確認五個資料夾沒有互相引用。"""
import re
from pathlib import Path

import pytest
import yaml

from guru.buffett import screen as B
from guru.data import us_fetch as U
from guru.data.company import _debt, _norm_us
from guru.engine import status
from guru.hohn import screen as H
from guru.lynch import screen as L
from guru.schloss import screen as S
from guru.templeton import screen as T

ROOT = Path(__file__).resolve().parents[1]


def cfg(g, m="tw"):
    d = yaml.safe_load((ROOT / g / "settings.yaml").read_text("utf-8"))
    return {**d["common"], **d[m]}


def co(**k):
    n = 10
    a = {"rev": [100 * 1.08 ** i for i in range(n)], "gp": [50 * 1.08 ** i for i in range(n)], "op": [30 * 1.08 ** i for i in range(n)], "ni": [24 * 1.08 ** i for i in range(n)],
         "eq": [100 * 1.07 ** i for i in range(n)], "cfo": [28 * 1.08 ** i for i in range(n)], "capex": [4.0] * n, "da": [4.0] * n, "inv": [5.0] * n, "div": [None] * n,
         "ta": [150.0] * n, "tl": [50.0] * n, "te": [100 * 1.07 ** i for i in range(n)]}
    for x in ("ca", "cl", "gw", "itg", "cash", "sti", "lti", "debt"):
        a[x] = [None] * n
    c = {"market": "TW", "board": "上市", "code": "1", "name": "x", "sector": "其他業", "sic": "", "price": 10.0, "sh": 1, "mcap": 300.0, "liq": 1e9, "dy": .04, "listed_years": 20, "fin": False,
         "y": [str(2016 + i) for i in range(n)], "a": a, "ttm": {"ni": 50, "rev": 210, "op": 63, "gp": 105}, "q": {"eq": 190, "te": 190, "tl": 60, "debt": 20, "ca": 100, "cl": 50, "cash": 30},
         "px": {"d": [f"{2021 + i // 52}{1 + (i % 52) // 5:02d}15" for i in range(260)], "c": [6.0] * 130 + [10.0] * 130}, "rev": [], "trend": None, "flags": [], "enriched": True, "rank": 1, "peers": 20, "mkt_dd": -.05}
    c.update(k)
    return c


def st(mod, g, c, m="tw"):
    r = mod.evaluate(c, cfg(g, m))
    return None if r is None else status(r, cfg(g, m), c["price"])


def test_no_cross_import():
    names = ["buffett", "schloss", "templeton", "lynch", "hohn"]
    for g in names:
        s = (ROOT / g / "screen.py").read_text("utf-8")
        for o in names:
            if o != g:
                assert not re.search(rf"import.*\b{o}\b|guru\.{o}", s), (g, o)


def test_buffett():
    assert st(B, "buffett", co()) == "hit"
    assert st(B, "buffett", co(mcap=800.0)) == "wait"
    assert st(B, "buffett", co(mcap=5000.0)) is None
    c = co(); c["a"]["ni"][3] = -1
    assert st(B, "buffett", c) is None
    c = co(); c["a"]["da"] = [None] * 10
    assert st(B, "buffett", c) == "pending"
    assert st(B, "buffett", co(fin=True)) is None
    assert B.owner_earnings(100, 20, 50) == 70 and B.owner_earnings(100, 20, 5) == 100


def test_schloss():
    k = dict(mcap=120.0, px={"d": [], "c": [12.0] * 100 + [9.5] * 60})
    assert st(S, "schloss", co(**k)) == "hit"
    assert st(S, "schloss", co(**{**k, "q": {"eq": 190, "te": 190, "tl": 200}})) is None
    assert st(S, "schloss", co(**{**k, "mcap": 500.0})) is None
    c = co(**{**k, "q": {"eq": 190, "te": 190, "tl": 60, "gw": 100}})
    assert st(S, "schloss", c) != "hit"                 # 扣掉商譽後就不便宜


def test_templeton():
    p = {"d": [], "c": [20.0] * 100 + [10.0] * 120}
    assert st(T, "templeton", co(px=p)) == "hit"
    assert st(T, "templeton", co(px=p, rank=9)) is None
    assert st(T, "templeton", co()) != "hit"            # 沒有恐慌就不買
    assert st(T, "templeton", co(mkt_dd=-.25)) == "hit"


def test_lynch():
    c = co(); c["a"]["ni"] = [10, 11, 12, 13, 14, 15, 16, 20, 26, 34]; c["ttm"]["ni"] = 36
    c["a"]["rev"] = [100 * 1.12 ** i for i in range(10)]
    r = L.evaluate(c, cfg("lynch")); assert r["level"] == "快速成長" and status(r, cfg("lynch"), 10) == "hit"
    c["a"]["inv"][-1] = 9.0
    assert st(L, "lynch", c) is None                    # 存貨跑太快
    assert L.evaluate(co(sector="航運業"), cfg("lynch"))["level"] == "景氣循環"
    assert L.evaluate(co(ttm={"ni": -5, "rev": 1}), cfg("lynch"))["level"] == "轉機"
    r = L.evaluate(co(sector="航運業"), cfg("lynch")); assert r["show"]["PEG"] is None


def test_hohn():
    assert st(H, "hohn", co()) == "manual"              # 財報全過也要人工確認壁壘
    assert st(H, "hohn", co(sector="鋼鐵工業")) is None
    c = co(); c["a"]["capex"] = [None] * 10
    assert st(H, "hohn", c) == "pending"
    c["a"]["cfo"] = [5.0] * 10
    assert st(H, "hohn", c) is None


def test_us_parse():
    fl = {("2024-01-01", "2024-12-31"): (100, "a"), ("2025-01-01", "2025-09-30"): (90, "b"), ("2024-01-01", "2024-09-30"): (70, "a")}
    assert U.ttm(fl, "2024-12-31", "2025-09-30") == 120
    assert _debt({}) is None and _debt({"ltdn": 5, "dc": 2}) == 7 and _debt({"ltd": 5, "stb": 1}) == 6
    assert _norm_us({"tle": 10, "te": 4})["tl"] == 6


@pytest.mark.parametrize("ok,exp", [((True, True), "hit"), ((True, None), "pending"), ((None, False), None)])
def test_status(ok, exp):
    r = {"checks": [{"ok": ok[0], "g": "quality"}, {"ok": ok[1], "g": "price"}], "target": 9}
    assert status(r, {}, 10) == exp


def test_recent_decline_is_priced_in():
    c = co(ttm={"ni": 15, "rev": 210, "op": 63, "gp": 105})
    r = B.evaluate(c, cfg("buffett"))
    assert r["flags"] and r["show"]["業主盈餘殖利率"] < B.evaluate(co(), cfg("buffett"))["show"]["業主盈餘殖利率"]


def test_lynch_memory_and_never_profitable():
    assert L.evaluate(co(code="2451"), cfg("lynch"))["level"] == "景氣循環"
    c = co(ttm={"ni": -5, "rev": 250}); c["a"]["ni"] = [-9.0] * 10
    r = L.evaluate(c, cfg("lynch")); assert r["level"] == "轉機" and status(r, cfg("lynch"), 10) is None


def test_short_history_never_counts_as_pass():
    """只有四年資料時，需要長期紀錄的條件不可以算通過"""
    c = co(short=True, listed_years=None, px={"d": [], "c": [12.0] * 100 + [9.5] * 60}, mcap=120.0)
    c["y"] = c["y"][-4:]; c["a"] = {k: v[-4:] for k, v in c["a"].items()}
    for mod, g in ((B, "buffett"), (S, "schloss"), (H, "hohn")):
        assert st(mod, g, c) == "pending", g
    c["a"]["ni"][0] = -5
    assert st(B, "buffett", c) is None and st(H, "hohn", c) is None


def test_spin_off_is_not_a_split():
    from guru.data.company import is_split
    assert all(is_split(k) for k in (2, 25, 1.5, 1.25, 0.1, 10)) and not any(is_split(k) for k in (6.665, 1.137, 0))
