# -*- coding: utf-8 -*-
"""AI-native 康养城市测算器：市场规模、单客户经济、区域 P&L、老公司转型账。"""
import argparse
import json
import math
from pathlib import Path


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def money(v):
    return f"{v:,.0f}"


def unit_econ(d):
    care = d["package_hours"] * d["caregiver_hourly"]
    travel = d["visits_per_month"] * d["travel_per_visit"]
    admin = d["admin_per_client"]
    cac = d["cac_per_client"]
    insurance = d.get("insurance_per_client", 20)
    cost = care + travel + admin + cac + insurance
    net = d["package_price"] - cost
    return {
        "care": care, "travel": travel, "admin": admin, "cac": cac,
        "insurance": insurance, "cost": cost, "net": net,
        "margin": net / d["package_price"] if d["package_price"] else 0,
    }


def area_econ(d, clients, u):
    hours = clients * d["package_hours"]
    caregivers = math.ceil(hours / d["caregiver_fte_hours"])
    supervisors = math.ceil(caregivers / d["supervisor_span"])
    caregiver_cost = caregivers * d["caregiver_monthly"]
    supervisor_cost = supervisors * d["supervisor_salary"]
    variable = clients * (d["travel_per_visit"] * d["visits_per_month"] + d["admin_per_client"] + d["cac_per_client"] + d.get("insurance_per_client", 20))
    revenue = clients * d["package_price"]
    cost = caregiver_cost + supervisor_cost + variable
    return {
        "clients": clients, "hours": hours, "caregivers": caregivers,
        "supervisors": supervisors, "revenue": revenue,
        "caregiver_cost": caregiver_cost, "supervisor_cost": supervisor_cost,
        "variable": variable, "cost": cost, "net": revenue - cost,
        "margin": (revenue - cost) / revenue if revenue else 0,
    }


def score(d):
    """人口归一评分：城市/县可比，不被绝对人口规模系统性压低。"""
    elderly = d["population"] * d["age60_share"]
    severe = elderly * d["severe_rate"]
    severe_per_10k = severe / elderly * 10000 if elderly else 0
    ltci_cov = d.get("ltci_insured", 0) / d["population"] if d["population"] else 0
    home_per_10k = d.get("home_agencies", 0) / (elderly / 10000) if elderly else 0
    nursing_per_10k = d.get("nursing_homes", 0) / (elderly / 10000) if elderly else 0

    s = 0
    s += min(3, d["age60_share"] / 0.10)                 # 60+ 30% 得 3
    s += min(3, severe_per_10k / 250 * 3)                # 重度失能 250/万老人 得 3（2.5%）
    s += min(2, ltci_cov / 0.90 * 2)                     # 长护险覆盖率 90% 得 2
    s += min(1, home_per_10k / 10)                       # 居家机构 10 家/万老人 得 1
    s += min(1, nursing_per_10k / 3)                     # 护理院 3 家/万老人 得 1
    return round(min(10, s), 1)


def assumptions_table(d):
    rows = []
    a = d.get("assumptions", {})
    for k, v in a.items():
        if isinstance(v, dict):
            rows.append((k, v.get("value", ""), v.get("year", ""), v.get("source", ""), v.get("confidence", "")))
        else:
            rows.append((k, v, "", "", ""))
    if not rows:
        return ""
    out = ["## 假设与来源\n", "| 字段 | 取值 | 年份 | 来源 | 置信度 |", "|---|---:|---|---|---|"]
    for k, v, y, src, conf in rows:
        out.append(f"| {k} | {v} | {y} | {src} | {conf} |")
    out.append("")
    return "\n".join(out)


def sensitivity(d):
    u = unit_econ(d)
    lines = ["## 敏感性分析\n", "### 包价格与护理员成本（单客户月净利）\n",
             "| 包价格 | 护理员 22 元/h | 护理员 26 元/h | 护理员 30 元/h |",
             "|---:|---:|---:|---:|"]
    for price in (800, 1000, 1200):
        vals = []
        for h in (22, 26, 30):
            cost = d["package_hours"] * h + d["visits_per_month"] * d["travel_per_visit"] + d["admin_per_client"] + d["cac_per_client"] + d.get("insurance_per_client", 20)
            vals.append(price - cost)
        lines.append(f"| {price} | " + " | ".join(f"{v:,.0f}" for v in vals) + " |")
    lines.append("")
    lines.append("### 长护险支付（1000 元包，单客户月净利）\n")
    lines.append("| 长护险/月 | 单客户净利 |")
    lines.append("|---:|---:|")
    for ltci in (0, 800, 1200):
        lines.append(f"| {ltci} | {1000 + ltci - u['cost']:,.0f} |")
    lines.append("")
    return "\n".join(lines)


def report(d):
    severe = d["population"] * d["age60_share"] * d["severe_rate"]
    addressable = severe * d.get("addressable_rate", 1.0)
    u = unit_econ(d)
    lines = []
    lines.append(f"# {d['city']} · AI-native 康养测算报告\n")
    lines.append(f"> 人口 {money(d['population'])}；60+ 占比 {d['age60_share']:.1%}；重度失能率 {d['severe_rate']:.1%}；1000 元包 {d['package_hours']} 小时/月。\n")

    at = assumptions_table(d)
    if at:
        lines.append(at)
    lines.append("## 1. 市场盘子\n")
    lines.append(f"- 60+ 人口：约 **{money(d['population'] * d['age60_share'])}**")
    lines.append(f"- 重度失能：约 **{money(severe)}**")
    if d.get("addressable_rate", 1.0) < 1:
        lines.append(f"- 可付/可服务客群：约 **{money(addressable)}**（按重度失能 {d["addressable_rate"]:.0%} 估，见假设表）")
    lines.append(f"- 失能半失能（按 11.6% 估）：约 **{money(d['population'] * d['age60_share'] * 0.116)}**\n")
    lines.append("| 渗透率（占重度） | 客户数 | 占可付客群 | 月收入 | 年收入 |")
    lines.append("|---|---:|---:|---:|---:|")
    for p in d["penetrations"]:
        c = severe * p
        payable_pct = c / addressable if addressable else 0
        lines.append(f"| {p:.0%} | {money(c)} | {payable_pct:.1%} | {money(c * d['package_price'])} | {money(c * d['package_price'] * 12)} |")
    lines.append("")

    lines.append("## 2. 单客户模型（1000 元包）\n")
    lines.append("| 项 | 金额 |")
    lines.append("|---|---:|")
    lines.append(f"| 护理员工时 {d['package_hours']}h × {d['caregiver_hourly']} 元 | {money(u['care'])} |")
    lines.append(f"| 路程 {d['visits_per_month']} 次 × {d['travel_per_visit']} 元 | {money(u['travel'])} |")
    lines.append(f"| 管理/AI | {money(u['admin'])} |")
    lines.append(f"| 获客摊销 | {money(u['cac'])} |")
    lines.append(f"| 保险/风险 | {money(u['insurance'])} |")
    lines.append(f"| **总成本** | **{money(u['cost'])}** |")
    lines.append(f"| **净利** | **{money(u['net'])}（{u['margin']:.1%}）** |")
    lines.append("")

    lines.append("## 3. 区域 P&L（按渗透率）\n")
    lines.append("| 渗透率（占重度） | 客户 | 占可付客群 | 护理员 | 督导 | 月收入 | 月成本 | 月净利 | 净利率 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for p in d["penetrations"]:
        a = area_econ(d, severe * p, u)
        payable_pct = a["clients"] / addressable if addressable else 0
        lines.append(f"| {p:.0%} | {money(a['clients'])} | {payable_pct:.1%} | {a['caregivers']} | {a['supervisors']} | {money(a['revenue'])} | {money(a['cost'])} | {money(a['net'])} | {a['margin']:.1%} |")
    lines.append("")

    lines.append("## 4. 一个县/区的模型\n")
    county_name = d.get("county_name", "县/区")
    county_pop = d.get("county_population", 500000)
    county_share = d.get("county_age60_share", 0.25)
    county_rate = d.get("county_severe_rate", 0.02)
    county_severe = county_pop * county_share * county_rate
    county_addressable = county_severe * d.get("county_addressable_rate", d.get("addressable_rate", 1.0))
    county_clients = county_addressable * d.get("county_penetration", 0.10)
    ca = area_econ(d, county_clients, u)
    lines.append(f"- {county_name}人口 {money(county_pop)}，60+ {county_share:.0%}，重度 {money(county_severe)}")
    lines.append(f"- {county_name}做 {d.get('county_penetration', .1):.0%}：{money(county_clients)} 客户，月收入 {money(ca['revenue'])}，月成本 {money(ca['cost'])}，月净利 {money(ca['net'])}（{ca['margin']:.1%}）")
    lines.append(f"- 护理员 {ca['caregivers']} 人，督导 {ca['supervisors']} 人\n")

    lines.append("## 5. 老公司转型账\n")
    lines.append(f"- 100 床基本盘：记录/申报 + 排班 + 家属/质控，一年可多出 **15–30 万净利**（按行业常见漏损估）")
    lines.append("- 新单元：独立核算，用老公司牌照/护理员池/本地关系，不背老公司房租和行政摊派")
    lines.append(f"- 试点：先做 {money(county_clients)} 客户，月净利 {money(ca['net'])}；跑 6 个月看单客户毛利、记录完整率、退单率、护理员流失率\n")

    lines.append("## 6. 城市评分\n")
    sc = score(d)
    lines.append(f"**{sc}/10**（老龄化、重度失能规模、长护险覆盖、居家/护理院供给）\n")
    if sc >= 8:
        lines.append("结论：适合做样板城市，老龄化高、支付方相对完整、供给分散，先做 1 个县/区，再复制。\n")
    elif sc >= 6:
        lines.append("结论：可做，但先确认长护险覆盖和护理员供给，选一个密度最高的区县试点。\n")
    else:
        lines.append("结论：暂不建议重仓，先做机构后台或轻资产试点。\n")

    lines.append("## 7. 12 个月路线\n")
    lines.append("| 阶段 | 动作 | 目标 |")
    lines.append("|---|---|---|")
    lines.append("| 0–3 月 | 算三笔账；上记录/申报/排班；选一个县 | 基本盘净利 +3 个点；30–50 客户 |")
    lines.append("| 3–6 月 | 新单元独立核算；1000 元包 + 长护险；签 3–5 家机构后台 | 单客户毛利转正；100–150 客户 |")
    lines.append("| 6–12 月 | 复制第二个县；固化督导/获客/夜间模型 | 250 客户；新单元月净利 5–7 万 |")
    lines.append("")

    lines.append(sensitivity(d))
    if d.get("sources"):
        lines.append("## 8. 数据来源\n")
        for s in d["sources"]:
            lines.append(f"- {s}")
        lines.append("")
    lines.append("> 说明：假设可调；实际以当地长护险政策、人工价格、入住率为准。不构成投资建议。\n")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("city_json")
    ap.add_argument("--md", help="write markdown report to file")
    args = ap.parse_args()
    d = load(args.city_json)
    text = report(d)
    if args.md:
        Path(args.md).write_text(text, encoding="utf-8")
        print("written", args.md)
    else:
        print(text)


if __name__ == "__main__":
    main()
