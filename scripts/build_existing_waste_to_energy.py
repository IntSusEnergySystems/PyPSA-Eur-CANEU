# SPDX-License-Identifier: MIT
"""
Non-renewable waste burned in power and heat plants per country, 2023, and its CO2
(``existing_only.waste_to_energy_file``, base-year run 2025). Data script, run once:

    python scripts/build_existing_waste_to_energy.py <eurostat_energy_balances.csv> \
        data/waste_to_energy_2023.csv

Sources (see the file header): Eurostat energy balances (TI_EHG_E, W6100 industrial
waste, W6220 non-renewable municipal waste) for the EU countries and Norway; DESNZ
DUKES 2024 Table 6.1 for GB; BFE renewable energy statistics 2023 for CH. CO2: IPCC
2006 Vol. 2 Table 2.2 defaults, 143 t/TJ industrial, 91.7 t/TJ municipal non-biomass.
"""

import sys

import pandas as pd

YEAR = 2023
TJ_PER_TWH = 3600.0
#: t CO2 / TJ (IPCC 2006 Vol. 2 Ch. 2 Table 2.2) -> Mt / TWh
FACTOR = {"W6100": 143.0 * TJ_PER_TWH / 1e6, "W6220": 91.7 * TJ_PER_TWH / 1e6}
COUNTRIES = ["AT", "BE", "BG", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR",
             "HU", "IE", "IT", "LT", "LU", "LV", "NL", "PL", "PT", "RO", "SE", "SI",
             "SK", "NO"]
#: national sources (TWh, municipal factor: composition not published)
NATIONAL = {
    # DUKES 2024 Table 6.1: non-renewable waste, transformation input 2023, 1924.47 ktoe
    "GB": 1924.47 * 11.63 / 1e3,
    # BFE Statistik der erneuerbaren Energien 2023, table 6.1: 50 % of the waste
    # burned in KVA is non-renewable, 6428 GWh
    "CH": 6.428,
}

HEADER = """# Non-renewable waste burned in power and heat plants, 2023 [TWh/a] and its CO2 [Mt/a]
# (existing_only.waste_to_energy_file; scripts/build_existing_waste_to_energy.py).
# EU + NO: Eurostat energy balances (nrg_bal_c), TI_EHG_E, W6100 industrial waste x
# 143 t/TJ, W6220 non-renewable municipal waste x 91.7 t/TJ (IPCC 2006 Vol. 2 Ch. 2
# Table 2.2). GB: DESNZ DUKES 2024 Table 6.1, non-renewable waste transformation input
# 2023 (1924.47 ktoe). CH: BFE Schweizerische Statistik der erneuerbaren Energien 2023
# (Sept 2024), 50 % of the waste burned in KVA (6428 GWh). GB, CH at the municipal factor.
"""


def main(eurostat: str, out: str) -> None:
    e = pd.read_csv(eurostat)
    sel = e[(e.nrg_bal == "TI_EHG_E") & (e.year == YEAR) & e.siec.isin(FACTOR)]
    fuel = sel.pivot_table(index="country", columns="siec", values="value",
                           aggfunc="sum").reindex(COUNTRIES).fillna(0.0)
    df = pd.DataFrame(
        {
            "waste to energy fuel": fuel.sum(axis=1),
            "waste to energy co2": sum(fuel[s] * f for s, f in FACTOR.items()),
        }
    )
    for ct, twh in NATIONAL.items():
        df.loc[ct] = [twh, twh * FACTOR["W6220"]]
    df.index.name = "country"
    with open(out, "w") as f:
        f.write(HEADER)
        df.sort_index().round(4).to_csv(f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
