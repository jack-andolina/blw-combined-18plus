#!/usr/bin/env python3
"""
Validate value labels for mapped survey columns.

This script validates that matched variables have consistent value labels between
the raw data and the database, and creates value label entries for new variables.

Usage:
    python scripts/validate_value_labels.py <path_to_survey_json>
    python scripts/validate_value_labels.py --wave 18 --population experts

Example:
    python scripts/validate_value_labels.py mappings/w18_experts/survey.json
"""

import argparse
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import pyreadstat
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box
from psycopg2.extras import RealDictCursor
from db_utils import get_db_connection


console = Console()


def execute_query_with_connection(conn, query: str, params: tuple = None) -> List[Dict]:
    """
    Execute a query using an existing connection.
    
    Args:
        conn: psycopg2 connection object
        query: SQL query string
        params: Optional tuple of query parameters
        
    Returns:
        List of dictionaries, one per row
    """
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(query, params)
        results = cur.fetchall()
        return [dict(row) for row in results]


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Validate value labels for mapped survey columns."
    )
    
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "survey_json",
        nargs="?",
        help="Path to survey.json file (e.g., mappings/w18_experts/survey.json)"
    )
    group.add_argument(
        "--wave",
        type=int,
        help="Wave number (use with --population)"
    )
    
    parser.add_argument(
        "--population",
        choices=["experts", "public"],
        help="Population type (use with --wave)"
    )
    
    args = parser.parse_args()
    
    # Validate that wave and population are both provided if either is provided
    if args.wave is not None and args.population is None:
        parser.error("--wave requires --population")
    if args.population is not None and args.wave is None:
        parser.error("--population requires --wave")
    
    # Construct path from wave and population if provided
    if args.wave is not None:
        args.survey_json = f"mappings/w{args.wave}_{args.population}/survey.json"
    
    return args


def load_survey_json(filepath: str) -> Dict:
    """Load survey.json file."""
    console.print(f"\n[bold]Loading survey mapping:[/bold] {filepath}")
    
    if not os.path.exists(filepath):
        console.print(f"[red]Error: File not found: {filepath}[/red]")
        raise FileNotFoundError(filepath)
    
    with open(filepath, 'r') as f:
        data = json.load(f)
    
    console.print(f"  Wave: {data['wave']}, Population: {data['population']}")
    console.print(f"  Raw data: {data['path_to_raw_data']}")
    console.print(f"  Columns: {len(data['column_map'])}")
    
    return data


def load_raw_data_value_labels(filepath: str) -> Dict[str, Dict[Any, str]]:
    """
    Load value labels from raw data file metadata.
    
    Returns:
        Dict mapping column names to their value label dicts {value: label, ...}
    """
    console.print(f"\n[bold]Loading value labels from raw data:[/bold] {filepath}")
    
    if not os.path.exists(filepath):
        console.print(f"[red]Error: File not found: {filepath}[/red]")
        raise FileNotFoundError(filepath)
    
    file_ext = os.path.splitext(filepath)[1].lower()
    
    try:
        if file_ext == '.sav':
            df, meta = pyreadstat.read_sav(filepath, metadataonly=True)
        elif file_ext == '.dta':
            df, meta = pyreadstat.read_dta(filepath, metadataonly=True)
        else:
            raise ValueError(f"Unsupported file format: {file_ext}")
        
        # Get value label information
        # For SPSS/Stata files, meta.variable_value_labels maps variable names
        # directly to their {value: label} dicts
        
        value_labels = {}
        
        if hasattr(meta, 'variable_value_labels'):
            # variable_value_labels directly contains the value->label mappings
            value_labels = dict(meta.variable_value_labels)
        
        console.print(f"  Found value labels for {len(value_labels)} columns")
        return value_labels
        
    except Exception as e:
        console.print(f"[red]Error reading file: {e}[/red]")
        raise


def get_db_value_labels(variable_name: str, conn) -> Optional[Dict[Any, str]]:
    """
    Get value labels for a variable from the database.
    
    Returns:
        Dict mapping values to labels, or None if no labels exist
    """
    query = """
        SELECT value, label
        FROM variables_values_labels
        WHERE variable_name = %s
        ORDER BY value;
    """
    
    results = execute_query_with_connection(conn, query, (variable_name,))
    
    if not results:
        return None
    
    # Build dict from results
    return {row['value']: row['label'] for row in results}


def compare_value_labels(
    db_labels: Optional[Dict[Any, str]],
    raw_labels: Optional[Dict[Any, str]]
) -> Tuple[bool, List[str]]:
    """
    Compare value labels from DB and raw data.
    
    Returns:
        Tuple of (matches: bool, differences: List[str])
    """
    differences = []
    
    # Case 1: Both None - OK
    if db_labels is None and raw_labels is None:
        return True, []
    
    # Case 2: One is None, other is not - MISMATCH
    if db_labels is None and raw_labels is not None:
        differences.append("DB has no value labels, but raw data has labels")
        return False, differences
    
    if db_labels is not None and raw_labels is None:
        differences.append("DB has value labels, but raw data has none")
        return False, differences
    
    # Case 3: Both exist - compare strictly
    db_values = set(db_labels.keys())
    raw_values = set(raw_labels.keys())
    
    # Check for values only in one source
    only_in_db = db_values - raw_values
    only_in_raw = raw_values - db_values
    
    if only_in_db:
        differences.append(f"Values only in DB: {sorted(only_in_db)}")
    
    if only_in_raw:
        differences.append(f"Values only in raw data: {sorted(only_in_raw)}")
    
    # Check for label differences on shared values
    common_values = db_values & raw_values
    for value in sorted(common_values):
        if db_labels[value] != raw_labels[value]:
            differences.append(
                f"Value {value}: DB='{db_labels[value]}' vs Raw='{raw_labels[value]}'"
            )
    
    matches = len(differences) == 0
    return matches, differences


def create_side_by_side_table(
    db_labels: Optional[Dict[Any, str]],
    raw_labels: Optional[Dict[Any, str]],
    column_name: str
) -> Table:
    """Create a rich table showing side-by-side comparison of value labels."""
    table = Table(
        title=f"Value Label Comparison: {column_name}",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan"
    )
    
    table.add_column("Value", style="yellow", width=15)
    table.add_column("Database Label", style="green", width=35)
    table.add_column("Raw Data Label", style="blue", width=35)
    table.add_column("Match", justify="center", width=8)
    
    # Get all unique values from both sources
    all_values = set()
    if db_labels:
        all_values.update(db_labels.keys())
    if raw_labels:
        all_values.update(raw_labels.keys())
    
    if not all_values:
        table.add_row("—", "No value labels", "No value labels", "✓")
        return table
    
    # Add rows for each value
    for value in sorted(all_values):
        db_label = db_labels.get(value, "—") if db_labels else "—"
        raw_label = raw_labels.get(value, "—") if raw_labels else "—"
        
        match = "✓" if db_label == raw_label and db_label != "—" else "✗"
        match_style = "green" if match == "✓" else "red"
        
        table.add_row(
            str(value),
            db_label,
            raw_label,
            f"[{match_style}]{match}[/{match_style}]"
        )
    
    return table


def validate_matched_variables(
    column_map: List[Dict],
    raw_value_labels: Dict[str, Dict[Any, str]],
    conn
) -> Tuple[List[Dict], List[Dict]]:
    """
    Validate matched variables against database.
    
    Returns:
        Tuple of (valid_matches, mismatches)
    """
    console.print("\n[bold cyan]Validating Matched Variables[/bold cyan]")
    console.print("=" * 80)
    
    valid_matches = []
    mismatches = []
    
    for column in column_map:
        matched_var = column.get('matched_variable')
        if not matched_var:
            continue
        
        column_name = column['column_name']
        
        # Get labels from both sources
        db_labels = get_db_value_labels(matched_var, conn)
        raw_labels = raw_value_labels.get(column_name)
        
        # Compare
        matches, differences = compare_value_labels(db_labels, raw_labels)
        
        if matches:
            valid_matches.append({
                'column_name': column_name,
                'variable_name': matched_var,
                'has_labels': db_labels is not None
            })
            console.print(f"  ✓ [green]{column_name}[/green] → {matched_var}")
        else:
            mismatch_info = {
                'column_name': column_name,
                'variable_name': matched_var,
                'db_labels': db_labels,
                'raw_labels': raw_labels,
                'differences': differences
            }
            mismatches.append(mismatch_info)
            
            console.print(f"  ✗ [red]{column_name}[/red] → {matched_var}")
            for diff in differences:
                console.print(f"      {diff}")
    
    console.print(f"\n  Summary: {len(valid_matches)} valid, {len(mismatches)} mismatches")
    
    return valid_matches, mismatches


def process_new_variables(
    column_map: List[Dict],
    raw_value_labels: Dict[str, Dict[Any, str]],
    mapping_dir: Path
) -> Tuple[List[Dict], List[str]]:
    """
    Process new variables and create value label entries.
    
    Returns:
        Tuple of (new_variable_labels, warnings)
    """
    console.print("\n[bold cyan]Processing New Variables[/bold cyan]")
    console.print("=" * 80)
    
    new_variable_labels = []
    warnings = []
    
    for column in column_map:
        new_var = column.get('new_variable')
        if not new_var:
            continue
        
        column_name = column['column_name']
        raw_labels = raw_value_labels.get(column_name)
        
        if raw_labels:
            # Create entry for new_variables_values_labels.json
            label_entry = {
                'variable_name': new_var,
                'value_labels': [
                    {'value': value, 'label': label}
                    for value, label in sorted(raw_labels.items())
                ]
            }
            new_variable_labels.append(label_entry)
            console.print(f"  ✓ [green]{column_name}[/green] → {new_var} ({len(raw_labels)} labels)")
        else:
            console.print(f"  ℹ [yellow]{column_name}[/yellow] → {new_var} (no value labels)")
            warnings.append(f"{new_var} ({column_name}) has no value labels in raw data")
    
    # Load existing new_variables_values_labels.json
    labels_file = mapping_dir / "new_variables_values_labels.json"
    existing_labels = []
    if labels_file.exists():
        with open(labels_file, 'r') as f:
            existing_labels = json.load(f)
    
    # Get existing variable names to avoid duplicates
    existing_vars = {entry['variable_name'] for entry in existing_labels}
    
    # Append only new entries
    added_count = 0
    for entry in new_variable_labels:
        if entry['variable_name'] not in existing_vars:
            existing_labels.append(entry)
            added_count += 1
    
    # Write back
    with open(labels_file, 'w') as f:
        json.dump(existing_labels, f, indent=2)
    
    console.print(f"\n  Summary: {added_count} new entries added to new_variables_values_labels.json")
    
    return new_variable_labels, warnings


def display_final_report(
    valid_matches: List[Dict],
    mismatches: List[Dict],
    new_variable_labels: List[Dict],
    warnings: List[str]
):
    """Display final summary report."""
    console.print("\n")
    console.print("=" * 80)
    console.print("[bold]VALIDATION REPORT[/bold]")
    console.print("=" * 80)
    
    # Summary statistics
    summary_table = Table(box=box.SIMPLE, show_header=False)
    summary_table.add_column("Metric", style="cyan")
    summary_table.add_column("Count", style="bold", justify="right")
    
    summary_table.add_row("Matched variables validated", str(len(valid_matches)))
    summary_table.add_row("Mismatches requiring attention", str(len(mismatches)))
    summary_table.add_row("New variables with labels", str(len(new_variable_labels)))
    summary_table.add_row("Warnings", str(len(warnings)))
    
    console.print(summary_table)
    
    # Show mismatches in detail
    if mismatches:
        console.print("\n[bold red]MISMATCHES REQUIRING ATTENTION:[/bold red]")
        console.print("These variables need recode scripts or manual review.\n")
        
        for mismatch in mismatches:
            table = create_side_by_side_table(
                mismatch['db_labels'],
                mismatch['raw_labels'],
                f"{mismatch['column_name']} → {mismatch['variable_name']}"
            )
            console.print(table)
            console.print()
    
    # Show warnings
    if warnings:
        console.print("\n[bold yellow]WARNINGS:[/bold yellow]")
        for warning in warnings:
            console.print(f"  • {warning}")
    
    # Final status
    console.print("\n")
    if mismatches:
        console.print(Panel(
            "[bold red]ACTION REQUIRED:[/bold red] Review mismatches above and create recode scripts as needed.",
            border_style="red"
        ))
    else:
        console.print(Panel(
            "[bold green]✓ All validations passed![/bold green] No mismatches found.",
            border_style="green"
        ))


def main():
    args = parse_arguments()
    
    try:
        # Load survey.json
        survey_data = load_survey_json(args.survey_json)
        mapping_dir = Path(args.survey_json).parent
        
        # Load raw data value labels
        raw_value_labels = load_raw_data_value_labels(survey_data['path_to_raw_data'])
        
        # Connect to database
        console.print("\n[bold]Connecting to database...[/bold]")
        conn = get_db_connection()
        console.print("  ✓ Connected")
        
        try:
            # Validate matched variables
            valid_matches, mismatches = validate_matched_variables(
                survey_data['column_map'],
                raw_value_labels,
                conn
            )
            
            # Process new variables
            new_variable_labels, warnings = process_new_variables(
                survey_data['column_map'],
                raw_value_labels,
                mapping_dir
            )
            
            # Display final report
            display_final_report(valid_matches, mismatches, new_variable_labels, warnings)
            
        finally:
            conn.close()
            console.print("\n[dim]Database connection closed[/dim]")
        
        return 0 if not mismatches else 1
        
    except Exception as e:
        console.print(f"\n[red bold]Error:[/red bold] {e}")
        import traceback
        console.print(traceback.format_exc())
        return 1


if __name__ == "__main__":
    exit(main())
