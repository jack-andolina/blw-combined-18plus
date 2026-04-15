#!/usr/bin/env python3
"""
Test update_variables_batteries.py with valid test mappings.

This script ONLY works with the test database by explicitly loading .env.test.
It will NEVER touch the production database.

Tests the happy path where all mappings are valid.
"""

import os
import sys
import subprocess
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

from dotenv import load_dotenv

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
print("TEST: UPDATE SCRIPT WITH VALID MAPPINGS")
print("=" * 60)
print(f"Target database: {database_url}")
print(f"Mappings directory: test/mappings")
print()

# Run update script with test mappings
script_path = Path(__file__).parent.parent / 'scripts' / 'update_variables_batteries.py'
mappings_dir = Path(__file__).parent / 'mappings'

try:
    # Run the script with DATABASE_URL set and --mappings-dir flag
    env = os.environ.copy()
    env['DATABASE_URL'] = database_url
    
    result = subprocess.run(
        [sys.executable, str(script_path), '--mappings-dir', str(mappings_dir)],
        env=env,
        capture_output=False,
        text=True
    )
    
    sys.exit(result.returncode)
    
except Exception as e:
    print(f"✗ Error running update script: {e}")
    sys.exit(1)
