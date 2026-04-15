#!/usr/bin/env python3
"""
Rollback variables and batteries insertions from wave-population mappings.

This script undoes all changes made by update_variables_batteries.py by deleting
batteries and variables that were added based on the mappings in the mappings/
directory. It includes safety checks to prevent deletion if Pass 2 data exists.

Usage:
    python scripts/rollback_variables_batteries.py [--mappings-dir DIR]

The script will:
1. Discover all wave-populations from raw-data/
2. Validate mappings directory structure
3. Build deletion plan from all mapping JSON files
4. Validate deletion targets exist and check for dependencies
5. Execute deletions in single atomic transaction
6. Report summary of changes

Exits with error code 1 if any validation fails or if Pass 2 data is detected.
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Add scripts directory to path to import db_utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db_utils import get_db_connection, execute_query, execute_transaction
from rich.console import Console
from rich.table import Table

console = Console()

# Import functions from update script
from update_variables_batteries import (
    discover_raw_data_files,
    discover_mapping_directories,
    validate_mapping_ordering,
    load_mapping_json
)


def build_deletion_plan(mapping_wave_pops, mappings_dir='mappings'):
    """
    Build list of all variables and batteries to delete from mappings.
    
    Args:
        mapping_wave_pops: List of (wave, population) tuples
        mappings_dir: Path to mappings directory (default: 'mappings')
        
    Returns:
        dict: {'variables': set(), 'batteries': set()}
    """
    variables_to_delete = set()
    batteries_to_delete = set()
    
    for wave, population in mapping_wave_pops:
        mapping_name = f"w{wave}_{population}"
        mapping_dir = Path(mappings_dir) / mapping_name
        
        try:
            data = load_mapping_json(mapping_dir)
            
            # Collect variable names
            for var in data['new_variables']:
                if 'variable_name' in var:
                    variables_to_delete.add(var['variable_name'])
            
            # Collect battery names
            for bat in data['new_batteries']:
                if 'battery_name' in bat:
                    batteries_to_delete.add(bat['battery_name'])
        
        except Exception as e:
            console.print(f"[red]Error reading mapping {mapping_name}: {e}[/red]")
            sys.exit(1)
    
    return {
        'variables': variables_to_delete,
        'batteries': batteries_to_delete
    }


def validate_deletion_targets_exist(variables, batteries):
    """
    Verify that all deletion targets actually exist in the database.
    
    Args:
        variables: Set of variable names to delete
        batteries: Set of battery names to delete
        
    Returns:
        dict: {'missing_variables': list, 'missing_batteries': list}
    """
    missing = {
        'variables': [],
        'batteries': []
    }
    
    # Check variables
    if variables:
        placeholders = ','.join(['%s'] * len(variables))
        query = f"SELECT variable_name FROM variables WHERE variable_name IN ({placeholders})"
        results = execute_query(query, tuple(variables))
        existing = {row['variable_name'] for row in results}
        missing['variables'] = [v for v in variables if v not in existing]
    
    # Check batteries
    if batteries:
        placeholders = ','.join(['%s'] * len(batteries))
        query = f"SELECT battery_name FROM batteries WHERE battery_name IN ({placeholders})"
        results = execute_query(query, tuple(batteries))
        existing = {row['battery_name'] for row in results}
        missing['batteries'] = [b for b in batteries if b not in existing]
    
    return missing


def check_pass2_dependencies(variables):
    """
    Check if any variables to delete are referenced in Pass 2 tables.
    
    This is a safety check to prevent deleting variables that are already
    being used in variable_name_map or responses tables.
    
    Args:
        variables: Set of variable names to check
        
    Returns:
        dict: {'variable_name_map': list, 'responses': list} of variables found
    """
    if not variables:
        return {'variable_name_map': [], 'responses': []}
    
    dependencies = {
        'variable_name_map': [],
        'responses': []
    }
    
    placeholders = ','.join(['%s'] * len(variables))
    
    # Check variable_name_map
    query = f"""
        SELECT DISTINCT variable_name 
        FROM variable_name_map 
        WHERE variable_name IN ({placeholders})
    """
    results = execute_query(query, tuple(variables))
    dependencies['variable_name_map'] = [row['variable_name'] for row in results]
    
    # Check responses
    query = f"""
        SELECT DISTINCT variable_name 
        FROM responses 
        WHERE variable_name IN ({placeholders})
    """
    results = execute_query(query, tuple(variables))
    dependencies['responses'] = [row['variable_name'] for row in results]
    
    return dependencies


def check_battery_dependencies(batteries, variables_to_delete):
    """
    Check if batteries to delete are only referenced by variables being deleted.
    
    Args:
        batteries: Set of battery names to delete
        variables_to_delete: Set of variable names being deleted
        
    Returns:
        dict: Battery names mapped to list of non-deletable variables referencing them
    """
    if not batteries:
        return {}
    
    placeholders = ','.join(['%s'] * len(batteries))
    query = f"""
        SELECT battery_name, variable_name
        FROM variables
        WHERE battery_name IN ({placeholders})
    """
    results = execute_query(query, tuple(batteries))
    
    # Group by battery
    battery_refs = {}
    for row in results:
        battery = row['battery_name']
        variable = row['variable_name']
        
        # Only count as dependency if variable is NOT being deleted
        if variable not in variables_to_delete:
            if battery not in battery_refs:
                battery_refs[battery] = []
            battery_refs[battery].append(variable)
    
    return battery_refs


def execute_deletions(variables, batteries):
    """
    Delete variables and batteries in atomic transaction.
    
    Args:
        variables: Set of variable names to delete
        batteries: Set of battery names to delete
        
    Returns:
        dict: Statistics about deletions
    """
    operations = []
    
    # Delete variables first (due to foreign key constraint)
    if variables:
        placeholders = ','.join(['%s'] * len(variables))
        query = f"DELETE FROM variables WHERE variable_name IN ({placeholders})"
        operations.append((query, tuple(variables)))
    
    # Delete batteries
    if batteries:
        placeholders = ','.join(['%s'] * len(batteries))
        query = f"DELETE FROM batteries WHERE battery_name IN ({placeholders})"
        operations.append((query, tuple(batteries)))
    
    try:
        execute_transaction(operations)
    except Exception as e:
        console.print(f"[red]Error executing deletions:[/red]")
        console.print(f"  {e}")
        sys.exit(1)
    
    return {
        'variables': len(variables),
        'batteries': len(batteries)
    }


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Rollback variables and batteries from wave-population mappings'
    )
    parser.add_argument(
        '--mappings-dir',
        default='mappings',
        help='Directory containing mapping files (default: mappings)'
    )
    args = parser.parse_args()
    
    console.print("[bold]BLW Combined Database - Rollback Variables & Batteries[/bold]\n")
    console.print(f"Mappings directory: {args.mappings_dir}\n")
    
    console.print("[yellow]WARNING: This will delete all batteries and variables added by mappings.[/yellow]")
    console.print("[yellow]Make sure you have a database backup before proceeding![/yellow]\n")
    
    # Step 1 & 2: Discover and validate
    console.print("[bold]Step 1: Discovering wave-populations from raw-data/...[/bold]")
    raw_wave_pops = discover_raw_data_files()
    console.print(f"  Found {len(raw_wave_pops)} wave-populations in raw-data/")
    
    console.print("\n[bold]Step 2: Validating mappings directory...[/bold]")
    # For rollback, always include all mappings (force=True to ignore .processed markers)
    mapping_wave_pops, skipped = discover_mapping_directories(args.mappings_dir, force=True)
    
    if skipped:
        console.print(f"  (Ignoring {len(skipped)} .processed markers for rollback)")
    
    if not mapping_wave_pops:
        console.print("[yellow]  No mappings found. Nothing to rollback.[/yellow]")
        return
    
    console.print(f"  Found {len(mapping_wave_pops)} mappings")
    
    is_valid, error_msg = validate_mapping_ordering(mapping_wave_pops, raw_wave_pops)
    if not is_valid:
        console.print(f"[red]Error: Invalid mapping ordering:[/red]")
        console.print(f"  {error_msg}")
        sys.exit(1)
    
    console.print("  ✓ Mapping ordering is valid")
    
    # Step 3: Build deletion plan
    console.print("\n[bold]Step 3: Building deletion plan...[/bold]")
    deletion_plan = build_deletion_plan(mapping_wave_pops, args.mappings_dir)
    
    console.print(f"  Variables to delete: {len(deletion_plan['variables'])}")
    console.print(f"  Batteries to delete: {len(deletion_plan['batteries'])}")
    
    if not deletion_plan['variables'] and not deletion_plan['batteries']:
        console.print("[yellow]  Nothing to delete.[/yellow]")
        return
    
    # Step 4: Validate deletion targets exist
    console.print("\n[bold]Step 4: Validating deletion targets...[/bold]")
    missing = validate_deletion_targets_exist(
        deletion_plan['variables'],
        deletion_plan['batteries']
    )
    
    if missing['variables'] or missing['batteries']:
        console.print("[yellow]  Warning: Some deletion targets not found in database:[/yellow]")
        if missing['variables']:
            console.print(f"    Missing variables: {len(missing['variables'])}")
        if missing['batteries']:
            console.print(f"    Missing batteries: {len(missing['batteries'])}")
        console.print("  This may indicate an inconsistent state.")
    else:
        console.print("  ✓ All deletion targets exist in database")
    
    # Step 5: Check for dependencies (safety checks)
    console.print("\n[bold]Step 5: Checking for dependencies (safety checks)...[/bold]")
    
    # Check Pass 2 dependencies
    console.print("  Checking for Pass 2 data...")
    pass2_deps = check_pass2_dependencies(deletion_plan['variables'])
    
    if pass2_deps['variable_name_map'] or pass2_deps['responses']:
        console.print("[red]  Error: Cannot rollback - Pass 2 data exists![/red]")
        if pass2_deps['variable_name_map']:
            console.print(f"    Variables in variable_name_map: {len(pass2_deps['variable_name_map'])}")
            console.print(f"    Examples: {', '.join(list(pass2_deps['variable_name_map'])[:5])}")
        if pass2_deps['responses']:
            console.print(f"    Variables in responses: {len(pass2_deps['responses'])}")
            console.print(f"    Examples: {', '.join(list(pass2_deps['responses'])[:5])}")
        console.print("\n  Pass 2 has already started. Manual intervention required.")
        sys.exit(1)
    
    console.print("    ✓ No Pass 2 data found")
    
    # Check battery dependencies
    console.print("  Checking battery dependencies...")
    battery_deps = check_battery_dependencies(
        deletion_plan['batteries'],
        deletion_plan['variables']
    )
    
    if battery_deps:
        console.print("[red]  Error: Cannot delete batteries with external dependencies![/red]")
        for battery, variables in battery_deps.items():
            console.print(f"    '{battery}' is referenced by {len(variables)} variables not in deletion plan")
            console.print(f"      Examples: {', '.join(variables[:5])}")
        console.print("\n  Manual intervention required.")
        sys.exit(1)
    
    console.print("    ✓ No battery dependencies found")
    
    # Step 6: Execute deletions
    console.print("\n[bold]Step 6: Executing deletions...[/bold]")
    
    # Final confirmation
    console.print(f"\n[yellow]About to delete:[/yellow]")
    console.print(f"  - {len(deletion_plan['variables'])} variables")
    console.print(f"  - {len(deletion_plan['batteries'])} batteries")
    
    response = console.input("\n[bold]Type 'DELETE' to confirm: [/bold]")
    
    if response != 'DELETE':
        console.print("[yellow]Rollback cancelled.[/yellow]")
        return
    
    stats = execute_deletions(deletion_plan['variables'], deletion_plan['batteries'])
    
    # Remove .processed marker files
    console.print(f"\n[bold]Removing .processed markers...[/bold]")
    markers_removed = 0
    for wave, population in mapping_wave_pops:
        mapping_name = f"w{wave}_{population}"
        mapping_dir = Path(args.mappings_dir) / mapping_name
        marker_file = mapping_dir / '.processed'
        if marker_file.exists():
            marker_file.unlink()
            markers_removed += 1
            console.print(f"  Removed marker for {mapping_name}")
    
    if markers_removed > 0:
        console.print(f"  ✓ Removed {markers_removed} .processed markers")
    else:
        console.print(f"  (No markers found)")
    
    # Final summary
    console.print("\n[bold green]✓ Rollback completed successfully![/bold green]")
    console.print(f"\nSummary:")
    console.print(f"  Variables deleted: {stats['variables']}")
    console.print(f"  Batteries deleted: {stats['batteries']}")
    console.print(f"  Markers removed: {markers_removed}")
    console.print(f"\n[bold]Database returned to pre-update state.[/bold]")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(1)
