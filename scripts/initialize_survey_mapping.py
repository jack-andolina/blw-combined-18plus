#!/usr/bin/env python3
"""
Initialize mapping files for a new survey data file.

This script creates the mapping directory structure and initial JSON files
for a new survey wave being added to the database.

Usage:
    python scripts/initialize_survey_mapping.py <path_to_raw_data>

Example:
    python scripts/initialize_survey_mapping.py raw-data/w18_experts.sav
"""

import argparse
import json
import os
import re
from pathlib import Path
import pyreadstat
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv


def parse_datafile_name(filepath):
    """
    Extract wave number and population from datafile name.
    
    Expected format: w{wave}_{population}.{ext}
    Examples: w18_experts.sav, w23_public.dta
    
    Args:
        filepath: Path to the raw data file
        
    Returns:
        tuple: (wave_number, population, relative_path)
        
    Raises:
        ValueError: If filename doesn't match expected pattern
    """
    filename = os.path.basename(filepath)
    
    # Pattern: w{digits}_{population}.{extension}
    match = re.match(r'w(\d+)_(experts|public)\.(sav|dta)$', filename)
    
    if not match:
        raise ValueError(
            f"Filename '{filename}' doesn't match expected pattern: "
            "w{{wave}}_{{population}}.{{ext}} (e.g., w18_experts.sav)"
        )
    
    wave = int(match.group(1))
    population = match.group(2)
    
    return wave, population, filepath


def read_column_metadata(filepath):
    """
    Read column names and labels from SPSS or Stata file.
    
    Args:
        filepath: Path to the .sav or .dta file
        
    Returns:
        list: List of dicts with 'column_name' and 'description' for each column
        
    Raises:
        ValueError: If file format is not supported
    """
    file_ext = os.path.splitext(filepath)[1].lower()
    
    print(f"Reading metadata from {filepath}...")
    
    try:
        if file_ext == '.sav':
            # Read SPSS file metadata only (usecols=[] reads no data, just metadata)
            df, meta = pyreadstat.read_sav(filepath, metadataonly=True)
        elif file_ext == '.dta':
            # Read Stata file metadata only
            df, meta = pyreadstat.read_dta(filepath, metadataonly=True)
        else:
            raise ValueError(f"Unsupported file format: {file_ext}")
        
        # Build column map from metadata
        column_map = []
        
        # Get variable value labels (maps variable names to their value label dictionaries)
        value_labels = meta.variable_value_labels if hasattr(meta, 'variable_value_labels') else {}
        
        # column_labels can be either a dict or a list depending on the file
        if isinstance(meta.column_labels, dict):
            # Dictionary: map column names to labels
            for col_name in meta.column_names:
                description = meta.column_labels.get(col_name, '') or ''
                
                column_map.append({
                    "column_name": col_name,
                    "description": description
                })
        else:
            # List: labels are in the same order as column_names
            for col_name, label in zip(meta.column_names, meta.column_labels):
                description = label if label else ''
                
                column_map.append({
                    "column_name": col_name,
                    "description": description
                })
        
        print(f"  Found {len(column_map)} columns")
        return column_map
        
    except Exception as e:
        print(f"Error reading file: {e}")
        raise


def find_variable_matches(description, db_connection, limit=5):
    """
    Find matching variables in the database using fuzzy text matching.
    
    Args:
        description: The column description to search for
        db_connection: Active psycopg2 database connection
        limit: Maximum number of matches to return
        
    Returns:
        list: List of matching variable dicts with similarity scores
    """
    if not description or not description.strip():
        return []
    
    query = """
        SELECT 
            v.variable_name,
            v.battery_name,
            COALESCE(b.question_prefix || ' ', '') || v.question_text AS full_question,
            COALESCE(b.description_prefix || ' ', '') || v.description AS full_description,
            GREATEST(
                similarity(COALESCE(b.description_prefix || ' ', '') || v.description, %s),
                similarity(COALESCE(b.question_prefix || ' ', '') || v.question_text, %s)
            ) AS similarity_score
        FROM variables v
        JOIN batteries b ON v.battery_name = b.battery_name
        WHERE 
            (COALESCE(b.description_prefix || ' ', '') || v.description) %% %s
            OR (COALESCE(b.question_prefix || ' ', '') || v.question_text) %% %s
        ORDER BY similarity_score DESC
        LIMIT %s;
    """
    
    try:
        with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, (description, description, description, description, limit))
            results = cur.fetchall()
            
            # Convert to plain dicts and format
            matches = []
            for row in results:
                matches.append({
                    "variable_name": row['variable_name'],
                    "battery_name": row['battery_name'],
                    "full_question": row['full_question'],
                    "full_description": row['full_description'],
                    "similarity_score": round(float(row['similarity_score']), 3)
                })
            
            return matches
    except Exception as e:
        print(f"    Warning: Database query failed: {e}")
        return []


def filter_matches(matches, max_dropoff=0.2, max_range=0.2, min_score=0.5):
    """
    Filter matches using three criteria to avoid showing low-quality suggestions:
    1. Minimum quality threshold: if best match is below min_score, return empty list
    2. Stop if drop between consecutive matches is too large (suggests clear winner)
    3. Don't show matches too far from the top score (not competitive)
    
    Args:
        matches: List of match dicts sorted by similarity_score (descending)
        max_dropoff: Maximum allowed drop between consecutive matches
        max_range: Maximum allowed difference from top score
        min_score: Minimum similarity score for the top match (below this = no suggestions)
        
    Returns:
        list: Filtered list of matches
    """
    if not matches:
        return []
    
    top_score = matches[0]['similarity_score']
    
    # If the best match is below the minimum threshold, return no suggestions
    if top_score < min_score:
        return []
    
    filtered = [matches[0]]  # Always keep the best match
    
    for i in range(1, len(matches)):
        # Check if this match is too far from the top score
        if (top_score - matches[i]['similarity_score']) > max_range:
            break
        
        # Check if the drop from the previous match is too large
        dropoff = matches[i-1]['similarity_score'] - matches[i]['similarity_score']
        if dropoff > max_dropoff:
            break
        
        filtered.append(matches[i])
    
    return filtered


def enrich_column_map_with_matches(column_map, database_url):
    """
    Enrich each column in column_map with suggested variable matches from the database.
    
    Args:
        column_map: List of column metadata dicts
        database_url: PostgreSQL connection string
        
    Returns:
        list: Enhanced column_map with suggested_matches added
    """
    print("\nConnecting to database to find variable matches...")
    
    try:
        conn = psycopg2.connect(database_url)
        print("  Database connected successfully")
    except Exception as e:
        print(f"  Warning: Could not connect to database: {e}")
        print("  Skipping variable matching - survey.json will be created without suggestions")
        # Add empty fields to column_map
        for column in column_map:
            column['suggested_matches'] = []
            column['matched_variable'] = None
            column['new_variable'] = None
            column['exclude'] = False
        return column_map
    
    try:
        print(f"  Finding matches for {len(column_map)} columns...")
        
        for i, column in enumerate(column_map, 1):
            description = column.get('description', '')
            
            # Find matches
            matches = find_variable_matches(description, conn, limit=5)
            
            # Filter matches to remove low-quality suggestions
            # min_score=0.5: only show suggestions if best match is at least 0.5 similarity
            filtered_matches = filter_matches(matches, max_dropoff=0.2, max_range=0.2, min_score=0.5)
            
            # Add to column
            column['suggested_matches'] = filtered_matches
            column['matched_variable'] = None
            column['new_variable'] = None
            column['exclude'] = False
            
            if filtered_matches:
                best_score = filtered_matches[0]['similarity_score']
                print(f"    [{i}/{len(column_map)}] {column['column_name']}: {len(filtered_matches)} matches (best: {best_score})")
            else:
                print(f"    [{i}/{len(column_map)}] {column['column_name']}: no matches")
        
        print("  Variable matching complete")
        
    finally:
        conn.close()
        print("  Database connection closed")
    
    return column_map


def create_mapping_structure(wave, population, raw_data_path, column_map):
    """
    Create the mapping directory and initialize all JSON files.
    
    Args:
        wave: Wave number
        population: Population type (experts or public)
        raw_data_path: Path to the raw data file
        column_map: List of column metadata dicts
    """
    # Create mapping subdirectory
    mapping_dir = Path(f"mappings/w{wave}_{population}")
    mapping_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"Created/verified directory: {mapping_dir}")
    
    # Define the 5 JSON files and their initial contents
    json_files = {
        "survey.json": {
            "path_to_raw_data": raw_data_path,
            "population": population,
            "wave": wave,
            "raw_data_transform": None,
            "recode": None,
            "rows_to_drop": None,
            "survey_type": "standard",
            "column_map": column_map
        },
        "new_batteries.json": [],
        "new_battery_groups.json": [],
        "new_variables_values_labels.json": [],
        "new_variables.json": []
    }
    
    # Create each JSON file
    for filename, content in json_files.items():
        filepath = mapping_dir / filename
        
        # Only create if it doesn't exist (don't overwrite)
        if filepath.exists():
            print(f"  Skipped (already exists): {filepath}")
        else:
            with open(filepath, 'w') as f:
                json.dump(content, f, indent=2)
            print(f"  Created: {filepath}")
    
    print(f"\nInitialization complete for w{wave}_{population}")
    print(f"  {len(column_map)} columns initialized in column_map")


def main():
    # Load environment variables from .env file
    load_dotenv()
    
    parser = argparse.ArgumentParser(
        description="Initialize mapping files for a new survey data file."
    )
    parser.add_argument(
        "datafile",
        help="Path to the raw data file (e.g., raw-data/w18_experts.sav)"
    )
    
    args = parser.parse_args()
    
    # Verify the data file exists
    if not os.path.exists(args.datafile):
        print(f"Error: File not found: {args.datafile}")
        return 1
    
    # Parse the filename
    try:
        wave, population, relative_path = parse_datafile_name(args.datafile)
    except ValueError as e:
        print(f"Error: {e}")
        return 1
    
    print(f"Initializing mapping for Wave {wave} {population.capitalize()} survey")
    print(f"Raw data: {args.datafile}\n")
    
    # Read column metadata from the raw data file
    try:
        column_map = read_column_metadata(args.datafile)
    except Exception as e:
        print(f"Error reading column metadata: {e}")
        return 1
    
    # Enrich column_map with variable matches from database
    database_url = os.getenv('DATABASE_URL')
    if database_url:
        column_map = enrich_column_map_with_matches(column_map, database_url)
    else:
        print("\nWarning: DATABASE_URL not found in environment")
        print("Skipping variable matching - add DATABASE_URL to .env file to enable matching")
        # Add empty fields
        for column in column_map:
            column['suggested_matches'] = []
            column['matched_variable'] = None
            column['new_variable'] = None
            column['exclude'] = False
    
    # Create the mapping structure
    create_mapping_structure(wave, population, args.datafile, column_map)
    
    return 0


if __name__ == "__main__":
    exit(main())
