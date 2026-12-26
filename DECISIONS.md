# Product decisions and requirements

A living record of decisions for the carbon footprint software in this project (`ghg-calculator/`,
the Emission Factor Explorer and anything built on them, such as the planned admin panel).

- Add an entry whenever a decision is made, with the date, and keep earlier entries (mark them
  "replaced by D-00x" instead of deleting them).
- Read the relevant entries before changing factor parsing, the calculation engine, the explorer
  or the admin panel.
- Entries describe what the software must do. "Current state" says what exists today, so the gap
  is visible.

---

## D-001 GWP values are configurable (AR5 and AR6), with explanations

Decided: 2026-12-06 (by the project owner)

**Decision.** The 100-year global warming potentials (GWP100) used to turn each gas into CO₂e must
be configurable in the admin panel. Both the IPCC AR5 and AR6 sets are available, filled with the
values below as defaults. An admin can pick the set used for calculations and adjust a value when
a standard or regulator requires it. The panel explains what a GWP is and why the two sets differ.

**Default values (GWP100)**

| Gas | Main sources | AR5 | AR6 |
|---|---|---:|---:|
| Carbon dioxide (CO₂) | Burning fuel, cement, deforestation | 1 | 1 |
| Methane (CH₄) | Cows, rice, landfills, gas leaks | 28 | 27 to 29.8 (see open point 1) |
| Nitrous oxide (N₂O) | Fertiliser, manure, some combustion | 265 | 273 |
| HFCs, e.g. HFC-134a | Fridges, air conditioning, car AC | 1,300 | 1,530 |
| PFCs, e.g. CF₄ / C₂F₆ | Aluminium smelting, electronics | 6,630 / 11,100 | 7,380 / 12,400 |
| Sulphur hexafluoride (SF₆) | Electrical switchgear | 23,500 | 24,300 (25,200 until 2026-12-26, see the correction below) |
| Nitrogen trifluoride (NF₃) | Making screens and chips | 16,100 | 17,400 |

The full per-gas lists (all HFCs, PFCs and refrigerant blends such as R-410A and R-404A) are in
`ghg-calculator/src/ghg_calculator/factors/gwp.py` and should seed the admin panel.

**Requirements**

1. One setting chooses the active set (AR5 or AR6) for all calculations, and every result records
   which set and which values were used, so a report can be reproduced later.
2. Values are editable per gas, with the IPCC default shown next to any changed value.
3. Each gas and each set has a short explanation in the panel, for example: "GWP100 = how much
   heat 1 kg of the gas traps over 100 years compared with 1 kg of CO₂. 1 kg of methane counts
   as 28 kg CO₂e under AR5."
4. Where a factor comes with its gases split out (kg CO₂, kg CH₄, kg N₂O per unit), CO₂e is
   recalculated with the chosen set. Where a source only publishes a CO₂e total, the total is
   used as published and the GWP set the publisher used is shown next to it.
5. Store gas amounts unweighted (kg of each gas) when the source gives them, so a change of GWP
   set needs no new data.

**Current state (2026-12-06)**

- `ghg_calculator/factors/gwp.py` has hard-coded AR5 and AR6 tables. `GHGCalculator` and the CLI
  (`--gwp ar5|ar6`) take the set, default AR5. Values cannot be edited without changing code, and
  there is no admin panel yet.
- The explorer keeps gas splits for some sources (UK DESNZ, ADEME Base Carbone, NZ MfE) in the
  detail panel. Other sources publish CO₂e only. Since 2026-12-06 it also keeps unweighted gases for
  EXIOBASE (every year, both tables), the US EPA supply-chain factors v1.1.1, v1.2 and v1.3 (17 gases
  per NAICS code from EPA's by-gas files), eGRID (CO₂, CH₄, N₂O rates per plant and region), FAOSTAT
  livestock and crop factors (kg CH₄ or N₂O per head, hectare or tonne), the NGA 2026 livestock
  tables, OpenIO-Canada 2016 and 2017 (kg CO₂, CH₄ and N₂O per CAD, supply chain, computed from
  CIRAIG's v2.1 tables), the EPA GHG Emission Factors Hub editions 2011-2024, eGRID 2005 and the Dutch
  CBS road fleet factors. The NGA fuel tables give their gas columns already weighted (AR5), so they cannot be
  re-weighted.
- GWP bases seen in the data so far: the explorer parsers in `scripts/explorer_parsers/gov_extra.py`
  that receive separate gases (US EPA Hub, eGRID, Canada NIR, Sweden and others) convert them to CO₂e
  with AR5 (`co2e(..., gwp=AR5)`); the AR6 constant there uses non-fossil methane, 27.0.
- EXIOBASE 3.8.2 (checked 2026-12-06 in the product and industry tables of every year 1995-2022):
  its impacts account has AR4-based rows ("GWP100 (IPCC, 2007)") and an AR5 row ("GHG emissions AR5
  (GWP100)"). The zips have no characterisation table, so an exact least-squares fit of the AR5 row
  against every greenhouse-gas stressor recovers its weights (residual 2e-12 or less in every zip):
  CO₂ 1, CH₄ 28, N₂O 265, SF₆ 23,500, HFC and PFC 1 (already CO₂e), and "CO2 - waste - biogenic -
  air" also with weight 1. So the AR5 total includes biogenic CO₂ from waste treatment. It is under
  0.1% of most factors but up to 89% for food-waste composting (such factors carry a note in the
  explorer). The explorer uses the AR5 row for totals and stores unweighted kg CO₂ (fossil and
  process), biogenic CO₂, CH₄, N₂O and SF₆ per EUR
  (`data/free_sources/derived/exiobase_3_8_2_<pxp|ixi>_<year>.csv`). `scripts/exiobase_factors.py`
  repeats the fit for each zip and stops if the weights differ within a gas group, or if the weighted
  parts differ from the total by more than 0.5% in any row. In the first runs the largest difference
  was 1.7e-7, because SF₆ amounts are so small that the fitted weight came out between 23,499.998 and
  23,500.004; the script now rounds weights that are that close to a whole number. HFCs and PFCs
  are only published in kg CO₂e, so they cannot be re-weighted.
- GWP sets of the sources added on 2026-12-06 (evening):
  - eGRID differs by edition. Fitting each edition's own plant totals (CO₂e − CO₂ against CH₄ and
    N₂O) gives SAR (CH₄ 21, N₂O 310) for eGRID2014 and 2016, AR4 for eGRID2021 and AR5 for
    eGRID2023. eGRID2018-2020 and 2022 imply CH₄ about 23-24 and N₂O about 305-310, which matches no
    single IPCC set. Each factor's detail states what its edition implies.
  - Climate TRACE: AR6 GWP100 (its documentation). FAOSTAT and the Australian NGA Factors 2026: AR5.
  - US EPA supply-chain factors v1.1.1 publish CO₂, CH₄ and N₂O separately; the explorer adds them
    with AR4 (CH₄ 25, N₂O 298), as EPA does for that edition.
  - Cullen et al. 2024 (chemicals) say GWP100 but not which IPCC set. OpenIO-Canada uses the
    IMPACT World+ indicator "Climate change, short term".
  - OpenIO-Canada v2.1 (2016 and 2017, added later the same evening): IMPACT World+ v1.30 short term
    weights CO₂ 1, CH₄ 36 and N₂O 298, the AR5 values with climate-carbon feedback, with all methane
    counted as fossil. Halocarbons and CO from the NPRI add about 0.15% and are kept as one part already
    in CO₂e.
  - Sources from the second search the same night: each EPA hub edition uses its own GWP table (2011
    SAR, 2014-2023 AR4, 2024 AR5). eGRID 2007-2012 publish CO₂e, and a fit of their own plant rates gives
    SAR; for eGRID 2005 and the CBS road factors, CO₂e is computed here with AR5. NGA 2023-2025 give AR5-
    weighted gas columns, as in 2026. The California LCFS and Oregon CFP carbon intensities come from
    their GREET models (life-cycle g CO₂e per MJ; the files do not state the GWP set). Statistics Canada's
    intensity table does not state its GWP set; RIVM 2019 uses ReCiPe.

**Correction (2026-12-26, asked for by the project owner: "Fix and rebuild")**

- Most refrigerant blends in `gwp.py` did not match their own components. R-410A had 2,088, its AR4 value, in
  the AR5 table. The blends are now the mass-weighted averages of the component values in the same table. The AR5
  ones equal the blend table of the US EPA GHG Emission Factors Hub 2025.

  | Blend | AR5 before | AR5 now | AR6 before | AR6 now |
  |---|---:|---:|---:|---:|
  | R-404A | 3,922 | 3,943 | 4,728 | 4,728 |
  | R-407A | 2,107 | 1,923 | 2,446 | 2,262 |
  | R-407C | 1,774 | 1,624 | 2,088 | 1,908 |
  | R-410A | 2,088 | 1,924 | 2,256 | 2,256 |
  | R-507A | 3,985 | 3,985 | 4,728 | 4,775 |
  | R-508B | 13,396 | 11,698 | 14,760 | 13,412 |

- SF₆ under AR6 is now 24,300, the value in the GHG Protocol's GWP list of August 2024 (was 25,200).
- The same blend values were corrected in the built-in factors (`scripts/build_factors.py` and
  `factors/data/epa_hub/v2025.json`, 8 entries).
- Results that used these gases change: 10 kg of leaked R-410A is 19,240 kg CO₂e under AR5, not 20,880.
- The library build keeps 25,200 in its check of published gas splits (`library_build.py`), because publishers
  used the first AR6 tables. No library value depends on it.
- `tests/unit/test_gwp.py` now checks every blend against its components in both sets.

**Open points**

1. AR6 gives two methane values: fossil methane 29.8 and non-fossil (biogenic) methane about 27.
   `gwp.py` currently uses a single 27.9, while the explorer parsers use 27.0, so the two parts of
   the project already disagree. Check the exact values against the IPCC AR6 WG1 Table 7.15 and the
   GHG Protocol's GWP list. Then decide whether the panel offers fossil and biogenic methane
   separately.
2. Decide whether AR4 should also be offered, read-only, to explain older sources (EXIOBASE 3.8.2
   still ships AR4-based rows next to its AR5 row).

---

## D-002 CO₂ vs CO₂e is tracked for every factor and configurable, with explanations

Decided: 2026-12-06 (by the project owner)

**Decision.** Every emission factor records whether it counts CO₂ only or all greenhouse gases
(CO₂e). How CO₂-only factors are treated in calculations is configurable, and the software
explains the difference to the user.

**Why.** Some factors count CO₂ only, for example the AIB European residual mixes and the German
UBA "CO₂-Emissionsfaktor". Others count all gases (CO₂e). A CO₂-only factor makes activities with
a lot of methane or refrigerant leakage look better than they are. For example, a CO₂-only
well-to-tank factor for natural gas leaves out the methane that leaks from wells and pipelines, and
a CO₂-only figure for a cooling system leaves out the leaked refrigerant.

**Requirements**

1. Each factor has a gas-basis field: CO₂ only, CO₂ + CH₄ + N₂O, or all Kyoto gases (CO₂e). It also
   records the GWP set the publisher used (see D-001).
2. Importers and parsers must check the unit column of every source ("kg CO₂" vs "kg CO₂e",
   "CO₂-Emissionsfaktor" vs "THG", "CO2 only" notes) and set the gas basis. A factor with no clear
   basis is flagged "basis unknown" and is not treated as CO₂e by default.
3. A setting controls how CO₂-only factors are used in calculations, for example: allow with a
   visible warning, or require CO₂e and block CO₂-only factors for inventory reporting. The
   default and the exact options are still open (see open point 1).
4. Results show which lines used CO₂-only factors, and the report explains what that means.
5. The explorer and the factor picker show the gas basis as a column and a filter, with a short
   explanation of CO₂ vs CO₂e.

**Current state (2026-12-06)**

- The explorer shows the publisher's unit and text but has no gas-basis field or filter.
- Since 2026-12-07 the factor library gives every factor a gas basis, from its own note or its source's
  unit, and the calculator warns about CO₂-only factors and factors with no recorded basis, or refuses them
  under a "block" policy (D-005). 16,986 factors are still "not recorded".
- Known CO₂-only sources in `ghg-calculator/data/raw/`: AIB residual mixes 2022-2025, UBA CO₂
  emission factors for fossil fuels, the Japanese electricity, city-gas and heat supplier factors
  (every year), EPA SmartWay carrier data (2011-2022), the vehicle-model ratings (fueleconomy.gov, NRCan,
  ADEME Car Labelling, UK VCA: tailpipe CO₂ only), eGRID 1996-2000 and 2004, and the EPA hub's mobile
  CO₂-by-fuel tables. Other sources still need checking,
  especially grid factors (several publish CO₂ only).
- eGRID sets the CO₂ from burning biomass to zero (its "adjusted" emissions), so the rate of a
  biomass plant is mostly CH₄ and N₂O. This is the same question as open point 3.

**Open points**

1. Default treatment of CO₂-only factors (warn or block), and whether an uplift to CO₂e is ever
   allowed (and from which source).
2. Go through all parsed sources (about 125 since 2026-12-06) and record the gas basis of each.
3. Some totals include biogenic CO₂ that the GHG Protocol reports outside the scopes, for example
   EXIOBASE 3.8.2's AR5 account for waste-treatment products (see D-001, current state). Decide
   whether the software subtracts that part for inventory reporting, shows it separately, or only
   warns.

---

## D-003 Open CEDA is offered for every price year and currency in Watershed's workbook

Decided: 2026-12-06 (by the project owner: "add the Open CEDA currency and year variants too")

**Decision.** Open CEDA factors are available for every price year and every currency that Watershed's
own workbook offers, at producer and at purchaser prices. The conversions use Watershed's own tables
and formula, not exchange rates or price indices from elsewhere.

**How the workbook converts.** The CEDA 2025 workbook (sheet GHG_t, driven by the Cover tab) computes

    factor = published factor × (purchaser/producer ratio, for purchaser prices)
             × price index[base year] ÷ price index[price year] ÷ (currency units per USD in the price year)

- Price indices: U.S. BEA, one per CEDA sector, 2018-2025 with 2023 = 100 (2025 workbook) and
  2018-2024 with 2022 = 100 (2024 workbook).
- Exchange rates: yearly averages from Openexchangerates.org for 107 currencies, same years. "1000 Yen"
  and "1000 KRW" are per thousand units.
- The CEDA 2024 workbook ships the same tables without the formula; the same formula is applied.
- The workbook's year lookup covers country factors only, so the 21 regional averages stay at 2023
  prices (Climatiq lists them the same way). Currency conversion applies to them too.

**Requirements**

1. A converted factor shows the published factor, base year, price year, price type, currency, and
   the price index and exchange rate used, so a result can be reproduced.
2. Converted factors are labelled as conversions of the published numbers, not as new data.

**Current state (2026-12-06)**

- The explorer makes the price-year rows when the page opens: 1,549,600 rows from the 238,400
  published country factors (both releases, both price types), so the file only carries the
  published rows and Watershed's tables. Currency is a switch ("Open CEDA currency") for all Open
  CEDA rows instead of rows: 107 currencies would mean about 190 million rows.
- Check: for price year 2025, 1000 Yen, producer price (the setting the 2025 workbook was saved
  with), all 59,600 country factors computed this way equal the workbook's own GHG_t values.
- Since 2026-12-07 the calculator uses Open CEDA factors through the factor library (D-005). Every
  price year has its own factor id (`<id>@2021`), and an amount in any of the 107 currencies is converted
  with Watershed's rate for the factor's price year. The result names the published factor, the price
  index and the exchange rate used.

**Open points**

1. Other spend-based sources publish no such tables: EXIOBASE (euros of the table's year), US EPA
   (USD of its year), UK multipliers (GBP), OpenIO-Canada (CAD), Japan (JPY). Converting them needs
   outside deflators and exchange rates (for example Eurostat HICP or World Bank rates). Decide
   whether the software should do that.
2. Spending after the last year in the workbook (2026 on) has no price index yet. Decide whether to
   use the last year's index or wait for the next Open CEDA release.

---

## D-004 Negative emission factors are explained and never netted silently

Decided: 2026-12-07 (by the project owner, approving "flag the suspect negative factors and label the
real credits")

**Decision.** Every negative emission factor says why it is negative. A real removal or credit is
labelled as one, with how to report it. A negative value that comes from a calculation error is
marked "use with care", with the reason and what to use instead. No negative factor is subtracted
from emissions without the user seeing that it is a removal or a credit.

**Why.** Negative factors mean very different things:
- **Removals:** carbon taken up by forests, soil, wood products or concrete.
- **Credits:** emissions avoided elsewhere, for example EN 15804 module D, recycling credits in EPA
  WARM, avoided methane in fuel-standard pathways and by-product credits in consequential food LCAs.
- **Errors:** dividing by a negative value added or net generation, or a negative entry in a
  source's own accounts.

The GHG Protocol reports removals separately from emissions and leaves avoided emissions out of an
inventory, so subtracting either one understates a company's emissions.

**Requirements**

1. The calculator does not net a negative factor against emissions. Removals and credits appear on
   their own line, apart from the emissions total.
2. A factor marked "use with care" cannot be used without a warning (warn or block: see open point 2).
3. Every new source gets the same check: a negative value that no rule explains is marked "use with
   care" until someone explains it.

**Current state (2026-12-07)**

The explorer build labels all 7,616 negative values in the file (`ghg-calculator/scripts/negative_values.py`, called by
`build_factor_explorer.py`).

7,322 are real. Each gets a "Negative value" note (why) and a "Reporting" note (how to use it):
- EN 15804 module D: 4,432 (Ökobaudat and the Danish BR18 table)
- biogenic carbon stored in a product, such as timber, cork or straw: 336
- CO₂ taken up in use or at end of life, mostly concrete carbonation: 424
- forest and grassland removals: 336 (NGA, New Zealand MfE, Base Carbone)
- avoided emissions: 328 (EPA WARM and Base Carbone's "avoided impacts" lines)
- California and Oregon fuel-standard credits: 830
- one negative stage in a positive food product total: 626 (CONCITO, WRAP)
- smaller groups: tree and soil carbon in 3 WRAP products, the biogenic feedstock in 5 bio-based
  chemicals, and a heat credit for biochar
- CO₂ taken up by incinerator bottom ash as it stabilises: 1, the Danish generic value for slag
  gravel ("Slaggegrus", −8.97 kg CO₂e per tonne in A1-A3). Checked on 2026-12-07: AAU's BUILD report
  2023:16 bases it on a single EPD (×0.9). That EPD (Afatek, EPD Danmark MD-21032) says the ash takes
  up CO₂ from the air while it is stored for about three months to stabilise. It counts 10 kg of the
  40 kg per tonne in production and gives the incineration plant's emissions to its electricity and
  heat.

190 are rounding noise (about −5.6e−17) in CONCITO stages.

104 are marked "use with care":
- 52 Eurostat intensities where the industry's gross value added was negative. Checked against
  Eurostat's nama_10_a64 for Cypriot and Hungarian air transport in 2021 and Danish refineries in 2014.
- 35 EXIOBASE factors for Slovak coal and lignite, other hydrocarbons and one rice row. EXIOBASE's
  own account gives these sectors negative direct CH₄.
- 10 eGRID rates for two Florida utilities whose net generation was negative. Checked in eGRID 2018.
- 4 luminaire EPDs in Ökobaudat (2 Zumtobel, 2 Thorn) whose module B3 (repair) is negative.
  Checked on 2026-12-07 in the Ökobaudat datasets:
  - Every indicator in that module is negative, including energy, water and waste. Repair cannot do
    that, so the module holds a credit that belongs in module D, or a sign error.
  - 1,364 of the 1,368 Ökobaudat lighting datasets with a B3 value give it as zero or positive.
  - The two Zumtobel products' sister variants declare +5 to +11 kg CO₂e.

  The rule now marks any negative value in modules B2 to B5.
- 3 Cullen et al. (2024) routes, for anhydrous hydrochloric acid and wet-process phosphoric acid,
  whose feedstock term is negative. Checked on 2026-12-07 in the paper and its supplementary tables:
  - The feedstock term is the sum of ecoinvent 3.8 factors times the recipe quantities.
  - Neither explains negative terms. Table S5 lists the negative minimums without comment.
  - The recipes are licensed (IHS), so the input behind the term cannot be traced.
  - These acids are not made from plants, so the term is not a removal.

  They stay marked.

The same Cullen term also lowers some positive totals, which is netting the user cannot see. The rule
marks the 15 positive totals where the negative feedstock term is 5% or more of the total (a common
materiality threshold). Two examples:
- Phosphoric acid by the dihydrate route is +0.126 kg CO₂e/kg, of which the feedstock term is −0.754.
- Hydrogen fluoride from fluorspar is +0.351, of which the feedstock term is −0.352.

19 more positive Cullen totals include a smaller term (under 5%) and are not marked. The Cullen
country file has no negative totals, and none of its rows reaches 5%.

The explorer's detail panel shows these notes as highlighted boxes above the source's own details.
Since 2026-12-07 the calculator keeps negative factors apart (D-005). Removals and avoided emissions are
reported on their own lines. A single stage and a negative "use with care" factor are listed but not
counted, and so is a negative custom factor. Rounding remainders count as zero.

**Open points**

1. Should the software ever show a netted figure? For example, a product footprint under
   ISO 14067 or EN 15804 counts biogenic uptake, while a company inventory must not. Decide whether
   a clearly labelled "net" view exists next to the gross inventory, or whether netting is never
   offered.
2. Factors marked "use with care": warn or block in the calculator? This is the same question as
   D-002 open point 1 for CO₂-only factors, so the two should get one answer.
3. Under the GHG Protocol's land-sector and removals rules, removals in an inventory need evidence
   that the carbon stays stored. Decide whether the software lets users claim removals at all, and
   which evidence it asks for.
4. ~~Check the 8 unexplained values in their EPDs and in the Cullen et al. paper.~~ Done 2026-12-07:
   - The slag gravel value is real CO₂ uptake and is now labelled as one.
   - The 4 luminaire values are errors and stay marked, now with the reason.
   - The 3 Cullen routes stay marked. The same check added the 15 positive Cullen totals above.
   See "Current state".
5. ~~Positive outliers are not covered by this decision.~~ Decided 2026-12-08: see D-007. While checking
   the luminaires, two Ökobaudat luminaire datasets turned up with a B3 (repair) of 3.7 million and 55,592
   kg CO₂e per piece (Zumtobel SLN2-B 1600-830, Thorn CHAL 74 LED900-830).

---

## D-005 Every explorer factor can be used in the calculator

Decided: 2026-12-07 (by the project owner: "add all the explorer factors to the calculator")

**Decision.** The calculator can use any factor of the Emission Factor Explorer. An activity record names
the factor by a stable id. The 967 built-in factors stay the defaults for records without one.

**How it works**

- `scripts/build_factor_library.py` reads the data inside the explorer page and writes
  `ghg-calculator/data/factor_library/factors.sqlite` (620 MB, about one minute). It holds the 1,383,278
  published rows and the 1,549,600 Open CEDA price-year conversions: 2,932,878 factors.
- Each factor gets an id `<source>:<16 hex digits>`, a hash of its source, category, activity, region,
  year, unit, scope and method. The id survives a rebuild as long as those stay the same. Rows that share
  all of them add their details to the hash (29,110 rows), and 37 identical listings get "-2", "-3".
  Open CEDA price years add `@<year>` to the published factor's id.
- `ghg library search`, `ghg library show`, `ghg library stats` and `ghg calculate --factor-id` find and use
  the factors, as do the MCP tools `search_factor_library` and `get_library_factor`. In an activity file:
  `"factor_id": "..."`, with the quantity in the factor's unit or in one that converts to it.

**Requirements**

1. A result names the factor it used (id, source, activity, region, year, unit, value, gas basis,
   licence) and every conversion (unit, currency, price year, GWP), so it can be reproduced without the
   library.
2. Units convert only within the same kind of quantity: passenger-km never becomes tonne-km. A factor on a
   gross or net calorific basis adds a note that the quantity must be on the same basis. An amount in
   another currency is refused, except for Open CEDA factors, which use Watershed's own exchange rates
   (D-003).
3. D-001: where a factor keeps its gases unweighted, CO₂e is recomputed with the GWP set the calculator
   runs with. This applies only when the gases reproduce the published total within 0.5% with one of the
   IPCC sets. Whatever they do not explain (for example HFCs that a source gives as one mass) stays as
   published.
4. D-002: every factor carries its gas basis. CO₂-only factors, CH₄-and-N₂O-only factors and factors with
   no recorded basis give a warning by default. A policy setting (`--co2-only block`,
   `--basis-not-recorded block`) refuses them.
5. D-004: a negative factor never lowers the emissions total. Removals and avoided emissions are reported
   on their own lines; a single life-cycle stage and a negative "use with care" factor are listed but not
   counted. "Use with care" factors give a warning, or are refused with `--use-with-care block`. A
   negative result from a custom factor is listed apart in the same way.
6. The library and the CSV files follow every update of the explorer data and are never left as stale
   snapshots (added 2026-12-08 by the project owner: "whenever the database or files get updated you do
   it ... as in future i will convert these things into a database and software"). The library is the
   seed of that future database, so its schema and factor ids stay backward compatible.

**Current state (2026-12-07)**

- Schema 2 since 2026-12-08: `nace` holds the official NACE Rev. 2.1 division and `nace_rev2` the Rev. 2
  one (D-006). The same day the Eurostat intensity labels were corrected, which changed the ids of the
  factors whose label changed (30 of the 78 activities). Ids are meant to stay; this was a one-off fix of
  wrong labels.
- Library built from the explorer page of 2026-12-07 23:30: 2,932,878 factors from 170 sources. By type:
  spend-based 2,241,189 (Open CEDA price years included), activity-based 416,487, life-cycle 129,697, grid
  intensity 95,249, intensity per value added 50,256.
- Gas basis: CO₂e 1,135,020; CO₂ only 227,498; CH₄ and N₂O only 2,379; CO₂e without biogenic carbon
  1,395; not recorded 16,986. Rows without a note of their own take their source's basis where the
  publisher's unit states it (`SOURCE_GAS_BASIS` in the build script). Not recorded so far: WRAP, the
  JRC Covenant of Mayors files, Cloud Carbon Footprint, the Climatiq 2021 snapshot, HESTIA, SU-EATABLE LIFE,
  parts of the MITECO and EPA hub files, and a few rows from three other sources.
- 463,900 factors have a gas split that reproduces their total (EXIOBASE, EPA supply-chain v1.1.1,
  OpenIO-Canada 2016 and 2017, eGRID, FAOSTAT, the EPA hub, the Swedish factors and others). The calculator
  re-weights these.
- Negative values: 1,105 removals, 5,591 avoided emissions, 626 single stages, 190 rounding remainders
  (counted as zero) and 104 "use with care". Together that is the 7,616 of D-004.
- Every factor is also written as CSV, grouped by type of factor and topic, in
  `ghg-calculator/data/factor_csv/` (63 files, 2.0 GB, with `index.csv`, `sources.csv` and a README).
  `uv run ghg library export-csv` rewrites them.
- HTML reports have two new sections: "Reported Separately" (removals, avoided emissions, lines not
  counted) and "Factor Warnings".
- Tests: 28 new tests in `tests/unit/test_library.py` (136 in all, passing).

**Open points**

1. ~~The library and the CSV files are snapshots of the explorer page; nothing rebuilds them
   automatically.~~ Done 2026-12-08: `build_factor_explorer.py` now rebuilds both after writing the page
   (requirement 6). `--no-downstream` skips that while iterating, and `--reuse-data` re-embeds the page's
   data into a changed template without parsing the sources again.
2. The default for CO₂-only, unrecorded-basis and "use with care" factors is "warn" until D-002 open
   point 1 and D-004 open point 2 are decided.
3. The calculator does not choose a library factor by itself (for example "the EXIOBASE factor for
   NACE C23 in Germany in 2022"): the user picks an id. Decide whether a record may name a source, region,
   year and NACE code instead, and what happens when several factors match.
4. Spend-based factors other than Open CEDA convert no currency or price year (D-003, open point 1).
5. 16,986 factors still have no recorded gas basis (D-002, open point 2).

---

## D-006 NACE Rev. 2.1 next to NACE Rev. 2

Decided: 2026-12-07 (by the project owner: "find the free resources for the NACE rev 2.1 as it is
latest one")

**Decision.** Factors carry a NACE Rev. 2.1 division next to their NACE Rev. 2 division. NACE Rev. 2.1 is
the classification the EU uses from 2025 (Delegated Regulation (EU) 2023/137, with the roll-out dates of
(EU) 2025/471). The mapping uses only Eurostat's official files.

**Update 2026-12-08** (by the project owner: "use the official NACE Rev. 2.1 list in the database"). The
database uses Eurostat's official NACE Rev. 2.1 list as its NACE. In the factor library, `nace` is the
official Rev. 2.1 division, and the Rev. 2 division moves to `nace_rev2` (schema 2). The library holds the
whole official list: every heading at every level, its titles in 24 languages, Eurostat's explanatory
notes, and the official Rev. 2 → Rev. 2.1 correspondence table. The owner's mixed list
(`data/nacecode_*.csv`) is no longer used anywhere in the build. Instead, a check of that list against
the official ones is written with the CSV files.

**Sources** (all free, downloaded 2026-12-07 into `ghg-calculator/data/raw/nace_rev2_1/`; URLs, dates and
SHA-256 hashes in `PROVENANCE.json` there)

- Eurostat (ShowVoc): the NACE Rev. 2.1 structure with titles in 24 languages, German included; the
  correspondence tables Rev. 2 → 2.1 and 2.1 → 2 at every level; the explanatory notes; and the NACE
  Rev. 2.1 manual (2026 edition, 430 pages). Reuse is free with acknowledgement (Decision 2011/833/EU);
  the manual is CC BY 4.0.
- EUR-Lex: Delegated Regulation (EU) 2023/137 in English and German, with corrigenda, and (EU) 2025/471.
- Destatis: the WZ 2025 structure and the WZ 2008 → WZ 2025 correspondence (copying allowed with a source
  credit).
- UN Statistics Division: the ISIC Rev. 5 structure, its notes and the ISIC Rev. 4 → 5 correspondence.
  The UN terms allow personal, non-commercial use only, so these files stay local and the mapping does not
  use them.

**How a factor gets its Rev. 2.1 division** (`ghg-calculator/scripts/nace_rev2_1.py`)

- NACE Rev. 2.1 has 22 sections, 87 divisions, 287 groups and 651 classes (Rev. 2: 21, 88, 272 and 615).
  56 Rev. 2 divisions map only to themselves and 32 send some classes to other divisions. Division 45 no
  longer exists.
- A Rev. 2 division keeps its own code when the correspondence keeps any of its classes there. Otherwise
  it goes to the division that receives most of its classes. The other divisions it splits into are listed
  with the factor (`nace_other` in the library, column `nace_rev2_1_other` in the CSV files).
- Division 45 (sale and repair of motor vehicles) is split by the activity's words: repair goes to 95,
  dealers and stores to 47, wholesale to 46. Mixed activities ("sale, maintenance, repair") get 46, with 47
  and 95 listed. These rules move 1,354 factors.
- Section letters changed from J onwards: J was split into J and K, and the old K to U each moved one
  letter down. Codes are therefore compared as division numbers, never as letters. Class codes are never
  joined directly either: 23 class codes exist in both versions with a different meaning.

**Current state (2026-12-07)**

- The factor library and the CSV files carry the Rev. 2.1 division of all 1,373,853 factors that have a
  Rev. 2 division (9,425 have none). `ghg library search --nace C23` filters by Rev. 2.1 division or
  section, and `--nace-rev2` by Rev. 2.
- Since 2026-12-08 the explorer page shows either version, both from Eurostat's own files: NACE Rev. 2.1
  by default (22 sections, 87 divisions) and NACE Rev. 2 on a switch (21 sections, 88 divisions, read from
  the Rev. 2 columns of the correspondence table). The details panel and the CSV export show both, and a
  split division lists its other Rev. 2.1 divisions. The explorer build computes each row's Rev. 2.1
  division, and the factor library takes it from there, so the two always agree.
- Found on 2026-12-08: the project's own code list, `ghg-calculator/data/nacecode_*.csv` (from the owner's
  database), mixes the two versions. It has Rev. 2.1's 22 sections, its titles and its new classes (such as
  46.89 and 95.31), but also Rev. 2's division 45 with its groups and classes: 22 sections, 88 divisions,
  305 groups and 761 classes, where Rev. 2.1 has 22, 87, 287 and 651. Codes such as 35.12 and 35.13 carry
  their Rev. 2.1 meaning there. The page used to show this list as "NACE Rev. 2.1", with division 45
  under Rev. 2.1 section letters; it now shows the official structures instead.
- Since 2026-12-08 the build no longer reads that list. `nace_mapping.load_nace()` checks the rules' codes
  against the official Rev. 2 list, and the Eurostat intensity parser takes its titles from there. The
  intensity file uses Rev. 2 codes, but its labels had come from the mixed list: "NACE K" was labelled
  telecommunications (in Rev. 2, K is finance), the sections L to T each carried the title of the section
  before them, and L68A read "real estate and agriculture" (it means imputed rents). 30 of its 78 labels
  changed, so the ids of those factors changed once (see D-005).
- The check of the owner's list (`ghg-calculator/data/factor_csv/nace/nacecode_list_check.csv`) finds:
  - all 1,047 official Rev. 2.1 codes: 1,044 with the official title, and 3 worded slightly differently
    (11.03, 20.42 and 47.6);
  - 129 codes that Rev. 2.1 no longer has: division 45, 18 groups and 110 classes. Each comes with the
    Rev. 2.1 codes Eurostat links it to, for example 45.11 → 46.18, 46.71, 47.81, 47.92.
- The library's NACE tables (`nace`, `nace_titles`, `nace_notes`, `nace_correspondence`) are also written
  as CSV in `factor_csv/nace/`. `ghg library nace C23` (or the MCP tool `get_nace_heading`) shows a
  heading with its German title, notes and correspondence.
- Eurostat publishes no emission data under NACE Rev. 2.1 yet. Its air emissions accounts switch for
  reference periods from 2026 (Regulation (EU) 2025/471), so the first Rev. 2.1 data will be for 2026.
- Fixed 2026-12-08: blended fuels. A keyword rule sent every factor that names a biofuel to division 20
  (chemicals), so pump fuels that are mostly fossil, such as DESNZ "Diesel (average biofuel blend)", sat with
  the biofuels. `nace_mapping.py` now checks for blends first: diesel, petrol and jet fuel described as a blend
  ("average biofuel blend", "incorporation 7 % de biodiesel", "Beimischung", "inkl./ohne
  Biokraftstoffanteil", "excluding biofuel portion", Dutch and Nordic wording) or labelled B2 to B50, E2 to
  E50 or HVO2 to HVO50 go to division 19. B100, E100, ED95, FAME100, HVO100 and E85 count as biofuels and go
  to 20. This follows Eurostat's notes: Rev. 2.1 class 19.20 includes "blending of biofuels, i.e. blending of
  alcohols with petroleum", and class 20.51 is the manufacture of liquid biofuels. The rebuild moved 295
  factors, the same in both versions, and changed no id (1,383,278 before and after):
  - 243 from 20 to 19: DESNZ 2014 to 2026 (220, combustion and well-to-tank), NZ MfE B5, B20, E3 and E10
    (12), GEMIS (4), JRC "excluding biofuel portion" (3), Climatiq (2) and the Dutch B30 diesel (2);
  - 21 pure biofuels from 19 to 20: MITECO B100 and E100 (14), ADEME B100 (4), Boverket ED95, FAME100 and
    HVO100 (3);
  - 31 ADEME rows to 49 (freight transport). "Diesel routier, incorporation 7 % de biodiesel" is a tonne-km
    of road freight, not a fuel, so everything under "Transport de marchandises > Routier" now goes to 49
    like other road freight; before, these rows sat in 20, 19, 35 or 93.

  Of the 3,039 factors still in 20 whose names mention diesel, petrol, gasoline, gazole or essence, 2,938 are
  pure biofuels (mostly EXIOBASE "Biodiesels" and "Biogasoline", 1,877, and the Californian and Oregon
  biodiesel pathways, 534). The other 101 are chemicals placed by their source's own rule (Cullen, Climate
  TRACE petrochemical plants).
- Fixed 2026-12-08: "sport" inside "transport". The keyword "sport" of division 93 (sport and recreation)
  also matched "transport" and "transportation", so 272 transport factors sat in 93. It no longer matches
  inside "transport" or "passport", and a few new keywords give the freed factors their transport division:
  - 119 OpenIO-Canada road and other transportation support services to 52;
  - 44 transport equipment (OpenIO-Canada, ADEME "Autres matériels de transport") to 30, and 13 OpenIO-Canada
    transportation construction to 42;
  - 34 water freight (Climatiq "Sea Transport" vessels, ADEME sea freight and "Transport par eau") and 3 ADEME
    sea passenger shuttles to 50;
  - 5 ADEME "Transports terrestres" and 4 ADEME e-bike, hoverboard and cable car factors to 49;
  - 50 stay not mapped because each mixes several industries or names no activity: DEFRA's COICOP 7.2.4
    (parking, tolls, driving lessons) and 7.3.4 (other transport services), 46, and Naturvårdsverket's
    domestic navigation "Fossil part" and "LBG", 4.

  The new keywords also corrected 30 factors outside 93: 11 EPA and Cornerstone "Waterborne Craft" from 49 to
  50, 16 OpenIO-Canada "transportation equipment and related parts" from 90 to 30 ("arts" had matched inside
  "parts"), and 3 ADEME mopeds from 28 to 49 ("moteur" inside "Cyclomoteur"). 302 factors moved in all, the
  same in both versions, and no id changed. Division 93 now holds 5,022 factors, none of them transport.

**Update (2026-12-26): process emissions are sorted by their table, not by keywords**

- Tables of process emissions (`PROCESS_SOURCES` in `nace_mapping.py`: Canada's NIR Annex 6, the EU monitoring
  regulation, US 40 CFR 98 and the three IPCC 2006 Volume 3 chapters) have their own rules. The general keywords
  sent lime to farming, soda ash to beverages and primary aluminium to chemicals.
- They now go to: coal mining 05, pulping liquor 17, coke and non-energy fuel use 19, chemicals 20, cement, lime,
  glass and carbonates 23, metals 24, industrial wastewater 37.
- One older factor moved: Canada's "Spent Pulping Liquor, Industrial Combustion", from 16 (wood) to 17 (paper).
- The rebuild of that day added 750 factors (1,383,278 to 1,384,028 published, 2,933,628 with the Open CEDA price
  years, 179 sources). A comparison with the library of 2026-12-08 found every old id, value and citation
  unchanged. The row check flagged no source.
- It was the first build on Windows. Source paths are now always stored with forward slashes, so ids and
  citations do not depend on the system. Run the scripts there with `PYTHONUTF8=1`.

**Open points**

1. ~~Add NACE Rev. 2.1 to the explorer page.~~ Done 2026-12-08 (a switch between the two versions).
2. ~~A division-level mapping is coarse for the 32 split divisions. Where a source gives finer codes (NAICS,
   NACE classes, CPA), a class-level mapping would place its factors exactly.~~ Done 2026-12-26 (D-014).
3. Add Eurostat's air emissions accounts under NACE Rev. 2.1 as a source once 2026 data appears.
4. ~~Decide which NACE list the future database uses.~~ Decided 2026-12-08: the official NACE Rev. 2.1 list
   (see "Update" above). Still to do in the owner's own database: replace the 129 Rev. 2 codes and the 3
   titles using `nacecode_list_check.csv`. Store the version next to any NACE code, because 23 class codes
   mean different things in the two versions.

---

## D-007 Positive outliers are marked "use with care"

Decided: 2026-12-08 (by the project owner, answering "Should the build also flag positive outliers like
the 3.7-million repair value?": "Yes, add that check")

**Decision.** A positive factor that is orders of magnitude off where it should be is marked "use with
care", with the reason and what to do instead, like the errors among negative factors (D-004). The check
runs in every explorer build, so it covers new sources too. The marks reach the factor library and the
calculator, which warn about these factors (D-005).

**The checks** (`ghg-calculator/scripts/outliers.py`, run by `build_factor_explorer.py` after all
parsers):

1. Electricity above 3 kg CO₂e per kWh. Even lignite plants emit only about 1.2, so a higher plant or
   grid rate comes from a tiny or incomplete generation figure (a plant that hardly ran that year, a
   wind or solar farm in its first months) or a unit error. The eGRID parsers already used the same
   limit.
2. Repair or maintenance (EN 15804 modules B2 to B5) more than 100 times the same product's own
   production footprint (A1-A3). Repairing a product cannot cost that much more than making it, so one
   of the two values is wrong.
3. More than 100 times the median of the same factor in the same source's other years and regions (at
   least 5 values, and only when the name identifies one factor: one value per year and region). This
   finds small-denominator artefacts: a sector or crop with almost no output in one country and year.

Several parsers already mark the outliers of their own source: EXIOBASE sectors with a tiny output,
FAOSTAT intensities over 10 times the commodity's median, eGRID plants above 3 kg per kWh, SmartWay
carriers, UK spend multipliers and OpenIO-Canada v2.1. Such a row keeps its note and gets no second one.

**Why not a wider check.** A check against every factor in the same category was tried and dropped. It
flagged real values, because categories mix very different items: rhodium and sand, a wind turbine and a
phone, wood and inert waste in landfill, SF₅CF₃ and other gases.

**Current state (2026-12-08)**

The checks find 2,479 outliers. 2,343 of them already had their parser's note. The other 136 are newly
marked:
- **Repair or maintenance (4).** The two luminaires above, with repair modules 15,941 and 203,684 times their
  production footprint. Also two emergency lights (IRIS, Thorn) whose B3 (battery replacement, 16 and 29 kg
  CO₂e) is 1,009 and 1,785 times an A1-A3 of 0.016 kg. There the A1-A3 is probably the wrong value.
- **Electricity (6).** Four Australian generators with a tiny generation figure, for example Goorambat East
  Solar Farm: 2.2 MWh generated in 2024-25, so 463 kg CO₂e per kWh. Also Climatiq's French Polynesia grid mix
  (543 and 1,094).
- **Same factor in other years and regions (126):**
  - 69 EXIOBASE cells the small-sector note did not cover, mostly "private households with employed
    persons" in China, Russia and Indonesia in the 1990s, at 10 to 12.5 kg CO₂e per EUR;
  - 36 Eurostat intensities on a tiny value added, for example Romanian residential care at 105 kg
    CO₂e per EUR in 2009;
  - 14 OpenIO-Canada provincial factors;
  - 5 eGRID plant years;
  - DESNZ's 2022 value for butane (R600), 4 kg CO₂e per kg where the other years give 0.006.

The EXIOBASE, FAOSTAT and UK spend-multiplier parsers wrote their note under "Data quality". The page
showed it, but the factor library and the calculator read only the "Use with care" key, so they did not
warn about those 37,601 factors. The build now moves these notes to "Use with care" (`move_parser_notes`
in `outliers.py`). No factor id changes, because none of these rows shares its identity with another row
(D-005).

**Open points**

1. Values that are too low are not checked. They understate emissions too, but many are real (renewable
   plants, services), so they need their own rule.
2. A factor that is wrong in every year of its source is only caught where its parser has its own rule
   (as for UK spend multipliers and OpenIO-Canada v2.1).

---

## D-008 Every factor records the file, sheet and row its value comes from

Decided: 2026-12-08 (by the project owner, answering "Store the sheet and row number for every factor in
the database?": "Yes, do it". It puts the guide's rule into practice: "Source id, version, table, row.
Someone must be able to repeat your number next year.")

**Decision.** Every factor says where its value sits in the publisher's file: the file, the sheet (or
table) and the row. The explorer, the factor library, the CSV files and the calculator's results all carry
it. The library also stores each file's SHA-256, size and date, so a reader can check that they have the
same file before looking up the row. Every build re-opens a sample of the cited rows to check them.

**What is recorded**

- **File:** the path relative to `ghg-calculator/`, for example
  `data/raw/uk_desnz_ghg_conversion_factors_2025/ghg-conversion-factors-2025-flat-format.xlsx`. A file inside
  a zip archive is written `archive.zip!member.csv`.
- **Table:** the sheet of a workbook, the JSON path of a list (`value` in a CBS OData file), the HTML table,
  or nothing for a CSV file.
- **Row:** the row number a spreadsheet program shows. For a CSV file it is the line number (header = 1),
  for JSON and Parquet the record number (from 1).
- A factor that combines several rows (one row per gas, twelve months, a total and its parts) cites the row
  that holds the published value, or the first row it is computed from. The detail "Source rows" lists all
  of them, for example "1581-1584".
- Tables with one column per year or per sector (Open CEDA, EEA, India CEA) cite the country's row. The
  column is the one headed by the factor's year, or by the sector code in its activity name.
- Factors that the project computes or transcribes cite the project's own table:
  - EXIOBASE 3.8.2 and OpenIO-Canada v2.1 cite `data/free_sources/derived/`. `scripts/exiobase_factors.py`
    and `scripts/openio_v21_factors.py` compute these tables from the publishers' matrices.
  - The 22 sources typed in from PDF reports cite `data/free_sources/curated/<source>.csv`. Each row there
    records the PDF page ("PDF page" in the details), and the category names the report's table.

**How it works** (`ghg-calculator/scripts/explorer_parsers/provenance.py`)

- The explorer build patches the readers it uses (openpyxl, the csv module, python-calamine), so every row
  they hand out knows its file, sheet and row. Reading a value from a row makes that row the current place,
  and a factor takes the current place when its parser builds it. Parsers that read JSON, Parquet or pandas
  data set the place themselves.
- Parsers that read a whole table before building their factors keep each factor's rows and set its place
  just before building it. Otherwise they would cite the last row they read.
- The page payload has three more columns (file, table, row). The factor library (schema 3) stores them as
  `source_file` (a row of the `source_files` table: path, SHA-256, bytes, date, number of factors),
  `source_table` and `source_row`, and the view `factor_list` spells them out. The SHA-256 of a file inside
  a zip archive is that of the archive. Hashes are cached in `data/factor_library/source_file_hashes.json`
  and computed again only when a file's size or date changes.
- The CSV files have the columns `source_file`, `source_table` and `source_row`. `source_files.csv` lists
  every file with its SHA-256, size and date.
- The explorer shows "Read from" (file, sheet, row) and "Source rows" in the detail panel and exports the
  three columns. Its Sources tab shows how many of a source's factors have a row.
- The calculator notes "Read from <file>, sheet "<sheet>", row <n>" on every result that uses a library
  factor and stores it in the result as `factor_place`. `ghg library show` prints it as `read_from`.

**Check** (`ghg-calculator/scripts/check_factor_rows.py`, run by the explorer build after the library and
the CSV files)

The check re-opens the cited row of up to 100 factors per source, the same ones every run. A row passes
when it holds the factor's value (directly or after a usual unit conversion), a number the factor records in
its details (such as the CH₄ and N₂O rates a CO₂e value is computed from), or the words of the activity. A
source is flagged when fewer than 90% of its samples pass, or when many samples cite the same row. The
results go to `data/factor_library/row_check.json` and `row_check.csv`.

While this was built, the check found four parsers that cited the wrong row: the Cornerstone hub, the eGRID
plant files, Open CEDA and the livestock tables of the NGA Factors. Each read a table to its end, or read
its header rows, before building the factor. All four are fixed.

**Current state (2026-12-08)**

- All 1,383,278 factors the explorer reads (170 sources) record their file. 1,382,491 also have a row
  number. The other 787 are found by a JSON key or path (ADEME DPE aggregates 431, the co2.js yearly grid
  file 352) or by an XML exchange list (PlasticsEurope eco-profiles, 4). The 1,549,600 Open CEDA price-year
  rows the page makes carry the place of the published factor they are computed from.
- The factors cite 269 files: 243 on disk, the rest members of zip archives. All have a SHA-256 in the
  library. The DESNZ file of the guide's example has the same SHA-256 there as in
  `data/raw/MANIFEST.json`, and its diesel factor is cited as sheet "Factors by Category", row 187, as the
  guide says.
- Row check of the first build: 14,929 rows re-opened. 13,791 hold the value itself, 1,072 a number
  recorded with the factor and 61 the activity's words. One FAOSTAT row matches only by its category, none
  fails, and the 4 PlasticsEurope XML profiles cannot be checked by row. No source is flagged.
- The values that are not in their row as published are computed by the parsers. Examples: the EPA hub's
  CO₂e from its CO₂, CH₄ and N₂O columns (with AR5), FAOSTAT's emissions per head or per tonne (the row holds
  the emissions total), and the CBS fleet CO₂e from the record's three gases.
- Cost: the page grew from 46.4 MB to 51.2 MB, the library from 624 MB to 633 MB. The row check takes about
  90 seconds.

**Open points**

1. The place has no column. In tables with one column per year or sector, the factor's year or code finds
   it. A column can be added if a source needs one.
2. A publisher can replace a file under the same name. The SHA-256 then shows that the file changed, but
   the old file is gone unless the original download is kept.
3. The 967 curated factors that ship with the calculator package (`registry`) are not covered. They name
   their source and table, but not a row.

---

## D-009 Scope 2 is reported both ways and never added: one total per method

Decided: 2026-12-12 (by the project owner, answering "Add a market-based total beside the location-based
one?": "Yes, add it". It followed the question whether location-based and market-based Scope 2 are added
together.)

**Decision.** Location-based and market-based Scope 2 are two results for the same electricity. The
software shows both and never adds them. Each total uses one of them:

- Total, location-based = Scope 1 + location-based Scope 2 + Scope 3
- Total, market-based = Scope 1 + market-based Scope 2 + Scope 3

Every report, table, chart and export with a total shows both, or says which one it shows. A table or
chart that adds up lines (by gas, by place, by source) uses the lines of one total, never both Scope 2
lines. A reduction target names the Scope 2 method it uses, and its base year total uses the same one.

**Why.** The GHG Protocol Scope 2 Guidance (2015) requires both results ("dual reporting") wherever
contractual instruments such as Guarantees of Origin exist, which includes the EU. The 2023 ESRS E1-6 asks
for the total both ways too. Adding the two would count the electricity twice: 40,000 kWh in Germany is
13.4 t (Ember 2025 grid average) or 28.1 t (AIB 2025 residual mix), never 41.5 t.

**How it works** (`ghg-calculator/src/ghg_calculator/models/results.py`)

- `InventoryResult.total_location_co2e_kg` and `total_market_co2e_kg` (and the `_tonnes` versions).
  `total_co2e_kg` stays the location-based total, so existing code gets the same number.
  `total_co2e_kg_for(method)` returns either one.
- `results_for_total(method)` gives the lines of one total. `all_results` still lists both Scope 2 lines,
  so it must not be summed.
- `scope2_coverage_note` compares what the two methods cover (the activity quantity per unit, energy in
  kWh). When they differ, for example when a record has only a location-based factor, it says so, because
  the market-based total would leave that electricity out.
- The HTML report has a total card per method, the Scope 2 card gives both figures, and the scope summary
  has a total row per method, with each row's share of the total it belongs to. Charts that use one
  method say which. The GHG Protocol output has `total_tco2e_location`, `total_tco2e_market` and
  `scope_2.coverage_note`, the MCP tools return both totals and the note, and `targets_table` takes the
  Scope 2 method.

**Current state (2026-12-12)**

- Before this change two places added both Scope 2 lines: the gas breakdown table (the report's
  "Emissions by Gas") and the bubbles on the report's map. Both now use the location-based lines only.
- Tests: `ghg-calculator/tests/unit/test_scope2_totals.py` (20 tests). All 164 tests pass.
- Example run with the factor library: an office with 10.9 t Scope 1, 40,000 kWh in Germany and 39.5 t
  Scope 3 gives 63.8 t location-based (Ember, 13.4 t) and 78.5 t market-based (AIB residual mix, 28.1 t).
  The AIB factor is CO₂ only, so the report also lists it under factor warnings (D-002).

**Open points**

1. Decided in D-010 (2026-12-12): the built-in calculator's market-based line used the grid average unless
   `factor_source` was set. It now takes the country's AIB residual mix where there is one.
2. Decided in D-011 (2026-12-14): a record carries its own market factor next to its grid factor, so one
   record gives both lines.
3. Location-based factors differ in what they count. Ember's are life-cycle CO₂e. UBA's 2025 German factor
   "without upstream chains" (0.352 kg CO₂e/kWh) counts only the power plants, which matches the GHG
   Protocol's Scope 2 boundary (upstream emissions belong in Scope 3 category 3). The calculator does not
   yet prefer one kind.

---

## D-010 The residual mix is the default market-based factor

Decided: 2026-12-12 (by the project owner, answering "Use the AIB residual mix as the default market-based
factor in Europe?": "Yes, do it". It was open point 1 of D-009.)

**Decision.** When an electricity record gives no certificates, contract or supplier rate, its
market-based line uses the residual mix of its country for its year. The grid average stands in only where
there is no residual mix. This is the order of the GHG Protocol Scope 2 Guidance: certificates or
contracts, then the supplier's own rate, then the residual mix, then the grid average. The default must
work without the factor library, so the residual mixes ship with the calculator.

**Data.** The AIB European residual mixes, CO₂ only: 127 values for 32 countries, 2022 to 2025. Germany
2025 is 701.47 g CO₂/kWh (`aib_european_residual_mix_2025`, sheet "CO2", row 9). Austria and Switzerland
have none (full disclosure: suppliers back all the electricity they sell with Guarantees of Origin), and
AIB's 2025 results give "NA" for the Netherlands.

**How it works**

- `ghg-calculator/scripts/build_residual_mix_defaults.py` copies the values from the factor library into
  `ghg-calculator/src/ghg_calculator/factors/residual_mix_aib.json`, with each value's factor-library id,
  file, sheet and row (D-008) and each source file's SHA-256. It stops on a country without an ISO code, a
  second value for a country and year, or a value that is not kg CO₂ per kWh. The explorer build runs it
  after the library (D-005), and a test compares the table with the library.
- The table is kept apart from the 967 built-in factors, so a residual mix is never picked as a
  location-based factor.
- `ElectricityCalculator` (`engine/scope2/electricity.py`) picks the market-based factor: the
  `factor_source` set on the record; else the residual mix (`factors/residual_mix.py`); else the grid
  average. The result notes which one and why. A residual mix line carries its factor-library id, year,
  source row and gas basis, with the CO₂-only warning (D-002).
- The year is the record's `year`, else the year of its end or start date, else the inventory's year. A
  year that is not published yet takes the latest one (AIB publishes each year's mixes around May of the
  next year), with a note. A country with no value in the chosen year gets the grid average: an older year
  does not stand in.
- A factor policy that blocks CO₂-only factors keeps the grid average.
- Building this showed two faults in the location-based line, both fixed: `"country": "UK"` (and `"EL"` for
  Greece) found no grid factor, and a country without a built-in grid factor (Malta, Montenegro) silently
  got the US average. UK and EL now mean GB and GR, and the US stand-in carries a warning.

**Current state (2026-12-12)**

- 40,000 kWh in Germany, 2025: location-based 14.0 t (built-in Ember 2024, 0.35 kg/kWh), market-based
  28.1 t (AIB 2025 residual mix). Before this change both were 14.0 t.
- Tests: `ghg-calculator/tests/unit/test_residual_mix.py` (23 tests). All 187 tests pass.

**Open points**

1. The residual mix counts CO₂ only (AIB's results give no CO₂e), while the location-based Ember figure is
   CO₂e, so the two lines are not on the same gas basis.
2. The AIB licence is not recorded ("unknown"). Check AIB's terms before the calculator is distributed with
   this table. Since 2026-12-17 the table is public in the GitHub repository with the code (D-012), credited
   to AIB; the terms are still to be checked.
3. Outside Europe there is no residual mix yet. For the US, Green-e publishes residual mix rates; they are
   in the factor library since 2026-12-26 (`us_green_e_residual_mix`, 239 rates by eGRID subregion), but the
   calculator does not use them as a default yet.
4. Decided in D-011 (2026-12-14): a record can carry certificates or a supplier rate next to the automatic
   grid average (`market_factor`).

---

## D-011 One electricity record gives both Scope 2 lines, with its own market data

Decided: 2026-12-14 (by the project owner, answering "Let one record carry its own market-based factor
(GOs, supplier rate)?": "Yes, add it". It was open point 2 of D-009.)

**Decision.** An electricity record can carry its own market-based data: certificates (Guarantees of
Origin, a renewable PPA), a green tariff or the supplier's emission rate, for all or part of its kWh. The
record still gets its location-based line from the grid average, so one record gives both Scope 2 lines and
cannot leave one method out. The kWh the market data does not cover get the default of D-010: the residual
mix, else the grid average.

**The fields** (`ActivityRecord`, Scope 2 only)

- `market_factor`: kg CO₂e per kWh for the market-based line. 0 for electricity covered by Guarantees of
  Origin or a renewable PPA, or the supplier's rate for a contract without certificates.
- `market_quantity`: how much of the record's quantity it covers, in the record's unit (default: all).
- `market_instrument`: what it is, shown in the results ("Guarantees of Origin, Norwegian hydro").
- `market_gas_basis`: "CO2e" or "CO2 only" (D-002). German supplier rates (Stromkennzeichnung) count CO₂
  only. A CO₂-only rate gets the CO₂-only warning, and a policy that blocks CO₂-only factors refuses it.

Example: 40,000 kWh in Germany with Guarantees of Origin for 30,000 kWh gives 14.0 t location-based
(built-in Ember 2024) and 7.0 t market-based: 0 for the 30,000 kWh, and the 2025 residual mix (701.47 g
CO₂/kWh) for the other 10,000.

**How it works**

- `ElectricityCalculator.market_lines` writes one market-based line for the covered kWh and one for the
  rest, each with its share of the record's quantity. The market-based lines cover the record's kWh exactly
  once, so the coverage check of D-009 holds.
- The location-based line is the built-in grid average, the record's `custom_factor` (which counts as
  location-based when a market factor is given), or a factor-library grid factor (`factor_id`). Where there
  is no residual mix, the rest takes that same grid average.
- With `factor_id`, the residual mix is looked up by the record's `country`, else by the grid factor's
  country ("Germany" for Ember's German factor). A market-based `factor_id`, such as an AIB residual mix,
  next to `market_factor` is refused, because the record would get two market-based lines.
- A record without `market_factor` works as before: a `custom_factor` alone gives one line with
  `scope2_method`, and a `factor_id` alone gives one line.
- With more than one instrument, the electricity is split into records by kWh (for example 30,000 kWh with
  certificates and 10,000 kWh on a supplier rate). Each record keeps its own location-based line.
- The MCP tool `calculate_single` takes `market_factor`, `market_quantity` and `market_instrument`. It read a
  two-letter `region` as an eGRID subregion, so a country got the US average; a two-letter region is now a
  country.

**Current state (2026-12-14)**

- Tests: `ghg-calculator/tests/unit/test_market_factor.py` (17 tests). All 204 tests pass.

**Open points**

1. The certificates are not checked: their volume, vintage, country and cancellation (the GHG Protocol's
   Scope 2 Quality Criteria) remain the reporter's job. The result shows `market_instrument` so a reader can
   follow it up.
2. A supplier rate is a number the user types. Where supplier mixes are published as data, a factor-library
   id could replace it.

---

## D-012 The public GitHub repository holds the code and documents, not the data

Decided: 2026-12-17 (by the project owner, answering "Set up git and push only the code and docs to
pc-calculator?": "Yes, push it".)

**Decision.** The project is on GitHub at https://github.com/adeelahmedcsku/pc-calculator, a public
repository. It holds the code, tests, scripts, the guide and this file. The calculator's own small tables go
in with the code: the 967 built-in factors and the AIB residual mixes (D-010). All other data stays out: the
downloads can be fetched again, and the build makes the rest.

**What stays out** (the root `.gitignore`)

- `ghg-calculator/data/raw/`: the downloads, 39.7 GiB (EXIOBASE 3.8.2 alone is 38.0 GiB).
  `scripts/download_free_sources.py` fetches them again, and `data/factor_library/source_file_hashes.json`
  checks they are the same files.
- What `scripts/build_factor_explorer.py` makes: `data/factor_csv/` (2.1 GiB),
  `data/factor_library/factors.sqlite` (604 MiB), `data/free_sources/factor_explorer.html` (49 MiB) and
  `data/free_sources/derived/` (164 MiB).
- `data/free_sources/curated/`: 22 tables typed in from PDF reports (1,086 factors). Their licences are
  unknown, or IPCC copyright for one.
- `data/nacecode_202611122136_2024_complete_equity_and_dbt_complete.csv`, an export from another system's
  database that no code reads.
- Other people's work: `claude-carbon/` (its own repository), the PPWA skills in `.claude/` and
  `claude-app-skills/`, and the CREEA booklet PDF in `ghg-calculator/docs/`.
- `.venv/` and tool caches.

**Why.** GitHub blocks files over 100 MiB (the library and four of the CSVs are bigger, up to 691 MiB),
takes at most 2 GiB in one push and asks for repositories under 1 GB. Git LFS on the free plan includes
10 GiB of storage and 10 GiB of transfer a month, a quarter of what the downloads take. And the repository
is public, so data in it would be republished: 55 sources (38,795 factors) have no known licence, and
2.2 million factors come from share-alike sources (CC BY-SA, ODbL).

**Added 2026-12-20: Claude's memory notes and the ghg-analyze skill** (the project owner asked for both to
go into the project and onto GitHub)

- `.claude/memory/` is a copy of Claude Code's memory notes for this project: seven notes and the
  `MEMORY.md` index. Claude Code keeps the live notes outside the project, in
  `~/.claude/projects/<project>/memory/`, so this copy is a snapshot. On another machine, copy the files
  into that machine's memory folder, or point `autoMemoryDirectory` (an absolute path) at this folder in
  `.claude/settings.local.json` so the notes stay in the repository.
- `.claude/skills/ghg-analyze/` holds the `/ghg-analyze` skill, which was only in `~/.claude/skills/`. As a
  project skill it loads in any Claude Code session in this repository; where a personal skill has the
  same name, the personal one runs. Its commands first used this machine's paths; see the change below.
- The rest of `.claude/` stays out: `settings.local.json`, `launch.json` and the PPWA skills.
- The repository is public, so these notes are public too.

**Changed 2026-12-20: the ghg-analyze skill works on Windows too** (the project owner is moving the project
to Windows and asked for it)

- Three files hold the skill, all the same: `.claude/skills/ghg-analyze/SKILL.md`,
  `ghg-calculator/.claude/skills/ghg-analyze/SKILL.md` (the calculator's original copy, which Claude Code
  offers as `ghg-calculator:ghg-analyze` for work inside `ghg-calculator/`) and the personal copy in
  `~/.claude/skills/` on this machine. Before, they pointed at `/data/PersonalCarboncalculator/ghg-calculator`
  or `~/ghg-calculator` and opened the report with `xdg-open` (Linux) or `open` (macOS).
- The commands find the calculator at `${CLAUDE_PROJECT_DIR}/ghg-calculator`. Claude Code fills in the
  folder the session started in; the skill says what to use when the session started inside
  `ghg-calculator/` or elsewhere.
- One command text works in Bash (Git Bash on Windows) and in PowerShell: `uv run --directory` replaces
  `cd ... &&`, and the Python code in the commands has no double quotes, `$` or backticks. Claude Code on
  Windows uses PowerShell when Git for Windows is missing, so `allowed-tools` lists `PowerShell` as well.
- Python runs with `-X utf8`. Without UTF-8 mode, Python on Windows reads and writes files, and the text it
  prints into a pipe, in the local code page (cp1252). The report holds `─`, which cp1252 lacks, so
  `ghg report` stopped with UnicodeEncodeError and left an empty file. Checked here with a non-UTF-8
  locale: the old command failed that way, the new one wrote the report.
- The package now names UTF-8 itself wherever it reads or writes a text file: the activity JSON in
  `ghg validate` and `ghg report`, the factor files, the report and the factor library's README; the tests
  do the same. So `uv run ghg report` typed by hand works on Windows too. With a non-UTF-8 locale it now
  writes the same report, byte for byte, as with UTF-8, and all 204 tests pass. `-X utf8` stays in the
  skill because Claude Code reads the commands' printed output through a pipe.
- `scripts/` (the downloads and the factor builds) still has 20 reads and writes without an encoding, so
  those scripts would hit the same problem on Windows.
- The report opens through Python's `webbrowser` module, which works on all three systems.
- Tested on Linux only: the three commands ran from a folder outside the project, on input with accented
  names. Claude Code documents `${CLAUDE_PROJECT_DIR}` for skill text, and version 2.1.321 on this machine
  has the code for it; a running session keeps the skill text it read at start, so the new text loads in
  the next session.

**Current state**

- 2026-12-17: first commit on `main`, 110 files, 2.9 MiB.
- 2026-12-20: second commit adds 9 files, Claude's memory notes and the ghg-analyze skill.
- 2026-12-20: third commit, 10 files: the ghg-analyze skill and the `ghg` package work on Windows.

**Open points**

1. The built data (the library, the CSVs, the explorer) could go out as release assets (up to 2 GiB per
   file, no limit on the total) once the licences allow it: the unknown ones checked, and share-alike data
   published under the same licence.
2. There is no LICENSE file, so others may read the code but not reuse it. Whatever licence the code gets,
   the built-in EXIOBASE factors stay CC BY-SA 4.0.
3. The AIB residual mixes are now public in `residual_mix_aib.json`, credited to AIB, while AIB's terms are
   still unchecked (D-010, open point 2).
4. The curated tables have no copy outside this machine, and the downloads can be fetched again only while
   their sources keep them online.

---

## D-013 The Windows copy is the main copy

Decided: 2026-12-26 (by the project owner, answering "Should this Windows copy be the main one from now on,
instead of the Kubuntu copy?": "Yes, use Windows")

**Decision.** Work continues in `D:\PersonalCarboncalculator` on the Windows laptop. The copy on the Kubuntu
laptop is the state before 2026-12-26 and is not developed further.

**Consequences**

- The corrected GWP values, the sorting rules and the 750 factors of 2026-12-26 exist only in the Windows copy
  until they are committed. The data itself stays out of git (D-012), so the new curated tables need their own
  backup.
- The `.venv` that came with the copy is a Linux one and does not run on Windows. Scripts run there in a separate
  Python environment with `PYTHONUTF8=1` and `PYTHONPATH=src`.

---

## D-014 Factors are linked to the 4-digit NACE Rev. 2.1 classes

Decided: 2026-12-26 (by the project owner: "Link the codes")

**Decision.** Next to its division, a factor carries the NACE Rev. 2.1 classes (four digits, e.g. 23.51 cement) that
its source's own code or wording points to. Several classes are kept when the source covers several. No class is given
when the source is too general: a guess would look more exact than it is. This closes open point 2 of D-006.

**How a link is made** (`ghg-calculator/scripts/nace_classes.py`; the reviewed tables are in `nace_class_tables.py`).
The library stores the basis with every link:

| Basis | Meaning | Factors |
|---|---|---:|
| official tables | The source's NAICS code, followed through the official tables: NAICS 2017 → ISIC Rev. 4 (US Census Bureau) → NACE Rev. 2 (Regulation (EC) 1893/2006, Annex I) → NACE Rev. 2.1 (Eurostat) | 64,055 |
| official tables, reviewed choice | The same chain gives several classes, and a reviewed table keeps those that fit the title | 202,917 |
| reviewed category | The source's own category tree or product code (CBAM goods, ÖKOBAUDAT, Climate TRACE) | 168,075 |
| reviewed name | A reviewed list of the source's product or sector names (EXIOBASE, OpenIO-Canada, FAOSTAT, food, chemicals) | 535,675 |
| words | Words in the activity, only within the division the factor already had | 36,526 |
| only class of its division | The division has a single class | 490 |

**Result** (library of 2026-12-26, schema 4)

- 1,007,738 of 1,384,028 published factors (73%) have at least one class; 768,138 have exactly one.
- Of the 651 classes, 499 have a factor of their own, 98 only have factors shared with other classes, and 54 have no
  linked factor. For 51 of the 54 the division still has factors; the other three (98.10, 98.20 and 99.00) have none.
- `data/factor_csv/nace/nace_rev2_1_class_coverage.csv` lists all 651 classes with their counts.
- 20,323 factors moved to another division, because the source's own code or category contradicts the division that
  keywords had found. Examples: ball bearings 25 → 28, asphalt 19 → 23, and power plants whose names contain "Metro" or
  "Barge" from transport to 35. Where the topic only followed from the division, it moved too.
- No factor was added or lost. No id, value, unit, year, gas or citation changed.

**Consequences**

- `ghg library search --nace 23.51` (or a group, 23.5) finds the linked factors; those for that class alone come first.
  A class without links finds nothing, so use its division.
- A link says which activity a factor describes. Many countries, years and sources repeat the same class, so a high
  count does not mean good quality, and a shared factor is an average over all its classes.
- Seven reviewed choices leave the official chain because its class does not fit the title. They are marked "!" in
  `nace_class_tables.py`.
- The explorer page shows divisions only.

**Open points**

1. The 54 classes without a factor: intermediation services (new in Rev. 2.1), wholesale agents (46.11 to 46.19), several
   repair, public administration and construction classes. No source in the library is that detailed.
2. The name and word rules were checked on samples, not factor by factor. Add a case to `test_nace_classes.py` when a wrong
   link is found.
3. The topic follows the division, so ice making (35.30) now has the topic "Electricity" and parking (52.21) "Freight
   transport". Six factors for blinds and gaskets have classes outside their division (31 and 32), because their NAICS code
   spreads over several divisions.
