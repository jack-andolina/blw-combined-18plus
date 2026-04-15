# Processed Marker File System

## Summary

Added a `.processed` marker file system to track which wave-populations have been successfully processed. This enables incremental database updates in your RA workflow.

## How It Works

**After successful processing:**
- Script creates `mappings/w{wave}_{population}/.processed` marker file

**On subsequent runs:**
- Script skips directories with `.processed` markers
- Only new (unmarked) mappings are processed

**On rollback:**
- Removed data from database
- Deletes `.processed` markers for rolled-back mappings

## Your Workflow Now

```bash
# 1. RA completes w18_experts
# Supervisor reviews and approves

python scripts/update_variables_batteries.py
# Processes w18_experts ✓
# Creates mappings/w18_experts/.processed

# 2. RA completes w18_public  
# Supervisor reviews and approves

python scripts/update_variables_batteries.py
# Skips w18_experts (already processed)
# Processes w18_public ✓
# Creates mappings/w18_public/.processed

# 3. RA completes w19_experts
# Supervisor reviews and approves

python scripts/update_variables_batteries.py
# Skips w18_experts, w18_public
# Processes w19_experts ✓
# Creates mappings/w19_experts/.processed

# And so on...
```

## CLI Options

**Default behavior (skip processed):**
```bash
python scripts/update_variables_batteries.py
```

**Force reprocess all (ignore markers):**
```bash
python scripts/update_variables_batteries.py --force
```
*Note: Will fail validation if variables already exist in database*

**Custom mappings directory:**
```bash
python scripts/update_variables_batteries.py --mappings-dir test/mappings
```

## Output Examples

**First run:**
```
Step 2: Validating mappings directory...
  Found 4 mappings to process
  ✓ Mapping ordering is valid
```

**Second run (all processed):**
```
Step 2: Validating mappings directory...
  Skipped 4 already-processed mappings
    - w18_experts
    - w18_public
    - w19_experts
    - w19_public
  No mappings to process.
```

**Second run (partial processed):**
```
Step 2: Validating mappings directory...
  Skipped 2 already-processed mappings
    - w18_experts
    - w18_public
  Found 2 mappings to process
  ✓ Mapping ordering is valid
```

## Rollback

Rollback now removes markers:

```bash
python scripts/rollback_variables_batteries.py

# ... validation output ...

Removing .processed markers...
  Removed marker for w18_experts
  Removed marker for w18_public
  ✓ Removed 2 .processed markers

Summary:
  Variables deleted: 4
  Batteries deleted: 1
  Markers removed: 2
```

After rollback, those wave-populations can be reprocessed.

## Safety

✅ Prevents duplicate processing  
✅ Only processes new mappings  
✅ Rollback removes markers so mappings can be reprocessed  
✅ `--force` flag available if needed (but validation will catch duplicates)  
✅ Marker files are simple text files (easy to inspect/manage manually if needed)
