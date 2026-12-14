# SPDX-License-Identifier: MIT
"""
Build ``data/existing_batteries/existing_batteries_2025.csv``: stationary battery fleet
at end 2025 per modelled country, split into ``home battery`` (residential and
commercial, behind the meter) and ``battery`` (utility-scale), energy and power.

Run locally (data script, no model): ``pixi run python scripts/build_existing_batteries.py``.
Sources (editions and dates in ``data/existing_batteries/README.txt`` and
``docs/energy.md``, "Existing batteries"):

Energy
- SolarPower Europe (SPE), EU Battery Storage Market Review 2025 (January 2026): EU fleet
  end 2025 77.3 GWh (Fig. 6); shares DE 33 %, IT 24 %, BG, NL, ES 4 % each (Fig. 10); UK
  "nearing 16 GWh" (Box 1). Same figures as the 2025 statistics column of the reports.
- National statistics where the rest of the EU (31 % = 24.0 GWh) has an official or
  established end-2025 figure (``NATIONAL``); the remainder of the 24.0 GWh is split
  over the other modelled EU countries by grid-connected PV capacity end 2025 (IRENA,
  ``data/renewable_capacities_2025.csv``): about 60 % of the European fleet is
  residential and commercial storage installed with PV.
- Outside the EU: GB from SPE; CH from Swissolar; NO has no register (0).

Segment split (share of energy in ``battery``, utility-scale)
- DE: MaStR via pv-magazine (6 January 2026): home storage about 80 % of the energy;
  commercial 0.86 of 20 GWh (mid-2025): utility-scale 16 %.
- IT: Terna Gaudi, ITALIA SOLARE "Sistemi di accumulo Q4 2025": stand-alone 6,901 of
  17,857 MWh at 31 December 2025.
- GB: Modo Energy, Q4 2025 (30 January 2026): 11 GWh operational grid-scale; the rest of
  SPE's 16 GWh is behind the meter.
- National figures: their segment as published.
- Others: SPE European Battery Market Outlook 2026-2030 (June 2026), Fig. 9, Europe
  2025: residential 48 %, C&I 11 %, utility-scale 41 %.

Power = energy / duration
- home battery 2.0 h: MaStR additions 2025 (<= 30 kW 5.8 GWh / 2.9 GW; 30 kW-1 MW
  0.243 GWh / 0.124 GW) and Italy's PV-coupled fleet end 2025 (10,956 MWh / 5,497 MW).
- National figures with power: as published; power only: home 2.0 h, utility in
  system-service markets (FR, FI: RTE, Fingrid) 1.0 h (SCB Sweden >= 1 MWh: 899 MWh /
  898 MW), IE 1.1 h (EirGrid).
- battery (utility): DE 1.87 h (MaStR additions 2025 > 1 MW, 1.244 GWh / 0.667 GW), IT
  3.85 h (stand-alone fleet, 6,901 MWh / 1,792 MW), GB 1.62 h (Modo, 11 GWh / 6.8 GW);
  2.0 h elsewhere.
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "existing_batteries" / "existing_batteries_2025.csv"
PV_FILE = ROOT / "data" / "renewable_capacities_2025.csv"

COUNTRIES = ["AT", "BE", "BG", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR",
             "HU", "IE", "IT", "LT", "LU", "LV", "NL", "PL", "PT", "RO", "SE", "SI",
             "SK", "CH", "GB", "NO"]
NON_EU = {"CH", "GB", "NO"}

SPE_EU_2025_GWH = 77.3
SPE_SHARES_EU_2025 = {"DE": 0.33, "IT": 0.24, "BG": 0.04, "NL": 0.04, "ES": 0.04}
SPE_UTILITY_SHARE_EUROPE = 0.41

# national figures (end 2025 unless noted), per carrier (MWh, MW); None = from the
# duration. EU countries count against SPE's rest of the EU.
H_SYS = 1.0  # system-service fleets: SCB, Sweden, batteries >= 1 MWh, 899 MWh / 898 MW
NATIONAL = {
    # ARE (Agencja Rynku Energii) via Gramwzielone.pl, 16 April 2026: units <= 50 kW
    # 594.3 MW / 1,415 MWh + 50 kW-10 MW 43.1 MW / 99.4 MWh (the five units > 10 MW,
    # 1.69 GW / 7.33 GWh, are pumped hydro)
    "PL": {"home battery": (1415.0 + 99.4, 594.3 + 43.1), "battery": (0.0, 0.0)},
    # ILR, national statistical report 2025 (30 June 2026): 9,843 systems, 101,104 kWh,
    # 98 % below 30 kWh
    "LU": {"home battery": (101.104, None), "battery": (0.0, 0.0)},
    # SCB TAB6631, grid-connected batteries 2025 (updated 2026-10-08): total 1,128 MW /
    # 1,172 MWh; class < 1 MWh 230 MW / 273 MWh -> home battery, the rest -> battery
    "SE": {"home battery": (273.0, 230.0), "battery": (1172.0 - 273.0, 1128.0 - 230.0)},
    # FH Technikum Wien for BMWET, PV-Speichersysteme Marktentwicklung 2024 (June 2025):
    # 2,201.911 MWh of PV storage at END 2024 (no 2025 edition yet; lower bound); no
    # verified figure for large-scale batteries
    "AT": {"home battery": (2201.911, None), "battery": (0.0, 0.0)},
    # RTE, Annual electricity review 2025 (April 2026) p. 50 and RTE_PAD_battery_capacity
    # (25 February 2026): 1,612 MW at 31 December 2025, of which 140 MW diffuse
    # (homes, small businesses); "still limited to the provision of system services"
    "FR": {"home battery": (None, 140.0), "battery": (None, 1612.398 - 140.0)},
    # Fingrid news, 24 February 2026: ~980 MW of systems >= 1 MW (early February 2026)
    # + ~70 MW of smaller batteries; mostly reserve markets
    "FI": {"home battery": (None, 70.0), "battery": (None, 980.0)},
    # Government of Ireland (DCEE press release, late 2025): "over 800 MW of grid-scale
    # battery storage"; duration 1.1 h (EirGrid feature, February 2026: > 1 GW, about
    # 1,100 MWh)
    "IE": {"home battery": (0.0, 0.0), "battery": (800.0 * 1.1, 800.0)},
    # Swissolar, Batteriemonitor 2026 (April 2026): home storage 2,461 MWh; front of the
    # meter at least 135 MWh in operation
    "CH": {"home battery": (2461.0, None), "battery": (135.0, None)},
    # GB: SPE 16 GWh, of which 11 GWh / 6.8 GW grid-scale (Modo Energy, Q4 2025)
    "GB": {"home battery": (5000.0, None), "battery": (11000.0, 6800.0)},
    # Norway: no public register of batteries (RME / Multiconsult 2025): 0
    "NO": {"home battery": (0.0, 0.0), "battery": (0.0, 0.0)},
}
DURATION_NATIONAL = {"FR": H_SYS, "FI": H_SYS}

UTILITY_SHARE = {"DE": 0.16, "IT": 6.901 / 17.857}
DURATION_HOME = 2.0
DURATION_UTILITY = {"DE": 1.87, "IT": 6.901 / 1.792}
DURATION_UTILITY_DEFAULT = 2.0


def pv_2025() -> pd.Series:
    df = pd.read_csv(PV_FILE, comment="#")
    df = df[(df.technology == "PV") & (df.year == 2025)]
    return df.set_index("country").capacity_mw


def build() -> pd.DataFrame:
    rows = []

    def add(ct, gwh_home, gwh_utility, method):
        for carrier, gwh, h in (
            ("home battery", gwh_home, DURATION_HOME),
            ("battery", gwh_utility,
             DURATION_UTILITY.get(ct, DURATION_UTILITY_DEFAULT)),
        ):
            rows.append((ct, carrier, gwh * 1e3, gwh * 1e3 / h, h, method))

    # SPE-named EU countries
    for ct, share in SPE_SHARES_EU_2025.items():
        gwh = share * SPE_EU_2025_GWH
        u = UTILITY_SHARE.get(ct, SPE_UTILITY_SHARE_EUROPE)
        add(ct, gwh * (1 - u), gwh * u, "SPE share")

    # national figures
    for ct, v in NATIONAL.items():
        for carrier, (mwh, mw) in v.items():
            h = (DURATION_HOME if carrier == "home battery"
                 else DURATION_NATIONAL.get(ct, DURATION_UTILITY_DEFAULT))
            mwh = mw * h if mwh is None else mwh
            mw = mwh / h if mw is None else mw
            rows.append((ct, carrier, mwh, mw, mwh / mw if mw else h,
                         "national statistics"))

    # the rest of the EU fleet, by PV capacity
    rest = SPE_EU_2025_GWH * (1 - sum(SPE_SHARES_EU_2025.values()))
    rest -= sum(r[2] for r in rows if r[0] in NATIONAL and r[0] not in NON_EU) / 1e3
    assert rest > 0, rest
    others = [ct for ct in COUNTRIES
              if ct not in SPE_SHARES_EU_2025 and ct not in NATIONAL]
    assert not set(others) & NON_EU
    pv = pv_2025().reindex(others)
    assert pv.notna().all(), pv[pv.isna()]
    for ct, w in (pv / pv.sum()).items():
        gwh = rest * w
        add(ct, gwh * (1 - SPE_UTILITY_SHARE_EUROPE), gwh * SPE_UTILITY_SHARE_EUROPE,
            "rest of SPE EU total by PV capacity")

    df = pd.DataFrame(
        rows, columns=["country", "carrier", "e_nom_mwh", "p_nom_mw", "duration_h",
                       "method"])
    assert set(df.country) == set(COUNTRIES)
    eu = df[~df.country.isin(NON_EU)].e_nom_mwh.sum() / 1e3
    assert abs(eu - SPE_EU_2025_GWH) < 1e-6, eu
    assert (df.p_nom_mw > 0).eq(df.e_nom_mwh > 0).all()
    return df.round({"e_nom_mwh": 1, "p_nom_mw": 1, "duration_h": 3})


if __name__ == "__main__":
    df = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Stationary battery fleet at end 2025 per country: energy (MWh) and power on\n"
        "# the AC side (MW). Built by scripts/build_existing_batteries.py; sources in\n"
        "# data/existing_batteries/README.txt and docs/energy.md (Existing batteries).\n"
    )
    OUT.write_text(header + df.to_csv(index=False))
    by_ct = df.pivot_table(index="country", columns="carrier", values="e_nom_mwh") / 1e3
    print(by_ct.round(2).to_string())
    print(df.groupby("carrier")[["e_nom_mwh", "p_nom_mw"]].sum() / 1e3)
