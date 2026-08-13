#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
النموذج المالي لدراسة الفرص الاستثمارية في السوق السعودي
Financial engine for the KSA investment opportunity study (capital band: SAR 10-20m).

يولّد: قائمة الدخل، التدفق النقدي الحر، معدل العائد الداخلي، صافي القيمة الحالية،
فترة الاسترداد، نقطة التعادل، تحليل الحساسية — لثلاث فرص مرشحة.

التشغيل:  python3 financial_model.py   ->  model_output.json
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


# ============================================================================
# الفرصة (أ) — مركز تلبية طلبات التجارة الإلكترونية + الميل الأخير (الرياض)
# ============================================================================

def project_a():
    p = Project(
        key="A",
        name_ar="مركز تلبية طلبات التجارة الإلكترونية والميل الأخير — الرياض",
        capex_items={
            "أرفف تخزين انتقائية وميزانين (6,000 م²)": 4_200_000,
            "نظام إدارة المستودعات WMS وتكاملات API وأجهزة مسح": 1_100_000,
            "معدات مناولة (رافعات شوكية ومعدات نقل)": 850_000,
            "أسطول الميل الأخير (12 مركبة — دفعة أولى وتجهيز)": 900_000,
            "تجهيزات مكتبية وبنية تقنية وأمن وسلامة": 350_000,
        },
        depreciation_years={
            "أرفف تخزين انتقائية وميزانين (6,000 م²)": 8,
            "نظام إدارة المستودعات WMS وتكاملات API وأجهزة مسح": 5,
            "معدات مناولة (رافعات شوكية ومعدات نقل)": 7,
            "أسطول الميل الأخير (12 مركبة — دفعة أولى وتجهيز)": 5,
            "تجهيزات مكتبية وبنية تقنية وأمن وسلامة": 5,
        },
        preopening={
            "تأسيس وتراخيص (سجل، ترخيص لوجستي موحد، هيئة النقل)": 300_000,
            "ضمان ومقدم إيجار (3 أشهر) وتهيئة الموقع": 1_050_000,
            "توظيف وتدريب وتشغيل تجريبي": 550_000,
            "احتياطي طوارئ 8%": 760_000,
        },
        working_capital_injection=4_500_000,
        maintenance_capex_pct=0.018,
        revenue=[13_800_000, 22_500_000, 30_500_000, 36_800_000, 41_500_000],
        cogs_pct=[0.630, 0.600, 0.578, 0.568, 0.562],
        fixed_opex=[7_200_000, 8_500_000, 9_600_000, 10_400_000, 11_000_000],
        ar_days=52, ap_days=35, inventory_days=0,
        # فترة سماح 24 شهراً ضرورية: بسماح 12 شهراً تهبط نسبة تغطية خدمة الدين
        # في السنة 2 إلى 0.11 وهو إخلال محقق بالتعهدات البنكية
        debt=4_000_000, debt_rate=0.085, debt_tenor=6, grace_years=2,
        regime="zakat",
        exit_ebitda_multiple=6.0,
        wacc=0.115,
        notes={
            "قاعدة الإيراد": "تخزين بالبالتة/الصندوق + رسوم التقاط وتغليف + توصيل ميل أخير + خدمات مضافة",
            "الطاقة": "6,000 م² ≈ 9,000 موقع تخزين؛ إشغال 46% سنة 1 ← 88% سنة 5",
        },
    )
    return p


# ============================================================================
# الفرصة (ب) — مجمع طبي متخصص (أسنان + جلدية وتجميل) — الرياض
# ============================================================================

def project_b():
    p = Project(
        key="B",
        name_ar="مجمع طبي متخصص: أسنان وجلدية وطب تجميلي — الرياض",
        capex_items={
            "تشطيب وتجهيز 1,400 م² طبقاً لاشتراطات وزارة الصحة": 4_480_000,
            "وحدات أسنان (10) وأشعة مقطعية CBCT ومختبر CAD/CAM": 3_200_000,
            "أجهزة ليزر وتقنيات جلدية وتجميلية (5 منصات)": 2_100_000,
            "نظام معلومات صحي HIS وربط نفيس وأثاث": 450_000,
        },
        depreciation_years={
            "تشطيب وتجهيز 1,400 م² طبقاً لاشتراطات وزارة الصحة": 10,
            "وحدات أسنان (10) وأشعة مقطعية CBCT ومختبر CAD/CAM": 8,
            "أجهزة ليزر وتقنيات جلدية وتجميلية (5 منصات)": 6,
            "نظام معلومات صحي HIS وربط نفيس وأثاث": 5,
        },
        preopening={
            "تراخيص المنشأة الصحية والتصنيف والاستشارات": 400_000,
            "ضمان ومقدم إيجار وتهيئة": 620_000,
            "استقطاب كوادر طبية وتسويق ما قبل الافتتاح": 700_000,
            "احتياطي طوارئ 8%": 700_000,
        },
        working_capital_injection=2_400_000,
        maintenance_capex_pct=0.025,
        revenue=[10_800_000, 17_200_000, 22_400_000, 26_000_000, 28_600_000],
        cogs_pct=[0.600, 0.555, 0.525, 0.515, 0.508],
        fixed_opex=[5_150_000, 6_000_000, 6_700_000, 7_200_000, 7_600_000],
        ar_days=88, ap_days=45, inventory_days=38,
        debt=3_000_000, debt_rate=0.085, debt_tenor=6, grace_years=1,
        regime="zakat",
        exit_ebitda_multiple=7.5,
        wacc=0.115,
        notes={
            "قاعدة الإيراد": "10 وحدات أسنان + 6 غرف جلدية/تجميل، 26 يوم عمل شهرياً",
            "المزيج": "55% تأمين (دورة تحصيل 75–95 يوماً) / 45% دفع مباشر",
        },
    )
    return p


# ============================================================================
# الفرصة (ج) — مصنع تحويل غذائي: وجبات ومكونات مبردة/مجمدة (إحلال استيراد)
# ============================================================================

def project_c():
    p = Project(
        key="C",
        name_ar="مصنع تحويل غذائي — وجبات ومكونات مبردة ومجمدة لقنوات الضيافة والتجزئة",
        capex_items={
            "تهيئة وتجهيز مصنع جاهز مستأجر من (مدن) — 3,500 م²": 2_400_000,
            "خطوط المعالجة والطهي والتبريد السريع والتعبئة": 7_100_000,
            "غرف تبريد وتجميد وأنظمة سلامة غذائية HACCP/ISO 22000": 1_950_000,
            "مركبات نقل مبرد (4) ومناولة داخلية": 950_000,
            "أنظمة ERP وتتبع دفعات ومختبر جودة": 700_000,
        },
        depreciation_years={
            "تهيئة وتجهيز مصنع جاهز مستأجر من (مدن) — 3,500 م²": 10,
            "خطوط المعالجة والطهي والتبريد السريع والتعبئة": 10,
            "غرف تبريد وتجميد وأنظمة سلامة غذائية HACCP/ISO 22000": 10,
            "مركبات نقل مبرد (4) ومناولة داخلية": 6,
            "أنظمة ERP وتتبع دفعات ومختبر جودة": 5,
        },
        preopening={
            "رخصة صناعية وتسجيل منتجات في الهيئة العامة للغذاء والدواء": 350_000,
            "دراسات هندسية وإشراف وتهيئة": 300_000,
            "إيجار مقدم وضمانات (مدن)": 400_000,
            "توظيف وتدريب وتشغيل تجريبي واعتمادات العملاء": 620_000,
            "احتياطي طوارئ 8%": 1_050_000,
        },
        working_capital_injection=2_150_000,
        maintenance_capex_pct=0.022,
        revenue=[11_500_000, 21_000_000, 29_800_000, 36_000_000, 40_500_000],
        cogs_pct=[0.695, 0.655, 0.628, 0.618, 0.612],
        fixed_opex=[6_500_000, 7_500_000, 8_400_000, 9_000_000, 9_500_000],
        ar_days=62, ap_days=48, inventory_days=45,
        debt=8_500_000, debt_rate=0.035, debt_tenor=10, grace_years=2,
        regime="zakat",
        exit_ebitda_multiple=5.5,
        wacc=0.098,
        notes={
            "قاعدة الإيراد": "طاقة 3,600 طن/سنة؛ استغلال 32% سنة 1 ← 82% سنة 5؛ متوسط سعر 15.6 ريال/كجم",
            "التمويل": "افتراض تمويل صندوق التنمية الصناعية بنسبة تصل إلى 75% من التكلفة الاستثمارية — يخضع للتحقق",
            "قرار هيكلي": "استئجار مصنع جاهز من (مدن) بدل البناء — يخفض التكلفة الاستثمارية نحو 6.3 مليون "
                          "ويُبقي المشروع داخل الشريحة الرأسمالية المستهدفة",
        },
    )
    return p


# ============================================================================
# الفرصة (د) — سلسلة حضانات ورياض أطفال (3 فروع) — الرياض
# ============================================================================

def project_d():
    p = Project(
        key="D",
        name_ar="سلسلة حضانات ورياض أطفال — 3 فروع، الرياض",
        capex_items={
            "تشطيب وتجهيز 3 مبانٍ مستأجرة (800 م² للفرع)": 6_240_000,
            "أثاث ووسائل تعليمية وملاعب وتجهيزات سلامة": 1_860_000,
            "أنظمة إدارة ومتابعة وكاميرات وتطبيق أولياء الأمور": 540_000,
            "منصة مركزية ومناهج وهوية تجارية ونظام تدريب": 700_000,
        },
        depreciation_years={
            "تشطيب وتجهيز 3 مبانٍ مستأجرة (800 م² للفرع)": 8,
            "أثاث ووسائل تعليمية وملاعب وتجهيزات سلامة": 6,
            "أنظمة إدارة ومتابعة وكاميرات وتطبيق أولياء الأمور": 5,
            "منصة مركزية ومناهج وهوية تجارية ونظام تدريب": 5,
        },
        preopening={
            "تراخيص وزارة التعليم والدفاع المدني واستشارات": 250_000,
            "ضمانات ومقدم إيجار للمواقع الثلاثة": 900_000,
            "استقطاب وتدريب كوادر وتسويق ما قبل الافتتاح": 750_000,
            "احتياطي طوارئ 8%": 900_000,
        },
        working_capital_injection=1_500_000,
        maintenance_capex_pct=0.020,
        revenue=[3_600_000, 7_300_000, 9_400_000, 11_100_000, 12_300_000],
        cogs_pct=[0.500, 0.460, 0.440, 0.432, 0.428],
        fixed_opex=[2_400_000, 2_850_000, 3_050_000, 3_150_000, 3_250_000],
        # رأس مال عامل سالب: الرسوم الدراسية تُحصَّل مقدماً (إيراد مؤجل)
        ar_days=-55, ap_days=25, inventory_days=0,
        debt=3_000_000, debt_rate=0.085, debt_tenor=6, grace_years=1,
        regime="zakat",
        exit_ebitda_multiple=7.0,
        wacc=0.115,
        notes={
            "قاعدة الإيراد": "540 مقعداً (180/فرع)؛ إشغال 31% سنة 1 ← 91% سنة 5؛ "
                             "متوسط رسوم 22,000 ريال/طفل/سنة",
            "ميزة نقدية": "التحصيل المقدم للرسوم يولّد رأس مال عامل سالباً — يمول النمو ذاتياً",
        },
    )
    return p


# ============================================================================

FACTORIES = {"A": project_a, "B": project_b, "C": project_c, "D": project_d}

REV_DELTAS = [-0.25, -0.15, 0.0, 0.15, 0.25]
MARGIN_DELTAS = [-0.04, -0.02, 0.0, 0.02, 0.04]


def main():
    out = {"currency": "SAR", "horizon_years": 5, "projects": {}}

    for key, base_factory in FACTORIES.items():
        # 1) تحجيم رأس المال العامل بما يضمن سيولة موجبة + احتياطي 3 أشهر
        sized_wc = size_working_capital(base_factory, buffer_months=3.0)

        def factory(_f=base_factory, _wc=sized_wc):
            p = _f()
            p.working_capital_injection = _wc
            return p

        p = factory()
        res = p.build()

        # سيناريو الملكية الأجنبية (ضريبة دخل 20%)
        p_cit = factory()
        p_cit.regime = "cit"
        res_cit = p_cit.build()

        # سيناريوهات متشائم/متفائل
        p_down = factory()
        p_down.revenue = [r * 0.78 for r in p_down.revenue]
        p_down.cogs_pct = [c + 0.03 for c in p_down.cogs_pct]
        p_down.fixed_opex = [f * 1.05 for f in p_down.fixed_opex]
        res_down = p_down.build()

        p_up = factory()
        p_up.revenue = [r * 1.18 for r in p_up.revenue]
        p_up.cogs_pct = [c - 0.02 for c in p_up.cogs_pct]
        res_up = p_up.build()

        out["projects"][key] = {
            "name_ar": p.name_ar,
            "capex_items": p.capex_items,
            "preopening": p.preopening,
            "working_capital_injection": p.working_capital_injection,
            "funding": {"equity": p.equity, "debt": p.debt, "debt_rate": p.debt_rate,
                        "tenor": p.debt_tenor, "grace": p.grace_years},
            "notes": p.notes,
            "base": res,
            "cit_scenario": {"project_irr": res_cit["metrics"]["project_irr"],
                             "equity_irr": res_cit["metrics"]["equity_irr"],
                             "npv_at_wacc": res_cit["metrics"]["npv_at_wacc"]},
            "downside": {"project_irr": res_down["metrics"]["project_irr"],
                         "equity_irr": res_down["metrics"]["equity_irr"],
                         "npv_at_wacc": res_down["metrics"]["npv_at_wacc"],
                         "y5_ebitda": res_down["rows"][-1]["ebitda"],
                         "min_dscr": res_down["metrics"]["min_dscr"]},
            "upside": {"project_irr": res_up["metrics"]["project_irr"],
                       "equity_irr": res_up["metrics"]["equity_irr"],
                       "npv_at_wacc": res_up["metrics"]["npv_at_wacc"]},
            "sensitivity": {
                "rev_deltas": REV_DELTAS, "margin_deltas": MARGIN_DELTAS,
                "project_irr_grid": sensitivity(factory, REV_DELTAS, MARGIN_DELTAS),
            },
        }

    with open("model_output.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)

    # ملخص للطباعة على الشاشة
    for key, d in out["projects"].items():
        m = d["base"]["metrics"]
        print(f"\n=== {key}: {d['name_ar']}")
        print(f"  التكلفة الكلية      : {m['total_project_cost']:,.0f} ريال "
              f"(حقوق ملكية {m['equity']:,.0f} / دين {m['debt']:,.0f})")
        for r in d["base"]["rows"]:
            print(f"  س{r['year']}  إيراد {r['revenue']:>12,.0f} | "
                  f"إجمالي {r['gross_margin']*100:5.1f}% | "
                  f"EBITDA {r['ebitda']:>11,.0f} ({r['ebitda_margin']*100:5.1f}%) | "
                  f"صافي {r['net_income']:>11,.0f} | FCFF {r['fcff']:>11,.0f}"
              + (f" | DSCR {r['dscr']:.2f}" if r['dscr'] else ""))
        print(f"  IRR المشروع {m['project_irr']*100:.1f}% | IRR الملكية "
              f"{m['equity_irr']*100:.1f}% | NPV@{m['wacc']*100:.1f}% "
              f"{m['npv_at_wacc']:,.0f}")
        fmt = lambda v, s="{:.2f}": s.format(v) if v is not None else "لا يتحقق"
        print(f"  الاسترداد {fmt(m['payback_years'])} سنة (مخصوم "
              f"{fmt(m['discounted_payback_years'])}) | مضاعف النقد "
              f"{fmt(m['moic_equity'])}x | أدنى DSCR (بعد السماح) {fmt(m['min_dscr'])}")
        print(f"  أدنى رصيد نقدي {m['min_cash_balance']:,.0f} ريال (السنة "
              f"{m['min_cash_year']}) — كفاية السيولة: "
              f"{'نعم' if m['cash_adequate'] else 'لا — يلزم زيادة الحقنة'}")
        print(f"  تعادل السنة 5: {m['breakeven_revenue_y5']:,.0f} ريال "
              f"({m['breakeven_pct_of_y5']*100:.0f}% من إيراد السنة 5)")
        print(f"  متشائم IRR {d['downside']['project_irr']*100:.1f}% | "
              f"متفائل IRR {d['upside']['project_irr']*100:.1f}% | "
              f"ملكية أجنبية (ض.دخل 20%) IRR {d['cit_scenario']['project_irr']*100:.1f}%")

    print("\nتم إنشاء model_output.json")


if __name__ == "__main__":
    main()
