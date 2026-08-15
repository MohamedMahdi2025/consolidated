#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
النموذج الكمّي لدراسة جدوى شركة دعاية وإعلان متوسطة الحجم — السعودية
مع مصنع لوحات وإعلانات داخلي، وذراع فعاليات ومعارض.

أربع وحدات:

  1) تحجيم السوق      — الإعلان + الفعاليات والمعارض، وسلسلة الاشتقاق كاملة.
  2) موسمية الفعاليات — التوزيع الشهري للطلب وأثره على السيولة والطاقة.
     هذه الوحدة تكشف أخطر خصائص هذا النشاط: الفارق بين الذروة والقاع.
  3) اقتصاديات المصنع — هل يستحق التصنيع الداخلي؟ مقارنة كاملة بمصنع وبدونه.
  4) النموذج المالي   — قوائم الدخل والتدفقات والعائد للسيناريوهين.

    python3 agency_model.py   ->  agency_output.json
"""

import json
from engine import Project, size_working_capital, sensitivity, irr, npv

# ============================================================================
# 1) تحجيم السوق
# ============================================================================

def market_module():
    """سلسلة اشتقاق صريحة لسوقين منفصلين يخدمهما نفس الكيان."""

    # ── سوق الإعلان ──
    digital_ad_bn_usd = 4.68              # الإنفاق الرقمي 2026
    digital_growth = 0.168
    dooh_mn_usd_2025 = 220.2              # الإعلان الخارجي الرقمي
    dooh_cagr = 0.0981

    # الوكالة المتوسطة لا تنافس على الإنفاق الإعلامي (شراء المساحات) بل على
    # الإنتاج والتنفيذ: الهوية، المحتوى، اللوحات، التفعيل. نقدّر حصة الإنتاج
    # والتنفيذ بـ18% من الإنفاق الإعلاني الكلي — الباقي شراء إعلامي ومنصات.
    production_share = 0.18

    # ── سوق الفعاليات والمعارض ──
    mice_bn_usd_2026 = 3.54
    mice_cagr = 0.109
    exhibitions_share = 0.401             # حصة المعارض من سوق الفعاليات

    # بناء الأجنحة والإنتاج الميداني حصة من إنفاق المعارض
    stand_build_share = 0.22

    usd = 3.75                            # ريال لكل دولار

    ad_production_bn_sar = digital_ad_bn_usd * production_share * usd
    exhibitions_bn_usd = mice_bn_usd_2026 * exhibitions_share
    stand_build_bn_sar = exhibitions_bn_usd * stand_build_share * usd

    tam = ad_production_bn_sar + stand_build_bn_sar

    # السوق القابل للخدمة: الرياض وجدة والشرقية، ومشاريع في نطاق قدرتنا
    geo_share = 0.62
    size_share = 0.45                     # المشاريع في نطاق 150 ألف – 3 ملايين
    sam = tam * geo_share * size_share

    som_y5_sar = 57_000_000
    return {
        "الإنفاق الإعلاني الرقمي 2026 (مليار دولار)": digital_ad_bn_usd,
        "نموه السنوي": digital_growth,
        "الإعلان الخارجي الرقمي 2025 (مليون دولار)": dooh_mn_usd_2025,
        "نموه السنوي المركّب": dooh_cagr,
        "حصة الإنتاج والتنفيذ من الإنفاق الإعلاني": production_share,
        "سوق إنتاج الإعلان (مليار ريال)": round(ad_production_bn_sar, 2),
        "سوق الفعاليات والمعارض 2026 (مليار دولار)": mice_bn_usd_2026,
        "نموه السنوي المركّب": mice_cagr,
        "حصة المعارض منه": exhibitions_share,
        "حصة بناء الأجنحة والإنتاج الميداني": stand_build_share,
        "سوق بناء الأجنحة (مليار ريال)": round(stand_build_bn_sar, 2),
        "السوق الكلي TAM (مليار ريال)": round(tam, 2),
        "الحصة الجغرافية": geo_share,
        "حصة نطاق حجم المشاريع": size_share,
        "السوق القابل للخدمة SAM (مليار ريال)": round(sam, 2),
        "إيرادنا المستهدف سنة 5 (مليون ريال)": som_y5_sar / 1e6,
        "نسبتنا من السوق القابل للخدمة": round(som_y5_sar / (sam * 1e9), 4),
    }


# ============================================================================
# 2) موسمية الفعاليات — أخطر ما في هذا النشاط
# ============================================================================

# مؤشر الطلب الشهري النسبي. موسم الرياض من أكتوبر إلى مارس، ورمضان والصيف
# قاعان عميقان. أرقام المعارض تتبع التقويم نفسه لأن قاعات العرض تُحجز فيه.
MONTHS = ["يناير","فبراير","مارس","أبريل","مايو","يونيو",
          "يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
EVENTS_INDEX  = [1.15, 1.20, 1.10, 0.70, 0.85, 0.60, 0.50, 0.55, 1.05, 1.35, 1.40, 1.25]
# اللوحات أقل موسمية بكثير: تجهيز المحلات والامتثال البلدي يجري طوال العام
SIGNAGE_INDEX = [1.05, 1.05, 1.00, 0.90, 0.95, 0.90, 0.85, 0.90, 1.10, 1.15, 1.10, 1.05]
CREATIVE_INDEX= [1.10, 1.05, 1.00, 0.85, 0.95, 0.90, 0.80, 0.85, 1.10, 1.15, 1.15, 1.10]


def _normalize(idx):
    s = sum(idx)
    return [i * 12 / s for i in idx]


def seasonality_module(y5_events, y5_signage, y5_creative, y5_fixed_opex):
    """يوزّع إيراد السنة الخامسة شهرياً ويقيس الفارق بين الذروة والقاع،
    ثم يحسب أثره على الربح الشهري مقابل مصاريف ثابتة مستوية."""
    ev, sg, cr = (_normalize(EVENTS_INDEX), _normalize(SIGNAGE_INDEX),
                  _normalize(CREATIVE_INDEX))
    monthly_fixed = y5_fixed_opex / 12
    # هوامش إجمالية للسنة الخامسة حسب الخط
    gm = {"events": 0.38, "signage": 0.50, "creative": 0.58}

    rows = []
    for i, m in enumerate(MONTHS):
        e = y5_events / 12 * ev[i]
        s = y5_signage / 12 * sg[i]
        c = y5_creative / 12 * cr[i]
        total = e + s + c
        gross = e * gm["events"] + s * gm["signage"] + c * gm["creative"]
        rows.append({"month": m, "events": e, "signage": s, "creative": c,
                     "revenue": total, "gross_profit": gross,
                     "ebitda": gross - monthly_fixed})

    ev_only_peak = max(r["events"] for r in rows)
    ev_only_trough = min(r["events"] for r in rows)
    rev_peak = max(r["revenue"] for r in rows)
    rev_trough = min(r["revenue"] for r in rows)

    # نفس التمرين لو كانت الشركة فعاليات فقط (بلا مصنع ولا إبداع)
    events_only = [y5_events / 12 * ev[i] for i in range(12)]
    eo_fixed = y5_fixed_opex * 0.55 / 12
    eo_ebitda = [x * gm["events"] - eo_fixed for x in events_only]

    return {
        "monthly": rows,
        "ذروة الفعاليات وحدها": ev_only_peak,
        "قاع الفعاليات وحدها": ev_only_trough,
        "نسبة الذروة إلى القاع — الفعاليات": round(ev_only_peak / ev_only_trough, 2),
        "ذروة الإيراد الكلي": rev_peak,
        "قاع الإيراد الكلي": rev_trough,
        "نسبة الذروة إلى القاع — كل الخطوط": round(rev_peak / rev_trough, 2),
        "أشهر بأرباح تشغيل سالبة (كل الخطوط)": sum(1 for r in rows if r["ebitda"] < 0),
        "أشهر بأرباح تشغيل سالبة (فعاليات فقط)": sum(1 for x in eo_ebitda if x < 0),
    }


# ============================================================================
# 3 و 4) النموذج المالي — سيناريوهان
# ============================================================================

# خطوط الإيراد بملايين الريالات
EVENTS   = [6.0, 11.5, 17.0, 21.5, 25.0]
SIGNAGE  = [4.5,  8.5, 13.0, 17.0, 20.0]
CREATIVE = [2.5,  5.0,  7.5, 10.0, 12.0]

# نسب التكلفة المباشرة — مع مصنع داخلي
COGS_EVENTS_IN   = [0.680, 0.660, 0.645, 0.632, 0.620]
COGS_SIGNAGE_IN  = [0.580, 0.555, 0.530, 0.510, 0.500]
COGS_CREATIVE    = [0.480, 0.455, 0.435, 0.425, 0.420]

# بدون مصنع: اللوحات تُشترى جاهزة من الباطن، والأجنحة تُصنَّع خارجياً
COGS_EVENTS_OUT  = [0.740, 0.722, 0.708, 0.696, 0.685]
COGS_SIGNAGE_OUT = [0.790, 0.778, 0.768, 0.760, 0.755]

FACTORY_CAPEX = {
    "طابعة UV مسطحة كبيرة الحجم": 950_000,
    "شاحنة تركيب برافعة ومركبتا خدمة": 680_000,
    "ماكينة قص ليزر ألياف للمعادن (1.5 ك.و)": 620_000,
    "خط طلاء إلكتروستاتيكي (بودرة) وفرن": 480_000,
    "مكبس ثني ومقص ومثقاب وعدد ورشة معادن": 430_000,
    "ماكينة CNC راوتر (2×3 م)": 380_000,
    "طابعة لفائف سولفنت 3.2 م وقاطع فينيل": 320_000,
    "ورشة نجارة: منشار طاولة وحواف وشفط غبار": 310_000,
    "ماكينة ثني الحروف البارزة ومعدات لحام": 240_000,
    "رافعة شوكية ومعدات مناولة": 220_000,
    "معدات تجميع وحدات LED وفحص": 180_000,
    "تهيئة المصنع: كهرباء ثلاثية وضغط هواء وشفط وسلامة": 720_000,
}

AGENCY_CAPEX = {
    "معدات فعاليات قابلة لإعادة الاستخدام (هياكل، شاشات LED، إضاءة، تراس)": 1_650_000,
    "استوديو إنتاج محتوى: كاميرات وإضاءة وصوت ومونتاج": 850_000,
    "مكاتب وتأثيث وأجهزة وشبكة": 620_000,
    "أنظمة: تخطيط موارد وإدارة مشاريع وأرشفة تصميم": 430_000,
    "مستودع الفعاليات: رفوف وصناديق نقل": 260_000,
}

PREOPENING_WITH = {
    "احتياطي طوارئ 8%": 1_020_000,
    "استقطاب وتدريب الفريق التأسيسي": 850_000,
    "ضمانات ومقدم إيجار (مصنع ومكتب ومستودع)": 720_000,
    "هوية الشركة والموقع وأعمال مرجعية أولى": 620_000,
    "تأسيس وتراخيص ورخصة صناعية وتصنيف": 480_000,
}

FIXED_WITH = [7_200_000, 9_800_000, 12_500_000, 14_800_000, 16_500_000]
# بدون مصنع: يسقط رواتب المصنع وإيجاره وصيانته
FIXED_WITHOUT = [5_150_000, 7_100_000,  9_100_000, 10_800_000, 12_050_000]


# بيع طاقة المصنع للغير: وكالات أخرى، مقاولو تشطيب، سلاسل تجزئة، منظمو معارض.
# هذا هو الفرق بين مصنع يخدم الطلب الداخلي وحده ومصنع يعمل كوحدة أعمال.
EXTERNAL      = [1.5, 4.0, 7.5, 11.0, 14.0]
COGS_EXTERNAL = [0.620, 0.600, 0.585, 0.572, 0.560]
FIXED_EXT_ADD = [400_000, 700_000, 1_000_000, 1_200_000, 1_400_000]


def revenue_build(with_factory=True, external=False):
    ce = COGS_EVENTS_IN if with_factory else COGS_EVENTS_OUT
    cs = COGS_SIGNAGE_IN if with_factory else COGS_SIGNAGE_OUT
    rows = []
    for i in range(5):
        e, s, c = EVENTS[i] * 1e6, SIGNAGE[i] * 1e6, CREATIVE[i] * 1e6
        x = EXTERNAL[i] * 1e6 if external else 0.0
        total = e + s + c + x
        cogs = (e * ce[i] + s * cs[i] + c * COGS_CREATIVE[i]
                + x * COGS_EXTERNAL[i])
        rows.append({
            "year": i + 1, "events": e, "signage": s, "creative": c,
            "external": x, "revenue": total, "cogs": cogs,
            "cogs_pct": cogs / total, "gross_margin": 1 - cogs / total,
            "gross_profit": total - cogs,
        })
    return rows


def make_factory(with_factory=True, external=False):
    rev = revenue_build(with_factory, external)
    capex = {**AGENCY_CAPEX}
    if with_factory:
        capex = {**FACTORY_CAPEX, **AGENCY_CAPEX}
    lives = {k: 8 for k in FACTORY_CAPEX}
    lives.update({
        "معدات فعاليات قابلة لإعادة الاستخدام (هياكل، شاشات LED، إضاءة، تراس)": 6,
        "استوديو إنتاج محتوى: كاميرات وإضاءة وصوت ومونتاج": 5,
        "مكاتب وتأثيث وأجهزة وشبكة": 5,
        "أنظمة: تخطيط موارد وإدارة مشاريع وأرشفة تصميم": 5,
        "مستودع الفعاليات: رفوف وصناديق نقل": 8,
        "شاحنة تركيب برافعة ومركبتا خدمة": 6,
        "رافعة شوكية ومعدات مناولة": 7,
    })
    pre = dict(PREOPENING_WITH)
    if not with_factory:
        pre = {**PREOPENING_WITH,
               "ضمانات ومقدم إيجار (مصنع ومكتب ومستودع)": 420_000,
               "تأسيس وتراخيص ورخصة صناعية وتصنيف": 310_000,
               "احتياطي طوارئ 8%": 640_000}

    def factory():
        return Project(
            key="AGENCY" if with_factory else "AGENCY_NF",
            name_ar=("شركة دعاية وإعلان متكاملة مع مصنع لوحات — الرياض"
                     if with_factory else
                     "شركة دعاية وإعلان بلا مصنع (تصنيع من الباطن) — الرياض"),
            capex_items=capex,
            depreciation_years=lives,
            preopening=pre,
            working_capital_injection=8_000_000,
            maintenance_capex_pct=0.020 if with_factory else 0.014,
            revenue=[r["revenue"] for r in rev],
            cogs_pct=[r["cogs_pct"] for r in rev],
            fixed_opex=([f + x for f, x in zip(FIXED_WITH, FIXED_EXT_ADD)]
                        if external else
                        (FIXED_WITH if with_factory else FIXED_WITHOUT)),
            # الوكالات تُحصّل ببطء، والفعاليات تُنفق قبل الحدث بأسابيع
            ar_days=85, ap_days=48,
            inventory_days=30 if with_factory else 10,
            debt=6_000_000 if with_factory else 3_000_000,
            debt_rate=0.080, debt_tenor=7, grace_years=2,
            regime="zakat",
            exit_ebitda_multiple=6.0 if with_factory else 5.5,
            wacc=0.115,
        )
    return factory, rev


def build(with_factory=True, external=False):
    factory, rev = make_factory(with_factory, external)
    wc = size_working_capital(factory, buffer_months=3.0)

    def sized(_wc=wc):
        p = factory()
        p.working_capital_injection = _wc
        return p

    base = sized().build()

    p_dn = sized()
    p_dn.revenue = [r * 0.75 for r in p_dn.revenue]
    p_dn.cogs_pct = [c + 0.03 for c in p_dn.cogs_pct]
    p_dn.fixed_opex = [f * 1.05 for f in p_dn.fixed_opex]
    down = p_dn.build()

    p_up = sized()
    p_up.revenue = [r * 1.20 for r in p_up.revenue]
    p_up.cogs_pct = [c - 0.02 for c in p_up.cogs_pct]
    up = p_up.build()

    p_cit = sized(); p_cit.regime = "cit"
    cit = p_cit.build()

    rev_d = [-0.25, -0.15, 0.0, 0.15, 0.25]
    mar_d = [-0.03, -0.015, 0.0, 0.015, 0.03]

    return {
        "revenue_build": rev,
        "capex_items": sized().capex_items,
        "preopening": sized().preopening,
        "working_capital_injection": wc,
        "funding": {"equity": sized().equity, "debt": sized().debt,
                    "rate": sized().debt_rate, "tenor": sized().debt_tenor,
                    "grace": sized().grace_years},
        "base": base,
        "downside_irr": down["metrics"]["project_irr"],
        "upside_irr": up["metrics"]["project_irr"],
        "cit_irr": cit["metrics"]["project_irr"],
        "sensitivity": {"rev_deltas": rev_d, "margin_deltas": mar_d,
                        "grid": sensitivity(sized, rev_d, mar_d)},
    }


# ============================================================================

def incremental(base, alt):
    """العائد الداخلي على القرار وحده: الفرق بين مجموعتي التدفقات.

    مقارنة العائد الكلي بين خيارين مضلّلة حين يختلف حجم رأس المال؛
    السؤال الصحيح هو: ما عائد الريال الإضافي المستثمَر في المصنع؟"""
    f_base = base["base"]["project_flows"]
    f_alt = alt["base"]["project_flows"]
    delta = [b - a for b, a in zip(f_base, f_alt)]
    return {"incremental_flows": delta, "incremental_irr": irr(delta),
            "incremental_npv": npv(0.115, delta),
            "extra_capital": -delta[0]}


def main():
    with_f = build(True)
    without_f = build(False)
    with_ext = build(True, external=True)

    season = seasonality_module(EVENTS[4] * 1e6, SIGNAGE[4] * 1e6,
                                CREATIVE[4] * 1e6, FIXED_WITH[4])

    out = {"currency": "SAR",
           "market_sizing": market_module(),
           "seasonality": season,
           "with_factory": with_f,
           "without_factory": without_f,
           "with_factory_external": with_ext}

    print("=" * 76)
    print("1) تحجيم السوق")
    print("=" * 76)
    for k, v in out["market_sizing"].items():
        print(f"  {k}: {v}")

    print("\n" + "=" * 76)
    print("2) موسمية السنة الخامسة")
    print("=" * 76)
    for r in season["monthly"]:
        bar = "█" * int(r["revenue"] / 400_000)
        print(f"  {r['month']:>7} {r['revenue']:>10,.0f} | EBITDA {r['ebitda']:>9,.0f} {bar}")
    for k in ("نسبة الذروة إلى القاع — الفعاليات", "نسبة الذروة إلى القاع — كل الخطوط",
              "أشهر بأرباح تشغيل سالبة (كل الخطوط)", "أشهر بأرباح تشغيل سالبة (فعاليات فقط)"):
        print(f"  {k}: {season[k]}")

    for label, d in (("مع مصنع — طلب داخلي فقط", with_f),
                     ("بدون مصنع", without_f),
                     ("مع مصنع + بيع للغير", with_ext)):
        m = d["base"]["metrics"]
        print("\n" + "=" * 76)
        print(f"3) النموذج المالي — {label}")
        print("=" * 76)
        print(f"  التكلفة الكلية {m['total_project_cost']:,.0f} "
              f"(ملكية {d['funding']['equity']:,.0f} / دين {d['funding']['debt']:,.0f}) "
              f"| رأس مال عامل {d['working_capital_injection']:,.0f}")
        for r, rb in zip(d["base"]["rows"], d["revenue_build"]):
            print(f"  س{r['year']} إيراد {r['revenue']:>12,.0f} | إجمالي {rb['gross_margin']*100:5.1f}% | "
                  f"EBITDA {r['ebitda']:>11,.0f} ({r['ebitda_margin']*100:5.1f}%) | "
                  f"صافي {r['net_income']:>11,.0f} | نقد {r['cash_balance']:>11,.0f}")
        print(f"  IRR {m['project_irr']*100:.1f}% | ملكية {m['equity_irr']*100:.1f}% | "
              f"NPV {m['npv_at_wacc']:,.0f} | استرداد {m['payback_years']:.2f}س | "
              f"مضاعف {m['moic_equity']:.2f}x")
        print(f"  أدنى DSCR {m['min_dscr']:.2f} | أدنى نقد {m['min_cash_balance']:,.0f} "
              f"(س{m['min_cash_year']}) | تعادل س5 {m['breakeven_pct_of_y5']*100:.0f}%")
        print(f"  متشائم {d['downside_irr']*100:.1f}% | متفائل {d['upside_irr']*100:.1f}%")

    print("\n" + "=" * 76)
    print("4) حكم المصنع — التحليل التفاضلي")
    print("=" * 76)
    for label, alt in (("مصنع للطلب الداخلي فقط", with_f),
                       ("مصنع + بيع طاقته للغير", with_ext)):
        inc = incremental(alt, without_f)
        a, b = alt["base"]["metrics"], without_f["base"]["metrics"]
        print(f"\n  {label} (مقابل بدون مصنع):")
        print(f"    رأس المال الإضافي        : {inc['extra_capital']:>+13,.0f}")
        print(f"    العائد على الإضافة وحدها : {inc['incremental_irr']*100:>+13.1f}%")
        print(f"    القيمة الحالية للإضافة   : {inc['incremental_npv']:>+13,.0f}")
        print(f"    فرق العائد الكلي         : {(a['project_irr']-b['project_irr'])*100:>+13.1f} نقطة")
        print(f"    فرق القيمة الحالية       : {a['npv_at_wacc']-b['npv_at_wacc']:>+13,.0f}")
        print(f"    فرق أرباح التشغيل س5     : {alt['base']['rows'][-1]['ebitda']-without_f['base']['rows'][-1]['ebitda']:>+13,.0f}")
        print(f"    فرق السيناريو المتشائم   : {(alt['downside_irr']-without_f['downside_irr'])*100:>+13.1f} نقطة")
        alt['incremental_vs_no_factory'] = {k: v for k, v in inc.items() if k != 'incremental_flows'}

    json.dump(out, open("agency_output.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("\nتم إنشاء agency_output.json")


if __name__ == "__main__":
    main()
