#!/usr/bin/env python3
"""
Test round-trip: update then rollback with valid test mappings.

This script ONLY works with the test database by explicitly loading .env.test.
It will NEVER touch the production database.

Tests that:
1. Update script successfully adds data
2. Rollback script successfully removes that data
3. Database returns to original state
"""

import os
import sys
import subprocess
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
    print("Refusing to proceed. This script only works with test database.")
    sys.exit(1)

print("=" * 60)
print("TEST: ROUND-TRIP UPDATE + ROLLBACK")
print("=" * 60)
print(f"Target database: {database_url}")
print(f"Mappings directory: test/mappings")
print()

# Get initial state
print("Initial database state:")
conn = psycopg2.connect(database_url)
cur = conn.cursor()
cur.execute("SELECT COUNT(*) FROM batteries")
initial_batteries = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM variables")
initial_variables = cur.fetchone()[0]
cur.close()
conn.close()
print(f"  Batteries: {initial_batteries}")
print(f"  Variables: {initial_variables}")
print()

# Run update script
print("=" * 60)
print("STEP 1: RUNNING UPDATE SCRIPT")
print("=" * 60)
update_script = Path(__file__).parent.parent / 'scripts' / 'update_variables_batteries.py'
mappings_dir = Path(__file__).parent / 'mappings'

try:
    env = os.environ.copy()
    env['DATABASE_URL'] = database_url
    
    result = subprocess.run(
        [sys.executable, str(update_script), '--mappings-dir', str(mappings_dir)],
        env=env,
        capture_output=False,
        text=True
    )
    
    if result.returncode != 0:
        print(f"\n✗ Update script failed with exit code {result.returncode}")
        sys.exit(1)
    
except Exception as e:
    print(f"✗ Error running update script: {e}")
    sys.exit(1)

# Check state after update
print()
print("Database state after update:")
conn = psycopg2.connect(database_url)
cur = conn.cursor()
cur.execute("SELECT COUNT(*) FROM batteries")
mid_batteries = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM variables")
mid_variables = cur.fetchone()[0]
cur.close()
conn.close()
print(f"  Batteries: {mid_batteries} (+{mid_batteries - initial_batteries})")
print(f"  Variables: {mid_variables} (+{mid_variables - initial_variables})")
print()

# Run rollback script
print("=" * 60)
print("STEP 2: RUNNING ROLLBACK SCRIPT")
print("=" * 60)
rollback_script = Path(__file__).parent.parent / 'scripts' / 'rollback_variables_batteries.py'

try:
    env = os.environ.copy()
    env['DATABASE_URL'] = database_url
    
    # Need to provide 'DELETE' confirmation via stdin
    result = subprocess.run(
        [sys.executable, str(rollback_script), '--mappings-dir', str(mappings_dir)],
        env=env,
        input='DELETE\n',
        capture_output=False,
        text=True
    )
    
    if result.returncode != 0:
        print(f"\n✗ Rollback script failed with exit code {result.returncode}")
        sys.exit(1)
    
except Exception as e:
    print(f"✗ Error running rollback script: {e}")
    sys.exit(1)

# Check final state
print()
print("Database state after rollback:")
conn = psycopg2.connect(database_url)
cur = conn.cursor()
cur.execute("SELECT COUNT(*) FROM batteries")
final_batteries = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM variables")
final_variables = cur.fetchone()[0]
cur.close()
conn.close()
print(f"  Batteries: {final_batteries}")
print(f"  Variables: {final_variables}")
print()

# Verify round-trip success
print("=" * 60)
if final_batteries == initial_batteries and final_variables == initial_variables:
    print("✓ ROUND-TRIP SUCCESS!")
    print("=" * 60)
    print(f"Database returned to initial state:")
    print(f"  Batteries: {initial_batteries} → {mid_batteries} → {final_batteries} ✓")
    print(f"  Variables: {initial_variables} → {mid_variables} → {final_variables} ✓")
    sys.exit(0)
else:
    print("✗ ROUND-TRIP FAILED!")
    print("=" * 60)
    print(f"Database did NOT return to initial state:")
    print(f"  Batteries: {initial_batteries} → {mid_batteries} → {final_batteries}")
    print(f"  Variables: {initial_variables} → {mid_variables} → {final_variables}")
    sys.exit(1)
