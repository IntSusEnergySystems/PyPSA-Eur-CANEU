Existing stationary batteries, end 2025 (fork option `existing_batteries`)

existing_batteries_2025.csv  built by scripts/build_existing_batteries.py (2026-12-02):
  energy (MWh) and power on the AC side (MW) per country, carrier `battery`
  (utility-scale, AC bus) and `home battery` (residential + commercial, low voltage).
  Method and checks: docs/energy.md, "Existing batteries".

Sources (all figures quoted in the build script; consulted 2026-12-02)
- SolarPower Europe, "EU Battery Storage Market Review 2025" (28 January 2026), Fig. 6,
  Fig. 10, Box 1; "European Battery Market Outlook 2026-2030" (June 2026), Fig. 9. PDFs in
  ../statistics_2025/spe_battery/ (copyright SPE: cite, no reuse of the report).
- scb/batt_2024_2025.csv: Statistics Sweden, TAB6631 "Grid connected batteries by storage
  capacity. Year 2024-2025" (source Swedish Energy Agency), updated 2026-10-08, PxWeb API
  https://api.scb.se/OV0104/v1/doris/en/ssd/START/EN/EN0105/EN0105A/Batterier
  Licence: SCB open data, CC0. Note in the table: totals "likely underreported".
- rte/: RTE, installed battery capacity (MW), see rte/README.txt; and RTE, "Annual
  electricity review 2025 - Full report" (April 2026), p. 50:
  https://assets.rte-france.com/analyse-et-donnees/2026-04/RTE%20-%20Annual%20electricity%20review%202025%20-%20Full%20report_0.pdf
- Germany: Marktstammdatenregister (Bundesnetzagentur), 2025 additions by size class and
  stock shares, as reported by pv magazine, 6 January 2026:
  https://www.pv-magazine.de/2026/01/06/weniger-neue-batteriespeicher-2025-installiert-aber-mit-mehr-kapazitaet/
  and 20 June 2025 (stock by segment, mid-2025).
- Italy: Terna Gaudi, ITALIA SOLARE "Sistemi di accumulo Q4 2025" (data at 31 December
  2025), as reported by infobuildenergia, 27 February 2026:
  https://www.infobuildenergia.it/accumuli-elettrochimici-18-gwh-nel-2025/
- Great Britain: Modo Energy, GB BESS buildout Q4 2025 (30 January 2026), 6.8 GW / 11 GWh
  (industry source, not official):
  https://modoenergy.com/research/gb-battery-energy-storage-capacity-buildout-q4-2025-projections-2026-clean-power
- Poland: Agencja Rynku Energii data, Gramwzielone.pl, 16 April 2026:
  https://www.gramwzielone.pl/?p=20357068
- Luxembourg: ILR national statistical report 2025 (30 June 2026), via chronicle.lu:
  https://chronicle.lu/category/surveys-reports/62120-solar-becomes-luxembourgs-largest-electricity-source-in-2025-ilr-reports
- Austria: FH Technikum Wien for BMWET, "PV-Speichersysteme - Marktentwicklung 2024"
  (June 2025), Tab. 2 (end 2024):
  https://www.bmwet.gv.at/dam/jcr:35a533b7-5724-464b-8737-ad014c18cd03/PV-Speichersysteme%20-%20Marktentwicklung%202024.pdf
- Finland: Fingrid news, 24 February 2026:
  https://www.fingrid.fi/en/news/news/2026/the-combined-capacity-of-electricity-storages-in-finland-now-exceeds-1000-mw/
- Ireland: Department of Climate, Energy and the Environment press release (Energy Storage
  Ireland conference, late 2025), "over 800 MW of grid-scale battery storage"; duration
  from the EirGrid feature in the Irish Times, 24 February 2026 (> 1 GW, about 1,100 MWh).
- Switzerland: Swissolar, Batteriemonitor 2026 (April 2026), via pv magazine, 7 April 2026:
  https://www.pv-magazine.de/2026/04/07/schweiz-photovoltaik-zubau-schrumpft-2025-speicher-gewinnen-an-bedeutung/
- Norway: no public register of batteries (RME / Multiconsult, 2025): 0.
- PV capacity end 2025 (key for the rest of the EU): ../renewable_capacities_2025.csv (IRENA 2026).
