#!/usr/bin/env python3
"""
Show all validation error outputs from test_update_invalid.py

Runs each test individually and displays the full error output.
"""

import subprocess
import sys
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

from dotenv import load_dotenv

# EXPLICITLY load .env.test
env_test_path = Path(__file__).parent.parent / '.env.test'
load_dotenv(env_test_path)

print("=" * 70)
print("VALIDATION ERROR OUTPUTS")
print("=" * 70)
print()
print("Running test_update_invalid.py in verbose mode...")
print()

# Run the test script in verbose mode
result = subprocess.run(
    [sys.executable, str(Path(__file__).parent / 'test_update_invalid.py'), '--verbose'],
    capture_output=False,
    text=True
)

sys.exit(result.returncode)
