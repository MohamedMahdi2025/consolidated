#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
المحرك المالي المشترك — مجرّد من أي مشروع بعينه
Financial engine for the KSA investment opportunity study (capital band: SAR 10-20m).

يولّد: قائمة الدخل، التدفق النقدي الحر، معدل العائد الداخلي، صافي القيمة الحالية،
فترة الاسترداد، نقطة التعادل، تحليل الحساسية — لثلاث فرص مرشحة.

يُستورد من نماذج المشاريع؛ لا يُشغَّل مباشرة.
"""

import json
from dataclasses import dataclass, field, asdict

# ----------------------------------------------------------------------------
# أدوات مالية عامة
# ----------------------------------------------------------------------------

def npv(rate, flows):
    """صافي القيمة الحالية؛ flows[0] في الزمن 0."""
    return sum(f / (1.0 + rate) ** i for i, f in enumerate(flows))


def irr(flows, lo=-0.95, hi=3.0, tol=1e-9, iters=400):
    """معدل العائد الداخلي بطريقة التنصيف."""
    f_lo, f_hi = npv(lo, flows), npv(hi, flows)
    if f_lo * f_hi > 0:
        return None
    for _ in range(iters):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid, flows)
        if abs(f_mid) < tol:
            return mid
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2.0


def payback(flows):
    """فترة الاسترداد البسيطة بالسنوات (استيفاء خطي داخل السنة)."""
    cum = 0.0
    for i, f in enumerate(flows):
        prev = cum
        cum += f
        if i > 0 and prev < 0 <= cum:
            return (i - 1) + (-prev / f)
    return None


def discounted_payback(flows, rate):
    cum = 0.0
    for i, f in enumerate(flows):
        d = f / (1.0 + rate) ** i
        prev = cum
        cum += d
        if i > 0 and prev < 0 <= cum:
            return (i - 1) + (-prev / d)
    return None


# ----------------------------------------------------------------------------
# محرك المشروع
# ----------------------------------------------------------------------------

@dataclass
class Project:
    key: str
    name_ar: str
    years: int = 5

    # التكلفة الاستثمارية
    capex_items: dict = field(default_factory=dict)        # أصول قابلة للإهلاك
    preopening: dict = field(default_factory=dict)         # مصاريف ما قبل التشغيل (تُطفأ 3 سنوات)
    working_capital_injection: float = 0.0                 # نقد تشغيلي أولي

    depreciation_years: dict = field(default_factory=dict) # عمر كل بند من capex_items
    maintenance_capex_pct: float = 0.02                    # % من الإيراد

    # التشغيل (قوائم بطول years)
    revenue: list = field(default_factory=list)
    cogs_pct: list = field(default_factory=list)           # التكلفة المباشرة كنسبة من الإيراد
    fixed_opex: list = field(default_factory=list)         # رواتب + إيجار + عمومية

    # رأس المال العامل
    ar_days: float = 45
    ap_days: float = 30
    inventory_days: float = 0                              # على COGS

    # التمويل
    debt: float = 0.0
    debt_rate: float = 0.08
    debt_tenor: int = 6
    grace_years: int = 1

    # الضريبة / الزكاة
    regime: str = "zakat"                                  # zakat | cit
    cit_rate: float = 0.20
    zakat_rate: float = 0.025

    # التقييم
    exit_ebitda_multiple: float = 7.0
    wacc: float = 0.115

    # ملاحظات نصية
    notes: dict = field(default_factory=dict)

    # ---------------------------------------------------------------- helpers
    @property
    def capex_total(self):
        return sum(self.capex_items.values())

    @property
    def preopening_total(self):
        return sum(self.preopening.values())

    @property
    def total_project_cost(self):
        return self.capex_total + self.preopening_total + self.working_capital_injection

    @property
    def equity(self):
        return self.total_project_cost - self.debt

    def depreciation(self, year_idx):
        """إهلاك خط مستقيم لكل بند + إطفاء مصاريف التأسيس على 3 سنوات."""
        dep = 0.0
        for item, amount in self.capex_items.items():
            life = self.depreciation_years.get(item, 7)
            if year_idx < life:
                dep += amount / life
        if year_idx < 3:
            dep += self.preopening_total / 3.0
        return dep

    def debt_schedule(self):
        """أقساط متساوية للأصل بعد فترة السماح (فوائد تُدفع خلال السماح)."""
        rows = []
        outstanding = self.debt
        amort_years = max(self.debt_tenor - self.grace_years, 1)
        principal_pmt = self.debt / amort_years if self.debt else 0.0
        for y in range(self.years):
            opening = outstanding
            interest = opening * self.debt_rate
            principal = 0.0 if y < self.grace_years else min(principal_pmt, opening)
            outstanding = opening - principal
            rows.append({
                "year": y + 1, "opening": opening, "interest": interest,
                "principal": principal, "closing": outstanding,
            })
        return rows

    # ------------------------------------------------------------------- run
    def build(self):
        ds = self.debt_schedule()
        rows, prev_nwc = [], 0.0

        for y in range(self.years):
            rev = self.revenue[y]
            cogs = rev * self.cogs_pct[y]
            gross = rev - cogs
            fixed = self.fixed_opex[y]
            ebitda = gross - fixed
            dep = self.depreciation(y)
            ebit = ebitda - dep
            interest = ds[y]["interest"]
            ebt = ebit - interest

            if self.regime == "cit":
                tax = max(ebt, 0) * self.cit_rate
                tax_label = "ضريبة دخل 20%"
            else:
                # الزكاة: 2.5% من الوعاء الزكوي (تقريب: حقوق الملكية + التمويل طويل الأجل
                # - صافي الأصول الثابتة)، وبحد أدنى 2.5% من صافي الربح المعدّل
                base_proxy = self.equity + ds[y]["opening"] - max(
                    self.capex_total - sum(self.depreciation(i) for i in range(y + 1)), 0)
                tax = max(0.025 * max(base_proxy, 0), 0.025 * max(ebt, 0))
                tax_label = "زكاة 2.5%"
            net = ebt - tax

            ar = rev * self.ar_days / 365.0
            inv = cogs * self.inventory_days / 365.0
            ap = cogs * self.ap_days / 365.0
            nwc = ar + inv - ap
            d_nwc = nwc - prev_nwc
            prev_nwc = nwc

            maint = rev * self.maintenance_capex_pct if y > 0 else 0.0
            fcff = ebitda - tax - maint - d_nwc                      # تدفق المشروع
            fcfe = fcff - interest - ds[y]["principal"]              # تدفق المساهمين

            rows.append({
                "year": y + 1, "revenue": rev, "cogs": cogs, "gross_profit": gross,
                "gross_margin": gross / rev if rev else 0,
                "fixed_opex": fixed, "ebitda": ebitda,
                "ebitda_margin": ebitda / rev if rev else 0,
                "depreciation": dep, "ebit": ebit, "interest": interest,
                "ebt": ebt, "tax": tax, "tax_label": tax_label, "net_income": net,
                "net_margin": net / rev if rev else 0,
                "nwc": nwc, "delta_nwc": d_nwc, "maintenance_capex": maint,
                "fcff": fcff, "fcfe": fcfe,
                "debt_principal": ds[y]["principal"], "debt_closing": ds[y]["closing"],
                "dscr": (ebitda - tax) / (interest + ds[y]["principal"])
                        if (interest + ds[y]["principal"]) > 0 else None,
            })

        # قيمة الخروج نهاية السنة الأخيرة — مضاعف قيمة المنشأة يتضمن رأس المال العامل
        # (لا يُضاف استرداد رأس المال العامل حتى لا يُحتسب مرتين)
        exit_ev = rows[-1]["ebitda"] * self.exit_ebitda_multiple
        exit_net_debt = rows[-1]["debt_closing"]
        exit_equity = exit_ev - exit_net_debt

        proj_flows = [-(self.capex_total + self.preopening_total + self.working_capital_injection)]
        proj_flows += [r["fcff"] for r in rows]
        proj_flows[-1] += exit_ev

        eq_flows = [-self.equity] + [r["fcfe"] for r in rows]
        eq_flows[-1] += exit_equity

        # اختبار كفاية السيولة: الرصيد النقدي = الحقنة الأولية + تراكم تدفق المساهمين
        cash, min_cash, min_cash_year = self.working_capital_injection, None, None
        for r in rows:
            cash += r["fcfe"]
            r["cash_balance"] = cash
            if min_cash is None or cash < min_cash:
                min_cash, min_cash_year = cash, r["year"]

        # نقطة التعادل (سنة الاستقرار = الأخيرة): الإيراد الذي يجعل EBITDA = 0
        last = rows[-1]
        cm = 1 - self.cogs_pct[-1]
        breakeven_rev = last["fixed_opex"] / cm if cm > 0 else None

        return {
            "rows": rows,
            "debt_schedule": ds,
            "exit": {"ev": exit_ev, "net_debt": exit_net_debt, "equity_proceeds": exit_equity,
                     "multiple": self.exit_ebitda_multiple},
            "project_flows": proj_flows,
            "equity_flows": eq_flows,
            "metrics": {
                "total_project_cost": self.total_project_cost,
                "equity": self.equity, "debt": self.debt,
                "project_irr": irr(proj_flows), "equity_irr": irr(eq_flows),
                "npv_at_wacc": npv(self.wacc, proj_flows),
                "npv_equity": npv(self.wacc + 0.02, eq_flows),
                "payback_years": payback(proj_flows),
                "discounted_payback_years": discounted_payback(proj_flows, self.wacc),
                "moic_equity": (sum(f for f in eq_flows[1:]) / self.equity) if self.equity else None,
                "breakeven_revenue_y5": breakeven_rev,
                "breakeven_pct_of_y5": breakeven_rev / last["revenue"] if last["revenue"] else None,
                # نسبة تغطية خدمة الدين تُقاس في سنوات السداد الفعلي (بعد فترة السماح)
                "min_dscr": min([r["dscr"] for r in rows
                                 if r["dscr"] is not None and r["debt_principal"] > 0], default=None),
                "min_cash_balance": min_cash,
                "min_cash_year": min_cash_year,
                "cash_adequate": (min_cash is not None and min_cash > 0),
                "first_ebitda_positive_year": next(
                    (r["year"] for r in rows if r["ebitda"] > 0), None),
                "first_net_positive_year": next(
                    (r["year"] for r in rows if r["net_income"] > 0), None),
                "wacc": self.wacc,
            },
        }


def size_working_capital(factory, buffer_months=3.0, rounding=50_000):
    """يحل عددياً عن أصغر حقنة رأس مال عامل تُبقي الرصيد النقدي موجباً
    مع احتياطي = عدد أشهر من المصاريف الثابتة لسنة الذروة النقدية.

    السبب: عجز السيولة في السنة 1–2 (لا ضعف الربحية) هو السبب الأول لتعثر
    المشاريع في هذه الشريحة الرأسمالية.
    """
    p = factory()
    injection = p.working_capital_injection
    for _ in range(12):
        p = factory()
        p.working_capital_injection = injection
        res = p.build()
        m = res["metrics"]
        peak_year = m["min_cash_year"] or 1
        target = buffer_months / 12.0 * p.fixed_opex[peak_year - 1]
        gap = target - m["min_cash_balance"]
        if abs(gap) < rounding:
            break
        injection = max(0.0, injection + gap)
    return round(injection / rounding) * rounding


def sensitivity(project_factory, rev_deltas, margin_deltas):
    """مصفوفة حساسية معدل العائد الداخلي للمشروع: تغير الإيراد × تغير هامش التكلفة المباشرة."""
    grid = []
    for rd in rev_deltas:
        row = []
        for md in margin_deltas:
            p = project_factory()
            p.revenue = [r * (1 + rd) for r in p.revenue]
            p.cogs_pct = [min(max(c + md, 0.05), 0.95) for c in p.cogs_pct]
            res = p.build()
            row.append(res["metrics"]["project_irr"])
        grid.append(row)
    return grid


