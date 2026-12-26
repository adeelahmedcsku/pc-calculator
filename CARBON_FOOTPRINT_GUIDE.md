# Beginner's guide: how this personal carbon calculator works

This guide walks through the maths in [script.js](script.js) and [index.html](index.html) and explains
the general ideas behind personal carbon footprint calculations.

> For an illustrated version, open [carbon_footprint_guide.html](carbon_footprint_guide.html). It covers the same material
> on one beginner-first page, with pictures, a glossary and eleven real-world scenarios (steel, cement, power plants,
> a dairy farm, a car factory, logistics, a cloud data centre with a calculator, and others).
>
> If you are new to carbon footprinting, start with [section 10](#10-carbon-footprinting-from-the-ground-up-the-whole-concept),
> which covers the whole concept (gases, scopes, boundaries, methods and a worked example), then come back to section 1.
>
> Terms are explained where they first appear. Every term also has an entry with a short example in the
> [glossary](#glossary) (section 12). [Section 11](#eu-rules) explains the three EU climate rules (EU ETS, CBAM and
> CSRD) with worked examples.

---

## 1. The one idea you need

Almost every carbon calculator uses the same formula:

```
Emissions = Activity  ×  Emission factor
            (how much)   (kg CO₂e per unit of that activity)
```

- **[Activity data](#g-activity)**: something you can measure, like km driven, kWh of electricity, or number of flights.
- **[Emission factor](#g-ef)**: how much greenhouse gas one unit of that activity releases, for example
  0.17 kg CO₂e per km in an average car.
- **[CO₂e](#g-co2e) (CO₂-equivalent)**: CO₂, methane, nitrous oxide and the other gases converted into one
  number using their warming power. Methane from cows, for example, is counted as "so many kg of CO₂ worth".

You do this for each activity, convert everything to a yearly figure and add it up.
The result is in tonnes CO₂e per year (1 tonne = 1,000 kg).

---

## 2. What this app does, step by step

The app has three categories: Transport, Home Energy and Diet.

### 2.1 Transport ([script.js:37-40](script.js:37))

| Input | Unit asked | To yearly | Factor used | Formula |
|---|---|---|---|---|
| Driving | km / week | × 52 weeks | **0.17 kg CO₂e/km** | `km × 52 × 0.17` |
| Public transport | km / week | × 52 weeks | **0.05 kg CO₂e/km** | `km × 52 × 0.05` |
| Flights | flights / year | already yearly | **500 kg per flight** (flat) | `flights × 500` |

```
transportTonnes = (driving + public + flights) / 1000
```

### 2.2 Home energy ([script.js:42-45](script.js:42))

| Input | Unit asked | To yearly | Factor used | Formula |
|---|---|---|---|---|
| Electricity | kWh / month | × 12 months | **0.3 kg CO₂e/kWh** | `kWh × 12 × 0.3` |
| Gas heating | kWh / month | × 12 months | **0.2 kg CO₂e/kWh** | `kWh × 12 × 0.2` |

Both are then divided by the number of people in the household, because everyone living in a home
shares its energy and each person is responsible only for their share.

```
energyTonnes = ((electricity + heating) / people) / 1000
```

### 2.3 Diet ([index.html:50-70](index.html:50))

Diet isn't calculated from inputs. Each choice is a fixed yearly value stored in its radio button:

| Diet | Tonnes CO₂e / year |
|---|---|
| Meat-heavy | 2.5 |
| Average | 1.8 |
| Low-meat | 1.4 |
| Pescatarian | 1.2 |
| Vegetarian | 1.0 |
| Vegan | 0.7 |

These are "typical person" averages. Food is hard to measure item by item, so most simple
calculators use diet profiles like this.

### 2.4 Grand total and rating ([script.js:50-67](script.js:50))

```
grandTotal = transportTonnes + energyTonnes + dietTonnes
```

The total is compared with 2.5 t CO₂e/year, a commonly cited per-person "1.5 °C-compatible lifestyle"
target for 2030:

| Total | Label |
|---|---|
| ≤ 2.5 t | Low Impact ("on track") |
| 2.5-5.0 t | Moderate Impact |
| > 5.0 t | High Impact |

### 2.5 The tip ([script.js:73-85](script.js:73))

If you're over 2.5 t, the app finds your largest category (transport, energy or diet) and
shows a fixed tip for it. It doesn't model how much the tip would save.

---

## 3. Worked example (using the form's placeholder values)

Inputs: 150 km driving/week, 50 km public transport/week, 2 flights/year,
250 kWh electricity/month, 850 kWh gas/month, 2 people, "Average" diet.

**Transport**
- Driving: 150 × 52 × 0.17 = 1,326 kg
- Public transport: 50 × 52 × 0.05 = 130 kg
- Flights: 2 × 500 = 1,000 kg
- Transport = 2,456 kg = **2.46 t**

**Home energy**
- Electricity: 250 × 12 × 0.3 = 900 kg
- Heating: 850 × 12 × 0.2 = 2,040 kg
- Household total 2,940 kg ÷ 2 people = 1,470 kg = **1.47 t**

**Diet**
- Average = **1.80 t**

**Total = 2.46 + 1.47 + 1.80 = 5.7 t CO₂e/year**, which the app rates "High Impact". The tip
is for transport, the biggest slice.

---

## 4. Are the numbers reasonable? (a quick reality check)

The factors are rounded "ballpark" values. That's fine for a learning tool, but it helps to know
where they're rough. The reference ranges below are my own approximations; the app does not use them:

| Factor in app | Typical published range | Comment |
|---|---|---|
| Car 0.17 kg/km | ~0.12-0.25 kg/km | Fair for an average petrol/diesel car. EVs are much lower; big SUVs higher. Car-sharing isn't considered. |
| Public transport 0.05 kg/km | Train ~0.03-0.04, bus ~0.08-0.12 | One blended number for every kind of transit. |
| Flight 500 kg each | Short-haul return ~0.2-0.4 t; long-haul return ~1.5-3 t | **The weakest assumption.** One flight to Mallorca and one to New York count the same. It's also unclear whether "a flight" means one-way or return. |
| Electricity 0.3 kg/kWh | France ~0.05, UK ~0.2, Germany ~0.35-0.4, Poland ~0.7 | Depends heavily on your country's grid and whether you buy green power. |
| Gas 0.2 kg/kWh | ~0.18-0.20 | Good. Burning natural gas is well understood. |
| Diet 0.7-2.5 t | Similar ballpark to UK diet studies (roughly 1-2.6 t) | Reasonable averages, a bit on the low side. |

---

## 5. What this calculator leaves out

A full personal footprint usually also includes:

1. **Consumption / shopping**: clothes, electronics, furniture. Often 1 to 3 t per person in rich countries.
2. **Services and leisure**: restaurants, hotels, streaming, banking, healthcare.
3. **Public/shared emissions**: your share of roads, schools, the army, government. The calculator of
   Germany's [UBA](#g-uba) (Umweltbundesamt, the Federal Environment Agency) adds roughly 0.8 t per person that no individual can avoid.
4. **Other heating fuels**: oil, district heating, heat pumps, wood. Only gas is covered here.
5. **Waste and water.**

This app therefore usually gives a lower total than comprehensive tools. For comparison, the average
German footprint is roughly 10 t CO₂e per year, which makes the 2.5 t target very ambitious.

---

## 6. The three "accounting rules" behind every calculator

1. **Annualise everything.** Multiply weekly figures by 52 and monthly figures by 12, and always compare per year.
2. **[Allocate](#g-allocation) shared things.** Divide household energy by the number of people (this app does) and
   a car's emissions by the number of passengers (this app doesn't).
3. **Use the right factor for your context.** Country grid mix, car type, flight distance and
   cabin class all matter, and better factors give a better answer.

---

## 7. How you could improve it (ideas for your own calculator)

- **Flights**: ask for distance or route and cabin class, and use per-km factors with a
  [radiative-forcing](#g-rf) uplift (non-CO₂ effects at altitude, such as contrails).
- **Electricity**: let the user pick a country (grid factor) and "green tariff: yes/no".
- **Car**: fuel type (petrol/diesel/hybrid/EV) and average passengers.
- **Shopping**: add a consumption/shopping section and a fixed "public services" share.
- **Breakdown**: show every category as a bar or pie chart, instead of naming only the biggest one.
- **Sources**: cite the source for every factor (UK [DESNZ](#g-desnz)/DEFRA conversion factors from the UK
  government, German UBA, grid factors from the International Energy Agency (IEA), Our World in Data food
  emissions) and the year they're from.

---

## 8. What an emission factor is (the Climatiq numbers explained)

### 8.1 A price list, but in CO₂

An **emission factor** works like a price on a price list, except the "price" is in kg CO₂e
instead of euros:

| Shop price list | Emission factor list |
|---|---|
| Apples: €2.50 **per kg** | Diesel: 2.7 kg CO₂e **per litre** |
| Electricity: €0.30 **per kWh** | Electricity in Germany: 0.35 kg CO₂e **per kWh** |
| Taxi: €2.00 **per km** | Long-haul flight: 0.15 kg CO₂e **per passenger-km** |

An emission factor is a multiplier that turns an activity into emissions: you multiply how much you used by the factor.
A [passenger-km](#g-pkm) (pkm) is one person carried one kilometre, so two people on a 1,000 km flight make 2,000 pkm.

```
100 litres of diesel × 2.7 kg CO₂e per litre = 270 kg CO₂e
```

### 8.2 Activities vs emission factors

The [Climatiq Data Explorer](https://www.climatiq.io/data/explorer) says
*"64,563 Activities, 1,846,300 Emission factors"*. The two numbers count different things:

- An **activity** is a kind of thing, such as "Electricity supplied from grid",
  "Articulated truck <34t, diesel" or "Hotel and restaurant services".
- An **emission factor** is one specific number for that activity, for one country, one
  year, one source and one calculation method.
- A **sector / category** is a folder that groups activities (Transport, Energy,
  Materials, Restaurants and accommodation, …).

Each activity therefore has many factors:

```
Activity: "Electricity supplied from grid"
├── Germany, 2024, source: Ember    → about 0.35 kg CO₂e/kWh
├── Germany, 2023, source: Ember    → a different number (the grid changes every year)
├── Germany, 2024, source: UBA      → a different number (another data provider)
├── France,  2024, source: Ember    → about 0.06 (mostly nuclear power)
├── Poland,  2024, source: Ember    → about 0.6  (mostly coal)
├── Germany, 2024, transmission losses only → a different number
└── … the same again for every country × year × source × part of the life cycle
```

On average that is 1,846,300 ÷ 64,563 ≈ 29 factors per activity. The explorer shows the count
for each row, for example:

- "Hotel and restaurant services": 216 factors ([EXIOBASE](#g-eeio), an economic input-output model: many regions × several years)
- "Articulated truck <34t, diesel": 9 factors ([GLEC](#g-iso14083), the freight emissions framework)
- "Silicon, electronics grade": 1 factor (ecoinvent, a paid life-cycle database)

### 8.3 Why one activity needs so many factors

Each filter on the explorer page stands for one of the reasons:

| Filter | What it means | Example |
|---|---|---|
| **Region** | Same activity, different country | Electricity in France vs Poland: about 10× different |
| **Year Valid** | Factors change over time | Grids get cleaner every year |
| **Source** | Different organisations publish their own numbers | DEFRA, US EPA, UBA, ecoinvent, GLEC |
| **Unit Type** | What you measure the activity in | Per litre, per km, per kWh, per € spent ("Money") |
| **Scope / Lifecycle Activity** | Which part of the emissions is counted | Only burning the fuel, or also producing and transporting it, or the whole life cycle |
| **Data Version** (`^39` in the URL) | Climatiq's database release | Recording it lets someone reproduce your result later |
| **License: Core / Premium** | Free-with-plan vs paid data | ecoinvent, IEA and newer EXIOBASE are premium |

Most of the 1.8 million come from a few huge databases: ecoinvent (tens of thousands of
processes × regions) and [spend-based](#g-spend) tables (kg CO₂e per $ spent) like EXIOBASE and CEDA (hundreds of sectors ×
~150 countries × several years).

### 8.4 You only ever need a few

A personal footprint uses about 10 to 20 factors and a company about 10 to 50, so what matters is
picking the right one each time:

1. **Right activity?** "Articulated truck" isn't "small van".
2. **Right region?** Use your country's grid, not the world average.
3. **Right year?** As close as possible to the year you're reporting.
4. **Trusted source?** Government data (UBA, DEFRA, EPA) or recognised databases.
5. **Right unit?** If your data is in litres, use a factor per litre, or convert carefully.
6. **Right scope?** Combustion only, or full life cycle ([LCA](#g-lca)). Be consistent and write it down.
7. **Document it.** Write down exactly which number you used: the source, its version, the table and
   the row. Someone else, or you next year, must be able to find the same number and get the same result.

Climatiq calls this step "mapping". It's also where the ghg-calculator bugs were: the right flight
and truck factors existed, but the wrong ones were picked.

**What "source, version, table, row" means, with a real example** (1,000 litres of diesel burned in UK
vans):

| Record | What it means | Example |
|---|---|---|
| **Source id** | Who published it, and which dataset | UK DESNZ, "Greenhouse gas reporting: conversion factors", flat file (id here: `uk_desnz_ghg_cf_2026_flat`) |
| **Version** | Which edition, and whether it was revised | 2026 edition, the revised file `ghg-conversion-factors-2026-flat-format-revised.xlsx` |
| **Table** | Which sheet or table in the file | Sheet "Factors by Category" |
| **Row** | Which line: row number, or better the publisher's own ID | Row 187, DESNZ ID `1_101_1011_8_1`: Scope 1 › Fuels › Liquid fuels › Diesel (average biofuel blend), litres, kg CO₂e |
| Value and unit | The number you multiplied by | 2.58354 kg CO₂e per litre |
| Where and when | Web address, download date, and a file hash proving it is the same file | gov.uk, downloaded 2026-11-12, SHA-256 `a9a455ab…` (in `ghg-calculator/data/raw/MANIFEST.json`) |
| Result | The calculation, so anyone can redo it | 1,000 litres × 2.58354 = 2,584 kg CO₂e |

- **Version:** the same DESNZ line gives 2.55784 kg CO₂e per litre in the 2022 edition, 2.51206 in 2023,
  2.51279 in 2024, 2.57082 in 2025 and 2.58354 in 2026. With only "DESNZ diesel" written down, next
  year's reader opens a newer file, gets another number, and cannot tell whether the emissions changed
  or only the factor.
- **Table and row:** the 2026 file has 8,740 rows. "Diesel (average biofuel blend)" alone has eight
  kg CO₂e lines: per litre, tonne, kWh net and kWh gross, each for burning it (Scope 1, 2.58354 per litre)
  and for producing and delivering it (well-to-tank, Scope 3, 0.61101 per litre).
- **Next year:** footprints are compared year on year, base years get recalculated, and under the CSRD an
  auditor checks the numbers. All of that needs the exact factor.

In this project the factor library keeps this whole record. Each factor has a fixed id (here
`uk_desnz_ghg_cf_2026_flat:a7e455d62c43ef39`) and records where its value sits in the publisher's file:
`data/raw/uk_desnz_ghg_cf_2026_flat/ghg-conversion-factors-2026-flat-format-revised.xlsx`, sheet
"Factors by Category", row 187, with the file's SHA-256. `uv run ghg library show <id>` prints all of it,
with the source, edition, publisher, licence, link and the publisher's row ID. Every calculation result
repeats the place in a note ("Read from …"), the explorer shows it in the detail panel, and each build
re-opens a sample of the cited rows to check them (DECISIONS.md D-008).

| | Activities / factors | Good for |
|---|---|---|
| **Climatiq** | 64,563 activities, ~1.8 million factors, 79 providers | Almost any activity, country and year |
| **ghg-calculator** (local copy) | 967 factors | US fuels and grid, UK travel, 120 countries' electricity, spend-based estimates |
| **This app** | 6 rounded factors | Learning the basic idea |

---

## 9. Where to get sectors, activities and factors for free

### 9.1 Where Climatiq's 1,846,300 factors come from

Climatiq creates almost none of these numbers itself (its own dataset has 640). It
collects them from 79 publishers, cleans them and makes them searchable. Its
[Data Sources page](https://www.climatiq.io/data/source) lists every publisher with a factor
count, and the counts add up to exactly 1,846,300. Eight publishers supply 91% of them:

| # | Publisher | Factors | Share | What it is | Can you get it free? |
|---|---|---:|---:|---|---|
| 1 | **Watershed (CEDA 2025)** | 872,605 | 47.3% | Spend-based (kg CO₂e per $) for ~400 sectors × 148 countries, plus land-use (FLAG: forest, land and agriculture) and per-kg variants, several years | ✅ **Yes**: [Open CEDA](https://openceda.org), CC BY-SA 4.0 (credit "CEDA by Watershed"). Climatiq lists this same CC BY-SA licence. |
| 2 | **sustamize** | 350,976 | 19.0% | Commercial product and material footprints | ❌ Paid (commercial vendor) |
| 3 | **Carbon Minds** | 135,878 | 7.4% | Chemicals and plastics life-cycle data | ❌ Paid |
| 4 | **EXIOBASE** | 131,914 | 7.1% | [Multi-regional input-output](#g-eeio) (MRIO) tables (EU research project) | ✅ **Yes**, on [Zenodo](https://zenodo.org/records/5589597). v3.8 and older: CC BY-SA. v3.9+: non-commercial only. You compute factors from the tables yourself (Python: `pymrio`). |
| 5 | **[PCAF](#g-pcaf)** | 56,368 | 3.1% | Factors for banks and investors (financed emissions) | ⚠️ Only for PCAF member financial institutions (the European buildings database is free) |
| 6 | **OpenIO-Canada** | 54,223 | 2.9% | Canadian input-output model (CIRAIG) | ✅ Yes, open source on GitHub |
| 7 | **[ÖKOBAUDAT](#g-oekobaudat)** | 44,189 | 2.4% | German building materials ([EPDs](#g-epd), verified product declarations) | ✅ Yes, [oekobaudat.de](https://www.oekobaudat.de) |
| 8 | **ecoinvent** | 43,196 | 2.3% | The largest life-cycle database | ❌ Paid (cheaper academic licences exist) |
| 9 | **EU [CBAM](#g-cbam)** | 31,579 | 1.7% | EU default values for imported steel, cement, aluminium, fertiliser… (CBAM is the EU's carbon charge on imports; see [section 11](#eu-cbam)) | ✅ Yes, published by the European Commission |
| 10 | **UK BEIS / DESNZ** | 21,315 | 1.2% | UK government conversion factors, all years | ✅ Yes, [gov.uk](https://www.gov.uk/government/collections/government-conversion-factors-for-company-reporting) |
| 11 | **[Agribalyse](#g-agribalyse)** | 19,576 | 1.1% | French food life-cycle data | ✅ Yes, [agribalyse.ademe.fr](https://agribalyse.ademe.fr) |
| 12 | **CONCITO & 2-0 LCA** | 16,982 | 0.9% | "The Big Climate Database": food in DK/FR/UK/ES/NL | ✅ Yes, free download |
| 13 | **BAFU** (Swiss Federal Office for the Environment) | 7,684 | 0.4% | Swiss life-cycle data | ❌ Premium on Climatiq |
| 14 | **GLEC** | 5,794 | 0.3% | Freight transport | ✅ Yes, free after registration |
| 15 | **WRAP** | 5,742 | 0.3% | Waste and materials (UK/EU) | ✅ Yes |
| 16 | **US EPA** | 5,637 | 0.3% | US fuels, vehicles, eGRID (US grid regions), waste (WARM model) | ✅ Yes, public domain |
| 17 | **IEA** (International Energy Agency) | 4,552 | 0.2% | Electricity and fuels for all countries | ❌ Paid |
| 18 | **ADEME** | 4,133 | 0.2% | French Base Empreinte | ✅ Yes, [base-empreinte.ademe.fr](https://base-empreinte.ademe.fr) |
| … | **61 more**, each under 4,000 factors | 33,957 | 1.8% | National agencies (UBA, UBA Austria, Netherlands, Belgium, Spain, Italy, NZ, Australia, Canada, India, Singapore…), IPCC, GHG Protocol, Ember, AIB, Climate TRACE… | ✅ Almost all free government or NGO data |

Grouped by access, the totals are:

| | Factors | Share |
|---|---:|---:|
| ✅ Free to download from the original publisher | ~1,240,000 | **~67%** |
| ⚠️ Members only (PCAF) | 56,368 | 3% |
| ❌ Paid (sustamize, Carbon Minds, ecoinvent, IEA, BAFU) | ~542,000 | **~29%** |
| ? Unclear (CCF, ICM, Greenview, Market Economics, …) | ~6,500 | <1% |

In practice this means:

- About two thirds of the 1.8 million are free, but most of those come from one dataset,
  Open CEDA (spend-based, "kg CO₂e per $ spent in sector X in country Y"). Climatiq's count is
  high because it stores every sector × country × year × variant as a separate factor.
- The activity-based factors (fuel, electricity, travel, food, materials) come from dozens of
  small, free government sources: DESNZ, EPA, UBA, ADEME, Agribalyse, ÖKOBAUDAT, GLEC, CBAM,
  [Ember](#g-ember), [IPCC](#g-ipcc). Together they are only ~180,000 factors, but they're the ones you'll actually use.
- The paid ~30% is mostly detailed product, chemical and material life-cycle data. You
  only need it for product footprints (LCA), not for a personal or company inventory.
- Even if you download all the free sources yourself, they come in different formats, units
  and names. Climatiq is mainly selling the work of cleaning and mapping them; the numbers
  themselves are largely free.

### 9.2 Climatiq itself: browse free, but not a free download

- **Data Explorer** ([climatiq.io/data](https://www.climatiq.io/data)): free to browse and
  search. You can read each factor's value, unit, source, region and year by hand.
- **API**: the free Community plan allows about 250 API calls per month for non-commercial use
  only, and needs an account (see [climatiq.io/pricing](https://www.climatiq.io/pricing);
  check the current terms there).
- **Bulk download**: downloading all 1.8 million factors is not free. Climatiq mostly collects and
  cleans data from other publishers, and some of those (ecoinvent, IEA) are paid licences.

Most of the useful data, however, comes from publishers who give it away, so you can go to the
original source instead.

### 9.3 Free original sources (download directly)

**Countries and governments (activity-based: fuels, electricity, travel, waste)**

| Source | What you get | Format / licence | Link |
|---|---|---|---|
| **UK DESNZ / DEFRA conversion factors** | ~thousands of factors: fuels, cars, flights (with cabin class), hotels, materials, waste. Updated yearly. The best all-round starting point. | Excel, Open Government Licence | [gov.uk](https://www.gov.uk/government/collections/government-conversion-factors-for-company-reporting) |
| **US EPA GHG Emission Factors Hub** | US fuels, vehicles, refrigerants, business travel | Excel, public domain | [epa.gov](https://www.epa.gov/climateleadership/ghg-emission-factors-hub) |
| **US EPA eGRID** | US electricity by grid region | Excel, public domain | [epa.gov/egrid](https://www.epa.gov/egrid) |
| **German UBA** | German electricity mix (g CO₂/kWh by year), fuels, transport (TREMOD, UBA's transport emissions model), ProBas process database | PDF/Excel/web, free | [umweltbundesamt.de](https://www.umweltbundesamt.de/themen/klima-energie/energieversorgung/strom-waermeversorgung-in-zahlen), [ProBas](https://www.probas.umweltbundesamt.de) |
| **ADEME Base Empreinte** (ex Base Carbone) | France's official database: ~thousands of factors for energy, transport, food, purchases | CSV, free account, Licence Ouverte | [base-empreinte.ademe.fr](https://base-empreinte.ademe.fr) |
| **Australia NGA Factors**, **Canada** national factors | Their national fuel and grid factors | Free downloads | (search "National Greenhouse Accounts Factors") |
| **IPCC Emission Factor Database (EFDB)** | Default factors from the IPCC guidelines, used worldwide when nothing local exists | Web database, free | [ipcc-nggip.iges.or.jp/EFDB](https://www.ipcc-nggip.iges.or.jp/EFDB/main.php) |

**Electricity by country**

| Source | What you get | Licence | Link |
|---|---|---|---|
| **Ember** | Grid carbon intensity for ~200 countries, yearly and monthly | CC BY 4.0 | [ember-climate.org/data](https://ember-climate.org/data/) |
| **Our World in Data** | Same idea, easy charts and CSV | CC BY | [ourworldindata.org](https://ourworldindata.org/grapher/carbon-intensity-electricity) |

**Sectors / spend-based (kg CO₂e per € or $ spent)**

| Source | What you get | Licence | Link |
|---|---|---|---|
| **Open CEDA** (Watershed) | ~60,000 factors, ~400 industries × 148 countries | CC BY-SA ("CEDA by Watershed") | [openceda.org](https://openceda.org) |
| **EXIOBASE 3** | Multi-regional input-output tables: ~200 products × 44 countries + 5 rest-of-world regions | CC BY-SA, on Zenodo | [exiobase.eu](https://www.exiobase.eu/) |
| **USEEIO / Supply Chain Factors** (US EPA) | ~1,000 US commodities by [NAICS](#g-naics) code (the North American sector classification) | Public domain | [epa.gov](https://www.epa.gov/land-research/us-environmentally-extended-input-output-useeio-technical-content) |

**Food, products and materials (life-cycle)**

| Source | What you get | Licence | Link |
|---|---|---|---|
| **Agribalyse** (ADEME/INRAE) | ~2,500 foods, full life cycle | Free, Licence Ouverte | [agribalyse.ademe.fr](https://agribalyse.ademe.fr) |
| **Poore & Nemecek 2018** via Our World in Data | kg CO₂e per kg of ~40 food types (the classic diet numbers) | CC BY | [ourworldindata.org](https://ourworldindata.org/environmental-impacts-of-food) |
| **ÖKOBAUDAT** (Germany) | Building materials (EPDs): concrete, steel, insulation… | Free | [oekobaudat.de](https://www.oekobaudat.de) |

**Freight and flights**

| Source | What you get | Notes |
|---|---|---|
| **GLEC Framework** (Smart Freight Centre) | Default factors per [tonne-km](#g-tkm) (one tonne carried one km) for truck, rail, ship, air | Free download after registration |
| **ICAO Carbon Emissions Calculator** | Per-passenger CO₂ for a specific flight route | Free web tool |

The paid sources behind Climatiq's "Premium" filter are ecoinvent (the largest life-cycle
database; cheaper academic licences exist), IEA emission factors, Carbon Minds, sustamize and
Sphera/GaBi.

### 9.4 A practical free starter kit

For a personal calculator like this app, four free sources cover everything:

1. **Electricity:** UBA (Germany) or Ember (any country)
2. **Heating fuels, car, train, flights:** UK DESNZ/DEFRA (or UBA / ADEME for local values)
3. **Food:** Agribalyse or Our World in Data
4. **Shopping and services (spend-based):** Open CEDA or EXIOBASE

Write down the source, year and version next to every factor you use.

For a company inventory, add EPA/eGRID for US sites, GLEC for freight, and an
input-output table (Open CEDA / EXIOBASE / USEEIO) for purchased goods.

The local `ghg-calculator` already shows how to automate this:
[scripts/build_factors.py](ghg-calculator/scripts/build_factors.py) downloads EPA Hub, DEFRA,
USEEIO, Ember and EXIOBASE and turns them into one searchable list of 967 factors. You could
add UBA, ADEME or Open CEDA the same way.

### 9.5 Downloaded copy in this project

All free sources found so far are catalogued in
[ghg-calculator/data/free_sources/README.md](ghg-calculator/data/free_sources/README.md)
(226 datasets: 166 from governments and agencies, 60 from research, NGO and open-data projects).
Of these, 199 are downloaded into `ghg-calculator/data/raw/<folder>/` (41.8 GB, of which EXIOBASE is 40.8 GB: one
input-output zip per year and table, 56 in all), each checked as a complete file and recorded with a SHA-256 hash in
`data/raw/MANIFEST.json`.

```bash
cd ghg-calculator
python3 scripts/download_free_sources.py --list      # what's in the catalogue
python3 scripts/download_free_sources.py             # fetch new or missing files
python3 scripts/download_free_sources.py --readme    # refresh the README list
```

These are raw publisher files (xlsx, csv, pdf, zip). The explorer parses them into one table, and the
calculator uses that table through the factor library (see "Use any factor in the calculator" below).
"Unknown" licence means the publisher states none; check before commercial use or before
redistributing factors derived from it.

#### Browse all factors: the Emission Factor Explorer

[ghg-calculator/data/free_sources/factor_explorer.html](ghg-calculator/data/free_sources/factor_explorer.html)
is one self-contained page (open it in any browser, ≈ 46 MB; the data inside is gzip-compressed and the page keeps it
in compact columns, so it opens in about 6 seconds and needs about 600 MB of browser memory) with 2,933,628 factors
from 179 of the downloaded sources: 1,384,028 read from 148 machine-readable files (xlsx, csv, json, ods, parquet,
xls, zip, one web table) and 32 tables extracted from PDF reports, regulations and small workbooks into
`ghg-calculator/data/free_sources/curated/*.csv` (with page numbers), plus 1,549,600 Open CEDA price-year rows that
the page makes from Watershed's own tables when it opens (see below).

The biggest free sets are read in full, the way commercial libraries count them:

| Source | Factors | What is included |
|---|---:|---|
| Open CEDA 2025 + 2024 (Watershed) | 1,804,800 | 400 sectors × 148 countries and a rest-of-world row for both releases, at producer and at purchaser prices, for every price year in Watershed's workbook (2018-2025 and 2018-2024), plus 21 UN sub-region averages at 2023 prices; any of 107 currencies through a switch (see below) |
| EXIOBASE 3.8.2, 1995-2022 | 393,263 | Spend-based kg CO₂e per € for 200 products (208,888) and 163 industries (184,375) × 49 regions, every year (see below) |
| FAOSTAT emissions intensities | 135,805 | Farm-gate kg CO₂e per kg for 14 commodities (cereals, rice, meat, eggs, milk) in about 200 countries, 1961-2024 |
| SmartWay freight carriers 2011-2022 | 86,728 | CO₂ per mile and per short ton-mile of individual truck, rail, barge, air and logistics carriers, twelve data years |
| Car ratings from Canada, the UK and France | 63,502 | Tailpipe CO₂ per km of new car and light-truck models: NRCan 1995-2026 (29,624), UK VCA 2019-2026 (33,222), ADEME Car Labelling 2026 (656) |
| eGRID 1996-2023 | 54,782 | US power plants, balancing authorities, NERC regions, subregions and states, data years 1996-2023 (historical files 1996-2012 added) |
| Eurostat GHG per € of value added | 50,256 | Direct emissions of 78 NACE activities × 33 countries, 1995-2025 |
| fueleconomy.gov | 49,006 | Tailpipe CO₂ per mile of every US car and light-truck model, 1984-2027 |
| ÖKOBAUDAT | 44,273 | Every EN 15804 life-cycle module (A1-A3 … C4, D), not just cradle to gate |
| UK conversion factors 2014-2026 | 30,909 | Thirteen yearly editions (DEFRA/DECC, BEIS, DESNZ), with the CO₂/CH₄/N₂O split |
| EU CBAM default values | 24,861 | Total per CN code and country, plus the direct and indirect parts as separate rows |
| Climate TRACE assets | 20,989 | Emission intensity of 8,392 power plants and 12,597 steel, cement, aluminium, chemical, refinery and mining sites (2025, modelled) |
| OpenIO-Canada v2.1, v2.11, v2.12 | 26,695 | 473 commodities × 13 provinces for 2022 and 2023 (purchaser prices, with and without capital goods), plus about 4,700 province-commodity factors each for 2016 and 2017 (basic prices, computed from CIRAIG's v2.1 tables; see below) |
| CONCITO Big Climate Database | 17,286 | 540 foods × 5 countries: totals plus the six life-cycle stages |
| AGRIBALYSE 3.2 | 17,157 | Product totals plus the six stages (farm, processing, packaging, transport, retail, home) |

Smaller additions on 2026-12-06 include: Japanese supplier factors for electricity (FY2020-2024), city gas and district
heat (9,783); US EPA supply-chain factors v1.1.1 (2010-2016) and v1.2 with their
gas split (7,555); UK spend-based multipliers 1997-2023 (5,575); Cullen et al. chemicals (4,413); Swedish, Finnish
and Danish construction databases (4,745); NZ factors 2022-2025 (3,341 more); Cloud Carbon Footprint server
embodied emissions (1,493); Australian NGA Factors 2026 and CER power stations (2,000); RIVM foods (1,163),
Boavizta IT devices (1,226), the Carbon Catalogue (866); EEA electricity intensity (1,008); FAOSTAT livestock and
crop factors (6,042); building factors per m² from French energy certificates and Japan's MOE database (480).
A second search the same evening (a separate session) added 32 government sources with 182,254 factors: besides the
SmartWay years, car ratings and eGRID files in the table, the EPA GHG Emission Factors Hub editions 2011-2024 (4,564),
California LCFS and Oregon Clean Fuels carbon intensities per fuel pathway (4,328, life-cycle g CO₂e per MJ, some
negative for manure biogas because of avoided methane), Statistics Canada's GHG intensity by industry 2009-2022 (1,528),
Australian NGA Factors 2023-2025 (728), RIVM foods 2019 (463) and Dutch road-fleet factors from CBS (154). Plant rates
above 3 kg CO₂e per kWh in eGRID (1,023, mostly combined heat and power plants) and SmartWay carriers more than ten
times their mode's median (59) carry a "use with care" note.

EXIOBASE does not publish "per euro" factors, so they are computed here from its input-output tables with
`scripts/exiobase_factors.py`: total factor = direct emissions × (I − A)⁻¹, which adds up the whole supply
chain. This is done for every year from 1995 to 2022, both for the product tables (200 products) and for the
industry tables (163 industries, which have their own NACE lookup): 56 zips in all. In every year the result agrees
with EXIOBASE's own multiplier table to within 3 × 10⁻¹¹ (relative). The totals use EXIOBASE's AR5 account (an exact
fit of that account against the gas data gives CH₄ 28, N₂O 265 and SF₆ 23,500 in every zip), and the CO₂, CH₄, N₂O
and SF₆ amounts are also kept unweighted, so they can be recalculated with another GWP set. That account also counts
biogenic CO₂ from waste treatment, which the GHG Protocol reports separately. It is kept in its own column and is
tiny for most products, but it is most of the total for food-waste composting, so those factors carry a note. Cells
where a country makes less than €1 million a year of the product are left out (their factors are numerical noise),
and small or unusual cells carry a "use with care" note.

Only 1995-2011 are compiled from full EXIOBASE data. Later years are estimates (nowcasts) from trade and
macro-economic data, with real greenhouse-gas statistics up to 2019 and energy data up to 2015, and EXIOBASE warns
that they are only partly suitable for trends over time. Each factor's detail says how real its year is; treat
2020-2022 as projections. Prices are euros of the table's own year (basic prices), so match the year of the factor to
the year of the spending, or adjust for inflation. All 56 zips come from Zenodo and were checked against Zenodo's
md5 checksums. The 2022 product zip is the Internet Archive copy taken earlier the same day, while Zenodo was not
responding; its md5 matches the checksum Zenodo publishes.

Open CEDA publishes each factor per US dollar of one year (2023 for CEDA 2025, 2022 for CEDA 2024) at producer
prices. Watershed's workbook converts a factor to purchaser prices, to another price year (with a U.S. BEA price
index per sector) and to another currency (with its own table of yearly exchange rates for 107 currencies). The
explorer does the same with the workbook's own tables: every country factor of both releases has a row for each
price year in the workbook (2018-2025 and 2018-2024), at producer and at purchaser prices, and an "Open CEDA
currency" switch shows all Open CEDA rows in any of the 107 currencies. The page makes the 1,549,600 price-year rows
itself when it opens, from the 238,400 published country factors and the index table, so the file does not grow.
Currencies are a switch rather than rows because 107 currencies would mean about 190 million rows. As a check: the
2025 workbook was saved with its lookup set to price year 2025, 1000 Yen, producer price, and all 59,600 country
factors computed this way equal the workbook's own values. These rows are conversions of the same numbers and add
no new emissions data. The 21 regional averages stay at 2023 prices, as in the workbook. See DECISIONS.md, D-003.

OpenIO-Canada (CIRAIG) publishes ready-made factor files only for its latest years: 2022 (v2.11) and 2023 (v2.12).
For 2016 and 2017 it published the model tables (v2.1 on Zenodo, CC BY 4.0), and `scripts/openio_v21_factors.py`
computes factors from them the same way as for EXIOBASE (C × S × (I − A)⁻¹), keeping CO₂, CH₄ and N₂O unweighted.
These two years differ from the newer files: basic prices instead of purchaser prices, no capital goods, imports
modelled with Canadian technology, and IMPACT World+ v1.30 weights (CH₄ 36, N₂O 298). Cells with less than
1 million CAD of output are left out, and 10 values more than ten times their commodity's median across provinces
carry a "use with care" note (for example natural gas "made" in New Brunswick). The remaining years (2014, 2015 and
2018-2021) exist only by running the model, which needs Statistics Canada's supply-use workbooks (catalogue
15-602-X, one Excel download of 220-400 MB per year). Their download pages sit behind a browser check, so they have to
be downloaded by hand; with them, the current model (v2.12) can run on EXIOBASE 3.8.2, which it supports, in about 45
minutes per year and variant.

Compared with Climatiq's 1,846,300, the explorer now matches about 1,188,000 of the same providers' factors
(64%), up from about 562,000 (30%) before the Open CEDA price years, 271,000 (15%) earlier the same day and
108,000 (6%) at the start (counted per provider, capped at Climatiq's number). Almost all of the last jump is
Open CEDA: the explorer now has 1.8 million Open CEDA rows against Climatiq's 872,605 Watershed factors, so that
provider counts as fully matched. Most of those rows are price-year conversions of the same numbers, and
Climatiq's Watershed set also has splits the free workbook does not publish (MRIO scopes 1, 2 and 3, and
land use). Another 337,000 factors come from providers Climatiq does not list (FAOSTAT, Eurostat, the car
ratings from the US, Canada, the UK and France, Climate TRACE plants, the Californian and Oregon fuel pathways,
Cullen et al., Japanese and Spanish supplier factors and more).
What is still missing:

- about 542,000 in paid libraries (sustamize, Carbon Minds, ecoinvent, BAFU, IEA) and 56,000 in PCAF (members only);
- about 10,000 behind a sign-up (GLEC, AusLCI, ICE) and about 48,500 from smaller free sets, mainly OpenIO-Canada:
  Climatiq also lists its v2.9 release and, judging by its count, factors for goods made outside Canada, which CIRAIG
  has not published as files.

#### Use any factor in the calculator: the factor library

Every factor of the explorer is also in `ghg-calculator/data/factor_library/factors.sqlite` (620 MB), which the
calculator reads. `scripts/build_factor_library.py` makes it from the explorer page in about a minute (DECISIONS.md,
D-005), and the explorer build runs it, and the CSV export below, every time it writes the page, so the library never
falls behind the explorer. It holds the same 2,933,628 factors: the 1,384,028 published rows and the 1,549,600 Open
CEDA price-year conversions. The 967 factors built into the calculator stay its defaults. A library factor is used
when an activity names it:

```bash
cd ghg-calculator
uv run ghg library search "cement" --region DE --type spend --year 2022   # find factor ids
uv run ghg library show exiobase_3_8_2_pxp:c8cf22dff9595b7d             # value, gases, notes, licence
uv run ghg calculate --scope 3 --category 1 --factor-id exiobase_3_8_2_pxp:c8cf22dff9595b7d \
  --quantity 10000 --unit EUR --gwp ar6
```

In an activity file the same factor is `"factor_id": "exiobase_3_8_2_pxp:c8cf22dff9595b7d"`. An id stays the same
when the library is rebuilt, as long as the factor's source, category, activity, region, year and unit stay the same.
Open CEDA price years add the year to the id: `open_ceda_2025:5017c169aeb6617c@2021`.

What the calculator does with a library factor:

- **Units.** It converts the quantity into the factor's unit when both measure the same kind of thing (gallons to
  litres, MWh to kWh, short ton-miles to tonne-km). Passenger-km never becomes tonne-km. An amount in another currency
  is refused, except for Open CEDA factors, which use Watershed's exchange rate for the factor's price year (for
  example 0.843 EUR per USD in 2021).
- **GWP.** For 463,900 factors the source gives the gases unweighted and they reproduce the published total
  (EXIOBASE, the EPA supply-chain factors v1.1.1, OpenIO-Canada 2016 and 2017, eGRID, FAOSTAT and others). For these
  the calculator recomputes CO₂e with the GWP set it runs with (`--gwp ar5` or `ar6`). For the others it uses the
  published total and names the publisher's GWP set (D-001).
- **Gas basis.** Every factor says whether it counts CO₂ only (227,498 factors), CH₄ and N₂O only (2,379) or all
  gases as CO₂e (1,136,415). For 16,986 the source does not say. CO₂-only factors and unknown ones give a warning,
  and `--co2-only block` or `--basis-not-recorded block` refuses them (D-002).
- **Negative values.** A negative factor never lowers the total. Removals (1,105 factors) and avoided emissions
  (5,591) are reported on their own lines, single life-cycle stages (626) are listed but not counted, and rounding
  remainders (190) count as zero. Factors marked "use with care" give a warning, or are refused with
  `--use-with-care block` (D-004).

The HTML report lists the lines kept apart under "Reported Separately" and the lines with warnings under "Factor
Warnings". The MCP server has two new tools for the library, `search_factor_library` and `get_library_factor`.

#### All factors as CSV files, grouped by type

`ghg-calculator/data/factor_csv/` holds every factor as CSV (63 files, 2.0 GB). There is one folder per type of
factor and one file per topic inside it (fuels, electricity, freight transport, food, materials and so on). All files
have the same 29 columns, among them the NACE Rev. 2 and Rev. 2.1 divisions, the gas basis, the GWP set, the
unweighted CO₂, CH₄ and N₂O where known, and the "use with care" and negative-value notes. `index.csv` lists the files
with their counts, `sources.csv` lists the sources with their licences, and the folder's README explains every column.
The largest file, spend-based materials and products, has 1,014,549 rows, just under a spreadsheet's limit of
1,048,576. The files are UTF-8 with a byte-order mark, so Excel shows accents correctly. They are rewritten with the
library every time the explorer is built (`uv run ghg library export-csv` does it by hand).

| Type of factor | Factors | Files |
|---|---:|---:|
| Spend-based (Open CEDA price years included) | 2,241,189 | 14 |
| Activity-based | 416,927 | 16 |
| Life-cycle (LCA) | 129,697 | 15 |
| Grid intensity | 95,559 | 6 |
| Intensity per value added | 50,256 | 12 |

#### NACE Rev. 2.1

NACE Rev. 2.1 is the EU's classification of economic activities from 2025 (Delegated Regulation (EU) 2023/137).
The free official files are in `ghg-calculator/data/raw/nace_rev2_1/`, each with its source and SHA-256 hash in
`PROVENANCE.json`:

| Publisher | Files | Reuse |
|---|---|---|
| Eurostat (ShowVoc) | Structure with titles in 24 languages, correspondence tables Rev. 2 ↔ Rev. 2.1 at every level, explanatory notes, the 430-page manual (2026 edition) | Free with acknowledgement; the manual is CC BY 4.0 |
| EUR-Lex | Regulations (EU) 2023/137 (English and German, with corrigenda) and (EU) 2025/471 | Free with acknowledgement |
| Destatis | WZ 2025 (the German version) and the WZ 2008 → WZ 2025 correspondence | Copying allowed with a source credit |
| UN Statistics Division | ISIC Rev. 5 structure and notes, ISIC Rev. 4 → 5 correspondence | Personal, non-commercial use only: kept local, not used |

Rev. 2.1 has 22 sections, 87 divisions, 287 groups and 651 classes (Rev. 2: 21, 88, 272 and 615). Most divisions keep
their number, but 32 send some of their classes elsewhere, and division 45 (sale and repair of motor vehicles) is gone:
its repair part moved to 95, retail to 47 and wholesale to 46. Section letters changed from J onwards, because the old
section J was split in two. `scripts/nace_rev2_1.py` reads Eurostat's correspondence table, gives every factor the
Rev. 2.1 division its Rev. 2 division mainly became, and lists the other divisions it partly moved to (D-006). The
explorer page shows NACE Rev. 2.1 by default, with a switch to Rev. 2; its details panel and CSV export show both.
Eurostat does not publish emission statistics under Rev. 2.1 yet: its air emissions accounts switch with the 2026
data.

The factor library uses the official NACE Rev. 2.1 list as its NACE. Each factor's `nace` is its Rev. 2.1 division,
and its Rev. 2 division is kept in `nace_rev2`. The library holds the whole official list: all 1,047 headings with
their titles in the 24 EU languages, Eurostat's explanatory notes (what each heading includes and excludes), and the
official correspondence table to Rev. 2. The same tables are written as CSV in `ghg-calculator/data/factor_csv/nace/`.
Where a source is detailed enough, the factor is also linked to the 4-digit NACE Rev. 2.1 classes it describes
(`nace_classes`, D-014): 1,007,738 of the 1,384,028 published factors. Of the 651 classes, 499 have at least one factor
of their own, 98 only share factors with other classes, and 54 have none; for those, use the division.
`nace/nace_rev2_1_class_coverage.csv` lists every class. To find the factors of one class:

```bash
uv run ghg library search --nace 23.51          # cement; 23.5 finds the whole group
```

To look a heading up, with its German title and notes:

```bash
uv run ghg library nace C23 --lang de             # a heading of the official list
uv run ghg library search "" --nace C23 --region DE --type spend --year 2022
```

The project's own NACE list, `ghg-calculator/data/nacecode_*.csv` (from the owner's database), turned out to mix the
two versions. It holds all 1,047 official Rev. 2.1 codes (three with slightly different wording: 11.03, 20.42 and
47.6) plus 129 Rev. 2 codes that Rev. 2.1 no longer has (division 45, 18 groups and 110 classes). The build no longer
uses it. `factor_csv/nace/nacecode_list_check.csv` lists every code in it with its official status and, for the Rev. 2
leftovers, the Rev. 2.1 codes Eurostat links them to, for example 45.11 → 46.18, 46.71, 47.81 and 47.92. That file is
the starting point for cleaning the list in the owner's database. A database that stores NACE codes should store the
version next to each code, because 23 class codes mean different things in the two versions (for example 35.12 and
35.13).

Retiring the mixed list also fixed the Eurostat intensity labels. That file uses Rev. 2 codes, but its labels came
from the mixed list, so "NACE K" was labelled as telecommunications (in Rev. 2, K is finance) and the sections L to T
each carried the title of the section before them. 30 of its 78 labels changed.

#### Free alternatives to the paid and restricted libraries

| Library you cannot get for free | Climatiq factors | Free substitutes now in the explorer | Still missing |
|---|---:|---|---|
| sustamize (industrial materials, parts, processes) | 350,976 | Climate TRACE intensities of 12,597 steel, cement, aluminium, glass, lime, pulp and paper, chemical and refinery sites and mines; EU CBAM default values (24,861); ÖKOBAUDAT, Boverket, CO2data.fi and BR18 construction materials (about 49,000); 866 company product footprints (Carbon Catalogue) | Machined parts, components and assemblies: no open dataset found |
| Carbon Minds (chemicals and plastics) | 135,878 | Cullen et al. 2024 (CC BY 4.0): 2,556 production routes for 1,264 chemicals plus 1,857 country averages; PlasticsEurope eco-profiles; Climate TRACE ammonia, methanol and steam-cracker plants | Far fewer substances and countries; the model's recipes come from a commercial process database |
| ecoinvent (life-cycle inventories) | 43,196 | The LCA sets already in (AGRIBALYSE, ÖKOBAUDAT, HESTIA, GEMIS, RIVM, CONCITO, WRAP); USLCI is downloaded | A general open inventory with results per process (USLCI would need an LCA calculation first) |
| BAFU (Swiss life-cycle data) | 7,684 | Not replaced. The free KBOB list (built on the same Swiss data) and mobitool have no reuse licence, so they are catalogued but not added | Written permission from KBOB |
| IEA (electricity and fuel factors) | 4,552 | Ember yearly and monthly, EEA ENER 038 (1,008), JRC Covenant of Mayors, IFI grid factors, Electricity Maps yearly averages, AIB residual mixes 2022-2025, and plant-level data: eGRID 2014-2023 (25,323), Climate TRACE power plants (8,392), Australia's CER (1,353) | IEA's upstream (well-to-tank) electricity factors |
| PCAF (members only) | 56,368 | EXIOBASE for every year (PCAF's own sector factors are based on EXIOBASE); Eurostat GHG per euro of value added (50,256); building factors per m2 from French energy certificates (431) and Japan's MOE database (49); fueleconomy.gov vehicle models (49,006) | PCAF's building database by country and energy label for the rest of Europe (free registration) |
| GLEC (after sign-up) | 5,794 | SmartWay carrier data (9,200), UK DESNZ freight factors, UBA TREMOD, NZ and Australian transport factors | The GLEC default values themselves |
| AusLCI (after sign-up) | 3,146 | Australian NGA Factors 2026 (647) and CER power-station data (1,353) | Australian material inventories |
| ICE (form; educational use only) | 1,095 | ÖKOBAUDAT, Boverket, CO2data.fi and BR18 Table 7 | Nothing important |
| Manual or unclear (Australia NGA, EEA, GHG Protocol tools, IPCC EFDB) | about 7,300 | NGA (Internet Archive copy of the official file) and EEA are in | The GHG Protocol workbook can be downloaded, but its terms forbid reproduction; the IPCC EFDB has no bulk export. Most of their values come from IPCC, EPA and DESNZ, which are in |

- **Sector = [NACE](#g-nace) Rev. 2.1** (the EU's official classification of economic activities, from
  `ghg-calculator/data/nacecode_*.csv`): a Section → Division tree (A Agriculture … V Extraterritorial
  organisations; 22 sections, 86 of the 88 divisions have factors). Each factor sits in the division of the
  industry that supplies or performs the activity: diesel → C19, grid power → D35, flour → C10,
  steel → C24, a hotel night → I55, a flight → H51, cloud computing → K63, a cement plant → C23, a dwelling's
  energy use per m² → L68. Factors with an industry code are mapped exactly through it: NAICS and BEA codes,
  EXIOBASE's NACE 1.1 codes (products and industries have their own lookups), UK SIC codes, Eurostat's NACE codes
  and the Japanese input-output codes; EU CBAM goods via their [CN codes](#g-cn) (the EU's 8-digit customs codes);
  farm-gate FAOSTAT factors go to A01. The rest are mapped by keyword rules in English, French, German, Dutch,
  Spanish and some Danish. About 9,300 factors stay "not mapped", mostly Eurostat totals for whole NACE sections
  that span several divisions, plus territorial statistics and mixed ratios.
- **Activity type**: what the factor measures (fuel combustion, fuel upstream, electricity, heat,
  passenger or freight transport, food, materials, construction, waste & water, refrigerants, ICT, services…).
- Further filters cover method, source, region, year (and "latest year only"), scope, unit and value. The page
  also has free-text search (including NACE codes like "24.1"), a detail panel with the source file, licence and an
  "amount × factor" calculator, CSV export of the filtered rows, and a Sources tab with all 226 catalogued sources.
- **Negative values** (7,616 factors) each carry a note in the detail panel that says why they are negative.
  - **Removals and credits (7,322):** EN 15804 module D, carbon stored in wood or taken up by concrete, forest
    growth, and recycling and fuel-standard credits. Their note says to report them separately and never subtract
    them from emissions.
  - **Errors (104), marked "use with care":**
    - Eurostat sectors whose value added was negative.
    - Negative methane in EXIOBASE's Slovak coal data.
    - Two Florida utilities whose net generation was negative.
    - Four luminaire EPDs with a negative repair module.
    - Three chemical routes in Cullen et al. (2024) with a negative feedstock term that the paper does not explain.
  - **Rounding noise (190):** values like −5.6e−17.

  The same unexplained Cullen feedstock term also lowers 15 positive chemical factors by 5% or more, so those are
  marked "use with care" too.

  The rules are in `scripts/negative_values.py`; see DECISIONS.md, D-004.
- **Positive outliers** that are orders of magnitude off where they should be are marked "use with care" too. Three
  checks run in every build:
  - electricity above 3 kg CO₂e per kWh;
  - a repair or maintenance module more than 100 times the product's own production footprint, such as a luminaire
    EPD that declares 3.7 million kg CO₂e for repairs;
  - a value more than 100 times the same factor in the source's other years and regions.

  They find 2,479 outliers. 2,343 already carried their parser's own note (EXIOBASE small sectors, FAOSTAT, eGRID
  plants), and the other 136 are newly marked. The calculator warns about all of them. The rules are in
  `scripts/outliers.py`; see DECISIONS.md, D-007.

Rebuild it after new downloads with:

```bash
cd ghg-calculator
# only after new EXIOBASE zips: compute their factors first (about 30 seconds and 4 GB of memory per zip)
for z in data/raw/exiobase_3_8_2_*/IOT_*.zip; do
    uv run --no-project --with numpy --with pandas python scripts/exiobase_factors.py "$z"
done
uv run --no-project --with openpyxl --with pyarrow --with xlrd --with python-calamine --with pandas \
    python scripts/build_factor_explorer.py
```

The build takes about 3 minutes and 2.5 GB of memory. Parsers live in `scripts/build_factor_explorer.py` and
`scripts/explorer_parsers/` (`gov_extra.py`, `open_extra.py`, `more_free.py`, and `added_free.py` for the sources
added on 2026-12-06); the NACE mapping is in `scripts/nace_mapping.py`. Downloaded but not parsed: model
databases (USLCI), inventories rather than factors (OWID), duplicates, and a few PDFs without factor tables.

#### What was downloaded (199), by theme

**All-round national factor sets (fuels, electricity, transport, waste, …)** (50)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [UK Government GHG Conversion Factors for Company Reporting 2026 - flat file](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2026) | UK DESNZ (Department for Energy Security and Net Zero) | United Kingdom | 2026 | Open Government Licence v3.0 | `uk_desnz_ghg_cf_2026_flat` |
| [UK Government GHG Conversion Factors 2026 - full set](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2026) | UK DESNZ | United Kingdom | 2026 | Open Government Licence v3.0 | `uk_desnz_ghg_cf_2026_full` |
| [UK GHG Conversion Factors 2026 - methodology report](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2026) | UK DESNZ | United Kingdom | 2026 | Open Government Licence v3.0 | `uk_desnz_ghg_cf_2026_methodology` |
| [UK GHG Conversion Factors 2014-2025 - flat files, 12 yearly editions](https://www.gov.uk/government/collections/government-conversion-factors-for-company-reporting) | UK DEFRA/DECC (2014-16), BEIS (2017-22), DESNZ (2023-25) | United Kingdom | 2014-2025 | Open Government Licence v3.0 | `uk_desnz_ghg_cf_<year>_flat` |
| [EPA GHG Emission Factors Hub 2025](https://www.epa.gov/climateleadership/ghg-emission-factors-hub) | US EPA Center for Corporate Climate Leadership | United States | 2025 | US federal work (public domain) | `us_epa_ghg_ef_hub_2025` |
| [Emission Factors Hub 2026 (machine-readable)](https://zenodo.org/records/20403776) | Cornerstone Sustainability Data Initiative | USA | 2026 | CC BY 4.0 (Zenodo) | `cornerstone_emission_factors_hub_2026` |
| [Base Carbone® v23.6 (open-data export)](https://data.ademe.fr/datasets/base-carboner) | ADEME (France) | France / international | 2026 | Licence Ouverte / Open Licence (Etalab) | `fr_ademe_base_carbone` |
| [CO2emissiefactoren.nl - lijst 2026](https://co2emissiefactoren.nl/downloads/) | Stichting Stimular / Dutch government partners (RVO, Rijkswaterstaat, Milieu Centraal) | Netherlands | 2026 | unknown | `nl_co2emissiefactoren_2026` |
| [CO2emissiefactoren.nl - full archive 2015-2026](https://co2emissiefactoren.nl/downloads/) | Stichting Stimular / Dutch government partners | Netherlands | 2026 | unknown | `nl_co2emissiefactoren_archive` |
| [MITECO - Factores de emisión, Registro de huella de carbono (2007-2025)](https://www.miteco.gob.es/es/cambio-climatico/temas/registro-huella/huella-de-carbonoinscripcion.html) | Ministerio para la Transición Ecológica y el Reto Demográfico (Spain) | Spain | 2026 | unknown | `es_miteco_factores_emision` |
| [MITECO - Calculadora de huella de carbono (organisations)](https://www.miteco.gob.es/es/cambio-climatico/temas/registro-huella/huella-de-carbonoinscripcion.html) | MITECO (Spain) | Spain | 2026 | unknown | `es_miteco_calculadora_hc` |
| [NZ Measuring Emissions Guidance - emission factors 2026 v2 (long CSV)](https://measuringemissionsguide.environment.govt.nz/files_download.html) | Ministry for the Environment (New Zealand) | New Zealand | 2026 | unknown | `nz_mfe_ef_2026_long` |
| [NZ Measuring Emissions Guidance - emission factors 2026 v2 (xlsx)](https://measuringemissionsguide.environment.govt.nz/files_download.html) | Ministry for the Environment (New Zealand) | New Zealand | 2026 | unknown | `nz_mfe_ef_2026_xlsx` |
| [Canada NIR 2026 - Annex 6 Emission Factors tables](https://open.canada.ca/data/en/dataset/779c7bcf-4982-47eb-af1b-a33618a05e5b) | Environment and Climate Change Canada (ECCC) | Canada (national/provincial) | 2026 | Open Government Licence - Canada | `ca_eccc_nir_annex6_ef` |
| [算定方法・排出係数一覧 (SHK system calculation methods and emission factors list)](https://policies.env.go.jp/earth/ghg-santeikohyo/calc.html) | Ministry of the Environment (Japan) | Japan | 2025 | unknown | `jp_moe_santei_ichiran` |
| [Carbon Audit Guidelines for Buildings in Hong Kong (2026 edition)](https://cnsd.gov.hk/en/green-business-and-industry/carbon-audit/) | Office of Climate Change and Carbon Neutrality / EPD / EMSD (HKSAR Government) | Hong Kong | 2026 | unknown | `hk_carbon_audit_guidelines_buildings_2026` |
| [溫室氣體排放係數 (official GHG emission factors announcement, 2024-02-05)](https://ghgregistry.moenv.gov.tw/epa_ghg/Downloads/FileDownloads.aspx?Type_ID=1) | Ministry of Environment (MOENV), Taiwan | Taiwan | 2024 | unknown | `tw_moenv_ghg_emission_factors` |
| [Calculadora de emisiones para el RENE v9 (2025)](https://www.gob.mx/semarnat/acciones-y-programas/registro-nacional-de-emisiones-rene) | SEMARNAT (Mexico) | Mexico | 2025 | unknown | `mx_semarnat_rene_calculator_2025` |
| [JRC CoM Default Emission Factors (fuels and RES)](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CoM/Default%20Emission%20Factors/) | European Commission JRC | EU / global |  | © European Union | `jrc_com_default_ef` |
| [JRC CoM - GHG emission factors for local energy use 2024](https://data.jrc.ec.europa.eu/dataset/72fac2b2-aa63-4dc1-ade3-4e56b37e4b7c) | European Commission JRC | EU | 2024 | © European Union | `jrc_com_ef_local_energy_2024` |
| [2006 IPCC Guidelines Vol.2 Ch.2 - Stationary Combustion (default EFs)](https://www.ipcc-nggip.iges.or.jp/public/2006gl/) | IPCC TFI | Global | 2006 | IPCC copyright | `ipcc_2006_gl_v2_ch2_stationary` |
| [Open Emission Factors Database (OEFDB), archived copy](https://opennetzero.org/climatiq/open-emission-factors-database) | Climatiq (original); copy on GitHub user rhozacc | Global | 2021 | CC BY-SA 4.0 (LICENSE file) | `climatiq_open_emission_factors_db` |
| [NZ Measuring Emissions Guidance - emission factors 2025 v3 (long CSV)](https://environment.govt.nz/publications/measuring-emissions-a-guide-for-organisations/) | New Zealand Ministry for the Environment | New Zealand | 2025 | unknown | `nz_mfe_ef_2025_long` |
| [NZ Measuring Emissions Guidance - emission factors 2022, 2023 and 2024 (flat files)](https://measuringemissionsguide.environment.govt.nz/) | New Zealand Ministry for the Environment | New Zealand | 2022-2024 | unknown | `nz_mfe_ef_<year>_flat` |
| [Australian National Greenhouse Accounts (NGA) Factors 2026 (workbook)](https://www.dcceew.gov.au/climate-change/publications/national-greenhouse-accounts-factors) | DCCEEW (Australian Government) | Australia (national, states) | 2026 | CC BY 4.0 (stated in the workbook's PDF companion) | `au_dcceew_nga_factors` (Internet Archive copy of the official file, because dcceew.gov.au does not answer from here) |
| [Australian National Greenhouse Accounts (NGA) Factors 2023, 2024 and 2025 (workbooks)](https://www.dcceew.gov.au/climate-change/publications/national-greenhouse-accounts-factors) | DCCEEW (Australian Government) | Australia (national, states) | 2023-2025 | CC BY 4.0 (stated in each edition's PDF) | `au_dcceew_nga_factors_2023` … `_2025` (Internet Archive copies of the official files, as for 2026) |
| [EPA GHG Emission Factors Hub, editions 2011, 2014, 2015, 2018 and 2020-2024](https://www.epa.gov/climateleadership/ghg-emission-factors-hub) | US EPA Center for Corporate Climate Leadership | United States | 2011-2024 | US federal work (public domain) | `us_epa_ghg_ef_hub_2011` … `_2024` (9 editions) |

**Fuels (CO₂ per litre, kWh or tonne of fuel)** (14)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [CO2-Emissionsfaktoren für fossile Brennstoffe (Climate Change 28/2022)](https://www.umweltbundesamt.de/publikationen/co2-emissionsfaktoren-fuer-fossile-brennstoffe-0) | Umweltbundesamt (UBA), Germany | Germany | 2022 | unknown | `de_uba_co2_ef_fossil_fuels_2022` |
| [Informationsblatt CO2-Faktoren - Bundesförderung Energie- und Ressourceneffizienz in der Wirtschaft (EEW)](https://www.bafa.de/) | BAFA / KfW (Germany) | Germany | 2026 | unknown | `de_bafa_eew_co2_factors` |
| [GEMIS 5.2 results (IINAS 2025)](https://iinas.org/en/downloads/gemis-downloads/) | IINAS (International Institute for Sustainability Analysis and Strategy); GEMIS originally Öko-Institut, public-domain model | Germany / international | 2025 | unknown | `de_iinas_gemis_5_2_results` |
| [Umweltbundesamt Austria REP-0948 - direct and upstream GHG emission factors](https://www.umweltbundesamt.at/) | Umweltbundesamt GmbH (Austria) | Austria | 2025 | unknown | `at_uba_thg_ef_rep0948` |
| [Nederlandse energiedragerlijst (versie januari 2026)](https://www.rvo.nl/) | RVO (Netherlands Enterprise Agency) | Netherlands | 2026 | unknown | `nl_rvo_energiedragerlijst_2026` |
| [VEKA - CO2-emissiefactoren, calorische onderwaarden en soortelijke gewichten (fossiele brandstoffen en elektriciteit)](https://www.vlaanderen.be/veka/energie-en-klimaatbeleid-in-cijfers/co2-emissiefactoren-calorische-onderwaarden-en-soortelijke-gewichten-van-fossiele-brandstoffen-en-elektriciteit) | Vlaams Energie- en Klimaatagentschap (Flanders, Belgium) | Belgium (Flanders) | 2025 | unknown | `be_vlaanderen_veka_ef` |
| [Energistyrelsen - Standardfaktorer for brændværdier og CO2-emissionsfaktorer, rapporteringsåret 2025](https://ens.dk/) | Danish Energy Agency (Energistyrelsen) | Denmark | 2025 | unknown | `dk_ens_standardfaktorer_2025` |
| [Naturvårdsverket - emissionsfaktorer och värmevärden, växthusgaser (bilaga klimat 2026-03-02)](https://www.naturvardsverket.se/vagledning-och-stod/luft-och-klimat/berakna-klimatpaverkan/berakna-direkta-utslapp-fran-forbranning/) | Naturvårdsverket (Swedish EPA) | Sweden | 2026 | unknown | `se_naturvardsverket_ef_klimat` |
| [BAFU - CO2-Emissionsfaktoren des Treibhausgasinventars der Schweiz](https://www.bafu.admin.ch/) | Swiss Federal Office for the Environment (BAFU/FOEN) | Switzerland |  | unknown | `ch_bafu_co2_ef_thg_inventar` |
| [ガス事業者別排出係数 (r08)](https://policies.env.go.jp/earth/ghg-santeikohyo/calc.html) | Ministry of the Environment (Japan) | Japan | 2026 | unknown | `jp_moe_gas_coefficient_r08` |
| [ガス事業者別排出係数, r06 and r07 editions (city gas supplier factors, FY2023 and FY2024 results)](https://policies.env.go.jp/earth/ghg-santeikohyo/calc.html) | Ministry of the Environment (Japan) | Japan | 2023-2024 | unknown | `jp_moe_gas_coefficient_r06`, `_r07` |
| [LCFS Pathway Certified Carbon Intensities (current pathways, all)](https://ww2.arb.ca.gov/resources/documents/lcfs-pathway-certified-carbon-intensities) | California Air Resources Board (CARB) | California (fuels from producers worldwide) | 2026 (list updated 2026-11-30) | unknown (no licence stated; page footer "Copyright © 2026 State of California") | `us_carb_lcfs_certified_pathways` |
| [Oregon Clean Fuels Program: current list of carbon intensity values](https://www.oregon.gov/deq/ghgp/cfp/Pages/Clean-Fuel-Pathways.aspx) | Oregon Department of Environmental Quality | Oregon (fuels from producers in the US and abroad) | 2025 (list revised 2025-07-10) | unknown (no licence stated) | `us_or_deq_cfp_carbon_intensities` |

**Electricity, heat and power plants (Scope 2)** (45)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [Ember Yearly Electricity Data (global)](https://ember-energy.org/data/yearly-electricity-data/) | Ember | Global (~215 countries + regions) | 2026 | CC BY 4.0 | `ember_yearly_electricity` |
| [Ember Monthly Electricity Data (global)](https://ember-energy.org/data/monthly-electricity-data/) | Ember | Global | 2026 | CC BY 4.0 | `ember_monthly_electricity` |
| [OWID Energy dataset](https://github.com/owid/energy-data) | Our World in Data | Global | 2026 | CC BY 4.0 | `owid_energy_data` |
| [CO2.js grid intensity data (Electricity Maps yearly + Ember averages)](https://github.com/thegreenwebfoundation/co2.js) | Green Web Foundation | Global | 2025 | Electricity Maps data: ODbL (attribution + share-alike). Ember averages: CC BY-SA 4.0 per repo. Code: Apache-2.0. | `co2js_electricity_maps_yearly` |
| [IFI Harmonized Default Grid Emission Factors 2021 v3.1 (UNFCCC), CO2.js copy](https://github.com/thegreenwebfoundation/co2.js) | International Financial Institutions TWG / UNFCCC (file mirrored by Green Web Foundation) | Global (country level) | 2021 | unknown (UNFCCC source); CO2.js publishes derived marginal data under CC BY-SA 4.0 | `ifi_default_grid_factors` |
| [AIB European Residual Mixes 2025 - final calculation results](https://www.aib-net.org/facts/european-residual-mix) | Association of Issuing Bodies (AIB; members are national GO issuing bodies) | Europe (EU, EEA, CH, Energy Community) | 2025 | unknown | `aib_european_residual_mix_2025` |
| [JRC Covenant of Mayors - emission factors for national electricity generation 2026](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CoM/) | European Commission Joint Research Centre | EU and Covenant countries | 2026 | © European Union (copyright.txt; reuse per Commission Decision 2011/833/EU) | `jrc_com_ef_national_electricity_generation_2026` |
| [JRC CoM - emission factors for national electricity consumption (NEEFE) 2024](https://data.jrc.ec.europa.eu/dataset/919df040-0252-4e4e-ad82-c054896e1641) | European Commission JRC | EU and Covenant countries | 2024 | © European Union | `jrc_com_ef_national_electricity_2024` |
| [Entwicklung der spezifischen Treibhausgas-Emissionen des deutschen Strommix 1990-2025 (Climate Change 16/2026)](https://www.umweltbundesamt.de/publikationen/entwicklung-der-spezifischen-treibhausgas-0) | Umweltbundesamt (UBA), Germany | Germany | 2026 | unknown | `de_uba_strommix_cc16_2026` |
| [eGRID2023 data file (rev2)](https://www.epa.gov/egrid/detailed-data) | US EPA | United States (plant, state, eGRID subregion, NERC, US) | 2023 | US federal work (public domain) | `us_epa_egrid2023_data` |
| [eGRID2023 summary tables (rev2)](https://www.epa.gov/egrid/summary-data) | US EPA | United States | 2023 | US federal work (public domain) | `us_epa_egrid2023_summary_tables` |
| [ISPRA Rapporto 430/2026 - Settore elettrico: emissioni di CO2 e altri impatti (Edizione 2026)](https://www.isprambiente.gov.it/it/pubblicazioni/rapporti/settore-elettrico-emissioni-di-co2-e-altri-impatti-edizione-2026) | ISPRA (Italy) | Italy (national, regional) | 2026 | unknown | `it_ispra_settore_elettrico_2026` |
| [NVE - Strømdeklarasjoner: faktorer (klimadeklarasjon / varedeklarasjon)](https://www.nve.no/energi/energisystem/energibruk/stroemdeklarasjoner/) | Norges vassdrags- og energidirektorat (NVE) | Norway | 2025 | unknown | `no_nve_stromdeklarasjoner` |
| [Canada NIR 2026 - Annex 7 Electricity Intensity tables](https://data-donnees.ec.gc.ca/data/substances/monitor/canada-s-official-greenhouse-gas-inventory/) | Environment and Climate Change Canada (ECCC) | Canada (national, provinces/territories) | 2026 | Open Government Licence - Canada | `ca_eccc_nir_annex7_electricity` |
| [CEA CO2 Baseline Database for the Indian Power Sector v22.0 (database)](https://cea.nic.in/) | Central Electricity Authority, Ministry of Power (India) | India | 2026 | unknown | `in_cea_co2_baseline_v22_db` |
| [CEA CO2 Baseline Database v22.0 - User Guide (August 2026)](https://cea.nic.in/) | Central Electricity Authority (India) | India | 2026 | unknown | `in_cea_co2_baseline_v22_guide` |
| [電気事業者別排出係数 (R6 actual, for FY2026 reporting) rev4](https://policies.env.go.jp/earth/ghg-santeikohyo/calc.html) | Ministry of the Environment / METI (Japan) | Japan | 2026 | unknown | `jp_moe_denki_coefficient_r08` |
| [关于发布2023年电力二氧化碳排放因子的公告 (2023 electricity CO2 emission factors)](https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202512/t20251231_1139517.html) | Ministry of Ecology and Environment (MEE) & National Bureau of Statistics, China | China (national, regional grids, provinces) | 2023 | unknown | `cn_mee_electricity_co2_ef_2023` |
| [关于发布2024年电力碳足迹因子数据的公告 (2024 electricity carbon-footprint factors)](https://www.mee.gov.cn/xxgk2018/xxgk/xxgk01/202510/t20251024_1130734.html) | MEE, NBS & National Energy Administration (China) | China | 2024 | unknown | `cn_mee_electricity_carbon_footprint_2024` |
| [Türkiye Elektrik Üretimi ve Elektrik Tüketim Noktası Emisyon Faktörleri 2023](https://enerji.gov.tr/evced-cevre-ve-iklim-elektrik-uretim-tuketim-emisyon-faktorleri) | Ministry of Energy and Natural Resources (ETKB), Türkiye | Türkiye | 2023 | unknown | `tr_menr_electricity_ef_2023` |
| [Türkiye Ulusal Elektrik Şebekesi Emisyon Faktörü (TUESEF) Bilgi Formu](https://enerji.gov.tr/) | Ministry of Energy and Natural Resources, Türkiye | Türkiye | 2021 | unknown | `tr_menr_grid_ef_tuesef` |
| [Aviso - Factor de Emisión del Sistema Eléctrico Nacional 2025 (for COA 2026)](https://www.gob.mx/semarnat/acciones-y-programas/registro-nacional-de-emisiones-rene) | SEMARNAT (Mexico) | Mexico | 2025 | unknown | `mx_semarnat_fesen_2025` |
| [Grid Emission Factor (GEF) in Malaysia 2022-2024 (provisional)](https://myenergystats.st.gov.my/) | Energy Commission (Suruhanjaya Tenaga), Malaysia | Malaysia (Peninsular, Sabah, Sarawak) | 2026 | unknown | `my_st_grid_ef_2022_2024` |
| [Google Cloud region carbon info](https://github.com/GoogleCloudPlatform/region-carbon-info) | Google Cloud | Google Cloud regions | 2025 | Apache-2.0 (repo) | `google_cloud_region_carbon` |
| [EEA indicator - Greenhouse gas emission intensity of electricity generation](https://www.eea.europa.eu/en/analysis/indicators/greenhouse-gas-emission-intensity-of-1) | European Environment Agency | EU-27, member states | 1990-2025 | EEA standard reuse policy (attribution, commercial use allowed) | `eea_ghg_intensity_electricity` |
| [eGRID data files 2014, 2016, 2018-2022 (7 editions)](https://www.epa.gov/egrid/historical-egrid-data) | U.S. EPA | United States (plant, state, balancing authority, NERC, eGRID subregion) | 2014-2022 | US federal work (public domain) | `us_epa_egrid<year>_data` |
| [電気事業者別排出係数, R04-R07 editions (FY2020-FY2023 results) - electricity supplier emission factors](https://policies.env.go.jp/earth/ghg-santeikohyo/calc.html) | Ministry of the Environment / METI (Japan) | Japan | 2020-2023 | unknown | `jp_moe_denki_coefficient_r04` … `_r07` |
| [AIB European Residual Mixes 2022, 2023 and 2024 - calculation results](https://www.aib-net.org/facts/european-residual-mix) | Association of Issuing Bodies (AIB) | Europe (EU, EEA, CH, Energy Community) | 2022-2024 | unknown | `aib_european_residual_mix_<year>` |
| [Greenhouse and energy information by designated generation facility, 2023-24 and 2024-25](https://cer.gov.au/markets/reports-and-data/nger-reporting-data-and-registers) | Clean Energy Regulator (Australia) | Australia (about 800 power stations) | 2023-24, 2024-25 | CC BY 4.0 (CER copyright page) | `au_cer_designated_generation_2023_24`, `_2024_25` |
| [熱供給事業者別排出係数, r06-r08 editions (district heat and cooling supplier factors, FY2023-FY2025 results)](https://policies.env.go.jp/earth/ghg-santeikohyo/calc.html) | Ministry of the Environment (Japan) | Japan | 2023-2025 | unknown | `jp_moe_heat_coefficient_r06` … `_r08` |
| [eGRID historical files 1996-2016 (zip)](https://www.epa.gov/egrid/historical-egrid-data) | U.S. EPA | United States (plant, state, eGRID subregion, NERC region, U.S.) | 1996-2012 data (the zip also holds 2014 and 2016, read from their own files) | US federal work (public domain) | `us_epa_egrid_historical_1996_2016` |

**Transport (passenger and freight)** (23)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [UBA/TREMOD emission comparison of passenger transport modes (Vergleich Verkehrsmittel Personenverkehr, 2024)](https://www.umweltbundesamt.de/themen/verkehr/emissionsdaten) | Umweltbundesamt (UBA), TREMOD 6.x | Germany | 2024 | unknown | `de_uba_tremod_passenger_2024` |
| [UBA/TREMOD emission comparison of freight transport modes (Güterverkehr, 2024)](https://www.umweltbundesamt.de/themen/verkehr/emissionsdaten) | Umweltbundesamt (UBA), TREMOD | Germany | 2024 | unknown | `de_uba_tremod_freight_2024` |
| [Umweltbundesamt Austria - Emissionskennzahlen Verkehrsmittel (per vehicle-km)](https://www.umweltbundesamt.at/mobilitaet) | Umweltbundesamt GmbH (Austria) | Austria |  | unknown | `at_uba_verkehrsmittel_fzkm` |
| [Étude - Facteurs d'émissions des différents modes de transport routier](https://data.ademe.fr/datasets/etude-facteurs-d'emissions-des-differents-modes-de-transport-routier) | ADEME (France) | France | 2026 | unknown | `fr_ademe_fe_transport_routier` |
| [ICAO Carbon Emissions Calculator (ICEC) methodology v13](https://www.icao.int/environmental-protection/environmental-tools/icec) | ICAO | Global aviation | current | unknown (ICAO copyright) | `icao_carbon_calculator_methodology` |
| [EcoTransIT World Methodology Report v4.1](https://www.ecotransit.org/en/methodology/) | EcoTransIT World Initiative (IFEU, INFRAS, IVE) | Global | 2024-2025 | unknown | `ecotransit_methodology` |
| [fueleconomy.gov vehicle data (vehicles.csv)](https://www.fueleconomy.gov/feg/ws/index.shtml#vehicle) | U.S. Department of Energy and U.S. EPA (Oak Ridge National Laboratory) | United States | 1984-2027 model years | US federal work (public domain) | `us_fueleconomy_vehicles` |
| [SmartWay carrier performance data, data year 2022](https://www.epa.gov/smartway/smartway-carrier-performance-ranking) | U.S. EPA SmartWay | United States and Canada | 2022 data (published 2024) | US federal work (public domain) | `us_epa_smartway_carriers_2022` |
| [SmartWay carrier performance data, data years 2011-2021](https://www.epa.gov/smartway/smartway-carrier-performance-ranking) | U.S. EPA SmartWay | United States and Canada | 2011-2021 data | US federal work (public domain) | `us_epa_smartway_carriers_2011` … `_2021` (11 files) |
| [Fuel consumption ratings, model years 1995-2026](https://open.canada.ca/data/en/dataset/98f1a129-f628-4ce4-b24d-6f16bf24dd64) | Natural Resources Canada (data collected by Environment and Climate Change Canada) | Canada | 2026 (files dated 2026-07-24 to 2026-10-06) | Open Government Licence - Canada | `ca_nrcan_fuel_consumption_ratings` |
| [VCA car fuel and CO2 data: latest list and yearly guides 2019-2025](https://carfueldata.vehicle-certification-agency.gov.uk/downloads/default.aspx) | Vehicle Certification Agency (Department for Transport) | United Kingdom | 2019-2026 | Creative Commons Attribution (data.gov.uk record "Car fuel data, CO2 and vehicle tax tools"); site footer: Crown copyright | `uk_vca_car_fuel_data` |
| [ADEME Car Labelling: CO2 and consumption of new cars on sale in France](https://data.ademe.fr/datasets/ademe-car-labelling) | ADEME | France | 2026 (data as of 2026-11-15, updated quarterly) | Licence Ouverte / Open Licence (Etalab 2.0) | `fr_ademe_car_labelling` |
| [CBS StatLine 85347NED: Emissies naar lucht op Nederlands grondgebied; wegverkeer](https://www.cbs.nl/nl-nl/cijfers/detail/85347NED) | Centraal Bureau voor de Statistiek (CBS) | Netherlands | 2026 (CBS marks the figures as provisional) | CC BY 4.0 (data.overheid.nl record) | `nl_cbs_road_fleet_emission_factors` |

**Spend-based (kg CO₂e per € or $ spent, by sector)** (18)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [Open CEDA 2025 (Comprehensive Environmental Data Archive)](https://registry.opendata.aws/open-ceda/) | Watershed Technology | Global (148 countries) | 2025 release (base year 2023) | CC BY-SA (per AWS Open Data Registry entry; attribution 'CEDA by Watershed') | `open_ceda_2025` |
| [Open CEDA 2024](https://registry.opendata.aws/open-ceda/) | Watershed Technology | Global | 2024 | CC BY-SA (per AWS Open Data Registry) | `open_ceda_2024` |
| [Supply Chain GHG Emission Factors for US Commodities v1.4.0](https://zenodo.org/records/17202747) | Cornerstone Sustainability Data Initiative (successor steward of EPA USEEIO; Stanford/ERG contributors) | United States | 2025 | CC-BY-4.0 | `us_supply_chain_ef_v1_4` |
| [Supply Chain GHG Emission Factors for US Industries and Commodities v1.3.0 (NAICS-6, CO2e, USD2022)](https://catalog.data.gov/dataset/supply-chain-greenhouse-gas-emission-factors-v1-3-by-naics-6) | US EPA Office of Research and Development (USEEIO) | United States | 2024 | US federal work (public domain) | `us_epa_supply_chain_ef_v1_3_co2e` |
| [Supply Chain GHG Emission Factors v1.3.0 (NAICS-6, by gas, USD2022)](https://catalog.data.gov/dataset/supply-chain-greenhouse-gas-emission-factors-v1-3-by-naics-6) | US EPA ORD | United States | 2024 | US federal work (public domain) | `us_epa_supply_chain_ef_v1_3_byghg` |
| [OpenIO-Canada emission factors v2.11](https://github.com/CIRAIG/OpenIO-Canada) | CIRAIG (Polytechnique Montreal) | Canada (provincial) | 2026 | CC BY 4.0 (Zenodo) | `openio_canada_ef` |
| [ExioML: Emission Factor Database for Scope 3 ML Benchmarks](https://zenodo.org/records/10604610) | Academic (Zenodo deposit) | Global (EXIOBASE regions) | 2024 | CC BY 4.0 (Zenodo metadata) | `exioml` |
| [EXIOBASE 3 v3.8.2 - product-by-product tables, 1995-2022](https://zenodo.org/records/5589597) | EXIOBASE Consortium (NTNU, TNO, SERI/WU, Utrecht, 2-0 LCA) | Global (44 countries + 5 rest-of-world regions) | 1995-2022 (2012 onwards nowcast) | CC BY-SA 4.0 | `exiobase_3_8_2_pxp` (28 yearly zips, each checked against Zenodo's md5; the 2022 zip is the earlier Internet Archive copy, whose md5 matches Zenodo's) |
| [EXIOBASE 3 v3.8.2 - industry-by-industry tables, 1995-2022](https://zenodo.org/records/5589597) | EXIOBASE Consortium | Global (44 countries + 5 rest-of-world regions) | 1995-2022 (2012 onwards nowcast) | CC BY-SA 4.0 | `exiobase_3_8_2_ixi` (28 yearly zips, each checked against Zenodo's md5) |
| [OpenIO-Canada emission factors v2.12 (purchaser price, 2023)](https://zenodo.org/records/24293004) | CIRAIG (Polytechnique Montreal) | Canada (provincial) | 2026 (reference year 2023) | CC BY 4.0 (Zenodo record 24293004) | `openio_canada_ef_v2_12` |
| [OpenIO-Canada v2.1 model tables, 2016 and 2017](https://zenodo.org/records/5553377) | CIRAIG (Polytechnique Montreal) | Canada (provincial) | 2016 and 2017 (model v2.1, published 2021) | CC BY 4.0 (Zenodo record 5553377) | `openio_canada_v2_1` |
| [Supply Chain GHG Emission Factors v1.2 (NAICS-6, CO2e and by gas, USD2021)](https://doi.org/10.23719/1528686) | U.S. EPA Office of Research and Development | United States | 2023 release (2019 data) | US federal work (public domain) | `us_epa_supply_chain_ef_v1_2_co2e`, `_byghg` |
| [Supply Chain GHG Emission Factors for US Industries and Commodities v1.1.1 (2010-2016)](https://doi.org/10.23719/1524744) | U.S. EPA Office of Research and Development | United States | 2022 release (data 2010-2016) | US federal work (public domain) | `us_epa_supply_chain_ef_v1_1_1` |
| [UK spend-based emissions multipliers, 1997 to 2023 (UK's carbon footprint)](https://www.gov.uk/government/statistics/uks-carbon-footprint) | Defra and University of Leeds | United Kingdom | 2026 (data to 2023) | Open Government Licence v3.0 | `uk_defra_spend_multipliers_1997_2023` |
| [排出原単位データベース Ver.3.61 - emission unit database for supply-chain GHG accounting](https://www.env.go.jp/earth/ondanka/supply_chain/gvc/estimate_05.html) | Ministry of the Environment, Japan | Japan | 2026 (Ver.3.61; input-output part from the 2005 table) | Government of Japan Standard Terms of Use 2.0 / PDL 1.0 (compatible with CC BY 4.0) | `jp_moe_emission_unit_db_v361` |
| [Eurostat air emissions intensities by NACE Rev. 2 activity (env_ac_aeint_r2), GHG per EUR value added](https://ec.europa.eu/eurostat/databrowser/view/env_ac_aeint_r2/default/table) | Eurostat | EU-27, EFTA and candidate countries (33) | 1995-2025 | CC BY 4.0 (Eurostat copyright notice) | `eurostat_env_ac_aeint_r2` |
| [Statistics Canada table 38-10-0098-01: direct plus indirect energy and GHG emissions intensity, by industry](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3810009801) | Statistics Canada | Canada | 2026 (data 2009-2022) | Statistics Canada Open Licence | `ca_statcan_ghg_intensity_by_industry` |

**Food and agriculture** (13)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [AGRIBALYSE v3.2 - Synthese (food products)](https://www.data.gouv.fr/datasets/agribalyse-synthese) | ADEME / INRAE | France | 2024-2026 (v3.2 content; dataset updated 2026-06) | Licence Ouverte / Open Licence 2.0 (Etalab) | `agribalyse_3_2_synthese` |
| [AGRIBALYSE v3.2 - detail by life-cycle stage](https://www.data.gouv.fr/datasets/agribalyse-r-detail-par-etape) | ADEME / INRAE | France | 2024-2026 (v3.2 content) | Licence Ouverte / Open Licence 2.0 (Etalab) | `agribalyse_3_2_etapes` |
| [The Big Climate Database v1.2 (Den Store Klimadatabase)](https://concito.dk/en/thebigclimatedatabase) | CONCITO with 2-0 LCA | Denmark (xlsx); website covers DK, GB, NL, FR, ES | 2025 (rev 18-12-2025) | CC BY 4.0 (stated on thebigclimatedatabase.com) | `concito_big_climate_database` |
| [SU-EATABLE LIFE carbon and water footprint database of food commodities](https://figshare.com/articles/dataset/SU-EATABLE_LIFE_a_comprehensive_database_of_carbon_and_water_footprints_of_food_commodities/13271111) | SU-EATABLE LIFE (EU LIFE project) / Petersson et al. 2021, Scientific Data | Global (EU focus) | 2021 | CC BY 4.0 | `su_eatable_life` |
| [WRAP Emission Factor Database v2.0 (Scope 3 Food & Drink)](https://www.wrap.ngo/resources/guide/scope-3-ghg-measurement-and-reporting-protocols-v2) | WRAP | UK / Europe-weighted, global | 2024 (March) | unknown | `wrap_emission_factor_database_v2` |
| [Food emissions across the supply chain (Poore & Nemecek 2018), via Our World in Data](https://ourworldindata.org/environmental-impacts-of-food) | Our World in Data | Global | 2018 data | CC BY 4.0 (OWID); underlying data from Poore & Nemecek 2018 | `owid_poore_nemecek_food` |
| [HESTIA aggregated agri-food LCA data](https://registry.opendata.aws/hestia-aggregated-data/) | HESTIA (University of Oxford) | Global (national and world averages) | 2026 (release 2026-04-30, v1.2) | CC BY 4.0 | `hestia_aggregated` |
| [FAOSTAT Emissions intensities (domain EI)](https://www.fao.org/faostat/en/#data/EI) | Food and Agriculture Organization of the United Nations (FAO) | Global (about 200 countries plus regional aggregates) | 1961-2024 | CC BY 4.0 (FAO Statistical Database Terms of Use) | `faostat_emissions_intensities` |
| [FAOSTAT Emissions from livestock (domain GLE)](https://www.fao.org/faostat/en/#data/GLE) | FAO | Global (about 200 countries plus regional aggregates) | 1961-2024 (+ projections) | CC BY 4.0 (FAO Statistical Database Terms of Use) | `faostat_emissions_livestock` |
| [FAOSTAT Emissions from crops (domain GCE)](https://www.fao.org/faostat/en/#data/GCE) | FAO | Global (about 200 countries plus regional aggregates) | 1961-2024 (+ projections) | CC BY 4.0 (FAO Statistical Database Terms of Use) | `faostat_emissions_crops` |
| [RIVM Database milieubelasting voedingsmiddelen (food environmental database), 2024](https://www.rivm.nl/voeding/duurzaam-voedsel/database-milieubelasting-voedingsmiddelen) | RIVM (National Institute for Public Health and the Environment, Netherlands) | Netherlands | 2024 (LCA update 2023) | CC BY 4.0 | `rivm_food_lca_2024` |
| [The Big Climate Database v1.2, all five country editions (web table)](https://thebigclimatedatabase.com/) | CONCITO and 2-0 LCA | Denmark, Great Britain, France, Spain, Netherlands | 2024 (v1.2) | CC BY 4.0 (footer of every page) | `concito_big_climate_database_web` (only the 269 values the downloadable file leaves empty are used) |
| [RIVM Database milieubelasting voedingsmiddelen, version 4 October 2019](https://www.rivm.nl/voeding/duurzaam-voedsel/database-milieubelasting-voedingsmiddelen) | RIVM (Netherlands) | Netherlands | 2019 (not directly comparable with the 2024 edition) | CC BY 4.0 | `rivm_food_lca_2019` |

**Materials, products, industrial plants and waste** (17)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [OEKOBAUDAT (OBD_2024_II)](https://www.oekobaudat.de/en/service/downloads.html) | German Federal Ministry BMWSB / BBSR | Germany / EU | 2024 release II | Provided free of charge and without restrictions (BMWSB statement on site) | `oekobaudat` |
| [PlasticsEurope Eco-profiles](https://plasticseurope.org/sustainability/circularity/life-cycle-thinking/eco-profiles-set/) | Plastics Europe | Europe | 2023-2026 | unknown (site Terms & Conditions) | `plasticseurope_eco_profiles` |
| [US Life Cycle Inventory Database (USLCI) v1.2026-09.0](https://github.com/FLCAC-admin/uslci-content) | Federal LCA Commons (NREL / ERG) | USA | 2026 (quarterly) | Repository MIT. Data terms per Federal LCA Commons (generally public domain/CC0; not verified). | `uslci` |
| [EPA Waste Reduction Model (WARM) v16 spreadsheet](https://www.epa.gov/waste-reduction-model/versions-waste-reduction-model) | US EPA | United States | 2023 | US federal work (public domain) | `us_epa_warm_v16` |
| [CBAM default values - definitive period (Excel, informative; corrected per Reg. 2026/1740)](https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism/cbam-legislation-and-guidance_en) | European Commission, DG TAXUD | EU import / third countries by origin | 2026 | © European Union (reuse per Commission Decision 2011/833/EU) | `eu_cbam_default_values_definitive` |
| [CBAM default values for the transitional period (2023-12)](https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism/cbam-legislation-and-guidance_en) | European Commission, DG TAXUD | EU / global | 2023 | © European Union | `eu_cbam_default_values_transitional` |
| [Boverket klimatdatabas (climate database) v02.07.000, English](https://www.boverket.se/sv/om-boverket/publicerat-av-boverket/oppna-data/boverkets-klimatdatabas/) | Boverket (Swedish National Board of Housing, Building and Planning) | Sweden | 2026 (v02.07.000) | Boverket open-data licence (non-exclusive, attribution; based on Svensk API-licens) | `boverket_klimatdatabas` |
| [CO2data.fi construction materials and infrastructure databases (JSON)](https://co2data.fi/) | Syke (Finnish Environment Institute) for the Finnish Ministry of the Environment | Finland | 2026 | Open and free of charge to everyone (no named licence) | `co2data_fi_construction`, `co2data_fi_infra` |
| [BR18 Bilag 2, Tabel 7 (2025): generic LCA data for building materials](https://www.bygningsreglementet.dk/bilag/b2/bilag_2/tabel_7/) | Social- og Boligstyrelsen (Danish Authority of Social Services and Housing) | Denmark | 2025 | No licence stated (annex to executive order BEK 271/2025) | `dk_br18_table7_2025` |
| [Cullen et al. 2024 chemical emission factors: process routes and averages by country (CO2e GWP100)](https://doi.org/10.5281/zenodo.10532626) | University of Cambridge, C-THRU project (Cullen, Meng, Lupton, Cullen), Nature Chemical Engineering 1 (2024) | Global (144 countries) | 2024 | CC BY 4.0 (Zenodo record 10532626) | `cullen_chemicals_process_efs`, `cullen_chemicals_country_efs` |
| [Climate TRACE sector packages: manufacturing, fossil fuel operations, mineral extraction (asset level)](https://climatetrace.org/data) | Climate TRACE coalition | Global (asset level) | 2026 (v5.10.0) | CC BY 4.0 (stated in each package's About the Data PDF) | `climate_trace_manufacturing`, `climate_trace_fossil_fuel_operations`, `climate_trace_mineral_extraction` |
| [The Carbon Catalogue: carbon footprints of 866 commercial products (public database)](https://springernature.figshare.com/articles/dataset/The_Carbon_Catalogue_public_database_Carbon_footprints_of_866_commercial_products_across_8_industry_sectors_and_5_continents/16908979) | Meinrenken et al., Columbia University (Scientific Data 9, 87, 2022), on figshare | Global (products from 5 continents) | 2022 (data 2013-2017) | CC0 1.0 (figshare metadata) | `carbon_catalogue` |
| [Boavizta environmental-footprint-data (IT devices)](https://github.com/Boavizta/environmental-footprint-data) | Boavizta | Global | 2023 (last update) | ODbL 1.0 (contents DbCL 1.0) | `boavizta_footprint_data` |

**Other (hotels, buildings, cloud, inventories)** (5)

| Dataset | Publisher | Region | Year | Licence | Folder in `data/raw/` |
|---|---|---|---|---|---|
| [Cornell Hotel Sustainability Benchmarking (CHSB) Index 2026](https://hdl.handle.net/1813/120192) | Greenview / Cornell University (eCommons) | Global (~30k hotels) | 2026 | unknown (no rights metadata on eCommons item) | `chsb_hotel_index_2026` |
| [Cloud Carbon Footprint (CCF) coefficients](https://github.com/cloud-carbon-footprint/ccf-coefficients) | Cloud Carbon Footprint (Thoughtworks-originated OSS) | AWS / Azure / GCP | 2026 (repo activity) | Apache-2.0 | `cloud_carbon_footprint_coefficients` |
| [Climate TRACE emissions inventory](https://climatetrace.org/data) | Climate TRACE coalition | Global (asset, country, sector) | 2026 (latest) | CC BY 4.0 (per Climate TRACE terms; not re-verified) | `climate_trace` |
| [OWID CO2 and Greenhouse Gas Emissions dataset](https://github.com/owid/co2-data) | Our World in Data | Global | 2026 | CC BY 4.0 | `owid_co2_data` |
| [ADEME DPE certificates: average GHG per m2 of French dwellings, by building type x label, heating energy, period, climate zone and département](https://data.ademe.fr/datasets/dpe03existant) | ADEME (Observatoire DPE) | France (national, by département) | certificates July 2021 - November 2026 | Licence Ouverte / Open Licence 2.0 (Etalab) | `fr_ademe_dpe_aggregates` (six API aggregations over 16.1 million certificates; no single records) |

**Added on 2026-12-26** (process emissions by industry, more grid factors)

| Dataset | Publisher | Region | Year | Licence | Folder |
|---|---|---|---|---|---|
| [2006 IPCC Guidelines Vol.3 Ch.2 - Mineral Industry Emissions](https://www.ipcc-nggip.iges.or.jp/guidelines/2006gl/vol3) | IPCC TFI | Global | 2006 | IPCC copyright | `ipcc_2006_gl_v3_ch2_mineral` |
| [2006 IPCC Guidelines Vol.3 Ch.3 - Chemical Industry Emissions](https://www.ipcc-nggip.iges.or.jp/guidelines/2006gl/vol3) | IPCC TFI | Global | 2006 | IPCC copyright | `ipcc_2006_gl_v3_ch3_chemical` |
| [2006 IPCC Guidelines Vol.3 Ch.4 - Metal Industry Emissions](https://www.ipcc-nggip.iges.or.jp/guidelines/2006gl/vol3) | IPCC TFI | Global | 2006 | IPCC copyright | `ipcc_2006_gl_v3_ch4_metal` |
| [SEAI Conversion Factors](https://www.seai.ie/data-and-insights/seai-statistics/conversion-factors) | Sustainable Energy Authority of Ireland | Ireland | 2025 | unknown | `ie_seai_conversion_factors` |
| [Singapore Energy Statistics Chapter 2 – Grid Emission Factor](https://www.ema.gov.sg/resources/singapore-energy-statistics/chapter2) | Energy Market Authority (Singapore) | Singapore | 2025 | unknown | `sg_ema_grid_ef` |
| [Electricity Grid Emission Factors and Upstream Fugitive Methane Emission Factor](https://data.gov.sg/datasets/d_3de362b580b2dd2fd50cc1006d4edd4f/view) | EMA via data.gov.sg | Singapore | 2020 | Singapore Open Data Licence | `sg_datagov_grid_ef_2005_2020` |
| [40 CFR Part 98 - Mandatory Greenhouse Gas Reporting (process emission factor tables)](https://www.ecfr.gov/current/title-40/chapter-I/subchapter-C/part-98) | US EPA / Office of the Federal Register (eCFR) | United States | 2026 | US federal work (public domain) | `us_ecfr_40cfr98` |
| [EU ETS Monitoring and Reporting Regulation (EU) 2018/2066 - Annex VI reference factors](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02018R2066-20250101) | European Commission (EUR-Lex) | EU | 2025 | © European Union (reuse per Commission Decision 2011/833/EU) | `eu_mrr_2018_2066` |
| [Green-e Residual Mix Emissions Rates, 2017-2025 editions (2015-2023 data)](https://www.green-e.org/residual-mix) | Center for Resource Solutions (Green-e) | United States (eGRID subregions) | 2025 | unknown | `us_green_e_residual_mix` |
| [IPCC Global Warming Potential Values (v2.0, August 2024)](https://ghgprotocol.org/) | GHG Protocol (WRI/WBCSD) | Global | 2024 | unknown (free download; GHG Protocol terms) | `ghg_protocol_gwp_values` |
| [Emission factors and reference values – Canada's GHG Offset Credit System](https://www.canada.ca/en/environment-climate-change/services/climate-change/pricing-pollution-how-it-will-work/output-based-pricing-system/federal-greenhouse-gas-offset-system/emission-factors-reference-values.html) | ECCC | Canada | 2026 | unknown | `ca_eccc_offset_ef_reference_values` |
| [CBAM benchmarks (2026-02-06)](https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism/cbam-legislation-and-guidance_en) | European Commission, DG TAXUD | EU | 2026 | © European Union | `eu_cbam_benchmarks` |
| [Energi Data Service – DeclarationGridEmission (hourly environmental declaration)](https://www.energidataservice.dk/) | Energinet (Danish TSO, state-owned) | Denmark (DK1, DK2) | 2026 | unknown | `dk_energinet_declaration_grid_emission` |
| [OECD Greenhouse Gas Footprints (GHGFP) 2025 edition, ICIO-based (successor of TECO2)](https://www.oecd.org/en/data/datasets/carbon-dioxide-emissions-embodied-in-international-trade.html) | OECD | Global (~76 economies) | 2025 | OECD terms (generally CC BY 4.0 for OECD data) | `oecd_ghg_footprints_2025` |

The last five are kept for reference and give no factors to the explorer.

#### Found but not downloaded (27)

Opt-in files can be fetched with `python3 scripts/download_free_sources.py --only <id>`.
The rest need someone to register, fill in a form, get an API key or open the page in a browser.

| Dataset | Region | Why not downloaded |
|---|---|---|
| [DEWA Sustainability Report 2025 (contains grid emission factor)](https://www.dewa.gov.ae/en/consumer/Sustainability/sustainability-reports) | UAE (Dubai) | web page only / blocks scripts |
| [ProBas - Prozessorientierte Basisdaten für Umweltmanagementsysteme](https://www.probas.umweltbundesamt.de/) | Germany / international | web page only / blocks scripts |
| [Statistics Finland - Fuel Classification 2026](https://stat.fi/en/luokitukset/polttoaineet/polttoaineet_1_20260101) | Finland | API (key or query needed) |
| [Base Empreinte®](https://base-empreinte.ademe.fr/) | France | web page only / blocks scripts |
| [IGES List of Grid Emission Factors](https://www.iges.or.jp/en/pub/list-grid-emission-factor/en) | Global (CDM/JCM host countries) | registration or form |
| [IPCC Emission Factor Database (EFDB)](https://www.ipcc-nggip.iges.or.jp/EFDB/main.php) | Global | web page only / blocks scripts |
| [Naturvårdsverket - emissionsfaktorer luftföroreningar 2026-03-02](https://www.naturvardsverket.se/vagledning-och-stod/luft-och-klimat/berakna-utslapp-av-luftfororeningar/) | Sweden | mostly air pollutants; URL not verified |
| [TGO Emission Factors for Carbon Footprint for Organization (CFO)](https://thaicarbonlabel.tgo.or.th/) | Thailand | web page only / blocks scripts |
| [Harmonized IFI Default Grid Factors (v3.2, 2021 data)](https://unfccc.int/node/183488) | Global (country grids) | web page only / blocks scripts |
| [AusLCI (V48) Carbon Emission Factors](https://www.auslci.com.au/emission-factors/) | Australia | registration or form |
| [BONSAI open product footprint database](https://bonsai.uno) | Global (~40 countries) | web page only / blocks scripts |
| [CarbonCloud ClimateHub](https://apps.carboncloud.com/climatehub/) | Global | web page only / blocks scripts |
| [CDP Open Data Portal (cities, states, regions)](https://data.cdp.net/) | Global | API (key or query needed) |
| [European reference Life Cycle Database (ELCD)](https://eplca.jrc.ec.europa.eu/) | EU | web page only / blocks scripts |
| [Electricity Maps datasets (data portal)](https://app.electricitymaps.com/datasets) | Global (zones) | registration or form |
| [Eora / Eora2 MRIO](https://eora.org) | Global (190 countries) | registration or form |
| [EXIOBASE 3 v3.11.2](https://zenodo.org/records/23039074) | Global | non-commercial licence; publishing derived factors not allowed |
| [EXIOBASE 3 v3.8.2, supply-use tables](https://zenodo.org/records/5589597) | Global (44 countries + 5 RoW regions) | not needed: the factors come from the input-output tables, which are downloaded for every year (`exiobase_3_8_2_pxp`, `exiobase_3_8_2_ixi`) |
| [KBOB/ecobau/IPB Ökobilanzdaten im Baubereich v9.0](https://www.kbob.admin.ch/de/oekobilanzdaten-im-baubereich) | Switzerland | free download, but no reuse licence (the admin.ch legal notice requires written consent to reproduce); the closest free substitute for the paid BAFU data, so ask KBOB first |
| [GHG Protocol calculation tools (cross-sector Excel tools incl. emission factors workbook)](https://ghgprotocol.org/calculation-tools-and-guidance) | Global | web page only / blocks scripts |
| [GLEC Framework v3.x (ISO 14083-aligned)](https://smartfreightcentre.org/page/glec) | Global | web page only / blocks scripts |
| [GLORIA Global MRIO database (Release 060)](https://ielab.info/resources/gloria) | Global (164 regions, 120 sectors) | registration or form |
| [Google Travel Impact Model (TIM)](https://github.com/google/travel-impact-model) | Global flights | API (key or query needed) |
| [ICE Database Educational V5.0 (Inventory of Carbon & Energy)](https://circularecology.com/embodied-carbon-footprint-database.html) | UK / global | registration or form |
| [OECD Inter-Country Input-Output (ICIO) tables](https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html) | Global | web page only / blocks scripts |
| [PCAF European Building Emission Factor Database](https://building-db.carbonaccountingfinancials.com) | EU27 + NO, CH, UK | registration or form |
| [World Input-Output Database (WIOD) Release 2016](https://www.rug.nl/ggdc/valuechain/wiod/wiod-2016-release) | 43 countries + RoW | 640 MB and has no emissions data |

---

## 10. Carbon footprinting from the ground up (the whole concept)

Sections 1 to 9 explain one calculator and its numbers. This section explains carbon footprinting
as a whole, the way professionals do it for people, companies and products. Once you have read it
from start to finish, the rest of the guide will fit into place.

### 10.1 What a carbon footprint is

> A **carbon footprint** is the total amount of greenhouse gases released because of
> something (a person, a company, a product, an event), over a defined period, expressed as
> one number in tonnes of [CO₂-equivalent](#g-co2e) (t CO₂e).

Three phrases in that definition need explaining:

- **"because of"**: it counts all the emissions you cause, not only the ones coming out of your own
  chimney. The fuel for your electricity is burned in a power plant far away, but it is burned for you.
- **"defined period"**: almost always one year (a "reporting year"), so footprints can be compared.
- **"CO₂-equivalent"**: several gases are added together using their warming power (10.2).

Footprinting is an accounting exercise, much like a financial balance sheet. Nobody measures the
emissions with a sensor; they're calculated from things you can count (litres, kWh, km, kg, €) using
emission factors (section 8).

### 10.2 Which gases, and what CO₂e means

The **[Kyoto basket](#g-kyoto)** is the list of seven greenhouse gases named in the UN's 1997 Kyoto Protocol.
Every serious standard covers all seven:

| Gas | Main sources | GWP100 (AR5) | GWP100 (AR6) |
|---|---|---:|---:|
| Carbon dioxide (CO₂) | Burning fuel, cement, deforestation | 1 | 1 |
| Methane (CH₄) | Cows, rice, landfills, gas leaks | 28 | 27-29.8 |
| Nitrous oxide (N₂O) | Fertiliser, manure, some combustion | 265 | 273 |
| HFCs (e.g. HFC-134a) | Fridges, air conditioning, car AC | 1,300 | 1,530 |
| PFCs | Aluminium smelting, electronics | thousands | thousands |
| Sulphur hexafluoride (SF₆) | Electrical switchgear | 23,500 | 24,300 |
| Nitrogen trifluoride (NF₃) | Making screens and chips | 16,100 | 17,400 |

**[GWP100](#g-gwp) (Global Warming Potential over 100 years)** says how much more one kg of a gas warms
the planet than one kg of CO₂. For example:

```
2 kg of HFC-134a leaking from a fridge  =  2 × 1,300  =  2,600 kg CO₂e
```

[AR5 and AR6](#g-ar5) are the 5th (2014) and 6th (2021) assessment reports of the IPCC
(Intergovernmental Panel on Climate Change, the UN body that summarises climate science). Each edition
updates the GWP values: methane is 28 in AR5 and 27 to 29.8 in AR6. Different standards use different editions; pick one and use it everywhere in a footprint. (ghg-calculator uses
AR5.)

### 10.3 Five kinds of footprint

The same idea is applied at five levels. They use different rules, so never mix their numbers.

| Footprint of a… | Question it answers | Main standard | Typical size |
|---|---|---|---|
| **Person / household** | How much does my lifestyle cause? | No formal standard; calculators like this app, UBA CO₂-Rechner | Germany ≈ 10 t per person per year; world average ≈ 6-7 t |
| **Organisation** (company, school, city hall) | How much does our activity cause in a year? | [GHG Protocol](#g-ghgp) Corporate Standard, [ISO 14064-1](#g-iso14064) | From tens of tonnes (a bakery) to millions (a carmaker) |
| **Product** (a loaf, a laptop, a kWh) | How much is caused across the product's life? | [ISO 14067](#g-iso14067), GHG Protocol Product Standard, based on LCA (life-cycle assessment, ISO 14040/44) | kg CO₂e per unit, e.g. wheat flour ≈ 0.79 kg CO₂e/kg (Agribalyse) |
| **City / country** | How much is emitted on our territory? | IPCC 2006 Guidelines (national inventories), [GPC](#g-gpc) (the city standard) | Germany ≈ 650 million t per year (territorial) |
| **Project** (a wind farm, an insulation programme) | How much does it *avoid* compared with not doing it? | GHG Protocol Project Protocol, [CDM](#g-cdm) methods (the UN Clean Development Mechanism) | Reported as "avoided emissions", never subtracted from a footprint |

**[Territorial vs consumption-based](#g-consumption):** a country's official inventory counts what is emitted
*inside* its borders. A person's footprint is **consumption-based**: it includes the emissions
of a phone made in China and sold in Germany. This is why Germany's per-person consumption
footprint (≈ 10 t) is higher than its territorial emissions per person (≈ 8 t).

### 10.4 Boundaries: deciding what's in and what's out

Before calculating anything, you draw three boundaries. This is where most mistakes start.

1. **Organisational boundary: whose emissions?** A company with subsidiaries, joint ventures and
   franchises picks one rule ([control approach](#g-control)) and applies it to everything:
   - **Operational control**: count 100% of what you run day to day (most common).
   - **Financial control**: count 100% of what you control financially.
   - **Equity share**: count your ownership percentage (if you own 40% of a plant, count 40%).
2. **Operational boundary: which emissions?** This is where the **scopes** come in (10.5).
3. **Time boundary: when?** One reporting year, usually the financial or calendar year. Also fix a
   [base year](#g-base-year) to compare later years against.

For products, the boundary is the life cycle instead:

```
raw materials → manufacturing → transport → use → end of life
|←—— cradle-to-gate ——→|
|←———————————————— cradle-to-grave ————————————————→|
```

A ["cradle-to-gate"](#g-cradle) figure stops at the factory gate: reinforcing steel is 0.642 kg CO₂e per kg
cradle-to-gate in ÖKOBAUDAT. "Cradle-to-grave" includes using and disposing of the product. Always check which one a number is before comparing two products.

### 10.5 The three scopes (GHG Protocol)

[Scopes](#g-scopes) sort an organisation's emissions by who emits them, so that nothing is counted twice
within one footprint.

| Scope | What | Personal analogy | Bakery example |
|---|---|---|---|
| **Scope 1: direct** | Burned or leaked on your own premises or in your own vehicles | Your gas boiler, your car's exhaust | Gas ovens, the diesel delivery van, refrigerant leaking from the cold room |
| **Scope 2: purchased energy** | Electricity, heat, steam or cooling you buy; emitted at the power plant | Your electricity bill | Electricity for mixers, lights and fridges |
| **Scope 3: value chain** | Everything else caused upstream (suppliers) and downstream (customers) | Your food, clothes, phone, flights, holidays | Flour, sugar, packaging, staff commuting, customers driving to the shop, waste |

One company's Scope 1 is another's Scope 3. The van's diesel is the bakery's Scope 1; the
flour mill's gas is the bakery's Scope 3, but that mill's Scope 1. Inside one footprint
nothing is counted twice; across a whole economy, Scope 3 numbers overlap on purpose.

The GHG Protocol requires Scope 2 to be reported in two ways:

- **[Location-based](#g-location)**: the average grid of your country (e.g. Germany 2025: 334 g CO₂e/kWh,
  Ember). It reflects the grid you physically draw power from.
- **Market-based**: what your contract says. A green tariff backed by [Guarantees of Origin](#g-go)
  (EU renewable certificates, one per MWh) can be close to 0, and so can a [PPA](#g-ppa) (a long-term
  contract with a wind or solar farm). Electricity *without* such certificates gets the
  **[residual mix](#g-residual)**, which is dirtier than the average because the clean power was already
  "sold" to someone else ([AIB](#g-aib), the Association of Issuing Bodies, publishes these; downloaded as `aib_european_residual_mix_2025`).

The two results are never added: a total uses one of them (11.3). In this project the calculator gives
every electricity record both lines. With no certificate, contract or supplier rate on the record, the
market-based line takes the country's AIB residual mix for the reporting year (32 European countries,
2022 to 2025), and the grid average only where AIB gives none, as for Austria and Switzerland
(DECISIONS.md D-009, D-010). A record can carry its own market data for all or part of its kWh:
`market_factor` 0 for Guarantees of Origin, or the supplier's rate (D-011).

Scope 3 has 15 categories and is usually 70 to 90% of a company's footprint:

| Upstream (what you buy and use) | Downstream (what happens after you sell) |
|---|---|
| 1 Purchased goods and services | 9 Downstream transport and distribution |
| 2 Capital goods (machines, buildings, IT) | 10 Processing of sold products |
| 3 Fuel- and energy-related (upstream of fuel and power, grid losses, called [T&D losses](#g-td)) | 11 Use of sold products (e.g. a car's fuel over its life) |
| 4 Upstream transport and distribution | 12 End-of-life of sold products |
| 5 Waste generated in operations | 13 Downstream leased assets |
| 6 Business travel | 14 Franchises |
| 7 Employee commuting | 15 Investments (the big one for banks: "financed emissions", PCAF) |
| 8 Upstream leased assets | |

### 10.6 How the calculation works

Everything comes back to the formula from section 1:

```
emissions (kg CO₂e) = activity data (units) × emission factor (kg CO₂e per unit)
```

What changes is the quality of the data. The GHG Protocol ranks four methods from best to
roughest; the table applies each one to the same purchase, a bakery buying flour:

| Method | Activity data | Factor | Quality |
|---|---|---|---|
| **Supplier-specific** | 50 t of flour | The mill's own measured product footprint | Best: reflects *this* supplier |
| **Hybrid** | Mill's energy and wheat data + your share | Calculated with the mill | Good |
| **Average-data (activity-based)** | 50 t of flour | Average wheat flour, 0.79 kg CO₂e/kg (Agribalyse) | Typical |
| **Spend-based** | €40,000 spent on flour | kg CO₂e per € for "grain milling" (Open CEDA, EXIOBASE: [input-output models](#g-eeio) that link spending to emissions) | Roughest: assumes price ∝ emissions |

Start with spend-based to see the whole picture quickly, then replace the biggest items with
better data. Almost every company footprint improves this way, year after year.

The same litre of diesel shows up in three places. These factors are from the downloaded UK DESNZ 2026 file:

| Line | Factor per litre | Where it goes |
|---|---:|---|
| Burning it in your van | 2.584 kg CO₂e | Scope 1 |
| Extracting, refining and transporting it (["well-to-tank"](#g-wtt), WTT) | 0.611 kg CO₂e | Scope 3, category 3 |
| CO₂ from the biodiesel share ([biogenic](#g-biogenic), from plants that recently took it out of the air) | 0.14 kg CO₂ | Reported separately, "outside of scopes" |

### 10.7 A worked example: a small German bakery, one year

Factors are from the downloaded files (DESNZ 2026, Ember 2025, Agribalyse 3.2) and AR5 GWPs.

| Source | Scope | Activity | Factor | Emissions |
|---|---|---|---|---:|
| Natural gas for ovens | 1 | 60,000 kWh | 0.182 kg/kWh (DESNZ) | 10.9 t |
| Diesel delivery van | 1 | 4,000 litres | 2.584 kg/litre (DESNZ) | 10.3 t |
| Refrigerant leak (HFC-134a) | 1 | 2 kg | GWP 1,300 | 2.6 t |
| **Scope 1 total** | | | | **23.8 t** |
| Electricity (location-based) | 2 | 40,000 kWh | 0.334 kg/kWh (Ember, Germany 2025) | 13.4 t |
| **Scope 2 total** | | | | **13.4 t** |
| Wheat flour | 3.1 | 50,000 kg | 0.791 kg/kg (Agribalyse) | 39.6 t |
| White sugar | 3.1 | 8,000 kg | 0.746 kg/kg (Agribalyse) | 6.0 t |
| Well-to-tank of the diesel | 3.3 | 4,000 litres | 0.611 kg/litre (DESNZ) | 2.4 t |
| **Scope 3 total** (only 3 items so far) | | | | **48.0 t** |
| **Footprint** | | | | **≈ 85 t CO₂e** |

Points to note from the example:

- Scope 3 is already the biggest share (56%) with just two ingredients, and adding butter,
  packaging, commuting and waste would push it higher. This is typical: the biggest lever is
  usually what you buy rather than what you burn.
- A green electricity tariff would cut the market-based Scope 2 to nearly 0, but the
  location-based number stays 13.4 t. Reporting both keeps the footprint honest.
- The choice of factor matters. The UK grid is 0.131 kg/kWh in DESNZ but 0.218 in Ember, and both
  are right: DESNZ counts the power plants' direct emissions for an earlier data year, while Ember
  uses life-cycle factors for 2025. Write down which source and year you used.

### 10.8 The process, step by step

1. **Purpose:** why are you doing this (a law like the [CSRD](#g-csrd), the EU reporting law in
   [section 11](#eu-csrd), a customer asking, your own target)?
2. **Boundaries:** organisational, operational (scopes), time (10.4).
3. **Screening:** a quick spend-based pass over all 15 Scope 3 categories to find the big ones.
4. **Collect activity data:** bills, fuel cards, meter readings, purchase lists, travel bookings.
5. **Choose emission factors:** right activity, region, year, source and boundary (section 8.4).
6. **Calculate** and add up by scope and category.
7. **Check quality:** compare with last year, look for unit errors and gaps, and estimate uncertainty.
8. **Report** in a standard format (GHG Protocol, [ESRS E1](#g-esrs-e1)), with sources, factor versions and
   assumptions. If required, an independent auditor checks the numbers ([assurance](#g-assurance)).
9. **Set a base year and targets** (e.g. science-based targets validated by the [SBTi](#g-sbti), the
   Science Based Targets initiative) and reduce emissions.
10. **Repeat every year** and replace estimates with better data.

### 10.9 Reduce, offset, avoid: keep them apart

- **Reductions** lower the footprint itself: insulation, heat pumps, electric vans, fewer
  flights, suppliers with lower-carbon products.
- **[Carbon credits / offsets](#g-offset)** (paying for a project elsewhere) are not subtracted from the
  footprint. They're reported separately, if at all.
- **Removals** (trees, soil carbon, direct air capture) take CO₂ out of the air. They're reported
  separately and are judged on permanence.
- **[Avoided emissions](#g-avoided)** ("our product saves customers X t") are never subtracted either.
- **[Net zero](#g-net-zero)** (SBTi) means cutting about 90% of emissions and neutralising only the
  hard-to-avoid rest with permanent removals.

### 10.10 Common mistakes

| Mistake | Example | How to avoid it |
|---|---|---|
| Wrong unit | Diesel in litres with a per-gallon factor (one of the ghg-calculator bugs) | Write the unit next to every number |
| Wrong region or year | French grid factor for a German office (≈ 8× too low) | Match the factor's region and year to the activity |
| Mixing boundaries | Cradle-to-gate for one product, cradle-to-grave for another | Note the boundary of each factor |
| Double counting | Electricity counted in Scope 2 *and* in a spend-based "utilities" line | Exclude from spend data what's already measured |
| Wrong vehicle or flight type | Average car factor for a heavy truck (≈ 5× too low) | Match the activity precisely (another fixed ghg-calculator bug) |
| Subtracting offsets | "Footprint 100 t − 100 t credits = 0" | Report credits separately |
| Inflation in spend data | 2025 € with a 2019 €-based factor | Adjust prices to the factor's currency year |
| Forgetting gases | CO₂ only, no methane or refrigerants | Use CO₂e factors and include leaks |

### 10.11 The standards in one map

| Standard | What it's for |
|---|---|
| **GHG Protocol Corporate Standard** + **Scope 2 Guidance** + **Scope 3 Standard** | The world's default rulebook for company footprints |
| **ISO 14064-1** | ISO version of company footprints; used for verification and certification |
| **ISO 14040 / 14044** | Life-cycle assessment (LCA), the method behind product footprints |
| **ISO 14067** / **GHG Protocol Product Standard** | Carbon footprint of a product |
| **ISO 14083** / **GLEC Framework** (Global Logistics Emissions Council) | Transport and logistics emissions, per tonne-km |
| **PCAF** (Partnership for Carbon Accounting Financials) | Banks' and investors' financed emissions (Scope 3, category 15) |
| **IPCC 2006 Guidelines** (+2019 refinement) | National inventories; the source of many default factors |
| **CSRD / ESRS E1** (EU Corporate Sustainability Reporting Directive / European Sustainability Reporting Standard E1 "Climate change") | The law requiring large EU companies to report Scopes 1, 2 and 3, targets and a transition plan, checked by an auditor. A report, with no price attached ([section 11](#eu-csrd)) |
| **[EU ETS](#g-eu-ets)** (EU Emissions Trading System) | [Cap-and-trade](#g-cap-trade) carbon market for power plants, heavy industry, aviation and shipping: one allowance per tonne ([section 11](#eu-ets)) |
| **[ETS2](#g-ets2)** | A second EU carbon market for heating and road fuels, paid by fuel suppliers; starts in 2028 |
| **CBAM** (Carbon Border Adjustment Mechanism) | The EU ETS carbon price applied to the [embedded emissions](#g-embedded) of imported steel, cement, aluminium, fertilisers, hydrogen and electricity ([section 11](#eu-cbam)) |
| **SBTi** (Science Based Targets initiative) | Checks whether a company's reduction targets match 1.5 °C |

### 10.12 Where each part of this guide fits

| Concept | Where in this guide or project |
|---|---|
| The formula | Section 1 |
| A simple personal footprint | Sections 2-7, the app in [script.js](script.js) |
| Emission factors and why there are millions | Section 8 |
| Where factors come from (free) | Section 9, raw files in `ghg-calculator/data/raw/` |
| Company footprints with scopes | `ghg-calculator` and the `/ghg-analyze` skill |
| Footprint of your AI use | The `claude-carbon` plugin (`/claude-carbon:carbon-report`) |
| EU rules: EU ETS, CBAM, CSRD | [Section 11](#eu-rules) |
| Every term with an example | [Section 12, glossary](#glossary) |

#### How to download the 27 missing sources yourself

None of these are hidden or paid, but a script can't fetch them: each needs a click in a
browser, a free sign-up, a form or an API key. After you save a file, register it so
everything stays in one place:

```bash
cd ghg-calculator
python3 scripts/download_free_sources.py --add <id> ~/Downloads/<file>
```

The file is copied to `data/raw/<id>/`, checked (to make sure it is not an HTML error page or a broken zip)
and recorded in the manifest. A parser still has to be written before its factors appear in
the explorer.

**A. One command (the files work but are big or restricted, so they are opt-in)**

| id | What | Command / note |
|---|---|---|
| `exiobase_3_8_2` | EXIOBASE 3.8.2 supply-use tables (MRSUT), CC BY-SA | `python3 scripts/download_free_sources.py --only exiobase_3_8_2 --max-mb 1000` (about 200 MB per year). Not needed for the factors: the input-output tables for every year are already in `exiobase_3_8_2_pxp` and `exiobase_3_8_2_ixi` |
| `kbob_oekobilanzdaten_v9` | Swiss KBOB building LCA list v9.0 | `--only kbob_oekobilanzdaten_v9`. Free file, but reproduction needs KBOB's written consent; local use only |
| `exiobase_3_11_2` | EXIOBASE 3.11.2, newest | Same with `--only exiobase_3_11_2`. **Non-commercial only**, and publishing derived factors is not allowed |
| `wiod_2016` | World Input-Output tables 2000-2014 | `--only wiod_2016 --max-mb 1000`. No emissions in it; low value |
| `se_naturvardsverket_ef_luft` | Swedish air-pollutant factors | `--only se_naturvardsverket_ef_luft`. Mostly non-greenhouse pollutants |

**B. Free, no account: open in a normal browser and save the file** (these sites block scripts
or build their download links with JavaScript)

| id | Where to click |
|---|---|
| `unfccc_ifi_harmonized_grid_factors` | [unfccc.int/node/183488](https://unfccc.int/node/183488): download "Harmonized IFI Default Grid Factors" (xlsx) |
| `ghg_protocol_calculation_tools` | [ghgprotocol.org/calculation-tools-and-guidance](https://ghgprotocol.org/calculation-tools-and-guidance): "Emission Factors from Cross-Sector Tools" (xlsx) |
| `glec_framework` | [smartfreightcentre.org/page/glec](https://smartfreightcentre.org/page/glec): download the GLEC Framework PDF (default factors are in its annex tables) |
| `oecd_icio_tables` | [OECD ICIO page](https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html): download the zip for the years you need |
| `ae_dewa_sustainability_report_2025` | [DEWA sustainability reports](https://www.dewa.gov.ae/en/consumer/Sustainability/sustainability-reports): download the 2025 PDF; the grid factor is in the text |
| `th_tgo_cfo_ef` | [Thailand Greenhouse Gas Management Organization](https://thaicarbonlabel.tgo.or.th/): "Emission factor CFO" document |

**C. Free with an API but no key: one URL in the browser gives a CSV/JSON**

| id | URL to open (then save) |
|---|---|
| `cdp_open_data` | [data.cdp.net](https://data.cdp.net/): each dataset has "Export → CSV" (city disclosures, not factors) |
| `fi_statfi_fuel_classification_2026` | Codes only, no factors: skip |

**D. Free, but you sign up or fill in a form first** (do this yourself; it asks for your name/e-mail)

| id | What you get | Note |
|---|---|---|
| `fr_ademe_base_empreinte` | Base Empreinte (superset of Base Carbone) | Free ADEME account. The Base Carbone part is already downloaded |
| `auslci_emission_factors` | Australian LCI emission factors | Free account at auslci.com.au |
| `pcaf_european_building_ef_db` | ~9,000 building factors by country and energy label | Free registration |
| `iges_grid_ef_list` | Grid factors for ~40 Asian countries | Short form (name, e-mail) |
| `ice_database` | ICE embodied-carbon database (educational) | Form; **its licence forbids use in calculator software** |
| `gloria_mrio` | GLORIA global input-output tables | E-mail request with an institutional address; non-commercial |
| `eora_mrio` | Eora global input-output tables | Academic login only |
| `electricity_maps_datasets` | Hourly grid data by zone | Academic access on request; yearly averages are already in via `co2js_electricity_maps_yearly` |

**E. Needs an API key**

| id | How |
|---|---|
| `google_travel_impact_model` | Create a Google Cloud project, enable the Travel Impact Model API, create a key, then query flights by route. Per-flight factors, not a file |

**F. Search online only (no bulk download exists)**

`ipcc_efdb` (IPCC Emission Factor Database: search and copy individual factors),
`de_uba_probas` (UBA ProBas: process database, browse online),
`carboncloud_climatehub` (food footprints, view only), `bonsai` (open footprints via a SPARQL
database), and `elcd` (retired by the EU; use the downloaded sources instead).

---

<a id="eu-rules"></a>

## 11. The three EU climate rules: EU ETS, CBAM and CSRD

Three EU laws come up again and again in carbon footprinting. Two of them put a price on emissions.
The third makes companies report them.

| Rule | What it does | Who it applies to | Price? |
|---|---|---|---|
| **EU ETS** (EU Emissions Trading System) | One allowance per tonne of CO₂e emitted inside the EU | Power plants, heavy industry, flights within Europe, shipping | Yes, about €85 per tonne in late 2026 |
| **CBAM** (Carbon Border Adjustment Mechanism) | The same price per tonne on the [embedded emissions](#g-embedded) of imports | EU importers of steel, aluminium, cement, fertilisers, hydrogen, electricity | Yes, the EU ETS price |
| **CSRD** with **ESRS E1** | A yearly climate report checked by an auditor | Companies with more than 1,000 employees and more than €450 million turnover | No |

The same tonnes can appear in all three. A cement plant's ETS emissions are its Scope 1 in its CSRD
report. A steel importer's CBAM emissions are its Scope 3, category 1.

<a id="eu-ets"></a>

### 11.1 EU ETS: the EU Emissions Trading System

**What it is.** A carbon market that started in 2005. The EU sets a total limit (the cap) on emissions
from the sectors it covers and issues one allowance for each tonne under the cap. Each year an operator
must hand in ("surrender") one allowance for every tonne of CO₂e it emitted. Operators that emit less
can sell spare allowances; operators that emit more must buy them. The cap shrinks every year, which
keeps allowances scarce. This is called [cap and trade](#g-cap-trade).

**Who it applies to.** Power and heat plants, refineries, steel, cement, lime, glass, paper, chemicals
and aluminium plants, flights within Europe, and large ships calling at EU ports. Together they make up
roughly 40% of EU emissions. A bakery, an office or a household is outside it.

**What it requires.** A monitoring plan approved by the national authority (DEHSt in Germany), a yearly
emissions report checked by an accredited verifier by 31 March, and surrender of allowances by
30 September for the previous year. Industries at risk of moving abroad receive part of their allowances
free of charge ([free allocation](#g-free-allocation)), calculated from a benchmark per tonne of product.

**Worked example: a cement plant making 1 million t of cement a year** (illustrative activity data)

1. Scope 1 emissions: process CO₂ from 750,000 t of clinker × 0.52 = 390,000 t, plus kiln fuel
   249,442 t = **639,442 t**. The plant's electricity (33,412 t) is not in its ETS bill, because the
   power plant that generated it is in the ETS itself.
2. It must surrender 639,442 allowances by 30 September of the next year.
3. Suppose it received 480,000 free allowances (illustrative; the real number comes from the clinker
   benchmark and the plant's past output). It must buy the other 159,442.
4. At about €85 per allowance (EU auction prices in late November 2026): 159,442 × €85 ≈
   **€13.6 million** a year.
5. Every tonne avoided saves one allowance. Cutting the clinker share of the cement from 75% to 55%
   lowers Scope 1 to 468,924 t, about 170,500 allowances fewer.

A second, separate market, [ETS2](#g-ets2), will cover the fuel used for heating buildings and for road
transport. Fuel suppliers will hand in the allowances and pass the cost on in fuel prices. Its start was
postponed from 2027 to 2028. At €45 per tonne, a litre of diesel (2.58 kg CO₂e) would cost about
12 cents more.

<a id="eu-cbam"></a>

### 11.2 CBAM: the Carbon Border Adjustment Mechanism

**What it is.** A charge at the EU border on the embedded emissions of some carbon-heavy imports.
EU steel and cement plants pay the ETS price; CBAM makes importers pay the same price per tonne, so that
production does not simply move abroad ([carbon leakage](#g-leakage)). As CBAM is phased in, the free
allocation for EU plants in the same sectors is phased out, from 2026 to 2034.

**Who it applies to.** EU importers of iron and steel, aluminium, cement, fertilisers, hydrogen and
electricity, identified by their CN code. Since a 2025 simplification, importers bringing in 50 t or
less of these goods in a year (electricity and hydrogen excepted) are exempt. Above 50 t, the importer
needs the status of [authorised CBAM declarant](#g-declarant) (in Germany from DEHSt).

**What it requires.** A test period from October 2023 to the end of 2025 required quarterly reports
only. The definitive period started on 1 January 2026: for each year the importer files a CBAM
declaration with the embedded emissions of everything it imported and surrenders one
[CBAM certificate](#g-cbam-cert) per tonne. The emissions come from the producer's verified data or, if
that is missing, from the Commission's [default values](#g-default). The importer may deduct a carbon
price already paid in the country of origin.

**Worked example: a German importer buys 1,000 t of hot-rolled steel coil from China in 2026**
(illustrative)

1. The coil is CN 7208 (hot-rolled flat steel, 600 mm or wider). 1,000 t is above the 50 t threshold,
   so the importer must be an authorised declarant.
2. No data from the mill: default value for China, CN 7208 = 3.187 t CO₂e per tonne
   (`eu_cbam_default_values_definitive`) → 1,000 × 3.187 = **3,187 t CO₂e**.
3. With verified data from the mill of, say, 2.1 t CO₂e per tonne (illustrative, close to a typical
   blast-furnace route): **2,100 t CO₂e**.
4. Price: for 2026 imports a certificate costs the average EU ETS auction price of the quarter of
   import. For Q3 2026 that was reported as €82.32. Before deductions: 3,187 × €82.32 = **€262,354**
   with the default, or 2,100 × €82.32 = €172,872 with real data. Good supplier data saves about €89,000.
5. Deductions make the 2026 bill much smaller. The obligation is reduced by the free allocation EU
   steelmakers still receive for the same product (97.5% of the EU benchmark in 2026, falling to 0 in
   2034), and by any carbon price actually paid in China for that steel.
6. Timing: certificates go on sale on 1 February 2027; the 2026 declaration and certificates are due by
   30 September 2027.
7. In the importer's own footprint the 3,187 t (or 2,100 t) is Scope 3, category 1. The CBAM payment is
   a cost, and it adds no emissions.

<a id="eu-csrd"></a>

### 11.3 CSRD and ESRS E1: compulsory sustainability reporting

**What it is.** The Corporate Sustainability Reporting Directive makes large companies publish a
sustainability statement in their annual management report, checked by an auditor (limited
[assurance](#g-assurance)). The content is set by the European Sustainability Reporting Standards (ESRS).
Climate is covered by ESRS E1 "Climate change". It sets no carbon price and no emission limit.

**Who it applies to.** After the 2026 "Omnibus" simplification, EU companies and groups with more than
1,000 employees and more than €450 million net turnover, plus non-EU groups with more than €450 million
turnover in the EU. The first large wave reports on financial year 2027, published in 2028. Companies
that already reported for 2024 and fall below the new thresholds can drop out, depending on national
law. Smaller suppliers can use a simpler voluntary standard ([VSME](#g-vsme)).

**What it requires.** First a [double materiality](#g-materiality) assessment, to find which topics
matter. Climate is material for almost every large company. ESRS E1 then asks for: a
[transition plan](#g-transition-plan), climate targets, energy use and mix, gross Scope 1, Scope 2
(location- and market-based) and Scope 3 by significant category, total emissions, emissions per euro of
revenue, removals and carbon credits shown separately, and the expected financial effects of climate
risks. A simplified ESRS with about 60% fewer mandatory datapoints was adopted in 2026.

**Worked example: a machinery group with 6,000 staff and €1.8 billion turnover, FY2027** (illustrative)

1. In scope: more than 1,000 employees and more than €450 million turnover. First report in 2028.
2. Scope 1: 15,000 t (gas for paint shops and heating, company cars, forklifts).
3. Scope 2: location-based 28,000 t; market-based 9,000 t, because the German sites buy power backed by
   Guarantees of Origin. Both numbers are reported.
4. Scope 3: 620,000 t, mostly category 1 (purchased steel and components) and category 11 (the
   electricity its machines use at customers over their lifetime).
5. Total (market-based): 15,000 + 9,000 + 620,000 = **644,000 t CO₂e**. Total (location-based):
   15,000 + 28,000 + 620,000 = **663,000 t CO₂e**. Both totals are reported, and the two Scope 2
   figures are never added (that would count the electricity twice). Intensity: 644,000 ÷ 1,800
   (€ million) = **358 t CO₂e per € million** of net revenue, or 368 location-based.
6. It also discloses its targets (for example a cut in Scope 1 and 2 of 42% from 2023 to 2030), its
   transition plan and any carbon credits, which are listed separately and never subtracted.

### 11.4 How they fit together

- The EU ETS charges plants inside the EU per tonne.
- CBAM applies the same charge to the embedded emissions of imports.
- The CSRD makes large companies report all their emissions, priced or not.
- A tonne in the ETS shows up as Scope 1 in the operator's CSRD report; a tonne declared under CBAM
  shows up as Scope 3, category 1 in the importer's report.

> **Dates change: status in December 2026**
>
> - CBAM: the definitive period started on 1 January 2026; certificate sales start on 1 February 2027;
>   the first declaration is due on 30 September 2027. From 2027 the certificate price is set weekly
>   instead of quarterly.
> - CSRD: the Omnibus I directive was published in February 2026, and member states must write it into
>   national law by March 2027. Dates for individual companies depend on that national law.
> - ETS2 starts in 2028. A Commission proposal from July 2026 to slow the phase-out of free allocation in
>   CBAM sectors was still under discussion.
> - Prices move daily. Check the Commission's CBAM price page and EU auction results before using a number.

---

<a id="glossary"></a>

## 12. Glossary

Each entry ends with a short example. Links in the text above point to these entries.

- <a id="g-activity"></a>**Activity data**: a measured or estimated quantity of an activity: kWh, litres, km, kg, €, cows, room-nights. *Example:* 12,000 kWh of gas from a household's yearly bill.
- <a id="g-agribalyse"></a>**Agribalyse**: the French public food LCA database by ADEME and INRAE, with footprints for thousands of foods from farm to shop. *Example:* beef steak 28.9 kg CO₂e/kg, wheat flour 0.791 kg CO₂e/kg (version 3.2).
- <a id="g-aib"></a>**AIB**: Association of Issuing Bodies, the umbrella group of the bodies that issue Guarantees of Origin in Europe. It publishes the yearly European residual mixes. *Example:* Germany's 2025 residual mix is 701.47 g CO₂/kWh.
- <a id="g-allocation"></a>**Allocation**: splitting shared emissions between users or products, e.g. per person, per vCPU-hour, per tonne-km. *Example:* 2,940 kg of household energy ÷ 2 people = 1,470 kg each (section 3).
- <a id="g-ar5"></a>**AR5 / AR6**: the IPCC's 5th (2014) and 6th (2021) Assessment Reports, each with its own GWP values. *Example:* methane is 28 in AR5 and 27 to 29.8 in AR6. Pick one edition per footprint.
- <a id="g-assurance"></a>**Assurance**: an independent check of reported numbers by an auditor. The CSRD requires limited assurance: the auditor states that nothing suggests the report is materially wrong. It is a lighter check than a financial audit. *Example:* the auditor samples a site's gas bills and recalculates its Scope 1.
- <a id="g-declarant"></a>**Authorised CBAM declarant**: the status an EU importer needs before importing more than 50 t of CBAM goods in a year. It is granted by the national authority. *Example:* a German steel trader applies to DEHSt before its first 1,000 t shipment.
- <a id="g-avoided"></a>**Avoided emissions**: emissions a product or project prevents compared with an alternative. Never subtracted from a footprint. *Example:* a heat-pump maker says each pump saves 2 t a year compared with a gas boiler. That is a claim about customers, and the maker's own footprint stays the same.
- <a id="g-base-year"></a>**Base year**: the reference year against which reductions and targets are measured. *Example:* a company picks 2023 as its base year and reports 2027 emissions as 18% below it.
- <a id="g-bf-bof"></a>**BF-BOF / EAF**: the two main steel routes. BF-BOF: a blast furnace reduces iron ore with coke, then a basic oxygen furnace turns the iron into steel. EAF: an electric arc furnace melts scrap with electricity. *Example:* about 2.2 t vs 0.7 t CO₂ per tonne of steel (worldsteel, approx.).
- <a id="g-biogenic"></a>**Biogenic CO₂**: CO₂ from recently grown biomass (wood, biofuel). Reported separately, "outside of scopes". *Example:* 0.14 kg CO₂ per litre of UK pump diesel comes from its biodiesel share.
- <a id="g-calcination"></a>**Calcination**: heating limestone so it splits into lime and CO₂ (CaCO₃ → CaO + CO₂); the process emission of cement. *Example:* 750,000 t of clinker × 0.52 = 390,000 t of process CO₂ (section 11.1).
- <a id="g-cap-trade"></a>**Cap and trade**: a market where the government sets a total limit (cap) on emissions, issues that many allowances, and lets companies buy and sell them. The cap falls every year. *Example:* a steel mill that cuts emissions sells its spare allowances to a power plant that needs more. The EU ETS works this way.
- <a id="g-capacity-factor"></a>**Capacity factor**: a plant's actual output in a year divided by what it would produce at full power all year. *Example:* 500 MW × 8,760 h × 60% = 2,628,000 MWh.
- <a id="g-leakage"></a>**Carbon leakage**: production moving to countries with weaker climate rules, so emissions move abroad instead of falling. CBAM and free allocation exist to prevent it. *Example:* if EU steel pays €85 per tonne of CO₂ and imported steel pays nothing, buyers switch to imports.
- <a id="g-cbam"></a>**CBAM**: EU Carbon Border Adjustment Mechanism: the EU ETS carbon price applied to the embedded emissions of imported iron and steel, aluminium, cement, fertilisers, hydrogen and electricity. Reporting started in October 2023; payment applies to imports from 1 January 2026. *Example:* 1,000 t of Chinese hot-rolled coil at the default value of 3.187 t CO₂e/t carries 3,187 t CO₂e (section 11.2).
- <a id="g-cbam-cert"></a>**CBAM certificate**: one certificate covers one tonne of embedded CO₂e. For 2026 imports the price is the average EU ETS auction price of the quarter of import; from 2027 it is set weekly. Sales start on 1 February 2027. *Example:* at the reported Q3 2026 price of €82.32, 100 certificates cost €8,232.
- <a id="g-cdm"></a>**CDM**: Clean Development Mechanism, the UN offset scheme under the Kyoto Protocol. Its methods for calculating a project's avoided emissions are still used. *Example:* a wind farm in India earned credits for the coal power it was assumed to replace.
- <a id="g-cfe"></a>**CFE (carbon-free energy)**: electricity from sources with no direct emissions: wind, solar, hydro, nuclear. Google's "CFE %" is the share of a region's hourly use matched by such power on the same grid in the same hour. *Example:* Paris region 96%, Johannesburg 15% (2025).
- <a id="g-clinker"></a>**Clinker**: the intermediate product of a cement kiln; the clinker ratio is its share in cement. *Example:* ordinary Portland cement (CEM I) is about 95% clinker; blended cements are much lower.
- <a id="g-cn"></a>**CN code**: Combined Nomenclature, the EU's 8-digit customs code for every kind of goods, built on the worldwide 6-digit HS system. CBAM goods are defined by CN code. *Example:* 7208 is hot-rolled flat steel 600 mm or wider; 2523 29 00 is grey Portland cement.
- <a id="g-co2e"></a>**CO₂e**: CO₂-equivalent: all greenhouse gases converted to the CO₂ that would cause the same warming (via GWP). *Example:* 2 kg of leaked HFC-134a × 1,300 = 2,600 kg CO₂e.
- <a id="g-consumption"></a>**Consumption-based vs territorial**: territorial accounting counts what is emitted inside a country's borders. Consumption-based accounting counts what its residents' purchases cause anywhere. *Example:* a phone made in China and bought in Germany is in China's territorial total and in Germany's consumption total.
- <a id="g-cradle"></a>**Cradle-to-gate / cradle-to-grave**: product boundaries: up to the factory gate, or including use and disposal. *Example:* ÖKOBAUDAT modules A1-A3 are cradle-to-gate; a car's footprint including 150,000 km of driving and scrapping is cradle-to-grave.
- <a id="g-csrd"></a>**CSRD**: Corporate Sustainability Reporting Directive, the EU law that makes large companies publish an audited sustainability statement each year. After the 2026 Omnibus it covers companies with more than 1,000 employees and more than €450 million turnover, from financial year 2027. *Example:* a machinery group with 6,000 staff reports its 2027 Scope 1, 2 and 3 in 2028 (section 11.3).
- <a id="g-default"></a>**Default value (CBAM)**: the emissions per tonne of good that the EU assumes when an importer has no verified data from the producer. Set per product and country of origin, and deliberately high. *Example:* China, hot-rolled flat steel (CN 7208): 3.187 t CO₂e per tonne.
- <a id="g-desnz"></a>**DESNZ**: UK Department for Energy Security and Net Zero. Its yearly GHG Conversion Factors are one of the most used free factor sets in the world. *Example:* diesel 2.58354 kg CO₂e per litre (2026 set).
- <a id="g-materiality"></a>**Double materiality**: the CSRD test for what to report: topics where the company has a big impact on people or the environment, and topics that create financial risks or opportunities for the company. If either is true, the topic is reported. *Example:* for a cement maker, climate is material on both counts.
- <a id="g-embedded"></a>**Embedded emissions**: the greenhouse gases released while an imported product was made, as counted under CBAM. For cement and fertilisers they include the electricity used (indirect emissions); for steel, aluminium and hydrogen only direct emissions count. *Example:* 3.187 t CO₂e embedded in each tonne of Chinese hot-rolled coil (EU default).
- <a id="g-ember"></a>**Ember**: an independent energy think tank that publishes open electricity data, including grid intensity, for most countries. *Example:* German grid 2025: 334 g CO₂e/kWh.
- <a id="g-embodied"></a>**Embodied emissions**: emissions from making something (a server, a building, a car) before it is used. *Example:* a two-socket server carries roughly 1 to 3 t CO₂e before it is switched on.
- <a id="g-ef"></a>**Emission factor**: kg CO₂e per unit of activity. The "price list" of carbon accounting. *Example:* diesel 2.584 kg CO₂e per litre: 100 litres × 2.584 = 258 kg CO₂e.
- <a id="g-enteric"></a>**Enteric methane**: methane produced by microbes in the stomachs of cattle, sheep and goats, burped out. *Example:* 2,700.7 kg CO₂e per dairy cow per year (NZ Ministry for the Environment, 2026).
- <a id="g-epd"></a>**EPD**: Environmental Product Declaration, a verified, standardised LCA report for one product (ISO 14025; EN 15804 for construction products). *Example:* the German cement association's average EPD for CEM I: 0.665 t CO₂e per tonne (ÖKOBAUDAT).
- <a id="g-esrs-e1"></a>**ESRS E1**: the climate standard ("Climate change") of the European Sustainability Reporting Standards used under the CSRD. It asks for a transition plan, targets, energy use, Scope 1, Scope 2 (location- and market-based), Scope 3, intensity per euro of revenue, removals and credits, and financial effects. A simplified version was adopted in 2026. *Example:* 644,000 t total ÷ €1,800 million revenue = 358 t CO₂e per € million (section 11.3).
- <a id="g-eu-ets"></a>**EU ETS**: EU Emissions Trading System, a cap-and-trade carbon market since 2005 for power plants, heavy industry, flights within Europe and shipping, about 40% of EU emissions. Operators surrender one allowance per tonne each year. *Example:* a cement plant emitting 639,442 t surrenders 639,442 allowances; at about €85 each, every tonne avoided saves €85.
- <a id="g-ets2"></a>**ETS2**: a second EU carbon market for fuel used in buildings and road transport. Fuel suppliers surrender the allowances and pass the cost on. Its start was postponed from 2027 to 2028. *Example:* at €45 per tonne, a litre of diesel (2.58 kg CO₂e) costs about 12 cents more.
- <a id="g-free-allocation"></a>**Free allocation**: EU ETS allowances given free of charge to industries at risk of carbon leakage, based on a benchmark per tonne of product. In CBAM sectors it is phased out between 2026 and 2034. *Example:* a cement plant emitting 640,000 t that receives 480,000 free allowances buys the other 160,000.
- <a id="g-ghgp"></a>**GHG Protocol**: the most used rulebook for company footprints, from the World Resources Institute (WRI) and the World Business Council for Sustainable Development (WBCSD). It defines the three scopes and the 15 Scope 3 categories. *Example:* the bakery in 10.7: gas ovens Scope 1, electricity Scope 2, flour Scope 3.
- <a id="g-go"></a>**GO (Guarantee of Origin)**: EU certificate proving 1 MWh was produced from a given source; used for market-based Scope 2. *Example:* a company that uses 40 MWh and cancels 40 GOs from Norwegian hydro can report about 0 market-based Scope 2.
- <a id="g-gpc"></a>**GPC**: Global Protocol for Community-Scale Greenhouse Gas Inventories, the GHG Protocol standard for cities. *Example:* a city counts the emissions of its buildings, transport and waste.
- <a id="g-grid"></a>**Grid intensity**: the emissions of all a country's power plants divided by the electricity they generate; the location-based Scope 2 factor. *Example:* Norway 28, Germany 334, Poland 591 g CO₂e/kWh (Ember 2025).
- <a id="g-cv"></a>**Gross vs net calorific value (CV)**: two ways to state a fuel's energy content; per-kWh factors differ by ~10% for gas. Match your bill. *Example:* natural gas 0.182 kg CO₂e per kWh gross CV, about 0.202 per kWh net CV (DESNZ).
- <a id="g-gwp"></a>**GWP100**: Global Warming Potential over 100 years: warming of 1 kg of a gas relative to 1 kg of CO₂. *Example:* methane 28 (AR5): 1 kg of methane counts as 28 kg CO₂e.
- <a id="g-eeio"></a>**Input-output model (EEIO / MRIO)**: an economic table of how much each sector buys from every other sector, extended with each sector's emissions (EEIO = environmentally extended input-output). A multi-regional version (MRIO), such as EXIOBASE, links many countries through trade. These models produce spend-based factors; Open CEDA and the US EPA's USEEIO are examples. *Example:* Open CEDA: 0.233 kg CO₂e per $ of computers bought in Germany.
- <a id="g-ipcc"></a>**IPCC**: Intergovernmental Panel on Climate Change, the UN body that assesses climate science. Its Assessment Reports set GWP values, and its 2006 Guidelines give default factors for national inventories. *Example:* other bituminous coal 95,025.5 kg CO₂e per TJ (IPCC 2006).
- <a id="g-iso14064"></a>**ISO 14064**: ISO 14064-1 sets the rules for an organisation's greenhouse gas inventory; ISO 14064-3 covers verifying it. *Example:* a company has a certification body verify its inventory against ISO 14064-1 before publishing it.
- <a id="g-iso14067"></a>**ISO 14067**: the ISO standard for the carbon footprint of a product, built on LCA. *Example:* a flour mill calculates the footprint of 1 kg of its flour under ISO 14067 and sends it to the bakery for its Scope 3.
- <a id="g-iso14083"></a>**ISO 14083 / GLEC**: ISO 14083 (2023) is the standard for transport-chain emissions. The GLEC Framework (Global Logistics Emissions Council, run by the Smart Freight Centre) is the practical guide. Both report per tonne-km. *Example:* about 94 g CO₂e per tonne-km for a regional diesel truck fleet.
- <a id="g-kyoto"></a>**Kyoto basket**: the seven greenhouse gases covered by the Kyoto Protocol and by company standards: CO₂, CH₄, N₂O, HFCs, PFCs, SF₆ and NF₃. *Example:* a fridge leaking HFC-134a counts, even though it releases no CO₂.
- <a id="g-lca"></a>**LCA**: life-cycle assessment, the method for product footprints (ISO 14040/44). It adds up impacts from raw materials to disposal. *Example:* Agribalyse's 1.27 kg CO₂e per kg of milk at the shop includes the farm, the dairy, packaging and transport.
- <a id="g-location"></a>**Location-based / market-based**: the two Scope 2 methods: grid average vs contractual instruments and residual mix. They are two results for the same electricity, so both are reported and they are never added: a total uses one of them (11.3). *Example:* 40,000 kWh in Germany: 13.4 t location-based (10.7), 28.1 t on the residual mix, about 0 with GOs. Scope 2 is 13.4 t or 28.1 t, never 41.5 t.
- <a id="g-nace"></a>**NACE**: the EU classification of economic activities (sections A-V, divisions, groups, classes). *Example:* a cement plant is in section C (manufacturing), division 23; a data centre in section K, division 63.
- <a id="g-naics"></a>**NAICS**: North American Industry Classification System, the US, Canadian and Mexican sector codes, up to six digits. US spend-based datasets use it. *Example:* 331110 iron and steel mills; 334111 electronic computer manufacturing.
- <a id="g-net-zero"></a>**Net zero**: cutting emissions ~90% and neutralising the rest with permanent removals (SBTi). *Example:* a company with 100,000 t in its base year cuts to 10,000 t by 2050 and removes those 10,000 t with permanent storage.
- <a id="g-oekobaudat"></a>**ÖKOBAUDAT**: the German government's free database of building-material footprints, mostly from EPDs, split into life-cycle modules (A1-A3 = cradle-to-gate). *Example:* reinforcing steel 0.642 kg CO₂e/kg (A1-A3, 2024-II).
- <a id="g-offset"></a>**Offset / carbon credit**: a certificate for a reduction or removal elsewhere. Reported separately, never subtracted. *Example:* buying 100 credits from a cookstove project leaves a 100 t footprint at 100 t; both numbers are reported.
- <a id="g-control"></a>**Operational / financial control, equity share**: the three ways to set an organisational boundary. *Example:* a company owns 40% of a plant it does not run: equity share counts 40% of the plant's emissions, operational control counts none.
- <a id="g-pcaf"></a>**PCAF**: Partnership for Carbon Accounting Financials, the standard banks and investors use to estimate the emissions they finance (Scope 3, category 15). *Example:* a bank whose loan equals 10% of a company's total value (equity plus debt) counts 10% of that company's emissions.
- <a id="g-pkm"></a>**pkm (passenger-km)**: one passenger carried one kilometre; the unit of passenger transport. *Example:* two people on a 1,000 km flight = 2,000 pkm.
- <a id="g-ppa"></a>**PPA**: Power Purchase Agreement, a long-term contract to buy power from a specific plant. *Example:* a data-centre operator signs a 15-year contract for the whole output of a wind farm.
- <a id="g-process"></a>**Process emissions**: emissions from chemical reactions rather than fuel (cement calcination, iron-ore reduction). *Example:* at least 1.18 t CO₂ per tonne of iron from reducing iron ore with carbon.
- <a id="g-pue"></a>**PUE**: Power Usage Effectiveness: total data-centre energy ÷ IT energy. *Example:* 1,200 kWh total for 1,000 kWh of IT energy = PUE 1.2.
- <a id="g-rf"></a>**Radiative forcing (RF)**: extra warming from aircraft contrails and NOₓ at altitude; DESNZ offers flight factors with and without it. *Example:* twenty short-haul return trips to London: 4.68 t with RF, 2.77 t without (DESNZ 2026).
- <a id="g-residual"></a>**Residual mix**: the grid mix left after certified renewable power has been claimed; used for uncontracted market-based Scope 2. *Example:* Norway's residual mix is 430.93 g CO₂/kWh although its production mix is 5.69 g, because its hydro certificates are sold abroad.
- <a id="g-sbti"></a>**SBTi**: Science Based Targets initiative. It checks whether company climate targets match the Paris goal of 1.5 °C, and runs the Corporate Net-Zero Standard. *Example:* cutting Scope 1 and 2 by about 4.2% a year fits the near-term 1.5 °C pathway.
- <a id="g-scopes"></a>**Scope 1 / 2 / 3**: direct; purchased energy; everything else in the value chain (15 categories). *Example:* the bakery in 10.7: gas ovens Scope 1, electricity Scope 2, flour and packaging Scope 3.
- <a id="g-spend"></a>**Spend-based method**: emissions = money spent × kg CO₂e per currency unit for that sector. *Example:* $50,170 of laptops × 0.233 kg CO₂e/$ = 11.7 t (Open CEDA 2025, Germany).
- <a id="g-td"></a>**T&D losses**: transmission and distribution losses: electricity lost as heat in power lines and transformers between the plant and the user, usually a few per cent. Generating the lost power is Scope 3, category 3 for the user. *Example:* DESNZ publishes a separate T&D factor per kWh used, on top of the generation factor.
- <a id="g-tkm"></a>**Tonne-km**: one tonne of goods moved one kilometre; the unit of freight activity. *Example:* 14 t of goods carried 100 km = 1,400 tonne-km.
- <a id="g-transition-plan"></a>**Transition plan**: a company's plan for how it will cut emissions in line with its targets, with actions, investments and dates. ESRS E1 asks for one. *Example:* a cement maker plans to cut its clinker ratio to 60% by 2030 and add carbon capture at one plant by 2035.
- <a id="g-uba"></a>**UBA**: Umweltbundesamt, Germany's Federal Environment Agency. It publishes the German electricity mix, fuel factors and the TREMOD transport model. *Example:* German electricity 2025: 0.406 kg CO₂e/kWh including upstream chains.
- <a id="g-vcpu"></a>**vCPU**: a virtual processor that a cloud provider rents out, roughly one processor thread of a physical server. *Example:* 100 vCPUs running all year = 876,000 vCPU-hours.
- <a id="g-vsme"></a>**VSME**: a voluntary, simpler reporting standard for small and medium companies. Large CSRD companies may not demand more from suppliers with up to 1,000 employees than it covers (the value-chain cap). *Example:* a 40-person supplier answers its customer's climate questionnaire with its VSME report.
- <a id="g-wtt"></a>**Well-to-tank (WTT)**: emissions of extracting, refining and delivering a fuel before it is burned; Scope 3, category 3. *Example:* 0.611 kg CO₂e per litre of diesel, on top of the 2.584 kg burned in the engine.
- <a id="g-wue"></a>**WUE**: Water Usage Effectiveness: litres of water per kWh of IT energy in a data centre. *Example:* 0.5 L/kWh × 8,760,000 kWh = 4,380 m³ of water a year.
