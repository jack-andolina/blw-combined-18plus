# BLW Combined Database Project

## Purpose

The **Bright Line Watch (BLW) Combined Database** consolidates survey data from multiple waves of BLW surveys into a single, queryable PostgreSQL database. This solves the problem of having to manually track and merge data across dozens of separate datafiles (one for each wave-population combination).

### The Problem It Solves

- BLW surveys are fielded in multiple waves, each with separate files for experts and public populations
- The same question across waves often uses different variable names in raw datafiles
- Example: "Politicians who lose free and fair elections will concede defeat" appears as:
  - `Q2.6_30` in expert surveys
  - `statements_30` or `statements_US_7` in public surveys (varies by wave)
- Researchers need to track these mappings manually to analyze trends over time

### The Solution

A unified database where:

- All survey questions are standardized with consistent variable names
- Responses from all waves and populations are accessible in one place
- Users can query arbitrary subsets (specific waves, populations, subgroups)

## Current Status

- Database populated through **Wave 17** (both experts and public)
- Current work: Adding **Wave 18+** data incrementally

## Database Schema

### Core Tables

**battery_groups**: Hierarchical grouping of question batteries

- `group_name` (PK): Unique identifier
- `group_description`: What this group contains
- `parent_battery_group`: For nested grouping

**batteries**: Collections of related questions

- `battery_name` (PK): Unique identifier
- `description`: What the battery measures
- `question_prefix`: Common text before each question
- `description_prefix`: Common text in descriptions
- `battery_group`: Links to battery_groups

**variables**: Individual survey questions

- `variable_name` (PK): Standardized name across all waves
- `question_text`: The actual question asked
- `description`: Brief description
- `quirks`: Notes about special handling
- `battery_name`: Links to batteries
- `type`: datatype (text, integer, timestamp, numeric)

**variables_values_labels**: Value coding for categorical variables

- Maps coded values (e.g., 1, 2, 3) to labels (e.g., "Strongly agree", "Agree")
- Composite PK: (variable_name, value, label)

**surveys**: Metadata for each wave-population

- `survey_id` (auto-generated)
- `wave`: Wave number (18, 19, 20...)
- `population`: "experts" or "public"
- `survey_type`: Additional categorization
- `raw_data_file`: Stored SPSS/Stata file (bytea)
- `id_column_name`: Which column identifies respondents

**variable_name_map**: Maps standardized to raw variable names

- Links `variable_name` to `survey_specific_name` for each survey

**responses**: The actual survey data

- `identifier`: Respondent ID from raw data
- `survey_id`: Which survey
- `variable_name`: Which question
- `response`: The answer (stored as text)

## Key Concepts

### Wave-Population

A **wave-population** is one survey administration:

- **Wave**: Survey iteration (numbered sequentially: 18, 19, 20...)
- **Population**: Either "experts" (political science experts) or "public" (general population)
- Example: "wave 18 experts" or "w18_experts"

### Column Mapping States

When processing raw datafiles, each column is mapped to one state:

- **EXCLUDED**: Technical data we don't want (timing info, metadata)
- **MATCHED_VARIABLE**: Question already in database from earlier wave
- **NEW_VARIABLE**: New question appearing for first time

### Batteries and Battery Groups

- **Battery**: A set of related questions (e.g., all questions about election integrity)
- **Battery Group**: Higher-level organization of batteries

## Workflow for Adding New Wave-Population

### Two-Pass Approach

The database population process uses a **two-pass approach** across all wave-populations starting with Wave 18:

**Pass 1: Questions & Batteries (Current Phase)**

- Process ALL wave-populations sequentially to add only `variables` and `batteries` tables
- Standardizes what questions exist and how they're organized
- Does NOT update: `variables_values_labels`, `surveys`, `variable_name_map`, or `responses` tables

**Pass 2: Value Labels & Responses (Future Phase)**

- After Pass 1 completes for all wave-populations, return to wave 18 experts
- Process variations in value coding across wave-populations
- Populate remaining tables: `variables_values_labels`, `surveys`, `variable_name_map`, `responses`

**Note**: `battery_groups` table can be updated ad-hoc after all wave-populations are complete.

### Rules

1. Process waves sequentially (don't skip)
2. Within each wave: experts first, then public
3. During Pass 1, focus only on column mapping and question identification
4. Get approval before moving to next wave-population

### Pass 1 Workflow Steps

**Step 0: Setup (one-time)**

- Clone repository
- Get `.env` file from Stu (contains DATABASE_URL—NEVER share!)
- Create venv: `python -m venv .venv`
- Activate: `source .venv/bin/activate`
- Install: `pip install -r requirements.txt`

**Step 1: Initialize Mapping Files**

For each wave-population, run the initialization script:

```bash
python scripts/initialize_survey_mapping.py raw-data/w{wave}_{population}.sav
```

Creates scaffolding in `mappings/w{wave}_{population}/`:

- `survey.json`: Core mapping file with column_map
- `new_variables.json`: New questions to add
- `new_batteries.json`: New batteries to add
- `new_battery_groups.json`: New battery groups (not used in Pass 1)
- `new_variables_values_labels.json`: Value labels (not used in Pass 1)

**Step 2: Map Columns**

Edit `survey.json` → `column_map` array. For each column, set exactly ONE of:

- `exclude: true` (technical data to skip)
- `matched_variable: "variable_name"` (existing question in database)
- `new_variable: "new_variable_name"` (new question to add)

**Step 3: Define New Questions**

For each column mapped to NEW_VARIABLE:

1. Add entry to `new_variables.json` with required fields:
   - `variable_name`: Must match the value in column_map
   - `question_text`: The actual question (excluding battery prefix)
   - `description`: Brief description
   - `battery_name`: Which battery this belongs to
   - `type`: Data type (text, integer, numeric, timestamp)
   - `quirks`: (optional) Notes about special handling

2. If the battery is new, add entry to `new_batteries.json`:
   - `battery_name`: Unique identifier
   - `description`: What the battery measures
   - `question_prefix`: (optional) Common text before each question
   - `description_prefix`: (optional) Common text in descriptions
   - `battery_group`: (optional) Link to battery group

Use helper scripts to explore existing batteries and variables:

```bash
python scripts/list-batteries.py
python scripts/list-variables.py --battery "search term"
```

**Step 4: Update Database**

After completing column mapping for one or more wave-populations, run:

```bash
python scripts/update_variables_batteries.py
```

This script:

1. Validates all mappings in `mappings/` directory are properly ordered
2. For each mapping, validates:
   - Column map is complete (every column mapped to one state)
   - All MATCHED_VARIABLE references exist in database
   - All NEW_VARIABLE entries have complete information
   - No orphaned entries in `new_variables.json` or `new_batteries.json`
   - All new entries are genuinely new (not already in database)
3. Updates database in atomic transactions:
   - Inserts new batteries from `new_batteries.json`
   - Inserts new variables from `new_variables.json`
   - Rolls back all changes if any insertion fails

The script processes mappings sequentially, so NEW_VARIABLE entries from earlier wave-populations become valid MATCHED_VARIABLE targets for later ones.

**Step 5: Iterate**

Repeat Steps 1-4 for each subsequent wave-population until all are complete.

## File Structure

```
├── raw-data/              # Original SPSS (.sav) and Stata (.dta) files
│   ├── w18_experts.sav
│   ├── w18_public.dta
│   └── ...
├── mappings/              # Generated during processing (gitignored)
│   └── w{wave}_{population}/
│       ├── survey.json
│       ├── new_variables.json
│       └── ...
├── scripts/               # Python utilities
│   ├── initialize_survey_mapping.py  # Step 1: Scaffold mapping files
│   ├── update_variables_batteries.py  # Step 4: Update DB with new questions/batteries
│   ├── db_utils.py                    # Database connection helpers
│   ├── list-variables.py              # Browse existing variables
│   ├── list-batteries.py              # Browse batteries
│   ├── list-battery-groups.py         # Browse battery groups
│   └── validate_value_labels.py       # Check value coding
├── tables.sql             # Database schema definition
├── requirements.txt       # Python dependencies
├── howto.md              # Detailed step-by-step instructions
└── .env                  # Database credentials (SECRET, not in git)
```

## Technology Stack

- **Database**: PostgreSQL with pg_trgm extension (fuzzy text search)
- **Language**: Python 3.12+
- **Key Dependencies**:
  - `pyreadstat`: Read SPSS (.sav) and Stata (.dta) files
  - `psycopg2-binary`: PostgreSQL adapter
  - `pandas`: Data manipulation
  - `python-dotenv`: Environment variable management
  - `rich`: Terminal formatting

## Helper Scripts

### Database Population

- `python scripts/initialize_survey_mapping.py <datafile>`: Initialize mapping files for a wave-population
- `python scripts/update_variables_batteries.py`: Validate and apply all mappings to update variables/batteries tables

### Browsing the Database

- `python scripts/list-variables.py`: View all variables
- `python scripts/list-batteries.py`: View all batteries
- `python scripts/list-battery-groups.py`: View battery groups
- `python scripts/validate_value_labels.py`: Check value label consistency

### Database Connection

All scripts use `db_utils.py` which:

- Loads DATABASE_URL from `.env`
- Provides connection pooling
- Returns results as dictionaries
- Handles errors gracefully

## Important Notes

### Security

- **NEVER commit or share .env file** (contains database credentials)
- .env must be obtained from Stu or Jack
- Exposure could allow database manipulation and incur costs

### Data Formats

- Raw data comes in SPSS (.sav) or Stata (.dta) format
- Both formats preserve variable labels and value labels
- Naming convention: `w{wave}_{population}.{ext}`
  - Example: `w23_public.sav`

### Search Capabilities

Database includes GIN indexes for fuzzy text matching:

- Search variable names, question text, descriptions
- Uses PostgreSQL pg_trgm extension
- Enables similarity queries in analysis

### Database Queries

**CRITICAL: DO NOT USE `psql` COMMAND-LINE TOOL IN COPILOT**

The `psql` command-line tool uses a pager (like `less`) that switches to an alternate screen buffer. When the pager exits, output disappears from the terminal's scrollback history, making it **invisible to Copilot**. This causes massive frustration and wasted time.

**ALWAYS use one of these alternatives instead:**

1. **PostgreSQL MCP Tools** (RECOMMENDED for ad-hoc queries):
   - VS Code PostgreSQL extension provides MCP (Model Context Protocol) tools
   - Best for interactive database exploration and one-off queries
   - Provides automatic schema validation and query planning
   - **Per-session workflow (Copilot does this automatically):**
     1. Load tools: `tool_search` with query "postgresql mcp" (only needed if tools not already loaded)
     2. List profiles: `mcp_pgsql-tools_pgsql_list_connection_profiles`
     3. Connect: `mcp_pgsql-tools_pgsql_connect` with the profile ID
     4. Once connected, use for all queries in the session
   - **Available tools:**
     - `mcp_pgsql-tools_pgsql_query`: Run SELECT queries with automatic validation
     - `mcp_pgsql-tools_pgsql_db_context`: Get complete database schema
     - `mcp_pgsql-tools_pgsql_query_plan`: Analyze query performance
     - `mcp_pgsql-tools_pgsql_modify`: Run INSERT/UPDATE/DELETE/DDL statements
     - `mcp_pgsql-tools_pgsql_list_databases`: List available databases
     - `mcp_pgsql-tools_pgsql_disconnect`: Close connection
   - **Example workflow:**
     ```
     1. tool_search("postgresql mcp")  # Load deferred tools
     2. mcp_pgsql-tools_pgsql_list_connection_profiles()
     3. mcp_pgsql-tools_pgsql_connect(profileId="...")
     4. mcp_pgsql-tools_pgsql_query(
          connectionId="mcp://...",
          query="SELECT variable_name, question_text FROM variables WHERE battery_name = 'partisanship and ideology'",
          ...
        )
     ```

2. **Python with `db_utils.py`** (RECOMMENDED for scripting):

   ```python
   from scripts.db_utils import execute_query
   result = execute_query("SELECT * FROM variables WHERE ...")
   ```

   - Already configured with DATABASE_URL from .env
   - Returns results as dictionaries for programmatic processing
   - Best for scripts that need to process results, batch operations, or combine queries with other Python logic
   - Works immediately with zero setup

3. **If you absolutely must use psql** (NOT RECOMMENDED):
   - Always disable pager: `psql "$DATABASE_URL" -P pager=off -c "SELECT ..."`
   - Write output to file first, then read the file
   - But seriously, just use MCP tools or Python instead

**When the user asks to "run a psql query" or "use psql":**

- **WARN THEM** that this will cause frustration due to the alternate buffer problem
- **SUGGEST** using MCP tools for ad-hoc queries or Python with `db_utils.py` for scripting
- If they insist on psql, use `-P pager=off` and be prepared for output visibility issues

## Contact

- **Supervisors**: Stu or Jack
- Required for approval before advancing to next wave-population
