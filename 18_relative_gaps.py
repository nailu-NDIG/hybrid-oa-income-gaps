"""
First-author hybrid OA, high-income rate relative to each middle-income group: rate ratios, odds
ratios and their change 2019-2024, with journal-cluster bootstrap CIs (1,000 resamples, seed 1).
Inputs : hoad_jcy.csv
Output: relative_gaps_first_author.csv
"""
import os

import numpy as np
import pandas as pd

os.chdir(os.environ.get("DATA_DIR", "data"))
HIC = "High income"
GROUPS = ["Upper-middle income", "Lower-middle income"]


def stats(x):
    t = x.groupby(["year", "income_group"])[["articles", "oa"]].sum()
    p = t.oa / t.articles
    o = p / (1 - p)
    out = {}
    for g in GROUPS:
        out[(g, "rate_ratio_2019")] = p[2019, HIC] / p[2019, g]
        out[(g, "rate_ratio_2024")] = p[2024, HIC] / p[2024, g]
        out[(g, "rate_ratio_change")] = out[(g, "rate_ratio_2024")] / out[(g, "rate_ratio_2019")]
        out[(g, "odds_ratio_2019")] = o[2019, HIC] / o[2019, g]
        out[(g, "odds_ratio_2024")] = o[2024, HIC] / o[2024, g]
        out[(g, "odds_ratio_change")] = out[(g, "odds_ratio_2024")] / out[(g, "odds_ratio_2019")]
        out[(g, "growth_high_income")] = p[2024, HIC] / p[2019, HIC]
        out[(g, "growth_group")] = p[2024, g] / p[2019, g]
    return out


def main():
    d = pd.read_csv("hoad_jcy.csv")
    s = d[d.top50_sjr2019 & d.year.isin([2019, 2024])]
    agg = s.groupby(["issn_l", "year", "income_group"], as_index=False)[["articles", "oa"]].sum()
    by = dict(tuple(agg.groupby("issn_l")))
    ids = np.array(list(by))
    rng = np.random.default_rng(1)
    point = stats(agg)
    B = pd.DataFrame([stats(pd.concat([by[j] for j in rng.choice(ids, len(ids))])) for _ in range(1000)])
    out = pd.DataFrame([{"group": k[0], "statistic": k[1], "estimate": v,
                         "lo": B[k].quantile(0.025), "hi": B[k].quantile(0.975)} for k, v in point.items()])
    out.to_csv("relative_gaps_first_author.csv", index=False)
    print(out.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
