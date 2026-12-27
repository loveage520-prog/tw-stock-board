# -*- coding: utf-8 -*-
"""穩定度測試：資料來源出狀況時，不可以把縮水或錯位的結果發布出去；目標價要和規則一致。"""
import copy
import json
import zipfile
from datetime import date, timedelta

import pytest

import guru.data.company as K
import guru.engine as G
from guru.buffett import screen as B
from guru.data import tw_fetch as TF
from guru.data import us_fetch as U
from guru.data import us_yahoo as Y
from guru.engine import status
from guru.hohn import screen as H
from guru.lynch import screen as L
from guru.templeton import screen as T
from guru.tests.test_guru import cfg, co


def at_price(c, p):
    k = p / c["price"]
    x = {**copy.deepcopy(c), "price": p, "mcap": c["mcap"] * k}
    x["px"]["c"][-1] = p
    return x


def test_buffett_target_price_really_passes():
    c = co(mcap=800.0)
    c["px"]["c"] = [6.0] * 200 + [10.0] * 60
    cf = cfg("buffett")
    r = B.evaluate(c, cf)
    assert status(r, cf, c["price"]) == "wait"
    x = at_price(c, r["target"] * 0.995)
    assert status(B.evaluate(x, cf), cf, x["price"]) == "hit"


def test_templeton_market_panic_does_not_need_stock_crash():
    """大盤已經極度悲觀時，目標價只看五年平均盈餘，不再要求個股先跌四成"""
    cf = cfg("templeton")
    c = co(mkt_dd=-.25, mcap=700.0)
    r = T.evaluate(c, cf)
    assert status(r, cf, c["price"]) == "wait"
    x = at_price(c, r["target"] * 0.995)
    assert status(T.evaluate(x, cf), cf, x["price"]) == "hit"
    x = at_price(c, r["target"] * 1.03)
    assert status(T.evaluate(x, cf), cf, x["price"]) != "hit"
    assert "個股" not in r["level"]


def test_revenue_gap_does_not_shift_months():
    ms = [f"{2024 + (i // 12)}{i % 12 + 1:02d}" for i in range(30)]
    c = co(rev=[[m, 100.0 * (1.1 if m >= "202601" else 1.0), None] for m in ms])
    s, _, _ = L.revenue_trend(c)
    assert s == pytest.approx(0.1, abs=1e-6)
    c["rev"] = [x for x in c["rev"] if x[0] != "202603"]        # 舊月份缺一個月，不影響近三月對去年同期
    assert L.revenue_trend(c)[0] == pytest.approx(0.1, abs=1e-6)
    c["rev"] = [x for x in c["rev"] if x[0] != "202605"]        # 需要的月份缺了：不硬算，退回財報
    assert L.revenue_trend(c)[0] != pytest.approx(0.1, abs=1e-6)


def test_moat_yaml_accepts_unquoted_codes(tmp_path):
    f = tmp_path / "m.yaml"
    f.write_text("4105:\n  智慧財產: 專利\n  品牌: 醫師習慣\nON:\n  轉換成本: x\n  亂寫的類型: y\nV:\n  品牌:\n  網路效應: z\n", "utf-8")
    m = H.load_moat(f)
    assert set(m["4105"]) == {"智慧財產", "品牌"}
    assert set(m["ON"]) == {"轉換成本"}                          # 不在六類裡的不算
    assert set(m["V"]) == {"網路效應"}                           # 沒寫證據的不算


def _fin(n):
    row = {"rev": 1.0, "g": 1}
    return {f"{k}_{q}": {str(1000 + i): row for i in range(n if q == "2026Q3" else 1900)} for k in ("is", "bs", "cf") for q in ("2026Q3", "2026Q2", "2025Q4")}


def test_latest_quarter_waits_until_most_companies_filed():
    assert TF.usable_quarter(_fin(1850), [(2026, 3), (2026, 2)]) == (2026, 3)
    assert TF.usable_quarter(_fin(300), [(2026, 3), (2026, 2)]) == (2026, 2)
    assert TF.usable_quarter({}, [(2026, 3)]) is None


def test_merge_base_keeps_old_price_when_source_blank():
    old = {"2330": {"n": "台積電", "px": 100.0, "pxd": "1151224", "sh": 1}}
    new = {"2330": {"n": "台積電", "sh": 1}}
    assert TF.merge_base(new, old)["2330"]["px"] == 100.0
    with pytest.raises(RuntimeError):
        TF.merge_base({}, {str(i): {"px": 1} for i in range(1900)})


def test_engine_refuses_shrunken_result(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "OUT", tmp_path)
    cs = [{**co(), "code": str(i)} for i in range(100)]
    meta = {"asof": "x", "price_date": "1", "unit": "TWD_K", "src": "TW"}
    monkeypatch.setattr(K, "load_companies", lambda mk: (cs, meta))
    G.run("schloss", ("TW",), quiet=True)
    before = (tmp_path / "schloss_tw.json").read_text("utf-8")
    monkeypatch.setattr(K, "load_companies", lambda mk: (cs[:50], meta))
    with pytest.raises(G.Shrunk):
        G.run("schloss", ("TW",), quiet=True)
    assert (tmp_path / "schloss_tw.json").read_text("utf-8") == before


def test_suspended_stock_is_dropped():
    a, b = co(), co()
    a["px"] = {"d": ["20261221"], "c": [1.0]}
    b["px"] = {"d": ["20260901"], "c": [1.0]}
    assert len(K._finish([a, b], None)) == 1


def test_yahoo_partial_run_keeps_old_companies():
    old = {f"T{i}": {"t": f"T{i}", "got": "2026-01-01"} for i in range(10)}
    uni = [{"t": f"T{i}"} for i in range(10)]
    todo = Y.plan(uni, old, "2026-02-01")
    assert len(todo) == 10
    old["T3"]["got"] = "2026-02-02"
    assert "T3" not in [u["t"] for u in Y.plan(uni, old, "2026-02-01")]
    assert len(Y.keep(uni, old)) == 10


def test_sec_parser_end_to_end(tmp_path):
    """用假的 SEC 檔走完整流程：十年年報＋今年三季，近四季與負債要算對"""
    def dur(vals, tag_form="10-K"):
        return vals
    y0 = date.today().year - 11
    ann, q = [], []
    for i in range(11):
        y = y0 + i
        ann.append({"start": f"{y}-01-01", "end": f"{y}-12-31", "val": 100 + i, "form": "10-K", "filed": f"{y + 1}-02-10"})
    ly = y0 + 10
    q += [{"start": f"{ly + 1}-01-01", "end": f"{ly + 1}-03-31", "val": 40, "form": "10-Q", "filed": f"{ly + 1}-05-01"},
          {"start": f"{ly}-01-01", "end": f"{ly}-03-31", "val": 25, "form": "10-Q", "filed": f"{ly}-05-01"}]
    inst = [{"end": x["end"], "val": 1000, "form": "10-K", "filed": x["filed"]} for x in ann] + [{"end": f"{ly + 1}-03-31", "val": 1200, "form": "10-Q", "filed": f"{ly + 1}-05-01"}]
    U_ = lambda v: {"units": {"USD": v}}  # noqa: E731
    js = {"facts": {"us-gaap": {"NetIncomeLoss": U_(ann + q), "Revenues": U_(ann + q), "Assets": U_(inst), "StockholdersEquity": U_(inst), "LongTermDebtNoncurrent": U_(inst)},
                    "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [{"end": f"{ly + 1}-04-20", "val": 50, "filed": f"{ly + 1}-05-01"}]}}}}}
    z = tmp_path / "cf.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("CIK0000000001.json", json.dumps(js))
    if date.today() < date(ly + 1, 4, 1) or (date.today() - date(ly, 12, 31)) > timedelta(days=460):
        pytest.skip("日期邊界")
    r = U.one((str(z), 1, "AAA", "Fake", "NYSE"))
    assert r["ttm"]["ni"] == 110 + 40 - 25 and r["sh"] == 50 and r["q"]["eq"] == 1200
    assert len(r["fy"]) == 11 and K._norm_us(r["q"])["debt"] == 1200
    assert U.one((str(z), 2, "BBB", "None", "NYSE")) is None


class _R:
    def __init__(self, code, js=None):
        self.status_code, self._js = code, js

    def json(self):
        return self._js


def test_sic_lookup_stops_when_sec_says_no_and_resumes(tmp_path, monkeypatch):
    import guru.data.common as C
    monkeypatch.setattr(C, "CACHE", tmp_path)
    monkeypatch.setattr(U.time, "sleep", lambda x: None)
    asked = []

    def get(cik):
        asked.append(cik)
        return _R(403) if len(asked) == 3 else _R(200, {"sic": "6020", "sicDescription": "Bank", "entityType": "operating"})
    rows = [{"cik": i} for i in range(5)]
    assert U.sic_all(rows, get) == 3 and len(asked) == 3          # 被拒絕就停，不硬闖
    asked[:] = []
    assert U.sic_all(rows, lambda c: (asked.append(c), _R(200, {"sic": None}))[1]) == 0
    assert asked == [2, 3, 4] and rows[0]["sic"] == "6020" and rows[4]["sic"] == "9999"


def test_corrupt_cache_is_not_fatal(tmp_path, monkeypatch):
    import guru.data.common as C
    monkeypatch.setattr(C, "CACHE", tmp_path)
    C.save("a.json.gz", {"x": 1})
    assert C.load("a.json.gz") == {"x": 1} and not list(tmp_path.glob("*.tmp"))
    (tmp_path / "a.json.gz").write_bytes(b"\x1f\x8b broken")
    assert C.load("a.json.gz", {}) == {}


def test_run_all_survives_one_broken_guru(tmp_path, monkeypatch):
    import guru.run_all as R
    monkeypatch.setattr(R, "OUT", tmp_path)
    ran = []

    def fake(g, m, force=False):
        ran.append(g)
        if g == "schloss":
            raise ValueError("x")
    monkeypatch.setattr(R, "run", fake)
    monkeypatch.setattr(R.sys, "argv", ["x", "TW"])
    assert R.main() == 1 and ran == R.GURUS and (tmp_path / "index.json").exists()


def test_health_flags_old_and_missing(tmp_path):
    from datetime import datetime

    from guru import health as Q
    now = datetime(2026, 12, 28, 9, 0, tzinfo=Q.TW)
    ok = {"name": "x", "built": "2026-12-28 08:00", "universe": 1900, "funnel": {"a": [1, 2, 3]}}
    for g in Q.GURUS:
        (tmp_path / f"{g}_tw.json").write_text(json.dumps({**ok, "price_date": "1151225", "src": "TW"}), "utf-8")
        (tmp_path / f"{g}_us.json").write_text(json.dumps({**ok, "price_date": "2026/12/21 當週", "src": "US4"}), "utf-8")
    assert Q.problems(tmp_path, now) == []
    (tmp_path / "hohn_tw.json").write_text(json.dumps({**ok, "price_date": "1151101", "built": "2026-12-20 08:00"}), "utf-8")
    (tmp_path / "lynch_us.json").unlink()
    assert len(Q.problems(tmp_path, now)) == 3


def test_engine_keeps_result_when_no_data(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "OUT", tmp_path)
    monkeypatch.setattr(K, "load_companies", lambda mk: ([], {}))
    assert G.run("schloss", ("TW",), quiet=True) == {}
    (tmp_path / "schloss_tw.json").write_text("{}", "utf-8")
    with pytest.raises(G.Shrunk):
        G.run("schloss", ("TW",), quiet=True)
