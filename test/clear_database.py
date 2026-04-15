#!/usr/bin/env python3
"""
Clear all data from test database tables.

This script ONLY works with the test database by explicitly loading .env.test.
It will NEVER touch the production database.

Empties all tables to reset database to clean state for testing.
"""

import os
import sys
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

from dotenv import load_dotenv
import psycopg2

# EXPLICITLY load .env.test - NOT .env
env_test_path = Path(__file__).parent.parent / '.env.test'

if not env_test_path.exists():
    print(f"Error: .env.test not found at {env_test_path}")
    sys.exit(1)

load_dotenv(env_test_path)

database_url = os.getenv('DATABASE_URL')

if not database_url:
    print("Error: DATABASE_URL not found in .env.test")
    sys.exit(1)

# Safety check: make sure we're connecting to test database
if 'blw-combined-test' not in database_url:
    print(f"SAFETY CHECK FAILED!")
    print(f"DATABASE_URL does not contain 'blw-combined-test'")
    print(f"URL: {database_url}")
    print("Refusing to connect. This script only works with test database.")
    sys.exit(1)

print("=" * 60)
print("CLEARING TEST DATABASE TABLES")
print("=" * 60)
print(f"Target: {database_url}")
print()

try:
    conn = psycopg2.connect(database_url)
    cur = conn.cursor()
    
    # Get counts before clearing
    tables_info = {}
    tables = ['battery_groups', 'batteries', 'variables', 'variables_values_labels', 
              'surveys', 'variable_name_map', 'responses', 'raw_data_transformers']
    
    print("Current table counts:")
    for table in tables:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = cur.fetchone()[0]
        tables_info[table] = count
        print(f"  {table}: {count}")
    
    print()
    print("Clearing tables...")
    
    # Truncate all tables (CASCADE handles foreign key constraints)
    # Order matters: delete dependent tables first to avoid FK violations
    truncate_order = [
        'responses',
        'variable_name_map',
        'surveys',
        'variables_values_labels',
        'raw_data_transformers',
        'variables',
        'batteries',
        'battery_groups'
    ]
    
    for table in truncate_order:
        cur.execute(f"TRUNCATE TABLE {table} CASCADE")
        print(f"  ✓ Cleared {table} ({tables_info[table]} rows)")
    
    conn.commit()
    
    # Verify tables are empty
    print()
    print("Verifying tables are empty...")
    all_empty = True
    for table in tables:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = cur.fetchone()[0]
        if count > 0:
            print(f"  ✗ {table} still has {count} rows!")
            all_empty = False
    
    if all_empty:
        print("  ✓ All tables empty")
    
    print()
    print("=" * 60)
    print("✓ DATABASE CLEARED!")
    print("=" * 60)
    print("Test database is ready for re-seeding.")
    
    cur.close()
    conn.close()
    
except Exception as e:
    print(f"✗ Error clearing database: {e}")
    if conn:
        conn.rollback()
    sys.exit(1)
