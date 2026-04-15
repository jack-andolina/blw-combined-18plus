#!/usr/bin/env python3
"""
Test database connection script.

This script ONLY connects to the test database by explicitly loading .env.test.
It will NEVER touch the production database.
"""

import os
import sys
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor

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
print("TEST DATABASE CONNECTION")
print("=" * 60)
print(f"Connecting to: {database_url}")
print()

try:
    conn = psycopg2.connect(database_url)
    print("✓ Connection successful!")
    
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # Get table counts
        cur.execute("SELECT COUNT(*) as count FROM battery_groups")
        battery_groups_count = cur.fetchone()['count']
        
        cur.execute("SELECT COUNT(*) as count FROM batteries")
        batteries_count = cur.fetchone()['count']
        
        cur.execute("SELECT COUNT(*) as count FROM variables")
        variables_count = cur.fetchone()['count']
        
        cur.execute("SELECT COUNT(*) as count FROM surveys")
        surveys_count = cur.fetchone()['count']
        
        cur.execute("SELECT COUNT(*) as count FROM responses")
        responses_count = cur.fetchone()['count']
    
    print()
    print("Current database state:")
    print(f"  Battery Groups: {battery_groups_count}")
    print(f"  Batteries: {batteries_count}")
    print(f"  Variables: {variables_count}")
    print(f"  Surveys: {surveys_count}")
    print(f"  Responses: {responses_count}")
    
    conn.close()
    print()
    print("✓ Test database ready for use!")
    
except Exception as e:
    print(f"✗ Connection failed: {e}")
    sys.exit(1)
