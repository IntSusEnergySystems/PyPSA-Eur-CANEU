# SPDX-License-Identifier: MIT
"""
Build ``data/interconnection_needs_tyndp2024.csv`` (``interconnection_limits``, needs
rule) from the ENTSO-E TYNDP 2024 system needs study.

    python scripts/update_interconnection_needs.py

Source: ENTSO-E TYNDP 2024 "Opportunities for a more efficient European power system in
2050 — Infrastructure Gaps Report" (version for ACER opinion, April 2025): cross-border
capacity increases that minimise system cost, additional to the 2030 grid (161 GW, = the
2025 grid + 35 GW of projects under construction or in advanced stages): +88 GW in 2030,
+108 GW in 2040, +224 GW in 2050 (p. 9, p. 17, p. 28). ENTSO-E publishes the increases
per border only as classes on the maps of its System Needs Study Explorer
(https://www.entsoe.eu/outlooks/tyndp/2024/), whose segment data are the scripts
``systemneeds-map-<year>.js`` (``data/interconnection_needs/``, README there): one
tooltip per segment, "Link: A-B" and "Range: 1001-2000 MW". The scripts are read as text
(regular expression), never executed.

Per border:
- a link's value is the larger of its two directions (as ``direction: max``);
- each class is taken at its middle (250, 750, 1 500, 2 500, 3 500, 4 500 MW); the links
  of the open class ">5000 MW" share equally what is left of the report's total for that
  year (2040: two links, about 13 GW each);
- map nodes → countries by their first two letters; offshore nodes (``NLNO``, ``DKWO``,
  ``GBAO`` ...) count for their country, so a hybrid corridor counts on the border it
  joins; NI (Northern Ireland) → IE, as the model's border keys; links inside one country
  (DKE–DKW, radial offshore connections) dropped; links of the same country pair summed.

So the per-border values are estimates: within their class, and summing to the report's
total over all borders.
"""

import collections
import datetime
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "data" / "interconnection_needs"
OUTPUT = ROOT / "data" / "interconnection_needs_tyndp2024.csv"
#: report totals [MW], additional to the 2030 grid (Infrastructure Gaps Report, p. 9)
TOTALS = {2030: 88000, 2040: 108000, 2050: 224000}
CLASSES = {  # class: (lower bound, middle)
    "1-500 MW": (1, 250),
    "501-1000 MW": (501, 750),
    "1001-2000 MW": (1001, 1500),
    "2001-3000 MW": (2001, 2500),
    "3001-4000 MW": (3001, 3500),
    "4001-5000 MW": (4001, 4500),
    ">5000 MW": (5001, None),
}
TOOLTIP = re.compile(r"Link:\s*([^<]+?)<br>\s*Range:\s*([^<\n]+?)\s*\n")


def country(node: str) -> str:
    return {"NI": "IE", "UK": "GB"}.get(node[:2], node[:2])


def links(text: str) -> dict[frozenset, str]:
    """Class of each undirected link: the larger of its two directions."""
    directed = collections.defaultdict(dict)
    for link, cls in set(TOOLTIP.findall(text)):
        if cls not in CLASSES:  # "Offshore node" markers
            continue
        a, b = link.strip().split("-")
        directed[frozenset((a, b))][(a, b)] = cls
    return {k: max(v.values(), key=lambda c: CLASSES[c][0]) for k, v in directed.items()}


def needs(text: str, total: float) -> pd.DataFrame:
    classes = links(text)
    open_ = [k for k, c in classes.items() if CLASSES[c][1] is None]
    closed = sum(CLASSES[c][1] for c in classes.values() if CLASSES[c][1] is not None)
    rest = (total - closed) / len(open_) if open_ else 0.0
    if open_ and rest < 5000:
        raise ValueError(f"open class gets {rest:.0f} MW per link, below 5000 MW")
    rows = collections.defaultdict(lambda: {"need_mw": 0.0, "links": []})
    for k, cls in classes.items():
        a, b = sorted(k)
        ca, cb = country(a), country(b)
        if ca == cb:
            continue
        row = rows[tuple(sorted((ca, cb)))]
        row["need_mw"] += CLASSES[cls][1] if CLASSES[cls][1] is not None else rest
        row["links"].append(f"{a}-{b} {cls}")
    return pd.DataFrame(
        [{"country0": c0, "country1": c1, "need_mw": round(r["need_mw"]),
          "links": "; ".join(sorted(r["links"]))} for (c0, c1), r in rows.items()]
    )


if __name__ == "__main__":
    tables = []
    for year, total in TOTALS.items():
        text = (FOLDER / f"systemneeds-map-{year}.js").read_text(encoding="utf-8")
        t = needs(text, total)
        t.insert(2, "year", year)
        tables.append(t)
        print(f"{year}: {len(t)} cross-border pairs, {t.need_mw.sum() / 1e3:.0f} GW "
              f"(report total {total / 1e3:.0f} GW, incl. links inside a country)")
    out = pd.concat(tables).sort_values(["year", "country0", "country1"])
    out["source"] = (
        "ENTSO-E TYNDP 2024 Infrastructure Gaps Report (Apr 2025) totals; per-border "
        "classes from the System Needs Study Explorer maps "
        "(https://www.entsoe.eu/assets/js/pages/systemneeds-map-<year>.js), read "
        f"{datetime.date.today().isoformat()}; class middles, open class = rest of total"
    )
    out.to_csv(OUTPUT, index=False)
