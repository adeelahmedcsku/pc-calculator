"""GHG Calculator CLI — Typer application."""

import json
import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.table import Table

from ..engine.calculator import GHGCalculator
from ..engine.library_calc import FactorBlocked, FactorPolicy
from ..factors.gwp import get_gwp, list_gases
from ..factors.library import FactorLibrary, LibraryNotFoundError
from ..factors.registry import FactorRegistry
from ..models.activity import ActivityRecord
from ..models.enums import (
    FactorSource,
    FuelType,
    GWPAssessment,
    ReportingLine,
    Scope,
    Scope1Category,
    Scope3Category,
)
from ..units.converter import converter

app = typer.Typer(
    name="ghg",
    help="GHG Protocol emissions calculator",
    no_args_is_help=True,
)
console = Console()

library_app = typer.Typer(
    help="The factor library: every factor of the Emission Factor Explorer (about 2.9 million).",
    no_args_is_help=True,
)
app.add_typer(library_app, name="library")


def _open_library() -> FactorLibrary:
    try:
        return FactorLibrary()
    except LibraryNotFoundError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)


@app.command()
def calculate(
    scope: Annotated[int, typer.Option(help="Emission scope (1, 2, or 3)")] = 1,
    category: Annotated[Optional[str], typer.Option(help="Emission category")] = None,
    fuel: Annotated[Optional[str], typer.Option(help="Fuel type")] = None,
    quantity: Annotated[float, typer.Option(help="Activity quantity")] = 0,
    unit: Annotated[str, typer.Option(help="Unit of quantity")] = "therm",
    region: Annotated[Optional[str], typer.Option(help="Grid subregion or country")] = None,
    custom_factor: Annotated[Optional[float], typer.Option("--factor", help="Custom emission factor (kg CO2e/unit)")] = None,
    refrigerant: Annotated[Optional[str], typer.Option(help="Refrigerant type")] = None,
    factor_id: Annotated[Optional[str], typer.Option(
        "--factor-id", help="Use this factor-library factor (find ids with `ghg library search`)")] = None,
    co2_only: Annotated[str, typer.Option(help="CO2-only factors: warn or block (D-002)")] = "warn",
    use_with_care: Annotated[str, typer.Option(help="Factors marked 'use with care': warn or block (D-004)")] = "warn",
    basis_not_recorded: Annotated[str, typer.Option(help="Factors with no recorded gas basis: warn or block")] = "warn",
    gwp: Annotated[str, typer.Option(help="GWP assessment (ar5 or ar6)")] = "ar5",
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
):
    """Calculate GHG emissions for a single activity."""
    if quantity <= 0:
        console.print("[red]Error: --quantity must be positive[/red]")
        raise typer.Exit(1)

    scope_enum = {1: Scope.SCOPE_1, 2: Scope.SCOPE_2, 3: Scope.SCOPE_3}[scope]
    gwp_assessment = GWPAssessment(gwp)

    # Build activity record
    scope1_cat = None
    scope3_cat = None
    fuel_type = None
    grid_subregion = None

    if scope == 1 and category:
        try:
            scope1_cat = Scope1Category(category)
        except ValueError:
            console.print(f"[red]Unknown Scope 1 category: {category}[/red]")
            console.print(f"Valid: {[c.value for c in Scope1Category]}")
            raise typer.Exit(1)

    if scope == 3 and category:
        try:
            scope3_cat = Scope3Category(int(category))
        except (ValueError, KeyError):
            console.print(f"[red]Unknown Scope 3 category: {category}[/red]")
            raise typer.Exit(1)

    if fuel:
        try:
            fuel_type = FuelType(fuel)
        except ValueError:
            pass  # Will use as custom_fuel

    if scope == 2 and region:
        grid_subregion = region

    activity = ActivityRecord(
        scope=scope_enum,
        scope1_category=scope1_cat,
        scope3_category=scope3_cat,
        quantity=quantity,
        unit=unit,
        fuel_type=fuel_type,
        custom_fuel=fuel if fuel_type is None else None,
        grid_subregion=grid_subregion,
        country=region if scope != 2 else None,
        custom_factor=custom_factor,
        refrigerant_type=refrigerant,
        factor_id=factor_id,
    )

    try:
        policy = FactorPolicy(co2_only=co2_only, use_with_care=use_with_care, basis_not_recorded=basis_not_recorded)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)
    calc = GHGCalculator(gwp_assessment=gwp_assessment, policy=policy)
    try:
        results = calc.calculate_single(activity)
    except (FactorBlocked, LibraryNotFoundError, ValueError) as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)

    if json_output:
        out = [r.model_dump(mode="json") for r in results]
        console.print_json(json.dumps(out, default=str))
        return

    for result in results:
        table = Table(title="Emission Calculation Result")
        table.add_column("Field", style="cyan")
        table.add_column("Value", style="green")

        table.add_row("Scope", result.scope.value)
        if result.scope1_category:
            table.add_row("Category", result.scope1_category.value)
        if result.scope2_method:
            table.add_row("Method", result.scope2_method.value)
        if result.scope3_category:
            table.add_row("Category", f"{result.scope3_category.value} - {result.scope3_category.name}")

        table.add_row("Total CO2e (kg)", f"{result.total_co2e_kg:,.2f}")
        table.add_row("Total CO2e (tonnes)", f"{result.total_co2e_tonnes:,.4f}")

        if result.gas_breakdown:
            for gb in result.gas_breakdown:
                table.add_row(
                    f"  {gb.gas.value.upper()}",
                    f"{gb.mass_kg:,.4f} kg → {gb.co2e_kg:,.4f} kg CO2e (GWP={gb.gwp_used})",
                )

        if result.factor_id:
            table.add_row("Factor", f"{result.factor_id} ({result.factor_source})")
        if result.factor_name:
            table.add_row("Factor used", f"{result.factor_value:.6g} kg per {result.factor_unit} "
                          f"({result.factor_name}, {result.factor_region}, {result.factor_year})")
        if result.gas_basis:
            table.add_row("Gas basis", result.gas_basis)
        if result.reporting_line != ReportingLine.EMISSIONS:
            table.add_row("Reported as", f"[bold]{result.reporting_line.value}[/bold] (not part of the emissions total)")
        for w in result.warnings:
            table.add_row("[yellow]Warning[/yellow]", f"[yellow]{w}[/yellow]")
        if result.notes:
            table.add_row("Notes", "\n".join(result.notes))

        console.print(table)
        console.print()


@app.command()
def factors(
    search: Annotated[Optional[str], typer.Argument(help="Search query")] = None,
    source: Annotated[Optional[str], typer.Option(help="Filter by source")] = None,
    category: Annotated[Optional[str], typer.Option(help="Filter by category")] = None,
    limit: Annotated[int, typer.Option(help="Max results")] = 20,
):
    """Search emission factors database."""
    registry = FactorRegistry.load()

    source_enum = FactorSource(source) if source else None
    results = registry.search(
        query=search or "",
        source=source_enum,
        category=category,
        limit=limit,
    )

    if not results:
        console.print("[yellow]No factors found.[/yellow]")
        raise typer.Exit(0)

    table = Table(title=f"Emission Factors ({len(results)} results)")
    table.add_column("ID", style="cyan", max_width=30)
    table.add_column("Name", style="white", max_width=40)
    table.add_column("CO2", style="green", justify="right")
    table.add_column("CH4", style="green", justify="right")
    table.add_column("N2O", style="green", justify="right")
    table.add_column("Unit", style="yellow")
    table.add_column("Source", style="magenta")

    for f in results:
        co2e_str = f"{f.co2e_factor:.4f}" if f.co2e_factor is not None else ""
        table.add_row(
            f.id,
            f.name,
            f"{f.co2_factor:.4f}" if f.co2_factor else co2e_str,
            f"{f.ch4_factor:.6f}" if f.ch4_factor else "",
            f"{f.n2o_factor:.6f}" if f.n2o_factor else "",
            f.activity_unit,
            f.source.value,
        )

    console.print(table)
    console.print(f"\nTotal factors in registry: {registry.factor_count}")


@library_app.command("stats")
def library_stats(
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
):
    """How many factors the library holds, by type and by source."""
    lib = _open_library()
    st = lib.stats()
    if json_output:
        console.print_json(json.dumps(st))
        return
    console.print(f"[bold]{st['total']:,}[/bold] factors in {st['path']} (built {st['built_at']}): "
                  f"{st['published']:,} published + {st['price_year_conversions']:,} Open CEDA price-year conversions")
    table = Table(title="By type of factor")
    table.add_column("Type")
    table.add_column("Factors", justify="right")
    for k, v in st["by_type"].items():
        table.add_row(k, f"{v:,}")
    console.print(table)
    table = Table(title=f"Largest sources (of {len(st['by_source'])})")
    table.add_column("Source")
    table.add_column("Factors", justify="right")
    for k, v in list(st["by_source"].items())[:15]:
        table.add_row(k, f"{v:,}")
    console.print(table)


@library_app.command("search")
def library_search(
    query: Annotated[str, typer.Argument(help="Words that must appear in the category or activity")] = "",
    source: Annotated[Optional[str], typer.Option(help="Source id, or its start (e.g. exiobase, open_ceda_2025)")] = None,
    region: Annotated[Optional[str], typer.Option(help="Region name, ISO code (DE, DEU, US-CA) or prefix ending in *")] = None,
    year: Annotated[Optional[int], typer.Option(help="Year (for Open CEDA: any price year 2018-2025)")] = None,
    type: Annotated[Optional[str], typer.Option("--type", help="Activity-based, Life-cycle, Spend-based, Grid intensity, Intensity per value added (start is enough)")] = None,
    topic: Annotated[Optional[str], typer.Option(help="Topic, e.g. 'Fuels (combustion)', 'Freight transport'")] = None,
    nace: Annotated[Optional[str], typer.Option(help="NACE Rev. 2.1 section (C), division (23), group (23.5) or class (23.51), official list")] = None,
    nace_rev2: Annotated[Optional[str], typer.Option("--nace-rev2", help="NACE Rev. 2 division or section (until 2024)")] = None,
    unit: Annotated[Optional[str], typer.Option(help="Unit label, e.g. kWh, litres, 'EUR (basic price)'")] = None,
    gas_basis: Annotated[Optional[str], typer.Option(help="CO2e, 'CO2 only', ...")] = None,
    price_years: Annotated[bool, typer.Option(help="Also list every Open CEDA price-year conversion")] = False,
    limit: Annotated[int, typer.Option(help="Max results")] = 25,
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
):
    """Find factors in the library; use the id as factor_id in an activity record."""
    lib = _open_library()
    hits = lib.search(query, source=source, region=region, year=year, type=type, topic=topic, nace=nace,
                      nace_rev2=nace_rev2, unit=unit, gas_basis=gas_basis, price_years=price_years, limit=limit)
    if json_output:
        console.print_json(json.dumps([h.model_dump(exclude={"detail"}) for h in hits], default=str))
        return
    if not hits:
        console.print("[yellow]No factors found.[/yellow]")
        if nace and "." in nace:
            console.print(f"No factor is linked to NACE {nace}; try its division: --nace {nace.partition('.')[0]}")
        raise typer.Exit(0)
    table = Table(title=f"Factor library ({len(hits)} shown)")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("NACE", no_wrap=True)
    table.add_column("Activity", max_width=48)
    table.add_column("Region", max_width=18)
    table.add_column("Year", justify="right")
    table.add_column("kg per unit", justify="right", style="green")
    table.add_column("Unit", style="yellow", max_width=22)
    table.add_column("Basis", max_width=10)
    table.add_column("Flags", max_width=14)
    for h in hits:
        flags = ", ".join(x for x in (h.negative and f"negative: {h.negative}", h.use_with_care and "use with care") if x)
        table.add_row(h.id, (" ".join(h.nace_classes[:2]) + (" ..." if len(h.nace_classes) > 2 else "")) or
                      f"{h.nace_section or ''}{h.nace or '-'}", h.activity, h.region, str(h.year or ""),
                      f"{h.value:.6g}", h.unit, h.gas_basis or "?", flags)
    console.print(table)


@library_app.command("nace")
def library_nace(
    code: Annotated[str, typer.Argument(help="NACE code: section (C), division (23 or C23), group (23.5) or class (23.51)")],
    rev2: Annotated[bool, typer.Option("--rev2", help="Look it up in NACE Rev. 2 instead of Rev. 2.1")] = False,
    lang: Annotated[str, typer.Option(help="Language of the title (en, de, fr, ...: 24 EU languages)")] = "en",
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
):
    """A heading of the official NACE list (Eurostat): titles, explanatory notes and correspondence."""
    lib = _open_library()
    h = lib.nace_heading(code, "2" if rev2 else "2.1")
    if h is None:
        console.print(f"[red]No NACE {'Rev. 2' if rev2 else 'Rev. 2.1'} heading {code!r}[/red]")
        raise typer.Exit(1)
    if json_output:
        console.print_json(json.dumps(h, ensure_ascii=False))
        return
    title = h["titles"].get(lang.lower()) or h["title"]
    console.print(f"[bold]NACE Rev. {h['rev']} {h['code']}[/bold] ({h['level']}): {title}")
    if h.get("parent"):
        console.print(f"  part of {h['parent']}")
    if "factors" in h:
        console.print(f"  {h['factors']:,} factors in the library")
    for k in ("includes", "includes_also", "excludes", "implementation_rule"):
        if h["notes"].get(k):
            console.print(f"\n[cyan]{k.replace('_', ' ').capitalize()}[/cyan]\n{h['notes'][k]}")
    if h["children"]:
        console.print("\n[cyan]Contains[/cyan]")
        for c in h["children"]:
            console.print(f"  {c['code']}  {c['title']}")
    links = [c for c in h["correspondence"] if c.get("rev2_code") and c.get("rev21_code")]
    if links:
        console.print("\n[cyan]Correspondence (Eurostat)[/cyan]")
        for c in links:
            console.print(f"  Rev. 2 {c['rev2_code']} -> Rev. 2.1 {c['rev21_code']}  ({c.get('correspondence') or ''})")


@library_app.command("show")
def library_show(
    factor_id: Annotated[str, typer.Argument(help="Factor id (Open CEDA price years: <id>@2021)")],
    json_output: Annotated[bool, typer.Option("--json", help="Output as JSON")] = False,
):
    """Everything about one factor: value, unit, gases, notes, source and licence."""
    lib = _open_library()
    f = lib.get(factor_id)
    if f is None:
        console.print(f"[red]No factor {factor_id!r}[/red]")
        raise typer.Exit(1)
    if json_output:
        console.print_json(json.dumps(f.model_dump(), default=str))
        return
    table = Table(title=f.id, show_header=False)
    table.add_column("Field", style="cyan")
    table.add_column("Value")
    for k, v in f.model_dump(exclude={"detail", "id"}).items():
        if v not in (None, "", {}):
            table.add_row(k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))
    if f.source_place:  # file, sheet and row in words, to find the value in the published file (D-008)
        table.add_row("read_from", f.source_place)
    for k, v in f.detail.items():
        table.add_row(f"[dim]{k}[/dim]", str(v))
    console.print(table)


@library_app.command("export-csv")
def library_export_csv(
    out: Annotated[Path, typer.Option(help="Output folder")] = Path("data/factor_csv"),
):
    """Write every factor as CSV files, grouped by type of factor and topic."""
    from ..factors.library_export import export_csv

    lib = _open_library()
    summary = export_csv(lib, out, log=lambda m: console.print(m))
    console.print(f"[green]{summary['factors']:,} factors in {summary['files']} files, "
                  f"{summary['bytes'] / 1e6:,.0f} MB, in {out}[/green]")


@app.command(name="gwp")
def gwp_cmd(
    gas: Annotated[Optional[str], typer.Argument(help="Gas name (e.g., ch4, hfc-134a)")] = None,
    assessment: Annotated[str, typer.Option(help="AR5 or AR6")] = "ar5",
):
    """Look up Global Warming Potential values."""
    gwp_assessment = GWPAssessment(assessment.lower())

    if gas:
        try:
            value = get_gwp(gas, gwp_assessment)
            console.print(f"GWP of [cyan]{gas}[/cyan] ({gwp_assessment.value}): [green]{value:,.0f}[/green]")
        except KeyError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1)
    else:
        gases = list_gases(gwp_assessment)
        table = Table(title=f"GWP Values ({gwp_assessment.value})")
        table.add_column("Gas", style="cyan")
        table.add_column("100-yr GWP", style="green", justify="right")
        for g in gases:
            table.add_row(g, f"{get_gwp(g, gwp_assessment):,.0f}")
        console.print(table)


@app.command()
def convert(
    value: Annotated[float, typer.Argument(help="Value to convert")],
    from_unit: Annotated[str, typer.Argument(help="Source unit")],
    to_unit: Annotated[str, typer.Argument(help="Target unit")],
):
    """Convert between units."""
    try:
        result = converter.convert(value, from_unit, to_unit)
        console.print(f"{value} {from_unit} = [green]{result:,.6g}[/green] {to_unit}")
    except Exception as e:
        console.print(f"[red]Conversion error: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def validate(
    file: Annotated[Path, typer.Argument(help="JSON file with activity records")],
):
    """Validate a JSON file of activity records."""
    if not file.exists():
        console.print(f"[red]File not found: {file}[/red]")
        raise typer.Exit(1)

    with open(file, encoding="utf-8") as f:
        data = json.load(f)

    records = data if isinstance(data, list) else [data]
    errors = []
    valid = 0

    for i, record in enumerate(records):
        try:
            ActivityRecord(**record)
            valid += 1
        except Exception as e:
            errors.append((i, str(e)))

    console.print(f"[green]{valid} valid records[/green]")
    if errors:
        console.print(f"[red]{len(errors)} invalid records:[/red]")
        for idx, err in errors:
            console.print(f"  Record {idx}: {err}")
        raise typer.Exit(1)


@app.command()
def report(
    file: Annotated[Path, typer.Argument(help="JSON file with activity records")],
    output: Annotated[Path, typer.Option(help="Output file path")] = Path("report.html"),
    title: Annotated[str, typer.Option(help="Report title")] = "GHG Emissions Report",
    format: Annotated[str, typer.Option(help="Report format: ghg_protocol, cdp, gri_305")] = "ghg_protocol",
):
    """Generate an emissions report from activity data."""
    if not file.exists():
        console.print(f"[red]File not found: {file}[/red]")
        raise typer.Exit(1)

    with open(file, encoding="utf-8") as f:
        data = json.load(f)

    records = data if isinstance(data, list) else [data]
    activities = [ActivityRecord(**r) for r in records]

    calc = GHGCalculator()
    inventory = calc.calculate_inventory(activities, name=title)

    # Import here to avoid circular imports and heavy deps at startup
    from ..reporting.generator import ReportGenerator
    from ..models.report import ReportConfig, ReportFormat

    config = ReportConfig(
        title=title,
        format=ReportFormat(format),
    )

    generator = ReportGenerator()
    generator.generate(inventory, config, output, activities=activities)
    console.print(f"[green]Report generated: {output}[/green]")


if __name__ == "__main__":
    app()
