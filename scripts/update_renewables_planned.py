# SPDX-License-Identifier: MIT
"""
Refresh ``data/renewables_planned_2030.csv`` (``renewable_limits`` option, T31) from the
ENTSO-E / ENTSOG TYNDP 2026 scenarios, National Trends+ (NT+).

    python scripts/update_renewables_planned.py [--xlsx NT+_KPI_Dashboard.xlsx] [--year 2030]

NT+ is the central TYNDP 2026 scenario, built on the Member States' final updated
NECPs (2024-2025) and the TSOs' national data. Its KPI dashboard
(2026-data.entsos-tyndp-scenarios.eu, "NT+_KPI_Dashboard.xlsx", one sheet per country)
gives the installed capacity per technology as a model *input* ("I"). The script reads
Wind Onshore, Wind Offshore Radial + Hub and Solar PV for ``--year`` (column "Weighted
WS"), in GW. UK and NI (Northern Ireland) are summed into GB.

Where the dashboard leaves out behind-the-meter PV (AT, CH, HU) or has no solar value
(EE, and NO, which has no value in the file), the solar cap is the recent trend instead
(user, 2026-11-18): IRENA installed PV capacity at the end of the last year (all grid
connections, behind-the-meter included) plus the average yearly addition of the last
three years times the years left to ``--year`` (``--trend-years``, default 2023-2025:
C2025 + (2030 - 2025) x (C2025 - C2022) / 3). Source: IRENASTAT, "Electricity
statistics by Country/area, Technology, Data Type, Grid connection and Year" (PxWeb
API). The ``solar_source`` column says which source each solar value comes from.

    python scripts/update_renewables_planned.py --from-csv   # only refill the trend
"""

import argparse
import datetime
import io
import urllib.request
from pathlib import Path

import pandas as pd

URL = (
    "https://2026-data.entsos-tyndp-scenarios.eu/output/model-results/kpi-dashboards/"
    "NT+_KPI_Dashboard.xlsx"
)
OUTPUT = Path(__file__).resolve().parent.parent / "data" / "renewables_planned_2030.csv"
ROWS = {
    "Wind Onshore": "onwind",
    "Wind Offshore Radial": "offwind",
    "Wind Offshore Hub": "offwind",
    "Solar PV": "solar",
}
#: dashboard sheet → PyPSA-Eur country
SHEETS = {"UK": "GB", "NI": "GB"}
SKIP = {"Info", "EU27"}
#: Solar PV in the dashboard leaves out behind-the-meter PV for AT, CH, HU (dashboard
#: "Info" sheet); no solar value at all for EE: no solar cap there (empty cell)
NO_SOLAR = {"AT", "CH", "HU"}
#: countries whose solar cap is the IRENA trend (empty or partial solar in NT+)
TREND = {"AT": "AUT", "CH": "CHE", "HU": "HUN", "EE": "EST", "NO": "NOR"}
IRENA_URL = (
    "https://pxweb.irena.org/api/v1/en/IRENASTAT/Power%20Capacity%20and%20Generation/"
    "Country_ELECSTAT_2026_H2_PX.px"
)


def irena_pv(codes: list[str], years: list[int]) -> pd.DataFrame:
    """IRENA installed solar PV capacity [MW], all grid connections: ISO3 x year."""
    import json

    meta = json.load(urllib.request.urlopen(IRENA_URL, timeout=120))
    year_var = next(v for v in meta["variables"] if v["code"] == "Year")
    year_code = dict(zip(year_var["valueTexts"], year_var["values"]))
    query = {
        "query": [
            {"code": "Country/area", "selection": {"filter": "item", "values": codes}},
            {"code": "Technology", "selection": {"filter": "item", "values": ["4"]}},
            {"code": "Data Type", "selection": {"filter": "item", "values": ["1"]}},
            {"code": "Grid connection", "selection": {"filter": "item", "values": ["0"]}},
            {"code": "Year", "selection": {"filter": "item",
                                           "values": [year_code[str(y)] for y in years]}},
        ],
        "response": {"format": "json-stat2"},
    }
    req = urllib.request.Request(IRENA_URL, data=json.dumps(query).encode(),
                                 headers={"Content-Type": "application/json"})
    d = json.load(urllib.request.urlopen(req, timeout=120))
    dims = d["id"]
    labels = [list(d["dimension"][k]["category"]["index"]) for k in dims]
    index = pd.MultiIndex.from_product(labels, names=dims)
    s = pd.Series(d["value"], index=index, dtype=float)
    s = s.droplevel([k for k in dims if k not in ("Country/area", "Year")])
    out = s.unstack("Year")
    out.columns = [int(next(t for t, c in year_code.items() if c == col))
                   for col in out.columns]
    return out


def solar_trend(capacity: pd.DataFrame, year: int) -> pd.Series:
    """Cap [GW] = last capacity + (``year`` - last year) x mean yearly addition over the
    years of ``capacity`` (columns: first = base year, then the trend years)."""
    first, last = capacity.columns.min(), capacity.columns.max()
    rate = (capacity[last] - capacity[first]) / (last - first)
    return (capacity[last] + (year - last) * rate) / 1e3


def fill_trend(table: pd.DataFrame, year: int, trend_years: tuple[int, int]
               ) -> pd.DataFrame:
    """Solar of the ``TREND`` countries from the IRENA trend; ``solar_source`` column."""
    first, last = trend_years
    cap = irena_pv(list(TREND.values()), list(range(first - 1, last + 1)))
    gw = solar_trend(cap, year).rename(index={v: k for k, v in TREND.items()})
    table = table.copy()
    if "solar_source" not in table:
        table["solar_source"] = "NT+"
    for ct, value in gw.items():
        table.loc[ct, "solar"] = round(value, 3)
        table.loc[ct, "solar_source"] = (
            f"IRENA trend: {cap.loc[TREND[ct], last] / 1e3:.3f} GW end {last} + "
            f"{year - last} x mean addition {first}-{last} (IRENASTAT ELECSTAT 2026 H2, "
            f"read {datetime.date.today().isoformat()})"
        )
    return table


def read(source, year: int) -> pd.DataFrame:
    sheets = pd.read_excel(source, sheet_name=None, header=None)
    rows = []
    for name, df in sheets.items():
        if name in SKIP:
            continue
        header = df.iloc[2].ffill()  # horizon of each column
        cols = df.columns[(header == year) & (df.iloc[3] == "Weighted WS")]
        if len(cols) != 1:
            raise ValueError(f"{name}: no single 'Weighted WS' column for {year}")
        # only the "Installed Capacity [GW]" block, up to the next block title
        # ("Generation [TWh]", ...): the same labels come back in every block
        blocks = df[0].where(df[0].astype(str).str.contains(r"\[", regex=True)).ffill()
        tech = df[1].astype(str).str.strip().where(blocks == "Installed Capacity [GW]")
        values = pd.to_numeric(df[cols[0]], errors="coerce").fillna(0.0)
        for label, group in ROWS.items():
            rows.append((SHEETS.get(name, name), group, values[tech == label].sum()))
    out = pd.DataFrame(rows, columns=["country", "group", "gw"])
    return out.pivot_table(index="country", columns="group", values="gw", aggfunc="sum")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--xlsx", help="NT+_KPI_Dashboard.xlsx (default: download)")
    parser.add_argument("--year", type=int, default=2030)
    parser.add_argument("--output", default=OUTPUT)
    parser.add_argument("--trend-years", type=int, nargs=2, default=(2023, 2025))
    parser.add_argument("--from-csv", action="store_true",
                        help="keep the NT+ values of --output, only refill the trend")
    args = parser.parse_args()
    columns = ["country", "onwind", "offwind", "solar", "solar_source", "source"]
    if args.from_csv:
        table = pd.read_csv(args.output, index_col="country")
        table = fill_trend(table, args.year, tuple(args.trend_years))
        table.reset_index()[columns].to_csv(args.output, index=False)
        print(table[["solar", "solar_source"]].to_string())
        raise SystemExit
    if args.xlsx:
        source, origin = args.xlsx, Path(args.xlsx).name
    else:
        with urllib.request.urlopen(URL, timeout=300) as r:
            source = io.BytesIO(r.read())
        origin = URL
    table = read(source, args.year).round(3)
    table.loc[table.index.isin(NO_SOLAR) | (table["solar"] == 0), "solar"] = None
    table["source"] = (
        f"ENTSO-E/ENTSOG TYNDP 2026 scenarios, National Trends+ {args.year} installed "
        f"capacity (input), {origin}, read {datetime.date.today().isoformat()}"
    )
    table = fill_trend(table, args.year, tuple(args.trend_years))
    table.reset_index()[columns].to_csv(args.output, index=False)
    print(table.drop(columns="source").to_string())
