#!/usr/bin/env python3
"""
List variables from the database, optionally filtered by search term and/or battery.

This script displays variables in a formatted table, showing their full composed
question text (battery prefix + variable text) and battery information.

Usage:
    python scripts/list-variables.py
    python scripts/list-variables.py --search "election"
    python scripts/list-variables.py --battery "assessing US performance"
    python scripts/list-variables.py -s "fraud" -b "democracy"
"""

import argparse
import sys
import os

# Add scripts directory to path to import db_utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rich.console import Console
from rich.table import Table
from db_utils import execute_query


def get_variables(search_term=None, battery_name=None):
    """
    Query variables from the database with composed question/description text.
    
    Args:
        search_term: Optional search term to filter by question/description
        battery_name: Optional battery name to filter by
        
    Returns:
        list: List of variable dictionaries with composed text
    """
    query = """
        SELECT 
            v.variable_name,
            COALESCE(b.question_prefix || ' ', '') || v.question_text AS full_question,
            COALESCE(b.description_prefix || ' ', '') || v.description AS full_description,
            v.battery_name,
            v.type
        FROM variables v
        JOIN batteries b ON v.battery_name = b.battery_name
    """
    
    conditions = []
    params = []
    
    if search_term:
        # Search in composed full question and full description
        conditions.append("""
            ((COALESCE(b.question_prefix || ' ', '') || v.question_text) ILIKE %s
            OR (COALESCE(b.description_prefix || ' ', '') || v.description) ILIKE %s)
        """)
        search_pattern = f"%{search_term}%"
        params.extend([search_pattern, search_pattern])
    
    if battery_name:
        conditions.append("v.battery_name ILIKE %s")
        params.append(f"%{battery_name}%")
    
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    
    query += " ORDER BY v.variable_name"
    
    return execute_query(query, tuple(params) if params else None)


def display_variables(variables, search_term=None, battery_name=None):
    """
    Display variables in a formatted table.
    
    Args:
        variables: List of variable dictionaries
        search_term: The search term used (for display in title)
        battery_name: The battery filter used (for display in title)
    """
    console = Console()
    
    # Create title
    title_parts = ["Variables"]
    filters = []
    if search_term:
        filters.append(f"search: '{search_term}'")
    if battery_name:
        filters.append(f"battery: '{battery_name}'")
    if filters:
        title_parts.append(f"({', '.join(filters)})")
    title = " ".join(title_parts)
    
    # Create table
    table = Table(
        title=title,
        show_header=True,
        header_style="bold magenta",
        show_lines=True  # Show lines between rows for better readability
    )
    
    # Add columns
    table.add_column("Variable Name", style="cyan", max_width=25)
    table.add_column("Full Question", style="white", max_width=50)
    table.add_column("Battery", style="yellow", max_width=30)
    table.add_column("Type", style="green", width=10)
    
    # Add rows
    for var in variables:
        table.add_row(
            var['variable_name'],
            var['full_question'],
            var['battery_name'],
            var['type']
        )
    
    # Print table
    console.print(table)
    console.print(f"\n[dim]Total: {len(variables)} variable(s)[/dim]")


def main():
    parser = argparse.ArgumentParser(
        description="List variables from the database with full composed question text",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                      # List all variables (may be very long!)
  %(prog)s --search "election fraud"            # Search in question/description text
  %(prog)s --battery "assessing US performance" # Show all variables in a battery
  %(prog)s -s "officials" -b "democracy"        # Combine search and battery filter
  
Note: Use quotes for multi-word search terms or battery names.
      Battery name matching is case-insensitive and uses partial matching.
        """
    )
    
    parser.add_argument(
        '-s', '--search',
        metavar='TERM',
        help='Search term to filter variables by question/description text (case-insensitive)'
    )
    
    parser.add_argument(
        '-b', '--battery',
        metavar='BATTERY',
        help='Battery name to filter by (case-insensitive, partial match)'
    )
    
    args = parser.parse_args()
    
    # Warn if no filters provided (could be a lot of output)
    if not args.search and not args.battery:
        console = Console()
        console.print("[yellow]Warning: Listing all 1800+ variables. Consider using --search or --battery to filter.[/yellow]")
        console.print("[dim]Press Ctrl+C to cancel, or Enter to continue...[/dim]")
        try:
            input()
        except KeyboardInterrupt:
            console.print("\n[dim]Cancelled[/dim]")
            return 0
    
    # Get variables
    variables = get_variables(args.search, args.battery)
    
    # Display results
    if variables:
        display_variables(variables, args.search, args.battery)
    else:
        console = Console()
        filters = []
        if args.search:
            filters.append(f"search term '{args.search}'")
        if args.battery:
            filters.append(f"battery '{args.battery}'")
        
        if filters:
            console.print(f"[yellow]No variables found matching {' and '.join(filters)}[/yellow]")
        else:
            console.print("[yellow]No variables found in database[/yellow]")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
