#!/usr/bin/env python3
"""
List battery groups from the database, optionally filtered by search term.

This script displays all battery groups in a formatted table, showing their
hierarchical relationships and allowing filtering by search term.

Usage:
    python scripts/list-battery-groups.py
    python scripts/list-battery-groups.py --search "democracy"
    python scripts/list-battery-groups.py -s "election"
"""

import argparse
import sys
import os

# Add scripts directory to path to import db_utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rich.console import Console
from rich.table import Table
from db_utils import execute_query


def get_battery_groups(search_term=None):
    """
    Query battery groups from the database.
    
    Args:
        search_term: Optional search term to filter results
        
    Returns:
        list: List of battery group dictionaries
    """
    if search_term:
        # Search in both group_name and group_description (case-insensitive)
        query = """
            SELECT 
                group_name,
                group_description,
                parent_battery_group
            FROM battery_groups
            WHERE 
                group_name ILIKE %s
                OR group_description ILIKE %s
            ORDER BY group_name
        """
        search_pattern = f"%{search_term}%"
        return execute_query(query, (search_pattern, search_pattern))
    else:
        # Get all battery groups
        query = """
            SELECT 
                group_name,
                group_description,
                parent_battery_group
            FROM battery_groups
            ORDER BY group_name
        """
        return execute_query(query)


def display_battery_groups(groups, search_term=None):
    """
    Display battery groups in a formatted table.
    
    Args:
        groups: List of battery group dictionaries
        search_term: The search term used (for display in title)
    """
    console = Console()
    
    # Create title
    if search_term:
        title = f"Battery Groups (filtered by '{search_term}')"
    else:
        title = "Battery Groups"
    
    # Create table
    table = Table(
        title=title,
        show_header=True,
        header_style="bold magenta",
        show_lines=False
    )
    
    # Add columns
    table.add_column("Group Name", style="cyan", no_wrap=True)
    table.add_column("Description", style="white", max_width=60)
    table.add_column("Parent Group", style="yellow", no_wrap=True)
    
    # Add rows
    for group in groups:
        table.add_row(
            group['group_name'],
            group['group_description'],
            group['parent_battery_group'] if group['parent_battery_group'] else ""
        )
    
    # Print table
    console.print(table)
    console.print(f"\n[dim]Total: {len(groups)} battery group(s)[/dim]")


def main():
    parser = argparse.ArgumentParser(
        description="List battery groups from the database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                        # List all battery groups
  %(prog)s --search democracy     # Search for groups containing "democracy"
  %(prog)s -s election            # Search for groups containing "election"
        """
    )
    
    parser.add_argument(
        '-s', '--search',
        metavar='TERM',
        help='Search term to filter battery groups (case-insensitive)'
    )
    
    args = parser.parse_args()
    
    # Get battery groups
    groups = get_battery_groups(args.search)
    
    # Display results
    if groups:
        display_battery_groups(groups, args.search)
    else:
        console = Console()
        if args.search:
            console.print(f"[yellow]No battery groups found matching '{args.search}'[/yellow]")
        else:
            console.print("[yellow]No battery groups found in database[/yellow]")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
