# SPDX-License-Identifier: MIT
"""
Rooftop share of existing solar PV per country
(``renewable_limits.existing_rooftop_share_file``, audit #6).

    python scripts/update_existing_rooftop_share.py [--out data/existing_rooftop_share.csv]

PyPSA-Eur splits the existing (IRENA, end-2024) solar fleet of every country 50/50
between ``solar`` (ground) and ``solar rooftop`` (``existing_capacities.
solar_rooftop_ratio``). This file gives national shares read in official statistics
(end-2024 stock). Countries without an official split are left out and keep the 0.5
default. Reasons and definitions in ``docs/energy.md`` ("Existing PV: rooftop and
ground").
"""

import argparse
from pathlib import Path

import pandas as pd

#: country: (rooftop MW, total MW, year, basis, source)
DATA = {
    "DE": (
        100_145 - 32_529, 100_145, 2024, "mounting type (ground >= 500 kWp only)",
        "Fraunhofer ISE, Aktuelle Fakten zur Photovoltaik in Deutschland (version "
        "11.11.2026), Abb. 17 (MaStR, end-2024): ground-mounted > 500 kWp 32,529 of "
        "100,145 MWp; BSW-Solar / MaStR Q1 2026: ground incl. other structures and "
        "water 42 of 122 GWp (34 %)",
    ),
    "FR": (
        16_638, 30_478, 2024, "IEA distributed (BAPV, BIPV) vs centralised, MW DC",
        "IEA PVPS Task 1, National Survey Report of PV Power Applications in France "
        "2024 (Becquerel Institute, July 2025), Table 4: distributed 16,638 of 30,478 MW",
    ),
    "GB": (
        19_432 - 8_780, 19_432, 2024, "size: >= 5 MW = ground (UK)",
        "DESNZ, Solar photovoltaics deployment ET 6.3 (October 2026 edition), "
        "Table_1_by_Capacity, UK Dec 2024: >= 5 MW 8,780 of 19,432 MW (45 %); "
        "Table_2_by_Accreditation: RO/CfD ground-mounted + FiT standalone 7,732 MW "
        "(40 %, lower bound: unaccredited 6,929 MW not typed)",
    ),
    "IE": (
        570, 1_320, 2024, "mounting type (SEAI rooftop vs solar farm), MW AC",
        "SEAI, Ireland's Energy Supply & Security of Supply 2025, Fig 4.12 (p. 21): "
        "end-2024 1.32 GW, rooftop about 0.57 GW (read on the chart)",
    ),
    "NL": (
        27_837.7 - 5_875.6, 27_837.7, 2024, "mounting type (CBS 'op veld' = ground)",
        "CBS StatLine 85005NED, Zonnestroom; vermogen en vermogensklasse, bedrijven en "
        "woningen, 2024: groot op veld (fields and water) 5,875.6 of 27,837.7 MWp; "
        "roofs incl. carports and all installations <= 15 kWp",
    ),
}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    p.add_argument("--out", type=Path, default=Path("data/existing_rooftop_share.csv"))
    out = p.parse_args().out
    df = pd.DataFrame(
        [
            (c, round(roof / total, 3), year, basis, source)
            for c, (roof, total, year, basis, source) in DATA.items()
        ],
        columns=["country", "rooftop_share", "year", "basis", "source"],
    )
    df.to_csv(out, index=False)
    print(df[["country", "rooftop_share", "basis"]].to_string(index=False))


if __name__ == "__main__":
    main()
