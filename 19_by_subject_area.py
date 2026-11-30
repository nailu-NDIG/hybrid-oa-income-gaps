"""
Hybrid OA by income group and agreement coverage (model 4) in health-science vs other journals.
Health sciences: journals in the top 50 of Medicine, Nursing, Dentistry or Health Professions (SCImago 2019).
Usage  : python3 19_by_subject_area.py   (DATA_DIR holds panel_jcy_ta.csv and sample_top50_by_area_sjr2019.csv)
Output : by_subject_area.csv (descriptives and model 4 by area), by_subject_area_tests.csv
         (difference in gap widening, journal-cluster bootstrap, and coverage x health interaction)
"""
import os
import numpy as np
import pandas as pd
import pyfixest as pf

os.chdir(os.environ.get("DATA_DIR", "data"))
HEALTH = {"Medicine", "Nursing", "Dentistry", "Health Professions"}
a = pd.read_csv("sample_top50_by_area_sjr2019.csv")
health = set(a[a.sjr_area.isin(HEALTH)].issn_l)
p = pd.read_csv("panel_jcy_ta.csv", low_memory=False)
p = p[p.income_group.notna() & (p.top50_sjr2019.astype(str) == "True")]
h = p[p.n_hybrid.notna() & (p.n_all > 0)].copy()
h["area"] = np.where(h.issn_l.isin(health), "Health sciences", "Other areas")
h["ta"] = h.ta_journal.astype(float)
for c in ("issn_l", "iso2", "year"):
    h[c] = h[c].astype(str)
h["jy"] = h.issn_l + "_" + h.year
h["jc"] = h.issn_l + "_" + h.iso2
h["cy"] = h.iso2 + "_" + h.year
rows = []
for ar, d in h.groupby("area"):
    g = d.groupby(["income_group", "year"])[["n_hybrid", "n_all"]].sum()
    g["pct"] = 100 * g.n_hybrid / g.n_all
    pc = g.pct.unstack()
    for grp in pc.index:
        rows.append(dict(area=ar, income_group=grp, journals=d.issn_l.nunique(),
                         hybrid_2019=pc.loc[grp, "2019"], hybrid_2024=pc.loc[grp, "2024"],
                         gap_2019=pc.loc["High income", "2019"] - pc.loc[grp, "2019"],
                         gap_2024=pc.loc["High income", "2024"] - pc.loc[grp, "2024"]))
    m = pf.fepois("n_hybrid ~ ta | jy+jc+cy", data=d, vcov={"CRV1": "issn_l+iso2"})
    ci = m.confint().loc["ta"]
    rows.append(dict(area=ar, income_group="model4_rate_ratio", journals=d.issn_l.nunique(),
                     hybrid_2019=np.exp(m.coef()["ta"]), hybrid_2024=np.exp(ci.iloc[0]), gap_2019=np.exp(ci.iloc[1]),
                     gap_2024=m._N))
out = pd.DataFrame(rows)
out.to_csv("by_subject_area.csv", index=False)
print(out.round(2).to_string(index=False))

# --- formal comparison between areas -------------------------------------------------
h["health"] = h.issn_l.isin(health).astype(int)
h["ta_h"] = h.ta * h.health
m = pf.fepois("n_hybrid ~ ta + ta_h | jy+jc+cy", data=h, vcov={"CRV1": "issn_l+iso2"})
ci = m.confint().loc["ta_h"]
tests = [dict(test="coverage_x_health_ratio_of_rate_ratios", estimate=np.exp(m.coef()["ta_h"]),
              lo=np.exp(ci.iloc[0]), hi=np.exp(ci.iloc[1]), p=float(m.pvalue()["ta_h"]))]

g = h[h.year.isin(["2019", "2024"])].groupby(["issn_l", "income_group", "year"])[["n_hybrid", "n_all"]].sum().reset_index()
g["k"] = g.income_group.map({"High income": "H", "Upper-middle income": "U", "Lower-middle income": "L",
                             "Low income": "I"}) + g.year.str[-2:]
nh = g.pivot(index="issn_l", columns="k", values="n_hybrid").fillna(0)
na = g.pivot(index="issn_l", columns="k", values="n_all").fillna(0)
js = nh.index.values
is_h = np.isin(js, list(health))


def widening(idx):
    out = []
    for msk in (is_h, ~is_h):
        ii = idx[msk[idx]]
        pc = lambda k: 100 * nh[k].values[ii].sum() / na[k].values[ii].sum()
        out.append([(pc("H24") - pc(x + "24")) - (pc("H19") - pc(x + "19")) for x in ("U", "L")])
    return np.array(out[0]) - np.array(out[1])


rng = np.random.default_rng(1)
pt = widening(np.arange(len(js)))
B = np.array([widening(rng.integers(0, len(js), len(js))) for _ in range(1000)])
for i, x in enumerate(("upper_middle", "lower_middle")):
    tests.append(dict(test=f"gap_widening_health_minus_other_{x}_pp", estimate=pt[i],
                      lo=np.percentile(B[:, i], 2.5), hi=np.percentile(B[:, i], 97.5), p=np.nan))
pd.DataFrame(tests).to_csv("by_subject_area_tests.csv", index=False)
print(pd.DataFrame(tests).round(3).to_string(index=False))
