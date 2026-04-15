#!/usr/bin/env python3
"""
Test update_variables_batteries.py with invalid mappings.

This script tests that the update script correctly detects and rejects
various types of invalid mapping configurations.

Uses dynamic fixtures: copies valid mappings, mutates them to be invalid,
runs test, then cleans up.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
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

# Global flag for verbose output
VERBOSE = False


def create_temp_mappings():
    """
    Create temporary directory with copy of valid test mappings.
    
    Returns:
        Path: Path to temporary mappings directory
    """
    # Create temp directory
    temp_dir = Path(tempfile.mkdtemp(prefix='test_mappings_'))
    
    # Copy valid mappings
    source_mappings = Path(__file__).parent / 'mappings'
    
    for wave_pop_dir in source_mappings.iterdir():
        if wave_pop_dir.is_dir():
            dest_dir = temp_dir / wave_pop_dir.name
            shutil.copytree(wave_pop_dir, dest_dir)
    
    return temp_dir


def run_update_script(mappings_dir):
    """
    Run update script with specified mappings directory.
    
    Args:
        mappings_dir: Path to mappings directory
        
    Returns:
        subprocess.CompletedProcess: Result with returncode, stdout, stderr
    """
    update_script = Path(__file__).parent.parent / 'scripts' / 'update_variables_batteries.py'
    
    env = os.environ.copy()
    env['DATABASE_URL'] = database_url
    
    result = subprocess.run(
        [sys.executable, str(update_script), '--mappings-dir', str(mappings_dir)],
        env=env,
        capture_output=True,
        text=True
    )
    
    return result


def run_invalid_mapping_test(test_name, mutation_fn, expected_error_pattern):
    """
    Test helper that creates invalid mapping, runs update, verifies failure.
    
    Args:
        test_name: Name of test for reporting
        mutation_fn: Function that mutates mappings to be invalid
        expected_error_pattern: String that should appear in error output
        
    Returns:
        bool: True if test passed, False otherwise
    """
    print(f"\n{'='*60}")
    print(f"TEST: {test_name}")
    print(f"{'='*60}")
    
    temp_dir = None
    try:
        # Create temp mappings
        temp_dir = create_temp_mappings()
        print(f"Created temp mappings at: {temp_dir}")
        
        # Apply mutation
        print(f"Applying mutation...")
        mutation_fn(temp_dir)
        
        # Run update script
        print(f"Running update script (should fail)...")
        result = run_update_script(temp_dir)
        
        # Check it failed
        if result.returncode == 0:
            print(f"✗ FAILED: Script succeeded when it should have failed")
            print(f"STDOUT:\n{result.stdout}")
            return False
        
        # Check error message
        combined_output = result.stdout + result.stderr
        if expected_error_pattern not in combined_output:
            print(f"✗ FAILED: Expected error pattern not found")
            print(f"Expected pattern: '{expected_error_pattern}'")
            print(f"Actual output:\n{combined_output}")
            return False
        
        print(f"✓ PASSED: Script failed as expected with correct error")
        if VERBOSE:
            print(f"\nFull output:")
            print("-" * 60)
            print(combined_output)
            print("-" * 60)
        else:
            print(f"Error excerpt: ...{expected_error_pattern}...")
        return True
        
    except Exception as e:
        print(f"✗ FAILED: Exception during test: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # Cleanup temp directory
        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir)
            print(f"Cleaned up temp directory")


# =============================================================================
# TEST CASES
# =============================================================================

def test_invalid_ordering_wave_gap():
    """Test 1: Invalid ordering - wave gap (w18, w20 without w19)"""
    
    def mutate(mappings_dir):
        # Rename BOTH w19_experts and w19_public to w20
        # This creates a wave gap: w18 → w20 (missing w19)
        
        # Rename w19_experts to w20_experts
        experts_old = mappings_dir / 'w19_experts'
        experts_new = mappings_dir / 'w20_experts'
        experts_old.rename(experts_new)
        
        # Update wave number in w20_experts survey.json
        survey_file = experts_new / 'survey.json'
        with open(survey_file) as f:
            survey = json.load(f)
        survey['wave'] = 20
        with open(survey_file, 'w') as f:
            json.dump(survey, f, indent=2)
        
        # Rename w19_public to w20_public
        public_old = mappings_dir / 'w19_public'
        public_new = mappings_dir / 'w20_public'
        public_old.rename(public_new)
        
        # Update wave number in w20_public survey.json
        survey_file = public_new / 'survey.json'
        with open(survey_file) as f:
            survey = json.load(f)
        survey['wave'] = 20
        with open(survey_file, 'w') as f:
            json.dump(survey, f, indent=2)
    
    return run_invalid_mapping_test(
        "Invalid ordering - wave gap",
        mutate,
        "Wave gap detected"
    )


def test_invalid_ordering_public_before_experts():
    """Test 1: Invalid ordering - public before experts in same wave"""
    
    def mutate(mappings_dir):
        # This test actually can't happen with proper directory names
        # because ordering is determined by directory names (w{wave}_{population})
        # and experts < public alphabetically
        # Instead, test missing experts wave-population
        
        # Remove w18_experts directory entirely
        exp_dir = mappings_dir / 'w18_experts'
        shutil.rmtree(exp_dir)
    
    return run_invalid_mapping_test(
        "Invalid ordering - missing experts, public exists",
        mutate,
        "experts is missing"
    )


def test_column_no_mapping_state():
    """Test 2: Column not mapped to any state"""
    
    def mutate(mappings_dir):
        survey_file = mappings_dir / 'w18_experts' / 'survey.json'
        with open(survey_file) as f:
            survey = json.load(f)
        
        # Add a column with no mapping state
        survey['column_map'].append({
            'column_name': 'unmapped_column'
        })
        
        with open(survey_file, 'w') as f:
            json.dump(survey, f, indent=2)
    
    return run_invalid_mapping_test(
        "Column with no mapping state",
        mutate,
        "No mapping state set"
    )


def test_column_multiple_mapping_states():
    """Test 2: Column mapped to multiple states"""
    
    def mutate(mappings_dir):
        survey_file = mappings_dir / 'w18_experts' / 'survey.json'
        with open(survey_file) as f:
            survey = json.load(f)
        
        # Modify first column to have multiple states
        survey['column_map'][0]['matched_variable'] = 'perf_elections_free'
        survey['column_map'][0]['exclude'] = True  # Now has both matched and excluded
        
        with open(survey_file, 'w') as f:
            json.dump(survey, f, indent=2)
    
    return run_invalid_mapping_test(
        "Column with multiple mapping states",
        mutate,
        "Multiple mapping states set"
    )


def test_matched_variable_not_in_db():
    """Test 3: Matched variable doesn't exist in database"""
    
    def mutate(mappings_dir):
        survey_file = mappings_dir / 'w18_experts' / 'survey.json'
        with open(survey_file) as f:
            survey = json.load(f)
        
        # Change matched variable to nonexistent one
        survey['column_map'][0]['matched_variable'] = 'nonexistent_variable_xyz'
        
        with open(survey_file, 'w') as f:
            json.dump(survey, f, indent=2)
    
    return run_invalid_mapping_test(
        "Matched variable not in database",
        mutate,
        "does not exist in variables table"
    )


def test_new_variable_missing_required_field():
    """Test 4: New variable missing required field"""
    
    def mutate(mappings_dir):
        new_vars_file = mappings_dir / 'w18_experts' / 'new_variables.json'
        with open(new_vars_file) as f:
            new_vars = json.load(f)
        
        # Remove required field 'question_text'
        del new_vars[0]['question_text']
        
        with open(new_vars_file, 'w') as f:
            json.dump(new_vars, f, indent=2)
    
    return run_invalid_mapping_test(
        "New variable missing required field",
        mutate,
        "Missing or empty"
    )


def test_new_variable_already_exists():
    """Test 5: New variable already exists in database"""
    
    def mutate(mappings_dir):
        # Change w18_experts new variable to reference an existing variable
        survey_file = mappings_dir / 'w18_experts' / 'survey.json'
        with open(survey_file) as f:
            survey = json.load(f)
        
        # Change NEW_VARIABLE to reference existing variable name
        survey['column_map'][1]['new_variable'] = 'perf_elections_free'  # This exists in seed data
        
        with open(survey_file, 'w') as f:
            json.dump(survey, f, indent=2)
        
        # Update new_variables.json to match
        new_vars_file = mappings_dir / 'w18_experts' / 'new_variables.json'
        with open(new_vars_file) as f:
            new_vars = json.load(f)
        
        new_vars[0]['variable_name'] = 'perf_elections_free'
        
        with open(new_vars_file, 'w') as f:
            json.dump(new_vars, f, indent=2)
    
    return run_invalid_mapping_test(
        "New variable already exists in database",
        mutate,
        "already exist in database"
    )


def test_orphaned_new_variable():
    """Test 6: Entry in new_variables.json not referenced in column_map"""
    
    def mutate(mappings_dir):
        new_vars_file = mappings_dir / 'w18_experts' / 'new_variables.json'
        with open(new_vars_file) as f:
            new_vars = json.load(f)
        
        # Add orphaned variable
        new_vars.append({
            'variable_name': 'orphaned_var',
            'question_text': 'This variable is not referenced',
            'description': 'Orphaned',
            'battery_name': 'test_battery',
            'type': 'integer',
            'quirks': ''
        })
        
        with open(new_vars_file, 'w') as f:
            json.dump(new_vars, f, indent=2)
    
    return run_invalid_mapping_test(
        "Orphaned entry in new_variables.json",
        mutate,
        "Orphaned entries in new_variables.json"
    )


def test_orphaned_new_battery():
    """Test 7: Entry in new_batteries.json not referenced by any new variable"""
    
    def mutate(mappings_dir):
        new_bats_file = mappings_dir / 'w18_experts' / 'new_batteries.json'
        with open(new_bats_file) as f:
            new_bats = json.load(f)
        
        # Add orphaned battery
        new_bats.append({
            'battery_name': 'orphaned_battery',
            'description': 'This battery is not used by any variable',
            'question_prefix': '',
            'description_prefix': '',
            'battery_group': None
        })
        
        with open(new_bats_file, 'w') as f:
            json.dump(new_bats, f, indent=2)
    
    return run_invalid_mapping_test(
        "Orphaned entry in new_batteries.json",
        mutate,
        "Orphaned entries in new_batteries.json"
    )


# =============================================================================
# MAIN
# =============================================================================

def main():
    """Run all invalid mapping tests."""
    global VERBOSE
    
    parser = argparse.ArgumentParser(
        description='Test update_variables_batteries.py with invalid mappings'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Show full error output for each test'
    )
    args = parser.parse_args()
    
    VERBOSE = args.verbose
    
    print("=" * 60)
    print("INVALID MAPPING TESTS")
    if VERBOSE:
        print("(VERBOSE MODE - showing full output)")
    print("=" * 60)
    print(f"Target database: {database_url}")
    print()
    
    tests = [
        test_invalid_ordering_wave_gap,
        test_invalid_ordering_public_before_experts,
        test_column_no_mapping_state,
        test_column_multiple_mapping_states,
        test_matched_variable_not_in_db,
        test_new_variable_missing_required_field,
        test_new_variable_already_exists,
        test_orphaned_new_variable,
        test_orphaned_new_battery,
    ]
    
    results = []
    for test in tests:
        passed = test()
        results.append((test.__doc__.split(':')[1].strip(), passed))
    
    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    passed_count = sum(1 for _, passed in results if passed)
    total_count = len(results)
    
    for test_name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {test_name}")
    
    print()
    print(f"Passed: {passed_count}/{total_count}")
    
    if passed_count == total_count:
        print("\n✓ ALL TESTS PASSED!")
        sys.exit(0)
    else:
        print(f"\n✗ {total_count - passed_count} TEST(S) FAILED")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(1)
