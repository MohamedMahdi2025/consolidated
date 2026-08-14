#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
النموذج الكمّي لدراسة مشروع مقاولات وتشغيل وصيانة الطاقة الشمسية الموزّعة — السعودية

ثلاث وحدات مستقلة:

  1) اقتصاديات العميل   — هل يوفّر النظام الشمسي مالاً للمنشأة المشتركة أصلاً؟
                          هذا أساس الطلب؛ إن سقط سقط المشروع كله.
  2) تحجيم السوق        — من الطاقة المضافة سنوياً إلى الحصة القابلة للالتقاط.
  3) النموذج المالي     — قوائم الدخل والتدفقات والعائد للشركة نفسها.

    python3 solar_model.py   ->  solar_output.json
"""

import json
from engine import Project, size_working_capital, sensitivity, irr, npv

SAR = "ريال"

# ============================================================================
# 1) اقتصاديات العميل — لماذا يشتري أحدٌ هذا المنتج؟
# ============================================================================

# إنتاجية النظام في المملكة بعد كل الفواقد (اتساخ، حرارة، أسلاك، محوّلات).
# الإشعاع في نجد والمنطقة الشرقية من الأعلى عالمياً، لكن الحرارة والاتساخ
# يقتطعان جزءاً معتبراً — لذلك 1,800 لا 2,100.
YIELD_KWH_PER_KWP = 1_800

# تعريفة الكهرباء حسب الفئة (ريال/كيلوواط ساعة)
TARIFFS = {
    "تجاري — استهلاك يتجاوز 6,000 ك.و.س شهرياً": 0.32,
    "تجاري — استهلاك دون 6,000 ك.و.س شهرياً": 0.22,
    "صناعي": 0.20,
}

# سعر النظام تسليم مفتاح للعميل (ريال/واط ذروة) وكلفة التشغيل والصيانة
SYSTEM_PRICE_PER_WP = 2.80
OM_COST_PER_KWP_YEAR = 65.0
DEGRADATION = 0.005          # تدهور سنوي في الإنتاج
ASSET_LIFE = 25              # عمر النظام بالسنوات
CUSTOMER_DISCOUNT = 0.09     # معدل خصم العميل


def customer_case(tariff, price_per_wp=SYSTEM_PRICE_PER_WP,
                  om=OM_COST_PER_KWP_YEAR, size_kwp=1_000,
                  tariff_growth=0.0):
    """اقتصاديات نظام لدى العميل: الاسترداد والعائد على مدى عمر الأصل."""
    capex = size_kwp * 1_000 * price_per_wp
    flows = [-capex]
    cum, payback = -capex, None
    for y in range(ASSET_LIFE):
        gen = size_kwp * YIELD_KWH_PER_KWP * (1 - DEGRADATION) ** y
        price = tariff * (1 + tariff_growth) ** y
        net = gen * price - size_kwp * om
        flows.append(net)
        prev = cum
        cum += net
        if payback is None and prev < 0 <= cum:
            payback = y + (-prev / net)
    return {
        "capex": capex,
        "year1_saving": flows[1],
        "payback_years": payback,
        "irr": irr(flows),
        "npv": npv(CUSTOMER_DISCOUNT, flows),
        "lifetime_net": sum(flows[1:]),
    }


def customer_module():
    out = {"assumptions": {
        "الإنتاجية (ك.و.س لكل ك.و.ذ سنوياً)": YIELD_KWH_PER_KWP,
        "سعر النظام (ريال/واط)": SYSTEM_PRICE_PER_WP,
        "كلفة التشغيل والصيانة (ريال/ك.و.ذ سنوياً)": OM_COST_PER_KWP_YEAR,
        "التدهور السنوي": DEGRADATION, "عمر الأصل": ASSET_LIFE,
    }, "segments": {}}

    for name, tariff in TARIFFS.items():
        base = customer_case(tariff)
        # حساسية الاسترداد لسعر النظام
        by_price = {f"{p:.2f}": customer_case(tariff, price_per_wp=p)["payback_years"]
                    for p in (2.40, 2.60, 2.80, 3.00, 3.20)}
        # أثر رفع التعرفة مستقبلاً (إصلاح الدعم)
        by_growth = {f"{g:.0%}": customer_case(tariff, tariff_growth=g)["payback_years"]
                     for g in (0.0, 0.02, 0.04)}
        out["segments"][name] = {
            "tariff": tariff, **base,
            "payback_by_system_price": by_price,
            "payback_by_tariff_growth": by_growth,
        }
    return out


# ============================================================================
# 2) تحجيم السوق — من الطاقة الوطنية إلى الحصة القابلة للالتقاط
# ============================================================================

def market_module():
    """سلسلة تحجيم صريحة: كل خطوة قابلة للاعتراض على حدة."""
    installed_2026_gw, installed_2031_gw = 13.47, 52.72
    additions_gw = installed_2031_gw - installed_2026_gw
    avg_annual_gw = additions_gw / 5

    # المرافق الكبرى تستحوذ على 70–80% من الإضافات السنوية؛ نأخذ الحد الأعلى
    # تحفظاً، فيتبقى للتوزيع 20%، ويقتسمها التجاري والصناعي مع السكني وخارج الشبكة.
    distributed_share = 0.20
    ci_share_of_distributed = 0.45          # التجاري والصناعي من التوزيع
    ci_mw_per_year = avg_annual_gw * 1_000 * distributed_share * ci_share_of_distributed

    price = 2.70                             # ريال/واط — متوسط الفترة
    tam_sar = ci_mw_per_year * 1_000_000 * price

    # السوق القابل للخدمة: الرياض والمنطقة الشرقية والقصيم — نحو 55% من الطلب
    sam_ratio = 0.55
    sam_sar = tam_sar * sam_ratio

    som_mw_y5 = 22.0                         # حصتنا المستهدفة في السنة الخامسة
    som_ratio = som_mw_y5 / (ci_mw_per_year * sam_ratio)

    return {
        "القدرة المركبة 2026 (غيغاواط)": installed_2026_gw,
        "القدرة المتوقعة 2031 (غيغاواط)": installed_2031_gw,
        "متوسط الإضافات السنوية (غيغاواط)": round(avg_annual_gw, 2),
        "حصة التوليد الموزّع من الإضافات": distributed_share,
        "حصة التجاري والصناعي من الموزّع": ci_share_of_distributed,
        "الطلب السنوي على التجاري والصناعي (ميغاواط)": round(ci_mw_per_year, 1),
        "متوسط السعر (ريال/واط)": price,
        "السوق الكلي TAM (مليار ريال سنوياً)": round(tam_sar / 1e9, 2),
        "السوق القابل للخدمة SAM (مليار ريال سنوياً)": round(sam_sar / 1e9, 2),
        "حصتنا المستهدفة سنة 5 (ميغاواط)": som_mw_y5,
        "نسبتها من السوق القابل للخدمة": round(som_ratio, 4),
    }


# ============================================================================
# 3) النموذج المالي للشركة
# ============================================================================

# خطة التنفيذ بالميغاواط وأسعار البيع المتوقعة
MW_INSTALLED   = [3.5, 7.5, 12.5, 17.5, 22.0]
EPC_PRICE_WP   = [2.85, 2.75, 2.65, 2.55, 2.48]     # ريال/واط — ينخفض بالمنافسة
OM_BASE_AVG_MW = [1.2, 6.1, 15.6, 29.5, 48.3]       # متوسط القاعدة المخدومة
OM_PRICE_KWP   = 65_000                              # ريال لكل ميغاواط سنوياً
OTHER_REV      = [350_000, 700_000, 1_100_000, 1_500_000, 1_800_000]

EPC_COGS   = [0.79, 0.78, 0.77, 0.76, 0.75]
OM_COGS    = [0.55, 0.52, 0.50, 0.49, 0.48]
OTHER_COGS = [0.45, 0.45, 0.45, 0.44, 0.44]


def revenue_build():
    """يبني الإيراد من الكميات والأسعار، ويشتق نسبة التكلفة المباشرة المرجّحة."""
    rows = []
    for i in range(5):
        epc = MW_INSTALLED[i] * 1_000_000 * EPC_PRICE_WP[i]
        om = OM_BASE_AVG_MW[i] * OM_PRICE_KWP
        other = OTHER_REV[i]
        total = epc + om + other
        cogs = epc * EPC_COGS[i] + om * OM_COGS[i] + other * OTHER_COGS[i]
        rows.append({
            "year": i + 1, "mw_installed": MW_INSTALLED[i],
            "epc_price_wp": EPC_PRICE_WP[i], "om_base_mw": OM_BASE_AVG_MW[i],
            "epc_revenue": epc, "om_revenue": om, "other_revenue": other,
            "revenue": total, "cogs": cogs, "cogs_pct": cogs / total,
            "gross_margin": 1 - cogs / total,
            "om_share_of_gross": (om * (1 - OM_COGS[i])) / (total - cogs),
        })
    return rows


def build_company():
    rev = revenue_build()

    def factory():
        return Project(
            key="SOLAR",
            name_ar="مقاولات وتشغيل وصيانة أنظمة الطاقة الشمسية الموزّعة — الرياض",
            capex_items={
                "معدات تركيب ورفع وسقالات وعدد كهربائية": 1_350_000,
                "أسطول مركبات (8) — دفعة أولى وتجهيز": 900_000,
                "معدات فحص وقياس (تصوير حراري، منحنى I-V، محلل جودة طاقة، مسح جوي)": 620_000,
                "منظومة غسيل شبه آلية وخزانات مياه منزوعة الأيونات": 780_000,
                "تجهيز مستودع وورشة ورفوف ومناولة": 550_000,
                "منصة رقمية: مراقبة عن بعد + إدارة مشاريع + تطبيق ميداني": 900_000,
                "تجهيزات مكتبية وبنية تقنية": 300_000,
            },
            depreciation_years={
                "معدات تركيب ورفع وسقالات وعدد كهربائية": 7,
                "أسطول مركبات (8) — دفعة أولى وتجهيز": 5,
                "معدات فحص وقياس (تصوير حراري، منحنى I-V، محلل جودة طاقة، مسح جوي)": 6,
                "منظومة غسيل شبه آلية وخزانات مياه منزوعة الأيونات": 7,
                "تجهيز مستودع وورشة ورفوف ومناولة": 8,
                "منصة رقمية: مراقبة عن بعد + إدارة مشاريع + تطبيق ميداني": 5,
                "تجهيزات مكتبية وبنية تقنية": 5,
            },
            preopening={
                "تأسيس وتراخيص وتسجيل مقاول لدى الجهة المنظّمة وتصنيف المقاولين": 380_000,
                "ضمانات ومقدم إيجار (مستودع ومكتب)": 480_000,
                "استقطاب وتدريب واعتمادات فنية من الشركات المصنّعة": 620_000,
                "تسويق وهوية ومشاريع مرجعية أولى بسعر التكلفة": 450_000,
                "احتياطي طوارئ 8%": 590_000,
            },
            working_capital_injection=5_000_000,     # يُحجَّم عددياً لاحقاً
            maintenance_capex_pct=0.012,
            revenue=[r["revenue"] for r in rev],
            cogs_pct=[r["cogs_pct"] for r in rev],
            fixed_opex=[3_600_000, 5_000_000, 6_600_000, 8_000_000, 9_100_000],
            # دورة المقاولات: تحصيل على مراحل + محتجزات، وموردون يتقدمون على العميل
            ar_days=78, ap_days=42, inventory_days=35,
            debt=4_000_000, debt_rate=0.085, debt_tenor=6, grace_years=2,
            regime="zakat",
            exit_ebitda_multiple=6.5,
            wacc=0.115,
            notes={
                "قاعدة الإيراد": "مقاولات بالميغاواط + عقود تشغيل وصيانة متكررة + خدمات مساندة",
                "محرك القيمة": "قاعدة الصيانة المتراكمة — إيراد متكرر عالي الهامش يرفع مضاعف الخروج",
            },
        )

    wc = size_working_capital(factory, buffer_months=3.0)

    def sized(_wc=wc):
        p = factory()
        p.working_capital_injection = _wc
        return p

    base = sized().build()

    p_cit = sized(); p_cit.regime = "cit"
    cit = p_cit.build()

    p_dn = sized()
    p_dn.revenue = [r * 0.75 for r in p_dn.revenue]
    p_dn.cogs_pct = [c + 0.03 for c in p_dn.cogs_pct]
    p_dn.fixed_opex = [f * 1.05 for f in p_dn.fixed_opex]
    down = p_dn.build()

    p_up = sized()
    p_up.revenue = [r * 1.20 for r in p_up.revenue]
    p_up.cogs_pct = [c - 0.02 for c in p_up.cogs_pct]
    up = p_up.build()

    # سيناريو خاص: انهيار سعر المقاولات بالمنافسة مع ثبات الكميات
    p_pw = sized()
    p_pw.revenue = [r["revenue"] - r["epc_revenue"] * 0.12 for r in rev]
    price_war = p_pw.build()

    # ─────────────────────────────────────────────────────────────────────
    # المتغيّر الثاني: الانضباط التعاقدي
    # دفعة مقدمة 25% عند التوقيع + فوترة على مراحل + تشديد شروط المحتجزات
    # تخفض أيام التحصيل من 78 إلى 48. مقابلها كلفة ضمانات بنكية (ضمان دفعة
    # مقدمة وضمان حسن تنفيذ) تُضاف إلى المصاريف الثابتة.
    # هذا ليس تحسيناً تجميلياً: رأس المال العامل هو أكبر بند في المشروع،
    # وشروط الدفع هي المتغيّر الوحيد الذي يحركه دون المساس بالحجم أو الهامش.
    # ─────────────────────────────────────────────────────────────────────
    def disciplined_factory():
        p = factory()
        p.ar_days = 48
        p.fixed_opex = [f + c for f, c in
                        zip(p.fixed_opex, [120_000, 180_000, 240_000, 300_000, 350_000])]
        return p

    wc_d = size_working_capital(disciplined_factory, buffer_months=3.0)

    def disciplined(_wc=wc_d):
        p = disciplined_factory()
        p.working_capital_injection = _wc
        return p

    disc = disciplined().build()

    p_dd = disciplined()
    p_dd.revenue = [r * 0.75 for r in p_dd.revenue]
    p_dd.cogs_pct = [c + 0.03 for c in p_dd.cogs_pct]
    p_dd.fixed_opex = [f * 1.05 for f in p_dd.fixed_opex]
    disc_down = p_dd.build()

    p_dpw = disciplined()
    p_dpw.revenue = [r["revenue"] - r["epc_revenue"] * 0.12 for r in rev]
    disc_pw = p_dpw.build()

    rev_d = [-0.25, -0.15, 0.0, 0.15, 0.25]
    mar_d = [-0.03, -0.015, 0.0, 0.015, 0.03]

    return {
        "disciplined": {
            "working_capital_injection": wc_d,
            "ar_days": 48,
            "bonding_cost_added": [120_000, 180_000, 240_000, 300_000, 350_000],
            "equity": disciplined().equity,
            "base": disc,
            "downside_irr": disc_down["metrics"]["project_irr"],
            "price_war_irr": disc_pw["metrics"]["project_irr"],
            "sensitivity_grid": sensitivity(disciplined, rev_d, mar_d),
        },
        "revenue_build": rev,
        "capex_items": sized().capex_items,
        "preopening": sized().preopening,
        "working_capital_injection": wc,
        "funding": {"equity": sized().equity, "debt": sized().debt,
                    "rate": sized().debt_rate, "tenor": sized().debt_tenor,
                    "grace": sized().grace_years},
        "base": base,
        "cit_scenario": {k: cit["metrics"][k] for k in
                         ("project_irr", "equity_irr", "npv_at_wacc")},
        "downside": {**{k: down["metrics"][k] for k in
                        ("project_irr", "equity_irr", "npv_at_wacc", "min_cash_balance")},
                     "y5_ebitda": down["rows"][-1]["ebitda"]},
        "upside": {k: up["metrics"][k] for k in
                   ("project_irr", "equity_irr", "npv_at_wacc")},
        "price_war": {**{k: price_war["metrics"][k] for k in
                         ("project_irr", "npv_at_wacc")},
                      "y5_ebitda": price_war["rows"][-1]["ebitda"],
                      "y5_margin": price_war["rows"][-1]["ebitda_margin"]},
        "sensitivity": {"rev_deltas": rev_d, "margin_deltas": mar_d,
                        "project_irr_grid": sensitivity(sized, rev_d, mar_d)},
    }


# ============================================================================

def main():
    out = {
        "currency": "SAR",
        "customer_economics": customer_module(),
        "market_sizing": market_module(),
        "company": build_company(),
    }
    json.dump(out, open("solar_output.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("=" * 72)
    print("1) اقتصاديات العميل — نظام 1 ميغاواط ذروة")
    print("=" * 72)
    for name, s in out["customer_economics"]["segments"].items():
        pb = s["payback_years"]
        print(f"\n  {name}  (تعرفة {s['tariff']:.2f} ريال/ك.و.س)")
        print(f"    التكلفة {s['capex']:>12,.0f} | وفر السنة 1 {s['year1_saving']:>10,.0f}")
        print(f"    الاسترداد {pb:.1f} سنة | العائد {s['irr']*100:.1f}% | "
              f"صافي القيمة الحالية {s['npv']:,.0f}")
        print(f"    الاسترداد حسب سعر النظام: " +
              " | ".join(f"{k}→{v:.1f}س" for k, v in s["payback_by_system_price"].items()))

    print("\n" + "=" * 72)
    print("2) تحجيم السوق")
    print("=" * 72)
    for k, v in out["market_sizing"].items():
        print(f"  {k}: {v:,}" if isinstance(v, (int, float)) else f"  {k}: {v}")

    print("\n" + "=" * 72)
    print("3) النموذج المالي للشركة")
    print("=" * 72)
    c = out["company"]; m = c["base"]["metrics"]
    print(f"  التكلفة الكلية {m['total_project_cost']:,.0f} "
          f"(ملكية {c['funding']['equity']:,.0f} / دين {c['funding']['debt']:,.0f})")
    print(f"  رأس المال العامل المحجّم: {c['working_capital_injection']:,.0f}")
    print()
    for r, rb in zip(c["base"]["rows"], c["revenue_build"]):
        print(f"  س{r['year']}  {rb['mw_installed']:>4.1f} م.و @ {rb['epc_price_wp']:.2f} | "
              f"إيراد {r['revenue']:>12,.0f} | إجمالي {r['gross_margin']*100:5.1f}% | "
              f"EBITDA {r['ebitda']:>10,.0f} ({r['ebitda_margin']*100:5.1f}%) | "
              f"صيانة {rb['om_share_of_gross']*100:4.1f}% من الربح الإجمالي")
    print()
    print(f"  IRR المشروع {m['project_irr']*100:.1f}% | IRR الملكية {m['equity_irr']*100:.1f}% | "
          f"NPV {m['npv_at_wacc']:,.0f}")
    print(f"  الاسترداد {m['payback_years']:.2f} سنة | مضاعف النقد {m['moic_equity']:.2f}x | "
          f"أدنى DSCR {m['min_dscr']:.2f}")
    print(f"  أدنى رصيد نقدي {m['min_cash_balance']:,.0f} (سنة {m['min_cash_year']}) — "
          f"كفاية: {'نعم' if m['cash_adequate'] else 'لا'}")
    print(f"  تعادل السنة 5: {m['breakeven_revenue_y5']:,.0f} "
          f"({m['breakeven_pct_of_y5']*100:.0f}% من إيراد السنة 5)")
    print(f"  متشائم {c['downside']['project_irr']*100:.1f}% | "
          f"متفائل {c['upside']['project_irr']*100:.1f}% | "
          f"حرب أسعار {c['price_war']['project_irr']*100:.1f}% "
          f"(هامش س5 {c['price_war']['y5_margin']*100:.1f}%)")

    d = c["disciplined"]; dm = d["base"]["metrics"]
    print("\n  " + "-" * 68)
    print("  المتغيّر الثاني: الانضباط التعاقدي (دفعة مقدمة 25% — تحصيل 48 يوماً)")
    print("  " + "-" * 68)
    print(f"  رأس المال العامل {d['working_capital_injection']:,.0f} "
          f"(بدل {c['working_capital_injection']:,.0f}) — فرق "
          f"{c['working_capital_injection']-d['working_capital_injection']:,.0f}")
    print(f"  التكلفة الكلية {dm['total_project_cost']:,.0f} | حقوق ملكية {d['equity']:,.0f}")
    print(f"  IRR المشروع {dm['project_irr']*100:.1f}% | IRR الملكية "
          f"{dm['equity_irr']*100:.1f}% | NPV {dm['npv_at_wacc']:,.0f}")
    print(f"  الاسترداد {dm['payback_years']:.2f} سنة | مضاعف النقد {dm['moic_equity']:.2f}x | "
          f"أدنى DSCR {dm['min_dscr']:.2f}")
    print(f"  متشائم {d['downside_irr']*100:.1f}% | حرب أسعار {d['price_war_irr']*100:.1f}%")
    print("\n  مصفوفة الحساسية (الانضباط التعاقدي): صفوف=الإيراد، أعمدة=التكلفة المباشرة")
    for rd, row in zip([-0.25,-0.15,0.0,0.15,0.25], d['sensitivity_grid']):
        print(f"    {rd:+.0%} | " + " | ".join(
            (f"{v*100:6.1f}%" if v is not None else "   n/a") for v in row))

    print("\nتم إنشاء solar_output.json")


if __name__ == "__main__":
    main()
