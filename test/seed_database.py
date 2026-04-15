#!/usr/bin/env python3
"""
Seed test database with baseline data.

This script ONLY writes to the test database by explicitly loading .env.test.
It will NEVER touch the production database.

Creates sample batteries and variables to simulate existing data from waves 1-17.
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
print("SEEDING TEST DATABASE")
print("=" * 60)
print(f"Target: {database_url}")
print()

# Define seed data
BATTERIES = [
    {
        'battery_name': 'democratic_performance',
        'description': 'Assessing US performance on characteristics of democracy',
        'question_prefix': 'How well does the following statement describe the United States as of today?',
        'description_prefix': 'Assessment of US performance:',
        'battery_group': None
    },
    {
        'battery_name': 'election_ratings',
        'description': 'Overall ratings of election quality',
        'question_prefix': 'On a scale from 0-100, how would you rate',
        'description_prefix': 'Rating of',
        'battery_group': None
    },
    {
        'battery_name': 'threat_assessments',
        'description': 'Assessment of threats to democracy',
        'question_prefix': 'How serious a threat is',
        'description_prefix': 'Threat level:',
        'battery_group': None
    },
    {
        'battery_name': 'expert_demographics',
        'description': 'Demographic information for expert respondents',
        'question_prefix': '',
        'description_prefix': '',
        'battery_group': None
    }
]

VARIABLES = [
    # democratic_performance battery
    {
        'variable_name': 'perf_elections_free',
        'question_text': 'Elections are free from government manipulation',
        'description': 'Elections are free from government manipulation',
        'quirks': '',
        'battery_name': 'democratic_performance',
        'type': 'integer'
    },
    {
        'variable_name': 'perf_media_independent',
        'question_text': 'The media is independent from government control',
        'description': 'Media independence from government',
        'quirks': '',
        'battery_name': 'democratic_performance',
        'type': 'integer'
    },
    {
        'variable_name': 'perf_courts_independent',
        'question_text': 'Courts are independent from political influence',
        'description': 'Judicial independence',
        'quirks': '',
        'battery_name': 'democratic_performance',
        'type': 'integer'
    },
    {
        'variable_name': 'perf_officials_accountable',
        'question_text': 'Government officials are held accountable for misconduct',
        'description': 'Official accountability',
        'quirks': '',
        'battery_name': 'democratic_performance',
        'type': 'integer'
    },
    {
        'variable_name': 'perf_equal_voting',
        'question_text': 'All citizens have equal voting rights',
        'description': 'Equality in voting rights',
        'quirks': '',
        'battery_name': 'democratic_performance',
        'type': 'integer'
    },
    
    # election_ratings battery
    {
        'variable_name': 'rating_us_now',
        'question_text': 'the United States as a democracy today',
        'description': 'Rating of US democracy currently',
        'quirks': '',
        'battery_name': 'election_ratings',
        'type': 'integer'
    },
    {
        'variable_name': 'rating_us_5years',
        'question_text': 'the United States as a democracy in 5 years',
        'description': 'Rating of US democracy in 5 years',
        'quirks': '',
        'battery_name': 'election_ratings',
        'type': 'integer'
    },
    {
        'variable_name': 'rating_2020_election',
        'question_text': 'the 2020 presidential election',
        'description': 'Rating of 2020 election quality',
        'quirks': '',
        'battery_name': 'election_ratings',
        'type': 'integer'
    },
    
    # threat_assessments battery
    {
        'variable_name': 'threat_foreign_interference',
        'question_text': 'foreign interference in elections',
        'description': 'Threat from foreign interference',
        'quirks': '',
        'battery_name': 'threat_assessments',
        'type': 'integer'
    },
    {
        'variable_name': 'threat_voter_suppression',
        'question_text': 'voter suppression efforts',
        'description': 'Threat from voter suppression',
        'quirks': '',
        'battery_name': 'threat_assessments',
        'type': 'integer'
    },
    {
        'variable_name': 'threat_misinformation',
        'question_text': 'misinformation and disinformation',
        'description': 'Threat from misinformation',
        'quirks': '',
        'battery_name': 'threat_assessments',
        'type': 'integer'
    },
    {
        'variable_name': 'threat_political_violence',
        'question_text': 'political violence',
        'description': 'Threat from political violence',
        'quirks': '',
        'battery_name': 'threat_assessments',
        'type': 'integer'
    },
    
    # expert_demographics battery
    {
        'variable_name': 'expert_party_id',
        'question_text': 'Party identification',
        'description': 'Expert party identification',
        'quirks': '',
        'battery_name': 'expert_demographics',
        'type': 'text'
    },
    {
        'variable_name': 'expert_ideology',
        'question_text': 'Ideological self-placement',
        'description': 'Expert ideological identification',
        'quirks': '',
        'battery_name': 'expert_demographics',
        'type': 'integer'
    },
    {
        'variable_name': 'expert_field',
        'question_text': 'Primary academic field',
        'description': 'Expert primary field of study',
        'quirks': '',
        'battery_name': 'expert_demographics',
        'type': 'text'
    }
]

try:
    conn = psycopg2.connect(database_url)
    cur = conn.cursor()
    
    # Insert batteries
    print("Inserting batteries...")
    for bat in BATTERIES:
        cur.execute(
            """
            INSERT INTO batteries (battery_name, description, question_prefix, description_prefix, battery_group)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (bat['battery_name'], bat['description'], bat['question_prefix'], 
             bat['description_prefix'], bat['battery_group'])
        )
    print(f"  ✓ Inserted {len(BATTERIES)} batteries")
    
    # Insert variables
    print("Inserting variables...")
    for var in VARIABLES:
        cur.execute(
            """
            INSERT INTO variables (variable_name, question_text, description, quirks, battery_name, type)
            VALUES (%s, %s, %s, %s, %s, %s::datatype)
            """,
            (var['variable_name'], var['question_text'], var['description'],
             var['quirks'], var['battery_name'], var['type'])
        )
    print(f"  ✓ Inserted {len(VARIABLES)} variables")
    
    conn.commit()
    
    # Verify
    cur.execute("SELECT COUNT(*) FROM batteries")
    bat_count = cur.fetchone()[0]
    
    cur.execute("SELECT COUNT(*) FROM variables")
    var_count = cur.fetchone()[0]
    
    print()
    print("=" * 60)
    print("✓ SEEDING COMPLETE!")
    print("=" * 60)
    print(f"Total batteries in database: {bat_count}")
    print(f"Total variables in database: {var_count}")
    print()
    print("Test database is now ready for testing the update/rollback scripts.")
    
    cur.close()
    conn.close()
    
except Exception as e:
    print(f"✗ Error seeding database: {e}")
    if conn:
        conn.rollback()
    sys.exit(1)
