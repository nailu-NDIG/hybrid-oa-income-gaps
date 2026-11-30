"""
Robustness analyses of the agreement-coverage model (model 4 of 07_models.R), run with pyfixest:
  - model 4 replication, with publisher x country x year fixed effects, and as a binomial logit
  - imputation event-study (Borusyak, Jaravel and Spiess) for journal-country pairs first
    exposed in 2020-2024, with pre-trend tests and journal-cluster bootstrap
  - leave-one-country-out re-estimation of the non-high-income interaction and low-income trend
Inputs : panel_jcy_ta.csv
Outputs: robustness_models.csv, event_study.csv, event_pretrend.csv, leave_one_country_out.csv
Usage  : python3 17_robustness_models.py   (set N_BOOT to change the number of resamples)
"""
import os
import warnings

import numpy as np
import pandas as pd
import pyfixest as pf

warnings.filterwarnings("ignore")
os.chdir(os.environ.get("DATA_DIR", "data"))
N_BOOT = int(os.environ.get("N_BOOT", 100))
CL = {"CRV1": "issn_l+iso2"}


def load():
    p = pd.read_csv("panel_jcy_ta.csv", low_memory=False)
    p = p[p.income_group.notna() & (p.top50_sjr2019.astype(str) == "True")].copy()
    p["t"] = p.year - 2019
    p["nonhic"] = (p.income_group != "High income").astype(int)
    h = p[p.n_hybrid.notna() & (p.n_all > 0)].copy()
    h["hyb_share"] = h.n_hybrid / h.n_all
    h["lnall"] = np.log(h.n_all)
    h["ta"] = h.ta_journal.astype(float)
    for c in ("issn_l", "iso2", "year"):
        h[c] = h[c].astype(str)
    h["jy"] = h.issn_l + "_" + h.year
    h["jc"] = h.issn_l + "_" + h.iso2
    h["cy"] = h.iso2 + "_" + h.year
    h["pcy"] = h.publisher.astype(str) + "_" + h.iso2 + "_" + h.year
    return h


def rr(m, var):
    ci = m.confint().loc[var]
    return np.exp(m.coef()[var]), np.exp(ci.iloc[0]), np.exp(ci.iloc[1])


def event_data(h):
    d = h.copy()
    d["yr"] = d.year.astype(int)
    d["g"] = d.jc.map(d[d.ta == 1].groupby("jc").yr.min())
    d = d[~(d.g == 2019)].copy()          # exposed in 2019: no pre-period
    d["k"] = d.yr - d.g
    return d


def impute(d):
    """counterfactual hybrid OA share from not-yet-exposed and never-exposed observations"""
    d0 = d[d.g.isna() | (d.yr < d.g)]
    m = pf.feols("hyb_share ~ 1 | jy+jc+cy", data=d0, weights="n_all", vcov="hetero")
    fx = m.fixef()
    d1 = d[d.g.notna() & (d.yr >= d.g)].copy()
    lk = 0
    for v in ("jy", "jc", "cy"):
        lk = lk + d1[v].map(fx[fx.variable == v].set_index("level").coefficient)
    d1["p0"] = lk.clip(0, 1)
    return d1[d1.p0.notna()]


def summarize(d1):
    out = {}
    for k, x in d1.groupby(d1.k.astype(int)):
        out[f"k{k}_pp"] = 100 * (x.n_hybrid.sum() - (x.n_all * x.p0).sum()) / x.n_all.sum()
        out[f"k{k}_ratio"] = x.n_hybrid.sum() / (x.n_all * x.p0).sum()
    out["pooled_pp"] = 100 * (d1.n_hybrid.sum() - (d1.n_all * d1.p0).sum()) / d1.n_all.sum()
    out["pooled_ratio"] = d1.n_hybrid.sum() / (d1.n_all * d1.p0).sum()
    return out


def main():
    h = load()
    rows = []

    def add(name, m, var="ta"):
        r = rr(m, var)
        rows.append({"model": name, "n_obs": int(m._N), "rate_ratio": r[0], "lo": r[1], "hi": r[2]})
        print(rows[-1], flush=True)

    add("m4", pf.fepois("n_hybrid ~ ta | jy+jc+cy", data=h, offset="lnall", vcov=CL))
    add("m4_publisher_country_year_fe", pf.fepois("n_hybrid ~ ta | jy+jc+pcy", data=h, offset="lnall", vcov=CL))
    # binomial logit through expanded binary rows (same likelihood as the fractional logit)
    e = pd.concat([h.assign(y=1, w=h.n_hybrid), h.assign(y=0, w=h.n_all - h.n_hybrid)])
    e = e[e.w > 0]
    add("binomial_logit_odds_ratio",
        pf.feglm("y ~ ta | jy+jc+cy", data=e, family="logit", weights="w", weights_type="fweights", vcov=CL))
    pd.DataFrame(rows).to_csv("robustness_models.csv", index=False)

    # leave-one-country-out
    h["tanon"] = h.ta * h.nonhic
    for g, c in (("lic", "Low income"), ("umic", "Upper-middle income"), ("lmic", "Lower-middle income")):
        h[f"{g}_t"] = h.t * (h.income_group == c)

    def f4(d):
        m = pf.fepois("n_hybrid ~ ta + tanon | jy+jc+cy", data=d, offset="lnall", vcov=CL)
        return rr(m, "tanon")

    def f3(d):
        m = pf.fepois("n_hybrid ~ lic_t+umic_t+lmic_t | jy+jc", data=d, offset="lnall", vcov=CL)
        return tuple(100 * (v - 1) for v in rr(m, "lic_t"))

    loo = []
    exposed = sorted(h[(h.ta == 1) & (h.nonhic == 1)].iso2.unique())
    lic = sorted(h[h.income_group == "Low income"].iso2.unique())
    for model, fn, countries in (("m4_nonhic_interaction", f4, exposed), ("m3_low_income_trend_pct", f3, lic)):
        est = fn(h)
        loo.append({"model": model, "left_out": "none", "estimate": est[0], "lo": est[1], "hi": est[2]})
        for c in countries:
            est = fn(h[h.iso2 != c])
            loo.append({"model": model, "left_out": c, "estimate": est[0], "lo": est[1], "hi": est[2]})
    pd.DataFrame(loo).to_csv("leave_one_country_out.csv", index=False)

    # imputation event-study
    d = event_data(h)
    d0 = d[d.g.isna() | (d.yr < d.g)].copy()
    for k in range(-5, -1):
        d0[f"L{-k}"] = ((d0.k == k) & d0.g.notna()).astype(int)
    lin = pf.feols("hyb_share ~ L5+L4+L3+L2 | jy+jc+cy", data=d0, weights="n_all", vcov={"CRV1": "issn_l"})
    poi = pf.fepois("n_hybrid ~ L5+L4+L3+L2 | jy+jc+cy", data=d0, offset="lnall", vcov=CL)
    pre = []
    for name, m, expo in (("linear_share", lin, False), ("poisson", poi, True)):
        t = m.tidy().reset_index()
        w = m.wald_test(R=np.eye(4))
        for r in t.itertuples():
            pre.append({"model": name, "lead": r.Coefficient, "estimate": np.exp(r.Estimate) if expo else r.Estimate,
                        "p_joint": float(w.pvalue)})
    pd.DataFrame(pre).to_csv("event_pretrend.csv", index=False)

    d1 = impute(d)
    point = summarize(d1)
    ids = d.issn_l.unique()
    by = {j: x for j, x in d.groupby("issn_l")}
    rng = np.random.default_rng(1)
    boot = []
    for b in range(N_BOOT):
        pick = rng.choice(ids, len(ids))
        db = pd.concat([by[j].assign(issn_l=f"{j}#{i}", jy=lambda x, i=i: x.jy + f"#{i}",
                                     jc=lambda x, i=i: x.jc + f"#{i}") for i, j in enumerate(pick)])
        boot.append(summarize(impute(db)))
    B = pd.DataFrame(boot)
    es = pd.DataFrame([{"statistic": k, "estimate": v, "lo": B[k].quantile(0.025), "hi": B[k].quantile(0.975)}
                       for k, v in point.items()])
    es["n_pairs"] = d.jc[d.g.notna()].nunique()
    es["n_boot"] = N_BOOT
    es.to_csv("event_study.csv", index=False)
    print(es.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
