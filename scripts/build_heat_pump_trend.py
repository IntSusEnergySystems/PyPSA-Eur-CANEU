# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Share of decentral building heat met by heat pumps per country and year, on a
logistic diffusion trend (``patex.heat_pump_cap_source: trend``).

Method (fork ``docs/buildings.md``, "Heat-pump cap from the market trend"):

- 2024 heat-pump heat per country: Eurostat ``nrg_bal_c`` ambient heat (``RA600``),
  other sectors without agriculture and fishing (``FC_OTH_E - FC_OTH_AF_E -
  FC_OTH_FISH_E``: households, services and the not-specified rest, where SE and RO
  report it), divided by ``1 - 1/SPF`` (RED II Annex VII: ambient heat = usable heat
  x (1 - 1/SPF)).
- Decentral useful heat of the base year: PyPSA-Eur's ``energy_totals`` space + water,
  residential + services, x ``heating_efficiencies``, x (1 - district heat share).
- Starting share s0 = their ratio. One EU diffusion rate r: slope of logit(s) over
  2012-2024, with s the EHPA 19-country heat-pump stock scaled to the 2024 heat share
  of the EHPA countries (EHPA Market Report 2025, Fig. 3).
- Countries in ``heat_pump_trend_floor_countries`` (Eurostat ambient heat judged
  under-reported): s0 at least the ``heat_pump_trend_floor_quantile`` quantile of the
  other countries' s0.
- s(t) = 1 / (1 + (1/s0 - 1) exp(-r (t - 2024))): ceiling = all decentral heat.

Second output (``patex.resistive_heat_cap``): today's decentral resistive heating
electricity per country [TWh/a] = ``energy_totals`` electricity for space + water,
residential + services (``energy_totals_year``) minus the heat pumps' electricity
(Eurostat ambient heat of that year / (SPF - 1); the base year where it is missing),
floored at 0.

Output: country x year (base year .. 2060) shares; columns ``s0`` and the years.
"""

import logging

import numpy as np
import pandas as pd

from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

EUROSTAT_GEO = {"EL": "GR", "UK": "GB"}
SECTORS = ("residential", "services")
USES = ("space", "water")


def eurostat_ambient_heat(path: str, year: int) -> pd.Series:
    """Building ambient heat [TWh] per country: other sectors minus agriculture, fishing."""
    t = pd.read_csv(path, sep="\t")
    t.columns = [c.strip() for c in t.columns]
    key = t.iloc[:, 0].str.split(",", expand=True)
    t["bal"] = key[1]
    t["geo"] = key[4].replace(EUROSTAT_GEO)
    t["value"] = pd.to_numeric(
        t[str(year)].astype(str).str.extract(r"([\d.]+)")[0], errors="coerce"
    )
    v = t.pivot_table(index="geo", columns="bal", values="value", aggfunc="sum")
    v = v.reindex(columns=["FC_OTH_E", "FC_OTH_AF_E", "FC_OTH_FISH_E"]).fillna(0.0)
    return (v["FC_OTH_E"] - v["FC_OTH_AF_E"] - v["FC_OTH_FISH_E"]) / 1e3


def decentral_useful_heat(
    energy_totals: pd.DataFrame,
    efficiencies: pd.DataFrame,
    district_heat_share: pd.Series,
) -> pd.Series:
    """Decentral building useful heat [TWh] per country (one year's rows)."""
    useful = sum(
        energy_totals[f"total {s} {u}"] * efficiencies[f"total {s} {u} efficiency"]
        for s in SECTORS
        for u in USES
    )
    dh = district_heat_share.reindex(useful.index).fillna(0.0)
    return useful * (1 - dh)


def resistive_electricity(
    energy_totals: pd.DataFrame, ambient: pd.Series, spf: float
) -> pd.Series:
    """Building heating electricity minus heat-pump electricity [TWh], ≥ 0."""
    electricity = sum(
        energy_totals[f"electricity {s} {u}"] for s in SECTORS for u in USES
    )
    hp = ambient.reindex(electricity.index).fillna(0.0) / (spf - 1)
    return (electricity - hp).clip(lower=0.0)


def logistic_rate(stock: pd.Series, share_last: float) -> float:
    """Slope of logit(share) over the years of ``stock``, share ∝ stock, = share_last at its end."""
    share = share_last * stock / stock.iloc[-1]
    logit = np.log(share / (1 - share))
    return float(np.polyfit(stock.index.to_numpy(float), logit.to_numpy(), 1)[0])


def logistic_shares(
    s0: pd.Series, rate: float, base_year: int, years: list[int]
) -> pd.DataFrame:
    """Share per country and year on s(t) = 1 / (1 + (1/s0 - 1) exp(-rate (t - base_year)))."""
    s0 = s0.clip(1e-4, 0.999)
    out = {
        y: 1 / (1 + (1 / s0 - 1) * np.exp(-rate * (y - base_year))) for y in years
    }
    return pd.DataFrame(out)


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("build_heat_pump_trend")
    configure_logging(snakemake)
    set_scenario_config(snakemake)

    base = int(snakemake.params.base_year)
    spf = float(snakemake.params.spf)
    year = int(snakemake.params.energy_totals_year)
    countries = snakemake.params.countries

    heat = eurostat_ambient_heat(snakemake.input.eurostat, base) / (1 - 1 / spf)

    et = pd.read_csv(snakemake.input.energy_totals, index_col=[0, 1]).xs(year, level=1)
    eff = pd.read_csv(snakemake.input.heating_efficiencies, index_col=[0, 1]).xs(
        year, level=1
    )
    dh = pd.read_csv(snakemake.input.district_heat_share, index_col=0)[str(year)]
    demand = decentral_useful_heat(et, eff, dh)

    ehpa = pd.read_csv(snakemake.input.ehpa_countries, index_col=0).index
    ref = [c for c in ehpa if c in heat.index and c in demand.index]
    share_ref = heat[ref].sum() / demand[ref].sum()
    stock = pd.read_csv(snakemake.input.ehpa_stock, index_col=0).iloc[:, 0]
    rate = logistic_rate(stock.loc[:base], share_ref)
    logger.info(
        f"heat pump trend: SPF {spf}, EHPA countries {ref}, {base} heat share "
        f"{share_ref:.3f}, logistic rate {rate:.4f}/a"
    )

    s0 = (heat / demand).reindex(countries)
    missing = s0.index[s0.isna()].tolist()
    if missing:
        logger.warning(f"heat pump trend: no Eurostat ambient heat for {missing}")
    s0 = s0.dropna()
    floor_countries = [c for c in snakemake.params.floor_countries if c in s0.index]
    if floor_countries:
        others = s0.drop(floor_countries)
        floor = float(others.quantile(snakemake.params.floor_quantile))
        logger.info(
            f"heat pump trend: s0 floor {floor:.3f} (quantile "
            f"{snakemake.params.floor_quantile} of the other countries) for "
            f"{floor_countries}, was:\n" + s0[floor_countries].round(3).to_string()
        )
        s0[floor_countries] = s0[floor_countries].clip(lower=floor)
    shares = logistic_shares(s0, rate, base, list(range(base, 2061)))
    shares.insert(0, "s0", s0)
    shares.index.name = "country"
    shown = [y for y in (2030, 2040, 2050) if y in shares]
    logger.info("heat pump trend shares:\n" + shares[shown].round(3).to_string())
    shares.to_csv(snakemake.output.trend)

    ambient = eurostat_ambient_heat(snakemake.input.eurostat, year)
    ambient = ambient.where(ambient > 0).fillna(
        eurostat_ambient_heat(snakemake.input.eurostat, base)
    )
    resistive = resistive_electricity(et, ambient, spf).reindex(countries).dropna()
    resistive.rename("resistive electricity").to_frame().rename_axis("country").to_csv(
        snakemake.output.resistive
    )
    logger.info(
        f"resistive heating electricity {year} [TWh/a]:\n"
        + resistive.round(2).to_string()
    )
