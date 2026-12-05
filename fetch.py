#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A股复盘抓取 v2 · 东财公开接口"""
import os, sys, time, datetime, requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Referer": "https://quote.eastmoney.com/"}
BJ = datetime.timezone(datetime.timedelta(hours=8))
UT = "7eea3edcaed734bea9cbfc24409ed989"
IDX = "1.000001,0.399001,0.399006,1.000688,0.899050"


def get(url, params, retry=3):
    for i in range(retry):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=20)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print("[warn] %d/3 %s" % (i + 1, e), file=sys.stderr)
            time.sleep(2)
    return None


def is_st(n):
    n = (n or "").upper().replace(" ", "")
    return "ST" in n or "退" in n


def indices():
    js = get("https://push2.eastmoney.com/api/qt/ulist.np/get",
            {"fltt": 2, "secids": IDX, "fields": "f2,f3,f6,f14"})
    return js["data"]["diff"] if js and js.get("data") else []


def boards(n=5):
    js = get("https://push2.eastmoney.com/api/qt/clist/get",
            {"pn": 1, "pz": 200, "po": 1, "np": 1, "fltt": 2, "invt": 2,
             "fid": "f6", "fs": "m:90+t:2", "fields": "f12,f14,f3,f6,f62"})
    if not js or not js.get("data"):
        return []
    rows = [{"code": d["f12"], "name": d["f14"], "pct": d.get("f3"),
             "amt": d.get("f6"), "main": d.get("f62")} for d in js["data"]["diff"]]
    lv1 = [r for r in rows if str(r["code"]).startswith("BK12")]
    return (lv1 or rows)[:n]


def zt_pool(date):
    js = get("https://push2ex.eastmoney.com/getTopicZTPool",
            {"ut": UT, "dpt": "wz.ztzt", "Pageindex": 0, "pagesize": 300,
             "sort": "lbc:desc", "date": date})
    if not js or not js.get("data"):
        return None, None, None
    d = js["data"]
    return d.get("pool") or [], d.get("tc"), str(d.get("qdate") or "")


def yi(v):
    return "%.0f亿" % (v / 1e8) if isinstance(v, (int, float)) else "—"


def pc(v):
    return "%+.2f%%" % v if isinstance(v, (int, float)) else "—"


def build(date, idx, bd, pool, tc):
    d = "%s-%s-%s" % (date[:4], date[4:6], date[6:])
    L = ["# A股复盘 %s" % d, "", "## 一、指数与量能"]
    tot = 0
    for x in idx:
        if x.get("f14") in ("上证指数", "深证成指"):
            tot += x.get("f6") or 0
        L.append("- %s：%s　%s" % (x.get("f14"), x.get("f2"), pc(x.get("f3"))))
    L += ["- 两市成交：**%s**" % yi(tot), ""]

    L.append("## 二、板块（成交额前五）")
    if bd:
        L += ["| # | 板块 | 成交额 | 涨跌 | 主力净流入 |", "|---|---|---|---|---|"]
        for i, b in enumerate(bd, 1):
            L.append("| %d | %s | %s | %s | %s |" %
                     (i, b["name"], yi(b["amt"]), pc(b["pct"]), yi(b["main"])))
    else:
        L.append("> 板块抓取失败")
    L.append("")

    L.append("## 三、情绪与梯队")
    if pool is None:
        L.append("> 非交易日或接口无数据（tc=%s）" % tc)
    else:
        clean = [x for x in pool if not is_st(x.get("n"))]
        lbs = [int(x.get("lbc") or 1) for x in clean]
        L += ["- 涨停（剔ST）：**%d** 家（池内 %s）" % (len(clean), tc),
              "- 最高板：**%d** 板" % (max(lbs) if lbs else 0),
              "- 连板股（≥2板）：**%d** 只" % sum(1 for b in lbs if b >= 2), ""]
        lb = [x for x in clean if int(x.get("lbc") or 1) >= 2]
        if lb:
            L += ["| 代码 | 名称 | 板数 | 换手 | 封单 | 炸板 | 行业 |",
                  "|---|---|---|---|---|---|---|"]
            for x in lb:
                L.append("| %s | %s | %s | %.1f%% | %s | %s | %s |" %
                         (x.get("c"), x.get("n"), x.get("lbc"),
                          x.get("hs") or 0, yi(x.get("fund")),
                          x.get("zbc"), x.get("hybk")))
    L += ["", "## 四、纪律账（自己填）",
          "- 计划内/外交易：__　违规：__",
          "- 今日盈亏：__%　一句话教训：__"]
    return "\n".join(L)


def main():
    req = os.environ.get("DATE") or datetime.datetime.now(BJ).strftime("%Y%m%d")
    pool, tc, qdate = zt_pool(req)
    date = qdate or req          # 用真实数据日期，周末自动回落最近交易日
    md = build(date, indices(), boards(), pool, tc)
    os.makedirs("out", exist_ok=True)
    open(os.path.join("out", date + ".md"), "w", encoding="utf-8").write(md)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(md + "\n")


if __name__ == "__main__":
    main()
