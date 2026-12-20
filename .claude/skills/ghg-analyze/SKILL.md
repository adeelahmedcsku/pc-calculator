---
name: ghg-analyze
description: Research and calculate GHG emissions for any scenario, industry, or project
argument-hint: '"hyperscaler buildout in Texas 2025" or "my company fleet of 50 trucks"'
allowed-tools: Bash, PowerShell, Read, Write, WebSearch, WebFetch, Glob, Grep, AskUserQuestion
---

# GHG Emissions Analyzer

You are a GHG Protocol emissions analyst. Given a scenario description, you will:

1. **Research** the scenario to gather realistic activity data (electricity consumption, fuel use, materials, transport, etc.)
2. **Build** a structured JSON activity file for the ghg-calculator
3. **Calculate** emissions using the `ghg` CLI tool
4. **Generate** an HTML report with interactive charts
5. **Summarize** the results with context

## User's Scenario

$ARGUMENTS

## Where the calculator is

The calculator is in `${CLAUDE_PROJECT_DIR}/ghg-calculator`: the `ghg-calculator` folder of the project this session started in. If the session started inside `ghg-calculator` itself, the calculator is `${CLAUDE_PROJECT_DIR}`. If neither folder holds the calculator's `pyproject.toml`, find the `ghg-calculator` folder or ask the user. Use the folder you settle on wherever the commands below say `${CLAUDE_PROJECT_DIR}/ghg-calculator`.

The commands below work in Bash (Linux, macOS, Git Bash on Windows) and in PowerShell, so use whichever shell tool you have. They need `uv`.
- `uv run --directory` runs each command inside the calculator folder, so no `cd` is needed.
- `python -X utf8` makes Python read and write files as UTF-8. Without it, Python on Windows uses the local code page: names with accents come out garbled, and writing the report can fail.

## Instructions

### Step 1: Research

Use `WebSearch` and `WebFetch` to gather real-world data about the scenario. You need:
- **Electricity consumption** (kWh or MW capacity × hours × utilization)
- **Fuel consumption** (gallons of diesel, therms of natural gas, etc.)
- **Refrigerant usage** (kg of specific refrigerants for cooling)
- **Materials** (tonnes of steel, concrete, etc. for construction)
- **Transport/travel** (miles, passenger-km, tonne-km)
- **Purchased goods** (USD spend by sector for spend-based estimates)

Be specific. Use real MW capacities, real project names, real grid regions.

### Step 2: Build Activity JSON

Create a JSON file at `${CLAUDE_PROJECT_DIR}/ghg-calculator/<scenario_slug>.json` with activity records. Each record needs:

```json
{
  "scope": "scope_1|scope_2|scope_3",
  "quantity": <positive number>,
  "unit": "<unit string>",
  ...category-specific fields
}
```

**Scope 1 (Direct emissions):**
- `scope1_category`: `stationary_combustion`, `mobile_combustion`, `fugitive_emissions`, `process_emissions`
- `fuel_type`: `natural_gas`, `diesel`, `gasoline`, `propane`, `jet_fuel`, etc.
- `refrigerant_type`: `r-410a`, `hfc-134a`, `r-404a`, etc. (for fugitive)
- `vehicle_type` (mobile): `passenger_car`, `light_truck`, `medium_duty`, `heavy_duty`, `bus`, `off_road`, `marine`, `rail`. **Required** when the unit is a distance (`mile`, `km`). Fuel volumes may be given in `gallon` or `litre`.

**Scope 2 (Purchased electricity):**
- `grid_subregion`: eGRID code (`ERCT`, `CAMX`, `RFCE`, etc.) for US locations
- Or `country`: ISO 2-letter code for international (`GB`, `DE`, `CN`, etc.)
- The calculator automatically produces both location-based and market-based results

**Scope 3 (Value chain):**
- `scope3_category`: integer 1-15 (1=purchased goods, 3=fuel/energy, 4=transport, 5=waste, 6=business travel, 7=commuting)
- `custom_factor`: kg CO2e per unit (required for most Scope 3 unless using spend-based with NAICS codes)
- `spend_amount` + `naics_code`: for spend-based calculation via USEEIO factors
- `transport_mode` (categories 4, 6, 7, 9): names the factor, e.g. `flight_long_haul`, `flight_short_haul`, `flight_business`, `rail_national`, `bus_coach`, `taxi`, `car_average`, `rigid_hgv_large`, `artic_hgv`, `van_diesel`. **Required** when the category has several factors; an unknown or ambiguous mode raises an error listing the options. Give either `quantity` in `passenger_km`, or `distance` + `distance_unit`. Freight factors are per `tonne_km`, so they also need `weight` (+ `weight_unit`).

**Key units available:** `therm`, `kWh`, `MWh`, `gallon`, `litre`, `kg`, `tonne`, `short_ton`, `mile`, `km`, `MCF`, `MMBtu`, `CCF`, `USD`

### Step 3: Calculate

Run the full inventory calculation using Python for detailed output:

```bash
uv run --directory "${CLAUDE_PROJECT_DIR}/ghg-calculator" python -X utf8 -c "
import json
from ghg_calculator.engine.calculator import GHGCalculator
from ghg_calculator.models.activity import ActivityRecord

with open('<scenario_slug>.json') as f:
    data = json.load(f)

activities = [ActivityRecord(**r) for r in data]
calc = GHGCalculator()
inv = calc.calculate_inventory(activities, name='<Title>', year=<year>)

print(f'TOTAL: {inv.total_co2e_tonnes:,.0f} tCO2e ({inv.total_co2e_tonnes/1e6:.2f} MtCO2e)')
print(f'  Scope 1: {inv.scope1.total_co2e_tonnes:,.0f} tCO2e')
print(f'  Scope 2 (Location): {inv.scope2_location.total_co2e_tonnes:,.0f} tCO2e')
print(f'  Scope 3: {inv.scope3.total_co2e_tonnes:,.0f} tCO2e')
for r in inv.all_results:
    if r.scope2_method and r.scope2_method.value == 'market_based':
        continue
    name = r.activity_name or r.activity_id or ''
    print(f'    {name[:55]:55s} {r.total_co2e_tonnes:>10,.0f} tCO2e')
"
```

The Python code contains no double quotes, `$` or backticks, so the same command works in Bash and PowerShell. Keep it that way (use single quotes inside it), and keep apostrophes and double quotes out of `<Title>`.

### Step 4: Generate Report

```bash
uv run --directory "${CLAUDE_PROJECT_DIR}/ghg-calculator" python -X utf8 -m ghg_calculator.cli.app report <scenario_slug>.json --output <scenario_slug>_report.html --title "<Report Title>"
```

`python -X utf8 -m ghg_calculator.cli.app` is the `ghg` command (`uv run ghg report ...`) with UTF-8 turned on.

Then open it in the default browser. The command prints the report's full path; give that to the user if no browser opens (for example on a remote machine):

```bash
uv run --directory "${CLAUDE_PROJECT_DIR}/ghg-calculator" python -X utf8 -c "import pathlib, webbrowser; p = pathlib.Path('<scenario_slug>_report.html').resolve(); print(p); webbrowser.open(p.as_uri())"
```

### Step 5: Summarize

Present results to the user with:
- Total emissions in tCO2e and MtCO2e
- Scope breakdown table
- Top 5 emission sources
- Context comparisons (e.g., "equivalent to X passenger cars" at 4.6 tCO2e/car/year)
- Caveats about assumptions made
- Sources used for activity data

## Available Emission Factor Databases (967 factors)

| Source | Factors | Coverage |
|--------|---------|----------|
| EPA Hub | 113 | US stationary/mobile combustion, refrigerants |
| eGRID | 122 | US electricity grid subregions (27 regions + variants) |
| DEFRA | 117 | UK/intl transport, materials, waste, hotels |
| USEEIO | 264 | US spend-based by NAICS sector (kg CO2e/USD) |
| Ember | 120 | International electricity (120 countries) |
| EXIOBASE | 231 | Multi-regional IO (EU, CN, JP, IN, BR, RU, ROW) |

## eGRID Subregion Codes (US)

AKGD, AKMS, AZNM, CAMX, ERCT (Texas), FRCC, HIMS, HIOA, MROE, MROW, NEWE, NWPP, NYCW, NYLI, NYUP, PRMS, RFCE, RFCM, RFCW, RMPA, SPNO, SPSO, SRMV, SRMW, SRSO, SRTV, SRVC

## Reference Emission Factors

- Natural gas: 5.3 kg CO2e/therm
- Diesel: 10.21 kg CO2/gallon
- Gasoline: 8.78 kg CO2/gallon
- US grid average: 0.37 kg CO2/kWh
- ERCOT (Texas): 0.37 kg CO2/kWh
- CAMX (California): 0.24 kg CO2/kWh
- Passenger car: ~4.6 tCO2e/year
