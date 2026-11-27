# Setback distances to housing: synthesis of the 2026-11-27 research (proposal "v13")

Reference turbine: tip height H = 185 m, rotor 150 m, hub 110 m, 4 MW. Research by Haiku
agents (2026-11-27), per group in `setbacks_*_2026-11-27.md` and `*_round2_*`, noise and
sound power in `noise_limits_and_sound_power_2026-11-27.md`. "read" = figure read in the
official text (or an official document); "secondary" = secondary source or search snippet.

## Method proposed

1. A statutory or binding distance (law, decree, binding regional plan) for the reference
   turbine, where found.
2. Else an official guideline or proposal with a figure (flagged).
3. Else a noise-only jurisdiction: the distance at which a park meets the national night
   limit at dwellings, ISO 9613-2 (geometric divergence, air absorption 1.9 dB/km, hard
   ground ignored), sound power 106 dB(A) (V150-4.2 104.9 read on the Vestas page; N149/4.5
   106.1, SG 5.0-145 106.3, E-138 EP3 106.0 from datasheet snippets), 3 x 3 park at the
   model's 750 m spacing, receiver on the axis of the nearest row: 40 dB(A) -> 740 m,
   43 -> 470 m, 45 -> 340 m (single turbine: 490 / 350 / 280 m). Annual-average limits
   (NL Lden/Lnight, NO Lden) are looser than these worst-case levels.
4. Else (no rule, no national value found) a default: 740 m to settlements (40 dB(A) at
   night in residential areas, the most common value found: DE allgemeines Wohngebiet, SE,
   FI, CZ, EE) and 500 m to isolated dwellings (45 dB(A) in the countryside gives 340 m;
   the 500 m floor used since v7).
   Germany keeps the federal 2 H = 370 m (BauGB s. 249(10)) for isolated dwellings: TA
   Laerm 45 dB(A) in the outer area gives 340 m.

The last column is the share of the large existing turbines (OSM, height >= 100 m or rotor
>= 80 m; `results/turbines_v12`) closer to a settlement (GHSL cluster >= 5 ha) or to a v12
dwelling than the distance: a check against practice (older and smaller turbines, rules
that post-date them), not a target.

## Table

| Jurisdiction | v12 settl. / dwelling (m) | proposed settl. / dwelling (m) | basis | confidence | large turbines closer: v12 / proposed (%) |
|---|---|---|---|---|---|
| DE-BW | 700 / 370 | 700 / 370 | Planning guideline 700 m (Richtwert, up to 1 000); dwellings: federal 2 H | guidance (secondary) | 4 / 4 (n=373) |
| DE-BY | 1000 / 370 | 1000 / 370 | BayBO Art. 82a 1 000 m (10 H Art. 82 with exemptions; user 2026-11-24); dwellings 2 H | statute (read) | 26 / 26 (n=372) |
| DE-BE | 370 / 370 | 500 / 370 | Draft land-use plan 01/24: 500 m to residential areas | draft plan (read) | 25 / 25 (n=4) |
| DE-BB | 1000 / 370 | 1000 / 370 | BbgWEAAbG 2022/2023: 1 000 m to dwellings in built-up areas | statute (read) | 13 / 13 (n=669) |
| DE-HB | 370 / 370 | 620 / 370 | Land-use plan 2014: 620 m pure / 450 m general residential | old plan (secondary) | 56 / 75 (n=16) |
| DE-HH | 370 / 370 | 500 / 370 | Draft FNP F02/23: 500 m residential land, 300 m single houses (< 2 H) | draft plan (secondary) | 35 / 35 (n=17) |
| DE-HE | 1000 / 370 | 370 / 370 | LEP 1 000 m target reportedly repealed 2018; no state rule | unverified repeal | 10 / 2 (n=392) |
| DE-MV | 1000 / 800 | 1000 / 800 | LPlG s. 9a(5): 1 000 m / 800 m (2025 law) | statute (read; in-force date unverified) | 19 / 19 (n=187) |
| DE-NI | 370 / 370 | 370 / 370 | Windenergieerlass 2021: 2 H rule of thumb (expires 31.12.2026) | guidance (read) | 5 / 5 (n=1135) |
| DE-NW | 370 / 370 | 370 / 370 | 1 000 m rule repealed 2023; 2 H | statute repealed (secondary) | 6 / 6 (n=913) |
| DE-RP | 900 / 500 | 900 / 500 | LEP IV 2023: 900 m | binding plan (secondary) | 13 / 13 (n=1224) |
| DE-SL | 370 / 370 | 370 / 370 | No state rule; 2 H | none found | 1 / 1 (n=179) |
| DE-SN | 1000 / 370 | 1000 / 370 | SaechsBO s. 84: 1 000 m to >= 5 dwellings | statute (2026 status unverified) | 61 / 61 (n=108) |
| DE-ST | 370 / 370 | 370 / 370 | No state rule; 2 H | none found | 3 / 3 (n=189) |
| DE-SH | 800 / 400 | 800 / 400 | LEP Wind 2026 (in force 13.05.2026): distances unchanged, not read | binding plan (metres unread) | 5 / 5 (n=330) |
| DE-TH | 1000 / 370 | 1000 / 370 | ThuerBO s. 99: 1 000 m | statute (secondary) | 18 / 18 (n=222) |
| FR | 500 / 500 | 500 / 500 | Code env. L.515-44: 500 m | statute (read) | 5 / 5 (n=6802) |
| DK | 740 / 740 | 740 / 740 | BEK 923/2019 s. 2: 4 x total height | statute (read) | 63 / 63 (n=712) |
| BE-WAL | 592.5 / 400 | 592.5 / 400 | Cadre de reference 2024: 500 + H/2 to habitat zones, 400 m dwellings | circular (secondary; = pypsa-wal) | 20 / 20 (n=95) |
| BE-VLG | 500 / 500 | 500 / 500 | Noise only (39 dB(A) night in residential areas); 3 H rule only >= 200 m | noise (read); 83 % of turbines within 500 m | 94 / 94 (n=138) |
| NL | 400 / 400 | 400 / 400 | Noise only, Lnight 41 / Lden 47 annual averages (~ 300-400 m) | noise (read) | 24 / 24 (n=439) |
| LU | 500 / 500 | 740 / 500 | No rule found -> default (40 dB(A) residential: 740 m; dwellings 500 m floor) | default | 0 / 0 (n=54) |
| IE | 500 / 500 | 500 / 500 | 2006 guidelines (noise 43 dB(A) night, ~470 m); 2019 draft 4 x H not adopted | guidance (read) | 23 / 23 (n=522) |
| GB-ENG | 600 / 500 | 500 / 500 | No distance; ETSU-R-97 night 43 dB (~470 m) -> 500 m floor | noise (read) | 21 / 21 (n=183) |
| GB-WLS | 500 / 500 | 500 / 500 | No distance; ETSU-R-97 | noise (secondary) | 0 / 0 (n=53) |
| GB-SCT | 1250 / 500 | 500 / 500 | 2 km community separation not in NPF4; ETSU-R-97 | policy (read) | 7 / 5 (n=662) |
| GB-NIR | 500 / 500 | 1500 / 1500 | PPS 18 best practice: 10 x rotor (150 m), min 500 m | guidance (read) |  /  (n=) |
| NO | 500 / 500 | 800 / 800 | NVE licence-condition proposal: 4 x H, min 800 m | proposal (read) | 4 / 14 (n=1163) |
| SE | 1000 / 1000 | 740 / 740 | Noise 40 dB(A) (Naturvardsverket) -> 740 m for a park | noise (read) | 12 / 8 (n=4485) |
| FI | 1000 / 1000 | 1250 / 1250 | Bill HE 70/2026: 1 250 m (Land Use Act, intended 1.1.2027); today noise 40 dB(A) -> 740 m | bill (secondary) | 10 / 18 (n=598) |
| EE | 1000 / 500 | 740 / 740 | No national rule; noise target 40 dB(A) night (Reg. 71/2016) -> 740 m | noise (secondary) | 6 / 9 (n=115) |
| LV | 800 / 800 | 800 / 800 | Cabinet Reg. 240 p. 163: 800 m (> 2 MW) | statute (read) | 0 / 0 (n=13) |
| LT | 500 / 500 | 740 / 740 | RES Law: 4 x H (H = total height assumed) | statute (secondary; H ambiguous) | 15 / 45 (n=20) |
| PL | 700 / 700 | 700 / 700 | Act 2016 art. 4 (2023): 700 m | statute (secondary) | 33 / 33 (n=299) |
| AT-BGL | 1000 / 500 | 1200 / 500 | Bgld. RPG s. 22f: 1 200 m to closed residential land | statute (read) | 16 / 22 (n=32) |
| AT-NOE | 1200 / 750 | 1200 / 750 | NOe ROG s. 20(3a): 1 200 / 750 m | statute (read) | 11 / 11 (n=113) |
| AT-STM | 1000 / 1000 | 1000 / 700 | SAPRO Windenergie 2013: 1 000 m Bauland, 700 m dwellings | regulation (read) | 43 / 19 (n=37) |
| AT-OOE | 1000 / 1000 | 1000 / 1000 | ElWOG s. 12(2): 1 000 m | statute (read) | 14 / 14 (n=7) |
| AT-KTN | 1500 / 1500 | 1500 / 1500 | Windkraftstandortraeume-VO 2016: 1 500 m | regulation (read) |  /  (n=) |
| CZ | 500 / 500 | 740 / 740 | No distance; noise 40 dB(A) night (NV 272/2011) -> 740 m | noise (secondary) | 9 / 33 (n=101) |
| SK | 1000 / 1000 | 1000 / 1000 | Vyhl. 354/2025: 1 000 m (acceleration-zone criterion) | regulation (read) | 100 / 100 (n=4) |
| HU | 850 / 500 | 700 / 700 | OTEK s. 10/B (2024): 700 m from built-up boundary | decree (read; current status unverified) | 19 / 16 (n=32) |
| SI | 500 / 500 | 740 / 500 | No rule found -> default | default |  /  (n=) |
| CH | 500 / 500 | 500 / 500 | No federal distance; cantons decide; LSV values unread | none found | 53 / 53 (n=17) |
| ES | 500 / 500 | 740 / 500 | No national rule -> default | default | 4 / 5 (n=1981) |
| ES-GA | 925 / 925 | 925 / 500 | Ley 8/2009 DA5: max(500, 5 H) to nuclei; dispersed dwellings not covered | statute (read) | 57 / 4 (n=51) |
| ES-CL | 1000 / 500 | 1000 / 500 | DL 2/2022 art. 13 (DL 4/2022): 1 000 m from urban land | statute (read) | 3 / 3 (n=734) |
| PT | 500 / 500 | 740 / 500 | No distance; noise Ln 45 sensitive zones -> default | default | 14 / 18 (n=130) |
| IT | 750 / 500 | 1110 / 500 | DM 10/9/2010 Annex 4: 6 x H urban centres, 200 m dwellings (noise 45 dB -> 340 m; 500 m floor) | guidance (secondary) | 16 / 22 (n=463) |
| GR | 500 / 500 | 740 / 500 | SSFW 2008: 500 m small settlements; default 740 for other settlements | framework (secondary) | 0 / 1 (n=131) |
| HR | 500 / 500 | 740 / 500 | No rule found -> default | default | 0 / 10 (n=10) |
| RO | 500 / 500 | 1000 / 1000 | Health order 119/2014 / 499/2026: 1 000 m | order (secondary) | 1 / 19 (n=80) |
| BG | 500 / 500 | 740 / 500 | No rule found -> default | default | 17 / 17 (n=6) |

## Main open points

- Hessen: the 2018 repeal of the 1 000 m LEP target is unverified (VGH readings conflict).
- Saxony, Thuringia, Mecklenburg-Vorpommern: 2026 status / in-force date unverified.
- Schleswig-Holstein: LEP Wind 2026 in force, distances "unchanged" but not read.
- Finland: 1 250 m is a bill (intended 1.1.2027), not law; today noise only (740 m).
- Norway: 800 m is an NVE proposal for licence conditions, not adopted.
- Lithuania: 4 x H, with H ambiguous (hub 110 m -> 440 m; tip 185 m -> 740 m).
- Italy: DM 2010 figures from secondary sources (official PDF is a scan).
- Romania: 1 000 m from a health order known through secondary sources only.
- Spain: 6 of 17 communities resolved (GA, CL, CT 500 m, PV 500 m, VC none, NA unknown).
- Flanders, Netherlands: practice far below any noise-derived distance (Flanders 83 % of
  the large turbines within 500 m of an address): v12 kept.
