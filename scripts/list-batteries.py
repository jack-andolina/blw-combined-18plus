#!/usr/bin/env python3
"""
List batteries from the database, optionally filtered by search term and/or battery group.

This script displays batteries in a formatted table, showing their descriptions,
battery groups, and variable counts.

Usage:
    python scripts/list-batteries.py
    python scripts/list-batteries.py --search "democracy"
    python scripts/list-batteries.py --group "expert covariates"
    python scripts/list-batteries.py -s "election" -g "event predictions"
"""

import argparse
import sys
import os

# Add scripts directory to path to import db_utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rich.console import Console
from rich.table import Table
from db_utils import execute_query


def get_batteries(search_term=None, group_name=None):
    """
    Query batteries from the database.
    
    Args:
        search_term: Optional search term to filter by name/description
        group_name: Optional battery group name to filter by
        
    Returns:
        list: List of battery dictionaries with variable counts
    """
    query = """
        SELECT 
            b.battery_name,
            b.description,
            b.question_prefix,
            b.description_prefix,
            b.battery_group,
            COUNT(v.variable_name) as variable_count
        FROM batteries b
        LEFT JOIN variables v ON b.battery_name = v.battery_name
    """
    
    conditions = []
    params = []
    
    if search_term:
        conditions.append("(b.battery_name ILIKE %s OR b.description ILIKE %s)")
        search_pattern = f"%{search_term}%"
        params.extend([search_pattern, search_pattern])
    
    if group_name:
        conditions.append("b.battery_group ILIKE %s")
        params.append(f"%{group_name}%")
    
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    
    query += """
        GROUP BY b.battery_name, b.description, b.question_prefix, 
                 b.description_prefix, b.battery_group
        ORDER BY b.battery_name
    """
    
    return execute_query(query, tuple(params) if params else None)


def truncate_text(text, max_length=40):
    """Truncate text with ellipsis if too long."""
    if not text:
        return ""
    if len(text) <= max_length:
        return text
    return text[:max_length-1] + "…"


def display_batteries(batteries, search_term=None, group_name=None):
    """
    Display batteries in a formatted table.
    
    Args:
        batteries: List of battery dictionaries
        search_term: The search term used (for display in title)
        group_name: The group filter used (for display in title)
    """
    console = Console()
    
    # Create title
    title_parts = ["Batteries"]
    filters = []
    if search_term:
        filters.append(f"search: '{search_term}'")
    if group_name:
        filters.append(f"group: '{group_name}'")
    if filters:
        title_parts.append(f"({', '.join(filters)})")
    title = " ".join(title_parts)
    
    # Create table
    table = Table(
        title=title,
        show_header=True,
        header_style="bold magenta",
        show_lines=False
    )
    
    # Add columns
    table.add_column("Battery Name", style="cyan", max_width=35)
    table.add_column("Description", style="white", max_width=40)
    table.add_column("Group", style="yellow", max_width=30)
    table.add_column("Variables", style="green", justify="right", width=9)
    
    # Add rows
    for battery in batteries:
        table.add_row(
            battery['battery_name'],
            battery['description'],
            truncate_text(battery['battery_group'], 28) if battery['battery_group'] else "",
            str(battery['variable_count'])
        )
    
    # Print table
    console.print(table)
    console.print(f"\n[dim]Total: {len(batteries)} batter{'y' if len(batteries) == 1 else 'ies'}[/dim]")


def main():
    parser = argparse.ArgumentParser(
        description="List batteries from the database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                    # List all batteries
  %(prog)s --search democracy                 # Search for batteries containing "democracy"
  %(prog)s --group "expert covariates"        # Show batteries in a specific group
  %(prog)s -s election -g "event predictions" # Combine search and group filter
        """
    )
    
    parser.add_argument(
        '-s', '--search',
        metavar='TERM',
        help='Search term to filter batteries (case-insensitive)'
    )
    
    parser.add_argument(
        '-g', '--group',
        metavar='GROUP',
        help='Battery group name to filter by (case-insensitive, partial match)'
    )
    
    args = parser.parse_args()
    
    # Get batteries
    batteries = get_batteries(args.search, args.group)
    
    # Display results
    if batteries:
        display_batteries(batteries, args.search, args.group)
    else:
        console = Console()
        filters = []
        if args.search:
            filters.append(f"search term '{args.search}'")
        if args.group:
            filters.append(f"group '{args.group}'")
        
        if filters:
            console.print(f"[yellow]No batteries found matching {' and '.join(filters)}[/yellow]")
        else:
            console.print("[yellow]No batteries found in database[/yellow]")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
