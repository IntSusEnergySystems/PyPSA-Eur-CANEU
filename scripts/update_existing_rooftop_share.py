# SPDX-License-Identifier: MIT
"""
Rooftop share of existing solar PV per country
(``renewable_limits.existing_rooftop_share_file``, audit #6).

    python scripts/update_existing_rooftop_share.py [--out data/existing_rooftop_share.csv]

PyPSA-Eur splits the existing (IRENA, end-2024) solar fleet of every country 50/50
between ``solar`` (ground) and ``solar rooftop`` (``existing_capacities.
solar_rooftop_ratio``). This file gives national shares of the stock (end-2024, or
end-2023 where that is the latest split) read in national statistics, the IEA PVPS
National Survey Reports or national industry associations. Where a source gives only
one segment in MW, the total is IRENA's of the same year (the stock that is split).
Countries without a national split take the share of the most similar country, or the
mean of several (``PROXIES``). Reasons and definitions in ``docs/energy.md`` ("Existing PV: rooftop and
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
    "IT": (
        25_428, 37_002, 2024, "mounting type (GSE 'a terra' vs 'non a terra')",
        "GSE, Solare fotovoltaico - Rapporto statistico 2024, p. 9 and regional table "
        "p. 17: a terra 11,574 of 37,002 MW; non a terra = buildings, sheds, canopies, "
        "greenhouses",
    ),
    "AT": (
        7_991 + 500, 7_991 + 500 + 905, 2024,
        "IEA distributed (BAPV, BIPV) vs centralised",
        "IEA PVPS Task 1, National Survey Report Austria 2024, Table 4: distributed "
        "7,991 MW (+500 MW methodology correction) and centralised 905 MW",
    ),
    "CH": (
        1_797.8 - 8.3, 1_797.8, 2024,
        "installation site of 2024 additions (IEA stock: no centralised capacity)",
        "BFE / Swissolar, Statistik Sonnenenergie 2024, Sec. 2.4 'nach Ort': open ground "
        "5.9 + agri-PV 2.4 of 1,797.8 MW added in 2024; IEA PVPS NSR Switzerland 2024, "
        "Table 4: whole stock (8,161 MW) distributed",
    ),
    "ES": (
        8_346, 8_346 + 31_117, 2023, "IEA distributed (BAPV, BIPV) vs centralised, MW DC",
        "IEA PVPS Task 1, National Survey Report Spain 2023, Table 4: distributed 8,346 "
        "and centralised 31,117 MW (end-2023)",
    ),
    "PL": (
        11_330, 17_084, 2023, "size: micro-installations <= 50 kW = roof",
        "IEO, Rynek fotowoltaiki w Polsce 2024 (data URE / ARE), p. 4: micro <= 50 kW "
        "11,330 of 17,084 MW (end-2023); 50 kW-1 MW counted as ground (lower bound)",
    ),
    "CZ": (
        1_361.9 + 345.3 + 200.1, 4_050.3, 2024, "size: <= 100 kW = roof",
        "ERU, Rocni zprava o provozu ES CR 2025, Sec. 5.6, Vyvoj instalovaneho vykonu "
        "(2024 column): <= 10 kW 1,361.9, 10-30 kW 345.3, 30-100 kW 200.1, "
        "100 kW-1 MW 666.5, 1-5 MW 1,082.0, > 5 MW 394.5 MW",
    ),
    "LT": (
        1_395, 1_395 + 583, 2024, "owner: prosumers = roof (upper bound)",
        "Lithuanian Energy Agency, 2024 metine energetikos duomenu apzvalga, p. 7: "
        "prosumers 1,395 MW, solar parks 583 MW; remote prosumers partly ground",
    ),
    "FI": (
        1_203 - 123, 1_203, 2024, "size: parks >= 1 MW = ground (upper bound on roof)",
        "Suomen uusiutuvat, Teollisen kokoluokan aurinkovoima 2024 (4.1.2025): parks "
        ">= 1 MW 123 MW cumulative; total = IRENA end-2024 (1,203 MW)",
    ),
    "HU": (
        1_638, 5_910, 2023, "size: household plants <= 50 kVA = roof (lower bound)",
        "KSH, Napenergia infografika 2024 (data MEKH): household small power plants "
        "1,638 MW end-2023; total = IRENA end-2023 (5,910 MW)",
    ),
    "EE": (
        141, 1_325, 2024, "size: micro-producers <= 15 kW = roof (lower bound)",
        "Eesti Taastuvenergia Koda, aastaraamat 2024, Sec. 3.1.2 and 3.1.5: "
        "micro-producers 141 of 1,325 MW grid-connected solar",
    ),
    "GR": (
        0.063 * 7_087.5, 7_087.5, 2023, "size: <= 10 kWp = roof (lower bound)",
        "HELAPCO, Greek PV market statistics for 2023 (19.2.2024), p. 2: market "
        "segmentation 2010-2023 <= 10 kWp 6.3 % of 7,087.5 MWp; self-consumption "
        "456.9 MW (6.4 %)",
    ),
    "DK": (
        3_945 - 2_001 - 239, 3_945, 2024,
        "support scheme: merchant plants and tenders = ground (upper bound on roof)",
        "Energistyrelsen, Solcelleudbygningen pr. 4. kvartal 2024, Tabel 1: plants "
        "without support or self-consumption 2,001 MW in 63 plants (about 32 MW each) "
        "and earlier tenders 239 MW of 3,945 MW; earlier schemes (940 MW) partly ground",
    ),
    # 2026-11-18: national data replacing proxies
    "SE": (
        4_440.3, 4_808.4, 2024, "IEA distributed vs centralised (upper bound on roof)",
        "IEA PVPS Task 1, National Survey Report Sweden 2024 (summary, Oct 2025), "
        "highlight 2: grid-connected 4,808.4 MW = distributed 4,440.3 + centralised "
        "368.1 MW",
    ),
    "SI": (
        758 + 18.3, 1_424.5, 2024, "self-consumption (individual + community) = roof",
        "Ministry (gov.si, 30 Jan 2026), Table 1: end-2024 1,424.5 MW, individual "
        "self-consumption 758 MW, community 18.3 MW (end-2025: 815 + 36 of 1,571 MW)",
    ),
    "SK": (
        0.31 * 1_357 + 0.24 * 1_357, 1_357, 2025,
        "segment: households + local own-consumption sources = roof",
        "SAPI analysis via TASR (19 May 2026): 1,357 MW cumulative, large commercial "
        "sources 44 %, households 31 %, local own-consumption sources 24 % (secondary)",
    ),
    "RO": (
        2_379, 4_257.4, 2024, "owner: prosumers = roof",
        "ANRE prosumer statistics at 31.12.2024 via Agerpres (Feb 2025): 198,756 "
        "prosumers, 2,379 MW (secondary); total = IRENA end-2024 (4,257 MW)",
    ),
    "PT": (
        2_700, 2_700 + 2_900, 2024, "IEA decentralised vs centralised",
        "IEA PVPS Portugal country update 2024: end-2024 5.6 GW DC, decentralised "
        "(self-consumption + small plants) 2.7, centralised 2.9 GW (secondary); APREN "
        "Anuario 2025: plants >= 1 MW 2,147-2,830 MW of IRENA's 6,949 (end-2025), "
        "i.e. roof <= 0.59-0.69",
    ),
}

#: countries without a national split: mean of similar countries of ``DATA``
#: (user, 2026-11-17: "closest similar country or a mean of them, by judgement")
PROXIES = {
    "BE": (["NL"], "dense, small residential-led market with few ground parks; Wallonia "
           "(CWaPE 2024): <= 10 kVA alone 2,155 of >= 2,926 MWc (>= 74 %)"),
    "LU": (["DE"], "German-type feed-in market, mostly roofs; small territory"),
    "NO": (["FI"], "Nordic, residential and commercial roofs, very few parks"),
    "HR": (["AT", "HU"], "between Alpine rooftop and Pannonian park markets; business "
           "connections dominate (HEP ODS 2024, secondary)"),
    "BG": (["GR", "HU"], "Balkan market led by ground parks (press: about 3/4 ground)"),
    "LV": (["LT", "EE"], "Baltic: between LT (prosumer-led) and EE (park-led)"),
}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    p.add_argument("--out", type=Path, default=Path("data/existing_rooftop_share.csv"))
    out = p.parse_args().out
    rows = [
        (c, round(roof / total, 3), year, basis, source)
        for c, (roof, total, year, basis, source) in DATA.items()
    ]
    share = {c: r for c, r, *_ in rows}
    for c, (donors, why) in PROXIES.items():
        rows.append((
            c, round(sum(share[d] for d in donors) / len(donors), 3), None,
            f"proxy: {' and '.join(donors)}" + (" (mean)" if len(donors) > 1 else ""),
            f"no national split found; {why}",
        ))
    df = pd.DataFrame(
        rows, columns=["country", "rooftop_share", "year", "basis", "source"]
    ).sort_values("country")
    df.to_csv(out, index=False)
    print(df[["country", "rooftop_share", "basis"]].to_string(index=False))


if __name__ == "__main__":
    main()
