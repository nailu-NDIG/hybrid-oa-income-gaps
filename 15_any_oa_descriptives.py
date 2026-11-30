"""
OA by route and income group, all authors (full counting), hybrid journal-years of the main
sample, 2019 and 2024, from one OpenAlex extraction. Routes: hybrid; publisher-hosted OA
(hybrid, gold, diamond and bronze); green; any OA (all statuses). Gaps: high income minus
group, percentage points.
Input : anyoa_country_journal_year.csv, panel_jcy.csv
Output: any_oa_by_income.csv
"""
import os

import pandas as pd

os.chdir(os.environ.get("DATA_DIR", "data"))

LV = ["High income", "Upper-middle income", "Lower-middle income", "Low income"]
ST = ["hybrid", "gold", "diamond", "bronze", "green"]
a = pd.read_csv("anyoa_country_journal_year.csv", keep_default_na=False, na_values=[""])
a = a.drop_duplicates(["issn_l", "year", "variant", "iso2"], keep="last")
a = a.pivot_table(index=["issn_l", "year", "iso2"], columns="variant", values="n_works",
                  aggfunc="sum", fill_value=0).reset_index()
p = pd.read_csv("panel_jcy.csv", keep_default_na=False, na_values=[""],
                usecols=["issn_l", "year", "iso2", "n_hybrid", "income_group", "top50_sjr2019"])
p = p[p.top50_sjr2019 & p.year.isin([2019, 2024]) & p.n_hybrid.notna() & p.income_group.isin(LV)]
d = p[["issn_l", "year", "iso2", "income_group"]].merge(a, on=["issn_l", "year", "iso2"], how="inner")
d = d[d["all"] > 0]
d["publisher_hosted"] = d[["hybrid", "gold", "diamond", "bronze"]].sum(axis=1)
d["any_oa"] = d[ST].sum(axis=1)
g = d.groupby(["year", "income_group"]).agg(journals=("issn_l", "nunique"), articles=("all", "sum"),
                                            **{c: (c, "sum") for c in ST + ["publisher_hosted", "any_oa"]}).reset_index()
for c in ST + ["publisher_hosted", "any_oa"]:
    g[c + "_pct"] = 100 * g[c] / g.articles
g["other_oa_pct"] = g.any_oa_pct - g.hybrid_pct
for c in ["hybrid", "publisher_hosted", "green", "any_oa", "other_oa"]:
    hic = g[g.income_group == "High income"].set_index("year")[c + "_pct"]
    g[c + "_gap_pp"] = g.year.map(hic) - g[c + "_pct"]
g["income_group"] = pd.Categorical(g.income_group, LV)
g = g.sort_values(["year", "income_group"])
g.to_csv("any_oa_by_income.csv", index=False)
pd.set_option("display.width", 220)
print(g.round(1).to_string(index=False))
w = g.pivot(index="income_group", columns="year")[[c + "_gap_pp" for c in
        ("hybrid", "publisher_hosted", "green", "any_oa")]]
for c in ("hybrid", "publisher_hosted", "green", "any_oa"):
    print(c, "gap change 2019-2024:", (w[c + "_gap_pp"][2024] - w[c + "_gap_pp"][2019]).round(1).to_dict())
