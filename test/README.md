# Test Directory

This directory contains scripts for testing the database update/rollback functionality against a test database.

## Files

- **test_connection.py**: Connects to test database and shows current state
- **seed_database.py**: Seeds test database with baseline data (4 batteries, 15 variables)
- **clear_database.py**: Empties all tables in test database
- **test_update_valid.py**: Tests update script with valid mappings
- **test_roundtrip_valid.py**: Tests update → rollback round-trip with valid mappings
- **test_update_invalid.py**: Tests update script validation with invalid mappings (9 test cases)
- **mappings/**: Test mapping files for w18_experts, w18_public, w19_experts, w19_public

## Safety Features

All scripts:
- **EXPLICITLY load .env.test** (not .env)
- **Check that DATABASE_URL contains 'blw-combined-test'**
- **Refuse to run if connecting to production database**

## Usage

### Testing Workflow for update_variables_batteries.py

To test the update script with valid mappings:

```bash
# Step 1: Seed the test database with baseline data
python test/seed_database.py

# Step 2: Run the update script test
python test/test_update_valid.py

# Step 3: Clear all tables to reset for next test
python test/clear_database.py
```

This workflow ensures:
- Clean baseline state (15 variables, 4 batteries)
- Update script processes 4 test mappings successfully
- Database is cleared for next test run

### Individual Script Usage

**Check test database status:**
```bash
python test/test_connection.py
```

**Seed test database:**
```bash
python test/seed_database.py
```

**Clear all tables:**
```bash
python test/clear_database.py
```

**Test update script:**
```bash
python test/test_update_valid.py
```

**Test round-trip (update + rollback):**
```bash
python test/test_roundtrip_valid.py
```

**Test validation with invalid mappings:**
```bash
python test/test_update_invalid.py
```

### Re-seed from scratch
If you need to reset the test database:
```bash
# Drop and recreate database
psql "postgresql://postgres:ZEMBflLrVOPmoklwSyDkcJpIwivqnTIw@hopper.proxy.rlwy.net:36724/postgres" -c "DROP DATABASE IF EXISTS \"blw-combined-test\";"
psql "postgresql://postgres:ZEMBflLrVOPmoklwSyDkcJpIwivqnTIw@hopper.proxy.rlwy.net:36724/postgres" -c "CREATE DATABASE \"blw-combined-test\";"

# Recreate schema
psql "postgresql://postgres:ZEMBflLrVOPmoklwSyDkcJpIwivqnTIw@hopper.proxy.rlwy.net:36724/blw-combined-test" -f tables.sql

# Re-seed data
python test/seed_database.py
```

## Test Database Baseline Data

The seed script creates:

### Batteries (4)
1. **democratic_performance**: Assessing US performance on characteristics of democracy (5 variables)
2. **election_ratings**: Overall ratings of election quality (3 variables)
3. **threat_assessments**: Assessment of threats to democracy (4 variables)
4. **expert_demographics**: Demographic information for expert respondents (3 variables)

### Variables (15 total)
These variables can be used in MATCHED_VARIABLE entries when creating test mappings.

Key variables to reference in tests:
- `perf_elections_free`
- `perf_media_independent`
- `perf_courts_independent`
- `rating_us_now`
- `rating_2020_election`
- `threat_foreign_interference`
- `threat_misinformation`
- `expert_party_id`

## Test Mappings

The `mappings/` directory contains minimal test mappings for 4 wave-populations:
- w18_experts, w18_public, w19_experts, w19_public

Each mapping has 2 columns:
- Column 1: MATCHED_VARIABLE (references existing variable)
- Column 2: NEW_VARIABLE (adds new variable to test_battery)

**Expected results after running test_update_valid.py:**
- Starting: 4 batteries, 15 variables
- After update: 5 batteries (+test_battery), 19 variables (+4 new variables)

The test validates:
- ✓ Sequential processing (w19 can reference variables added in w18)
- ✓ Battery reuse (w18_public doesn't re-add test_battery)
- ✓ MATCHED_VARIABLE references work
- ✓ NEW_VARIABLE insertions work
- ✓ Atomic transactions succeed

## Invalid Mapping Tests

**test_update_invalid.py** validates that the update script correctly rejects invalid mappings.

Uses dynamic fixtures:
1. Copies valid test mappings to temporary directory
2. Applies specific mutation to make them invalid
3. Runs update script with temp mappings
4. Verifies script fails with expected error
5. Cleans up temp directory (even if test fails)

**Test cases (9 total):**

1. **Invalid ordering - wave gap**: Mappings skip a wave (w18, w20 without w19)
2. **Invalid ordering - missing experts**: Wave has public but no experts
3. **Column with no mapping state**: Column not mapped to EXCLUDED, MATCHED_VARIABLE, or NEW_VARIABLE
4. **Column with multiple states**: Column mapped to both MATCHED_VARIABLE and EXCLUDED
5. **Matched variable not in DB**: MATCHED_VARIABLE references nonexistent variable
6. **New variable missing field**: New variable entry missing required field (question_text)
7. **New variable already exists**: NEW_VARIABLE name already in database
8. **Orphaned new_variables.json entry**: Variable in new_variables.json not referenced in column_map
9. **Orphaned new_batteries.json entry**: Battery in new_batteries.json not used by any new variable

**Expected result:** All 9 tests should pass (script correctly rejects each invalid case)

## Next Steps

**Completed:**
- ✓ Valid mapping tests (test_update_valid.py)
- ✓ Round-trip tests (test_roundtrip_valid.py)
- ✓ Invalid mapping validation tests (test_update_invalid.py - 9 cases)

**Future work:**
- Test rollback script with Pass 2 data present (should refuse)
- Test edge cases (empty mappings directory, malformed JSON, etc.)
- Integration tests with real wave data
