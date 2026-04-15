#!/usr/bin/env python3
"""
Test the .processed marker file system.

This test verifies:
1. update_variables_batteries.py creates .processed markers after successful insertion
2. Subsequent runs skip mappings with .processed markers
3. --force flag reprocesses all mappings (ignoring markers)
4. rollback_variables_batteries.py removes .processed markers
"""

import subprocess
import sys
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

from dotenv import load_dotenv
import psycopg2

# EXPLICITLY load .env.test
env_test_path = Path(__file__).parent.parent / '.env.test'
load_dotenv(env_test_path)

# Verify we're using test database
import os
db_url = os.getenv('DATABASE_URL', '')
if 'blw-combined-test' not in db_url:
    print("ERROR: Not using test database!")
    print(f"DATABASE_URL: {db_url}")
    sys.exit(1)

print("=" * 70)
print("PROCESSED MARKER FILE SYSTEM TEST")
print("=" * 70)
print(f"Using database: {db_url.split('@')[1]}\n")

# Get paths
project_root = Path(__file__).parent.parent
test_mappings_dir = project_root / 'test' / 'mappings'
update_script = project_root / 'scripts' / 'update_variables_batteries.py'
rollback_script = project_root / 'scripts' / 'rollback_variables_batteries.py'

# Helper to check for markers
def check_markers():
    """Return list of mappings with .processed markers."""
    markers = []
    for mapping_dir in test_mappings_dir.iterdir():
        if mapping_dir.is_dir():
            marker = mapping_dir / '.processed'
            if marker.exists():
                markers.append(mapping_dir.name)
    return sorted(markers)

# Helper to count database rows
def count_db_rows():
    """Count batteries and variables in database."""
    conn = psycopg2.connect(db_url)
    cur = conn.cursor()
    
    cur.execute("SELECT COUNT(*) FROM batteries")
    batteries = cur.fetchone()[0]
    
    cur.execute("SELECT COUNT(*) FROM variables")
    variables = cur.fetchone()[0]
    
    cur.close()
    conn.close()
    
    return batteries, variables

print("=" * 70)
print("TEST 1: First run creates .processed markers")
print("=" * 70)

# Clear any existing markers
print("Clearing any existing .processed markers...")
for mapping_dir in test_mappings_dir.iterdir():
    if mapping_dir.is_dir():
        marker = mapping_dir / '.processed'
        if marker.exists():
            marker.unlink()
            print(f"  Removed {mapping_dir.name}/.processed")

markers_before = check_markers()
print(f"\nMarkers before: {markers_before}")

db_before = count_db_rows()
print(f"Database before: {db_before[0]} batteries, {db_before[1]} variables")

print("\nRunning update script...")
result = subprocess.run(
    [sys.executable, str(update_script), '--mappings-dir', str(test_mappings_dir)],
    capture_output=True,
    text=True
)

if result.returncode != 0:
    print("✗ FAILED: Update script failed")
    print("STDOUT:", result.stdout)
    print("STDERR:", result.stderr)
    sys.exit(1)

markers_after = check_markers()
db_after = count_db_rows()

print(f"\nMarkers after: {markers_after}")
print(f"Database after: {db_after[0]} batteries, {db_after[1]} variables")

if len(markers_after) == 4:
    print("✓ PASSED: All 4 mappings have .processed markers")
else:
    print(f"✗ FAILED: Expected 4 markers, found {len(markers_after)}")
    sys.exit(1)

if db_after[0] > db_before[0] and db_after[1] > db_before[1]:
    print(f"✓ PASSED: Database updated ({db_after[0] - db_before[0]} batteries, {db_after[1] - db_before[1]} variables added)")
else:
    print("✗ FAILED: Database not updated")
    sys.exit(1)

print("\n" + "=" * 70)
print("TEST 2: Second run skips processed mappings")
print("=" * 70)

db_before_2 = count_db_rows()
print(f"Database before: {db_before_2[0]} batteries, {db_before_2[1]} variables")

print("\nRunning update script again (should skip all)...")
result = subprocess.run(
    [sys.executable, str(update_script), '--mappings-dir', str(test_mappings_dir)],
    capture_output=True,
    text=True
)

if result.returncode != 0:
    print("✗ FAILED: Update script failed")
    print("STDOUT:", result.stdout)
    print("STDERR:", result.stderr)
    sys.exit(1)

db_after_2 = count_db_rows()
print(f"Database after: {db_after_2[0]} batteries, {db_after_2[1]} variables")

if "Skipped 4 already-processed mappings" in result.stdout:
    print("✓ PASSED: Script reported skipping 4 mappings")
else:
    print("✗ FAILED: Script did not report skipping mappings")
    print("Output:", result.stdout)
    sys.exit(1)

if db_after_2 == db_before_2:
    print("✓ PASSED: Database unchanged (no duplicate insertions)")
else:
    print("✗ FAILED: Database changed when it shouldn't have")
    sys.exit(1)

print("\n" + "=" * 70)
print("TEST 3: --force flag reprocesses all mappings")
print("=" * 70)

print("This test expects validation failure (orphaned entries or duplicate check)")
print("Running update script with --force...")
result = subprocess.run(
    [sys.executable, str(update_script), '--mappings-dir', str(test_mappings_dir), '--force'],
    capture_output=True,
    text=True
)

if result.returncode == 1:  # Should fail validation
    # Could fail either orphan check or genuinely_new check
    if "Orphaned entries" in result.stdout or "already exist in database" in result.stdout:
        print("✓ PASSED: --force flag attempted to reprocess (correctly failed validation)")
    else:
        print("✗ FAILED: Unexpected error")
        print("Output:", result.stdout)
        sys.exit(1)
else:
    print("✗ FAILED: Should have failed validation but didn't")
    print("Output:", result.stdout)
    sys.exit(1)

print("\n" + "=" * 70)
print("TEST 4: Rollback removes .processed markers")
print("=" * 70)

markers_before_rollback = check_markers()
db_before_rollback = count_db_rows()
print(f"Markers before: {markers_before_rollback}")
print(f"Database before: {db_before_rollback[0]} batteries, {db_before_rollback[1]} variables")

print("\nRunning rollback script...")
# Use echo to provide "DELETE" confirmation
result = subprocess.run(
    f'echo "DELETE" | {sys.executable} {rollback_script} --mappings-dir {test_mappings_dir}',
    shell=True,
    capture_output=True,
    text=True
)

if result.returncode != 0:
    print("✗ FAILED: Rollback script failed")
    print("STDOUT:", result.stdout)
    print("STDERR:", result.stderr)
    sys.exit(1)

markers_after_rollback = check_markers()
db_after_rollback = count_db_rows()
print(f"\nMarkers after: {markers_after_rollback}")
print(f"Database after: {db_after_rollback[0]} batteries, {db_after_rollback[1]} variables")

if len(markers_after_rollback) == 0:
    print("✓ PASSED: All .processed markers removed")
else:
    print(f"✗ FAILED: {len(markers_after_rollback)} markers still exist")
    print(f"Remaining: {markers_after_rollback}")
    sys.exit(1)

if db_after_rollback == db_before:
    print(f"✓ PASSED: Database rolled back to initial state")
else:
    print("✗ FAILED: Database not properly rolled back")
    sys.exit(1)

print("\n" + "=" * 70)
print("✓ ALL TESTS PASSED!")
print("=" * 70)
print("\nSummary:")
print("  - .processed markers created after successful processing")
print("  - Already-processed mappings skipped on subsequent runs")
print("  - --force flag allows reprocessing (validation catches duplicates)")
print("  - Rollback removes .processed markers")
