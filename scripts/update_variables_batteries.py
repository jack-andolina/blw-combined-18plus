#!/usr/bin/env python3
"""
Update variables and batteries tables from completed wave-population mappings.

This script validates and inserts new batteries and variables for Pass 1 of the
database population process. It processes all valid mappings in the mappings/
directory in sequential order, ensuring data integrity through comprehensive
validation before making any database changes.

Usage:
    python scripts/update_variables_batteries.py [--mappings-dir DIR]

The script will:
1. Discover all wave-populations from raw-data/
2. Validate mappings directory structure and ordering
3. For each mapping in order:
   - Validate column_map completeness
   - Validate all references and new entries
   - Insert new batteries and variables in atomic transaction
4. Report summary of changes

Exits with error code 1 if any validation fails.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from collections import defaultdict

# Add scripts directory to path to import db_utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db_utils import get_db_connection, execute_query, execute_transaction
from rich.console import Console
from rich.table import Table

console = Console()


def parse_wave_population(filename):
    """
    Parse wave and population from filename.
    
    Args:
        filename: File/directory name (e.g., 'w18_experts.sav' or 'w18_experts')
        
    Returns:
        tuple: (wave_number, population) or None if invalid
    """
    match = re.match(r'w(\d+)_(experts|public)', filename)
    if match:
        return (int(match.group(1)), match.group(2))
    return None


def discover_raw_data_files():
    """
    Scan raw-data/ directory and build canonical ordered list of wave-populations.
    
    Returns:
        list: Ordered list of (wave, population) tuples
    """
    raw_data_dir = Path('raw-data')
    
    if not raw_data_dir.exists():
        console.print("[red]Error: raw-data/ directory not found[/red]")
        sys.exit(1)
    
    wave_pops = set()
    
    for file_path in raw_data_dir.iterdir():
        if file_path.is_file() and file_path.suffix in ['.sav', '.dta']:
            parsed = parse_wave_population(file_path.name)
            if parsed:
                wave_pops.add(parsed)
    
    # Check for duplicates (shouldn't happen but validate)
    if len(wave_pops) != len(set(wave_pops)):
        console.print("[red]Error: Duplicate wave-populations found in raw-data/[/red]")
        sys.exit(1)
    
    # Sort: by wave ascending, then experts before public within wave
    sorted_wave_pops = sorted(wave_pops, key=lambda x: (x[0], 0 if x[1] == 'experts' else 1))
    
    return sorted_wave_pops


def discover_mapping_directories(mappings_dir='mappings', force=False):
    """
    Scan mappings/ directory and return list of wave-populations.
    
    Args:
        mappings_dir: Path to mappings directory (default: 'mappings')
        force: If True, include already-processed mappings (default: False)
    
    Returns:
        tuple: (list of (wave, population) tuples, list of skipped mapping names)
    """
    mappings_dir = Path(mappings_dir)
    
    if not mappings_dir.exists():
        return [], []
    
    wave_pops = []
    skipped = []
    
    for dir_path in mappings_dir.iterdir():
        if dir_path.is_dir():
            parsed = parse_wave_population(dir_path.name)
            if parsed:
                # Check for .processed marker
                marker_file = dir_path / '.processed'
                if marker_file.exists() and not force:
                    skipped.append(dir_path.name)
                else:
                    wave_pops.append(parsed)
    
    # Sort: by wave ascending, then experts before public within wave
    sorted_wave_pops = sorted(wave_pops, key=lambda x: (x[0], 0 if x[1] == 'experts' else 1))
    
    return sorted_wave_pops, skipped


def validate_mapping_ordering(mapping_wave_pops, raw_wave_pops, skipped_mappings):
    """
    Validate that mappings form a valid ordered subset of raw data files.
    
    Valid ordering rules:
    - Waves must be sequential (no gaps)
    - Within each wave, experts must come before public (if public exists)
    - Mappings must be subset of raw data files
    
    Args:
        mapping_wave_pops: List of (wave, population) from mappings/
        raw_wave_pops: List of (wave, population) from raw-data/
        skipped_mappings: List of already-processed mapping directory names
        
    Returns:
        tuple: (is_valid, error_message)
    """
    if not mapping_wave_pops:
        return (True, None)  # Empty is valid
    
    # Check all mappings correspond to raw data files
    raw_set = set(raw_wave_pops)
    for wp in mapping_wave_pops:
        if wp not in raw_set:
            return (False, f"Mapping directory w{wp[0]}_{wp[1]} found but no corresponding raw data file exists")
    
    # Parse skipped mappings to get their wave-populations
    skipped_wave_pops = set()
    for mapping_name in skipped_mappings:
        parsed = parse_wave_population(mapping_name)
        if parsed:
            skipped_wave_pops.add(parsed)
    
    # Build expected sequence for validation
    # For each wave in mappings, check ordering
    waves_in_mappings = sorted(set(wave for wave, _ in mapping_wave_pops))
    
    # Check waves are sequential (no gaps)
    if len(waves_in_mappings) > 1:
        for i in range(len(waves_in_mappings) - 1):
            if waves_in_mappings[i+1] - waves_in_mappings[i] != 1:
                return (False, f"Wave gap detected: found wave {waves_in_mappings[i+1]} but wave {waves_in_mappings[i]+1} is missing")
    
    # Check within-wave ordering: if public exists, experts must exist first
    # (either in to-be-processed list OR already processed)
    mapping_dict = defaultdict(list)
    for wave, pop in mapping_wave_pops:
        mapping_dict[wave].append(pop)
    
    for wave, pops in mapping_dict.items():
        if 'public' in pops and 'experts' not in pops:
            # Check if experts was already processed
            if (wave, 'experts') not in skipped_wave_pops:
                return (False, f"Invalid ordering: w{wave}_public found but w{wave}_experts is missing")
        
        # Check they appear in correct order in the list (if both unprocessed)
        if len(pops) == 2:
            # Find positions in original list
            expert_pos = mapping_wave_pops.index((wave, 'experts'))
            public_pos = mapping_wave_pops.index((wave, 'public'))
            if expert_pos > public_pos:
                return (False, f"Invalid ordering: w{wave}_public appears before w{wave}_experts")
    
    return (True, None)


def load_mapping_json(mapping_dir):
    """
    Load and parse JSON files for a mapping.
    
    Args:
        mapping_dir: Path to mapping directory
        
    Returns:
        dict: Dictionary with 'survey', 'new_variables', 'new_batteries' keys
        
    Raises:
        SystemExit: If JSON files are missing or malformed
    """
    survey_file = mapping_dir / 'survey.json'
    new_vars_file = mapping_dir / 'new_variables.json'
    new_bats_file = mapping_dir / 'new_batteries.json'
    
    # Check files exist
    if not survey_file.exists():
        console.print(f"[red]Error: {survey_file} not found[/red]")
        sys.exit(1)
    if not new_vars_file.exists():
        console.print(f"[red]Error: {new_vars_file} not found[/red]")
        sys.exit(1)
    if not new_bats_file.exists():
        console.print(f"[red]Error: {new_bats_file} not found[/red]")
        sys.exit(1)
    
    try:
        with open(survey_file) as f:
            survey_data = json.load(f)
        with open(new_vars_file) as f:
            new_variables = json.load(f)
        with open(new_bats_file) as f:
            new_batteries = json.load(f)
    except json.JSONDecodeError as e:
        console.print(f"[red]Error: Malformed JSON in {mapping_dir}: {e}[/red]")
        sys.exit(1)
    
    return {
        'survey': survey_data,
        'new_variables': new_variables,
        'new_batteries': new_batteries
    }


def validate_column_map(column_map, mapping_name):
    """
    Validate that each column in column_map has exactly one mapping state.
    
    Args:
        column_map: List of column mapping objects
        mapping_name: Name of mapping for error messages
        
    Returns:
        dict: Statistics about column states
        
    Raises:
        SystemExit: If validation fails
    """
    stats = {
        'excluded': 0,
        'matched': 0,
        'new': 0,
        'invalid': []
    }
    
    for col in column_map:
        col_name = col.get('column_name', 'UNKNOWN')
        
        # Count how many states are set
        is_excluded = col.get('exclude', False) == True
        has_matched = col.get('matched_variable') is not None and col.get('matched_variable') != ''
        has_new = col.get('new_variable') is not None and col.get('new_variable') != ''
        
        states_set = sum([is_excluded, has_matched, has_new])
        
        if states_set == 0:
            stats['invalid'].append(f"{col_name}: No mapping state set")
        elif states_set > 1:
            stats['invalid'].append(f"{col_name}: Multiple mapping states set")
        elif is_excluded:
            stats['excluded'] += 1
        elif has_matched:
            stats['matched'] += 1
        elif has_new:
            stats['new'] += 1
    
    if stats['invalid']:
        console.print(f"[red]Error: Invalid column mappings in {mapping_name}:[/red]")
        for error in stats['invalid']:
            console.print(f"  - {error}")
        sys.exit(1)
    
    return stats


def validate_matched_variables(column_map, mapping_name):
    """
    Validate that all matched_variable values exist in database.
    
    Args:
        column_map: List of column mapping objects
        mapping_name: Name of mapping for error messages
        
    Raises:
        SystemExit: If any matched variable doesn't exist
    """
    matched_vars = [
        col['matched_variable'] 
        for col in column_map 
        if col.get('matched_variable')
    ]
    
    if not matched_vars:
        return  # No matched variables to validate
    
    # Query database for existence
    placeholders = ','.join(['%s'] * len(matched_vars))
    query = f"SELECT variable_name FROM variables WHERE variable_name IN ({placeholders})"
    results = execute_query(query, tuple(matched_vars))
    existing = {row['variable_name'] for row in results}
    
    invalid = [var for var in matched_vars if var not in existing]
    
    if invalid:
        console.print(f"[red]Error: Invalid matched_variable references in {mapping_name}:[/red]")
        for var in invalid:
            console.print(f"  - '{var}' does not exist in variables table")
        sys.exit(1)


def validate_new_variables(column_map, new_variables, new_batteries, mapping_name):
    """
    Validate that all new_variable columns have complete entries.
    
    Args:
        column_map: List of column mapping objects
        new_variables: List of new variable definitions
        new_batteries: List of new battery definitions
        mapping_name: Name of mapping for error messages
        
    Raises:
        SystemExit: If validation fails
    """
    # Get all new_variable names from column_map
    new_var_names = [
        col['new_variable'] 
        for col in column_map 
        if col.get('new_variable')
    ]
    
    if not new_var_names:
        return  # No new variables to validate
    
    # Build lookup for new_variables
    new_vars_dict = {var['variable_name']: var for var in new_variables if 'variable_name' in var}
    
    # Build set of new battery names
    new_battery_names = {bat['battery_name'] for bat in new_batteries if 'battery_name' in bat}
    
    # Query existing batteries
    existing_batteries = execute_query("SELECT battery_name FROM batteries")
    existing_battery_names = {row['battery_name'] for row in existing_batteries}
    
    errors = []
    valid_types = {'text', 'integer', 'numeric', 'timestamp'}
    
    for var_name in new_var_names:
        if var_name not in new_vars_dict:
            errors.append(f"'{var_name}': No entry in new_variables.json")
            continue
        
        var_def = new_vars_dict[var_name]
        
        # Check required fields
        if 'question_text' not in var_def or not var_def['question_text']:
            errors.append(f"'{var_name}': Missing or empty 'question_text'")
        if 'description' not in var_def or not var_def['description']:
            errors.append(f"'{var_name}': Missing or empty 'description'")
        if 'battery_name' not in var_def or not var_def['battery_name']:
            errors.append(f"'{var_name}': Missing or empty 'battery_name'")
        if 'type' not in var_def or not var_def['type']:
            errors.append(f"'{var_name}': Missing or empty 'type'")
        elif var_def['type'] not in valid_types:
            errors.append(f"'{var_name}': Invalid type '{var_def['type']}' (must be one of: {', '.join(valid_types)})")
        
        # Check battery exists or is being created
        battery_name = var_def.get('battery_name')
        if battery_name and battery_name not in existing_battery_names and battery_name not in new_battery_names:
            errors.append(f"'{var_name}': Battery '{battery_name}' not found in database or new_batteries.json")
    
    if errors:
        console.print(f"[red]Error: Invalid new_variable entries in {mapping_name}:[/red]")
        for error in errors:
            console.print(f"  - {error}")
        sys.exit(1)


def validate_consistency(column_map, new_variables, new_batteries, mapping_name):
    """
    Validate consistency between column_map and JSON files.
    
    Args:
        column_map: List of column mapping objects
        new_variables: List of new variable definitions
        new_batteries: List of new battery definitions
        mapping_name: Name of mapping for error messages
        
    Raises:
        SystemExit: If orphaned entries found
    """
    # Get new_variable names from column_map
    new_vars_in_map = {
        col['new_variable'] 
        for col in column_map 
        if col.get('new_variable')
    }
    
    # Get variable_names from new_variables.json
    new_vars_in_json = {
        var['variable_name'] 
        for var in new_variables 
        if 'variable_name' in var
    }
    
    # Check for orphans in new_variables.json
    orphaned_vars = new_vars_in_json - new_vars_in_map
    if orphaned_vars:
        console.print(f"[red]Error: Orphaned entries in new_variables.json for {mapping_name}:[/red]")
        for var in orphaned_vars:
            console.print(f"  - '{var}' not referenced in any NEW_VARIABLE column")
        sys.exit(1)
    
    # Check for missing entries
    missing_vars = new_vars_in_map - new_vars_in_json
    if missing_vars:
        console.print(f"[red]Error: Missing entries in new_variables.json for {mapping_name}:[/red]")
        for var in missing_vars:
            console.print(f"  - '{var}' referenced in column_map but not defined in new_variables.json")
        sys.exit(1)
    
    # Get battery names referenced by new variables
    batteries_referenced = {
        var['battery_name'] 
        for var in new_variables 
        if 'battery_name' in var and var['battery_name']
    }
    
    # Get battery names defined in new_batteries.json
    batteries_in_json = {
        bat['battery_name'] 
        for bat in new_batteries 
        if 'battery_name' in bat
    }
    
    # Query existing batteries to see which references are to existing vs new
    if batteries_referenced:
        placeholders = ','.join(['%s'] * len(batteries_referenced))
        query = f"SELECT battery_name FROM batteries WHERE battery_name IN ({placeholders})"
        results = execute_query(query, tuple(batteries_referenced))
        existing_batteries = {row['battery_name'] for row in results}
    else:
        existing_batteries = set()
    
    # Batteries that are new (referenced but not in DB)
    new_batteries_needed = batteries_referenced - existing_batteries
    
    # Check for orphans in new_batteries.json (defined but not used)
    orphaned_batteries = batteries_in_json - new_batteries_needed
    if orphaned_batteries:
        console.print(f"[red]Error: Orphaned entries in new_batteries.json for {mapping_name}:[/red]")
        for bat in orphaned_batteries:
            console.print(f"  - '{bat}' not referenced by any new variable")
        sys.exit(1)


def validate_genuinely_new(new_variables, new_batteries, mapping_name):
    """
    Validate that entries are genuinely new (not already in database).
    
    Args:
        new_variables: List of new variable definitions
        new_batteries: List of new battery definitions
        mapping_name: Name of mapping for error messages
        
    Raises:
        SystemExit: If any entries already exist
    """
    errors = []
    
    # Check batteries
    if new_batteries:
        battery_names = [bat['battery_name'] for bat in new_batteries if 'battery_name' in bat]
        if battery_names:
            placeholders = ','.join(['%s'] * len(battery_names))
            query = f"SELECT battery_name FROM batteries WHERE battery_name IN ({placeholders})"
            results = execute_query(query, tuple(battery_names))
            existing = [row['battery_name'] for row in results]
            
            if existing:
                errors.append(f"Batteries already exist in database: {', '.join(existing)}")
    
    # Check variables
    if new_variables:
        var_names = [var['variable_name'] for var in new_variables if 'variable_name' in var]
        if var_names:
            placeholders = ','.join(['%s'] * len(var_names))
            query = f"SELECT variable_name FROM variables WHERE variable_name IN ({placeholders})"
            results = execute_query(query, tuple(var_names))
            existing = [row['variable_name'] for row in results]
            
            if existing:
                errors.append(f"Variables already exist in database: {', '.join(existing)}")
    
    if errors:
        console.print(f"[red]Error: Duplicate entries in {mapping_name}:[/red]")
        for error in errors:
            console.print(f"  - {error}")
        sys.exit(1)


def insert_mapping_data(new_batteries, new_variables, mapping_name):
    """
    Insert new batteries and variables into database in atomic transaction.
    
    Args:
        new_batteries: List of battery definitions to insert
        new_variables: List of variable definitions to insert
        mapping_name: Name of mapping for error messages
        
    Returns:
        dict: Statistics about inserted rows
        
    Raises:
        SystemExit: If insertion fails
    """
    operations = []
    
    # Prepare battery inserts
    for bat in new_batteries:
        query = """
            INSERT INTO batteries (battery_name, description, question_prefix, description_prefix, battery_group)
            VALUES (%s, %s, %s, %s, %s)
        """
        params = (
            bat['battery_name'],
            bat['description'],
            bat.get('question_prefix') or None,
            bat.get('description_prefix') or None,
            bat.get('battery_group') or None
        )
        operations.append((query, params))
    
    # Prepare variable inserts
    for var in new_variables:
        query = """
            INSERT INTO variables (variable_name, question_text, description, quirks, battery_name, type)
            VALUES (%s, %s, %s, %s, %s, %s::datatype)
        """
        params = (
            var['variable_name'],
            var['question_text'],
            var['description'],
            var.get('quirks') or None,
            var['battery_name'],
            var['type']
        )
        operations.append((query, params))
    
    # Execute transaction
    try:
        execute_transaction(operations)
    except Exception as e:
        console.print(f"[red]Error: Failed to insert data for {mapping_name}:[/red]")
        console.print(f"  {e}")
        sys.exit(1)
    
    return {
        'batteries': len(new_batteries),
        'variables': len(new_variables)
    }


def process_mapping(wave, population, mappings_dir='mappings'):
    """
    Process a single wave-population mapping.
    
    Args:
        wave: Wave number
        population: Population name ('experts' or 'public')
        mappings_dir: Path to mappings directory (default: 'mappings')
        
    Returns:
        dict: Statistics about processing
    """
    mapping_name = f"w{wave}_{population}"
    mapping_dir = Path(mappings_dir) / mapping_name
    
    console.print(f"\n[bold cyan]Processing {mapping_name}...[/bold cyan]")
    
    # Load JSON files
    data = load_mapping_json(mapping_dir)
    column_map = data['survey'].get('column_map', [])
    new_variables = data['new_variables']
    new_batteries = data['new_batteries']
    
    # Validation steps
    console.print(f"  Validating column_map completeness...")
    stats = validate_column_map(column_map, mapping_name)
    console.print(f"    ✓ {stats['excluded']} excluded, {stats['matched']} matched, {stats['new']} new")
    
    console.print(f"  Validating MATCHED_VARIABLE references...")
    validate_matched_variables(column_map, mapping_name)
    console.print(f"    ✓ All matched variables exist in database")
    
    console.print(f"  Validating NEW_VARIABLE entries...")
    validate_new_variables(column_map, new_variables, new_batteries, mapping_name)
    console.print(f"    ✓ All new variables have complete information")
    
    console.print(f"  Validating consistency...")
    validate_consistency(column_map, new_variables, new_batteries, mapping_name)
    console.print(f"    ✓ No orphaned entries found")
    
    console.print(f"  Validating entries are genuinely new...")
    validate_genuinely_new(new_variables, new_batteries, mapping_name)
    console.print(f"    ✓ All entries are new")
    
    # Insert data
    console.print(f"  Inserting data into database...")
    insert_stats = insert_mapping_data(new_batteries, new_variables, mapping_name)
    console.print(f"    ✓ Inserted {insert_stats['batteries']} batteries, {insert_stats['variables']} variables")
    
    # Create .processed marker file
    marker_file = mapping_dir / '.processed'
    marker_file.write_text(f"Processed successfully\n")
    console.print(f"    ✓ Created .processed marker")
    
    return insert_stats


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Update variables and batteries tables from wave-population mappings'
    )
    parser.add_argument(
        '--mappings-dir',
        default='mappings',
        help='Directory containing mapping files (default: mappings)'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Process all mappings, including those already processed (ignores .processed markers)'
    )
    args = parser.parse_args()
    
    console.print("[bold]BLW Combined Database - Update Variables & Batteries[/bold]\n")
    console.print(f"Mappings directory: {args.mappings_dir}\n")
    
    # Step 1 & 2: Discover and validate
    console.print("[bold]Step 1: Discovering wave-populations from raw-data/...[/bold]")
    raw_wave_pops = discover_raw_data_files()
    console.print(f"  Found {len(raw_wave_pops)} wave-populations in raw-data/")
    
    console.print("\n[bold]Step 2: Validating mappings directory...[/bold]")
    mapping_wave_pops, skipped = discover_mapping_directories(args.mappings_dir, args.force)
    
    if skipped:
        console.print(f"  Skipped {len(skipped)} already-processed mappings")
        for mapping in skipped:
            console.print(f"    - {mapping}")
        if args.force:
            console.print("  [yellow](Would be skipped but --force flag is set)[/yellow]")
    
    if not mapping_wave_pops:
        console.print("[yellow]  No mappings to process.[/yellow]")
        return
    
    console.print(f"  Found {len(mapping_wave_pops)} mappings to process")
    
    is_valid, error_msg = validate_mapping_ordering(mapping_wave_pops, raw_wave_pops, skipped)
    if not is_valid:
        console.print(f"[red]Error: Invalid mapping ordering:[/red]")
        console.print(f"  {error_msg}")
        sys.exit(1)
    
    console.print("  ✓ Mapping ordering is valid")
    
    # Step 3: Process each mapping
    console.print("\n[bold]Step 3: Processing mappings...[/bold]")
    
    total_batteries = 0
    total_variables = 0
    
    for wave, population in mapping_wave_pops:
        stats = process_mapping(wave, population, args.mappings_dir)
        total_batteries += stats['batteries']
        total_variables += stats['variables']
    
    # Final summary
    console.print("\n[bold green]✓ All mappings processed successfully![/bold green]")
    console.print(f"\nSummary:")
    console.print(f"  Mappings processed: {len(mapping_wave_pops)}")
    console.print(f"  Total batteries added: {total_batteries}")
    console.print(f"  Total variables added: {total_variables}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(1)
