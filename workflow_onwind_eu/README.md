# Onshore-wind potential with the pypsa-wal method, on European data

A stand-alone analysis: PyPSA-Eur reads nothing here directly, but since v13
(2026-11-27) its country totals are exported to the model's onshore cap after 2030
(`../data/onshore_wind_potential_national_v13.csv`, see "Reproduce v13" below). It
started from one question: what would the onshore-wind potential of
the PatEx countries be if it were computed with the method of pypsa-wal's
`workflow_onwind_wal` (IntSusEnergySystems/pypsa-wal, commit 32bab4e9) instead
of taken from JRC ENSPRESO ("Reference – Large turbines", the caps in
`data/onshore_wind_potential.csv`, audit #15)?

## Method

The Walloon workflow computes the potential of Wallonia from the Region's own
regulatory maps and places individual machines on the land left. Here the same
rules are applied, uniformly, in every NUTS2 region of GB IE BE NL LU DE FR DK NO,
with European datasets standing in for the Walloon ones. It is a **method
comparison**, not a potential under each country's own law (national setbacks
differ: 400 m in Wallonia, 1 000 m in parts of Germany, 2 km in Scotland...).

1. Grid EPSG:3035 at 100 m, region bounding box + 2.5 km.
2. Land cover (CORINE, PyPSA-Eur's raster) under one of three variants:
   - `walloon`: the Walloon zoning law everywhere: farmland only within 1.5 km of a
     main communication infrastructure (PIC: motorways, dual carriageways, railways,
     navigable waterways) or of an economic zone; conifers within 750 m of a PIC;
     industrial / extraction / leisure land; no broad-leaved or mixed forest, no
     natural land.
   - `generic`: the rules that transfer: farmland, conifers and open natural land
     (grassland, moors, shrub, sparse vegetation) everywhere; no broad-leaved/mixed
     forest.
   - `generic_nolandscape`: `generic` without the landscape family.
   - `national`: each jurisdiction's own rules (`national_rules` in `config.yaml`,
     sources in `rules_research/`): distances from settlements and isolated
     dwellings, admitted forest, Natura 2000 and landscape areas; Wallonia keeps its
     zoning law; JRC ENSPRESO distances where the law sets none.
3. Setbacks of the Walloon Cadre de référence 2024 for the reference turbine
   (NREL 4 MW, hub 110 m, rotor 150 m, tip 185 m): residential zones 500 + H/2 =
   592.5 m, dwellings 400 m, roads 1.5 × D/2, railways 50 m (high-speed 190 m),
   HV lines 1.5 × D.
4. Nature (Natura 2000 + national designations), landscape (IUCN V, AONB, National
   Scenic Areas, Heritage Coasts, biosphere reserves), flood RP100, slope, airports,
   weather radars.
5. Machines placed with pypsa-wal's `placement_lib.place_parks` (copied unchanged):
   5 D between machines, parks of >= 4 machines within 1.5 km, then smaller groups,
   130° of open horizon within 4 km of every village (>= 10 ha).
6. Walloon residual allowance for families without geometry (ornithology 10 %,
   partial constraints 15 %): net = gross × 0.765.

Also reported per region: area × 5 MW/km² (ENSPRESO's density) and PyPSA-Eur's
default eligibility × 3 MW/km².

### Calibration on existing turbines (variant `national`, v7, 2026-11-25)

The national variant's proxies are calibrated on the large existing turbines
(OpenStreetMap, `data/wind_turbines/<ISO2>.csv`; height >= 100 m or rotor >= 80 m):
`scripts/sample_all.sh` samples every layer at each turbine (`sample_turbines.py`),
`summarize_turbines.py` gives percentiles, `dwelling_threshold.py` the GHSL dwelling
threshold (French law: no turbine within 500 m of a habitation), `turbines_on_eligible.py`
the share of turbines on eligible land per jurisdiction and per criterion. Values and
evidence are in the comments of `config.yaml` (`variants.national`, `national_rules`):
slope 15 %, altitude 1 500 m, wind screen CF 0.20, dwelling threshold 1 000 m2,
settlements >= 5 ha, airports 6 km, flood areas admitted, distances not set by law fitted
on the turbines with a 500 m floor to dwellings, existing sites (300 m) repowered first
(two-pass placement in `region_potential.place`, horizon-exempt, `check_layout(horizon_exempt=)`).

## Data (`data/*/README.txt`: editions, URLs, licences)

| Layer | Dataset | Walloon original |
|---|---|---|
| land cover | CORINE (PyPSA-Eur raster, CLC 2006, 250 m) | plan de secteur |
| dwellings, residential zones, villages | JRC GHSL GHS-BUILT-S R2023A 2020, 100 m, residential = total − non-residential (CC BY 4.0) | ICAR address points, plan-de-secteur habitat zones |
| dwellings (national variant, registers) | NL Kadaster BAG extract 2026-11-08 (CC0); Flanders Digitaal Vlaanderen GRAR 2026-11-16 (Modellicentie gratis hergebruik); Wallonia SPW ICAR points d'adresses 2026-11-23 (CC BY 4.0); LU OpenStreetMap addresses (ODbL); DK OpenStreetMap address nodes on house-sized building footprints, Geofabrik 2026-11-24 (ODbL) | ICAR address points |
| radio navigation aids | OurAirports navaids (public domain), VOR / VOR-DME / VORTAC | — |
| roads, railways, waterways, HV lines | OpenStreetMap, Geofabrik extracts 2026-11 (ODbL) | plan-de-secteur roads, Infrabel, Elia |
| nature | PyPSA-Eur Natura 2000 raster + WDPA national designations (Protected Planet, Nov 2026; EEA CDDA server unreachable) | Natura 2000, reserves, wetlands, caves |
| landscape | WDPA IUCN V and landscape designations | PIP / ADESA |
| flood risk | JRC river flood hazard RP100 v3.1.1 | flood, karst, landslide, catchments |
| slope | Copernicus DEM GLO-90 | ERRUISSOL 10 m slope classes |
| aviation | OurAirports large/medium airports (public domain) | DGTA obstacle map, inner rings |
| radar | EUMETNET OPERA radar database, operational | 3 reconstructed circles |

WDPA terms: no redistribution of the data; cite "UNEP-WCMC and IUCN (2026),
Protected Planet: WDPA/WD-OECM, November 2026, www.protectedplanet.net".

## Calibration on Wallonia (`scripts/calibrate.py`)

Proxy thresholds fitted against the Walloon workflow's own numbers
(T185_NREL4 unless stated):

| Proxy | Calibrated | Walloon target | Result |
|---|---|---|---|
| dwelling cell | GHSL residential >= 375 m² / 100 m cell | 400 m setback = 26.49 % of the envelope | 26.5 % |
| residential zone | >= 1 000 m², gaps closed 200 m | 568 m setback (T136) 10 232 km² | 10 195 km² |
| setback roads | OSM motorway, trunk, primary | infrastructure family (T136) 1 867 km² | 1 690 km² |
| airports | 9.25 km radius | inner DGTA rings 1 267 km² | 1 279 km² |
| slope | >= 7.5 % on GLO-90 | 7 % on 10 m removes 20.6 % of S5 | 21.4 % |
| nature | (none) | 2 240 km² | 2 441 km² |

Validation, Wallonia, variant `walloon` (WDPA has no landscape site in Wallonia, so
the like-for-like Walloon case is `no_landscape`):

| | Walloon workflow | this workflow |
|---|---|---|
| eligible after all exclusions | 507 km² (reference with landscape: 418) | 420 km² |
| gross, machines placed | 9 356 MW (reference: 8 172) | 7 932 MW |
| net (allowance) | (reference: 6 252) | 6 068 MW |

The 15 % gap comes from step 1: CORINE at 250 m admits less land than the plan de
secteur (4 919 vs 6 266 km²).

## Versions and results

Country totals of every version and their reading are in the fork's `docs/energy.md`
("Cross-check with the pypsa-wal method"); the calibration evidence behind each threshold
is in the comments of `config.yaml`.

| Version | Change (national variant) |
|---|---|
| v2 (2026-11-24) | four variants on the nine NWE countries (first comparison with ENSPRESO) |
| v3-v7 (11-24/25) | calibration on existing large turbines: distances, slope 15 %, altitude 1 500 m, CF screen, flood allowed, dwelling threshold 1 000 m², settlements >= 5 ha, airports 6 km, existing sites repowered first |
| v8-v9 (11-26) | dwelling registers NL, Flanders, Wallonia, LU; VOR 3 km |
| v10 (11-26) | Denmark from OSM buildings; 19 more countries (all 28 model countries) |
| v11 (11-26) | admitted forest of every type only near main roads; DE / PL landscape areas excluded |
| v12 (11-27) | OSM dwellings, transitional woodland as forest, military layer, existing sites no longer eligible by right |
| **v13 (11-27)** | distances re-researched per jurisdiction (`rules_research/`); restriction ladder A-F (`ladA`..`ladF` variants). **Step D (`ladD_road`) = national variant = the model's onshore cap after 2030** (`../data/onshore_wind_potential_national_v13.csv`) |

Kept locally: `results/nwe9_v7*` (cited in `docs/energy.md`), `eu_v12`, `eu_v13`,
`ladder_v13` (each with `summary/`) and the turbine sample `turbines_v12`. Intermediate
runs cited in `config.yaml` or `docs/energy.md` (`nwe9`..`nwe9_v6`, `nwe9_v8`, `nwe9_v9*`,
`dk_v10`, `eu_v10`, `eu_v11`, `turbines`..`turbines_v10`, `turbines_dk_v10`, `nofor_v11`,
`eu_v12x`) were deleted on 2026-12-03; their figures stay in those comments and docs.

First run (v2): 140 regions (139 NUTS2 + Wallonia), 24 min on 6 local processes, <= 5 GB
and 100 s per region. Check: PyPSA-Eur's default eligibility rebuilt on this grid gives
92-100 % of the model's own onshore potential per country. ENSPRESO is matched per
country (its NUTS2 codes are NUTS 2013: FR, GB, IE regions differ from NUTS 2021).

## Running

```bash
cd workflow_onwind_eu
PY=../.pixi/envs/default/bin/python
$PY -I scripts/build_regions.py --nuts3 ../resources/<run>/nuts3_shapes.geojson
$PY -I scripts/prepare_wdpa.py
scripts/prepare_osm.sh                      # or scripts/cluster/osm_extract_job.sh on nic6
$PY -I scripts/osm_to_gpkg.py
$PY -I scripts/calibrate.py                 # tables for the thresholds in config.yaml
scripts/run_all.sh results/nwe9 6           # every region, then scripts/compare.py
scripts/sample_all.sh results/turbines 6    # layers at the existing turbines (calibration)
```

Countries added later (v10, 2026-11-26): `config.yaml` `countries` / `iso3`, then on nic6
`scripts/cluster/osm_countries_job.sh` (lines + turbines per Geofabrik extract),
`osm_lines_job.sh` (append to `osm_lines.gpkg`), `wdpa_job.sh` (append to
`wdpa_national.gpkg`), `regions_array_job.sh` with MODE=sample, then MODE=potential.
Denmark's dwellings: `osm_buildings_job.sh denmark DK`.

### Reproduce v13, the ladder and the model's cap

On the cluster (all 28 countries, `resources/regions_all.txt`; sizes in `../../CLUSTER_NIC6.md`; FI / SE regions need
8 cores / 15.2 GB), after the layers above:

```bash
$PY -I scripts/prepare_dwellings.py <kind> <input> ...   # registers: nl, vlg, wal; osm*: LU, DK, others (scripts/cluster/dwellings_job.sh)
$PY -I scripts/prepare_military.py                       # resources/military.gpkg (data/military/README.txt)
sbatch --array=1-<n>%40 --cpus-per-task=4 --mem=7600M --time=0:40:00 \
  --export=ALL,MODE=sample,OUT=results/turbines_v12 scripts/cluster/regions_array_job.sh resources/regions_all.txt
sbatch ... --export=ALL,MODE=potential,OUT=results/eu_v13,RP_ARGS="--variant national" \
  scripts/cluster/regions_array_job.sh resources/regions_all.txt
sbatch ... --export=ALL,MODE=potential,OUT=results/ladder_v13,RP_ARGS="--variant ladA_road ladA_free ladB_road ladB_free ladC_road ladC_free ladD_road ladD_free ladE ladF" \
  scripts/cluster/regions_array_job.sh resources/regions_all.txt
$PY -I scripts/summarize_results.py --results results/ladder_v13 \
  --enspreso1 ../../PATEX2PYPSA/private_notes/onshore_research/ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX \
  --enspreso2 data/enspreso2/wind_onshore_NUTS.gpkg
$PY -I scripts/ladder_page_data.py --results results/ladder_v13 --out ladder_page   # ladder.json of the page
cd .. && python scripts/update_onshore_wind_potential.py \
  --onwind-eu workflow_onwind_eu/results/ladder_v13/summary/countries.csv \
  --variant ladD_road --run "v13 (ladder step D)" \
  --output data/onshore_wind_potential_national_v13.csv          # the cap read by renewable_limits
```

Countries outside the run (CY, MT) keep ENSPRESO in the cap file.

### Country pages of the ladder (2026-12-14)

The ladder page opens a page per country (`#<ISO2>`, e.g. `#FR`): the map of the land
each rule excludes (each 100 m cell under the first rule that removes it, in the ladder's
order, so the map adds up to `ladder_km2`), the eligible land, the placed turbines, the
land funnel, and the NUTS2 regions with their rules. Its data come from the ladder rerun
with `--save-reasons` (`<region>_reasons.tif`, one band per variant, codes `REASONS` in
`region_potential.py`; the run checks that the eligible cells equal `S8_existing`), then
`country_maps.py` (`ladder_page/countries/<CC>_<variant>.png` + `<CC>.json`, not committed: one PNG per
country and variant, per display pixel R = most frequent exclusion
reason, G = eligible share, B = placed turbines).

```bash
# Lemaitre4 (inputs copied from nic6 onwind_wt, 2026-12-14): 1 core / 6000M per small
# region, 2 cores / 12000M for resources/regions_all_big.txt
sbatch ... --export=ALL,MODE=potential,OUT=results/ladder_v13r,RP_ARGS="--variant ladA_road ... ladF --save-reasons" \
  scripts/cluster/regions_array_job.sh resources/regions_all_small.txt
$PY -I scripts/country_maps.py --results results/ladder_v13r --out ladder_page/countries
```

`data/`, `resources/`, `results/` are not committed. Every `data/<layer>/` folder has a
`README.txt` (source, edition, download date, licence).

## Caveats

- One rule set everywhere: the Walloon zoning variant is extreme outside Wallonia
  (farmland only near motorways and railways); the generic variant opens moorland and
  tundra, where only slope limits the land (Norway, Scotland).
- Capacity-factor screen (CF >= 0.20, GWA 3) only in the national variant.
- The national variant's proxies are calibrated on Europe's turbines; dwellings come
  from official registers in NL, Flanders, Wallonia and LU (v9), from OpenStreetMap
  buildings in Denmark (v10), from GHSL elsewhere (Denmark's BBR needs a login; GB
  AddressBase and Ireland's GeoDirectory are paid).
  Wallonia: 7.8 GW (Walloon workflow 6.25): airports, slope and settlements stay European
  calibrations. Large runs on nic6: `scripts/cluster/dwellings_job.sh`,
  `regions_array_job.sh` (one region per array task, <= 6.6 GB).
- CORINE is the 2006 edition used by PyPSA-Eur.
- Luxembourg and Latvia have no WDPA country file (Natura 2000 only).
- 19 countries added in v10 (all model countries): rules from secondary sources for most
  of them (research notes in `rules_research/`, re-researched for v13; see the
  `national_rules` comments); not
  mapped: Estonia's defence height limits, Nordic reindeer-herding and military zones,
  Italy's aree idonee. OPERA lists no radar for AT, BG, IT. Slope 15 % excludes many
  existing ridge turbines in GR, PT, IT (repowered sites stay eligible).
