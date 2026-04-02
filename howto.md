### Step 1

Activate the virtural environment:

`source .venv/bin/activate`

Going forward, make sure you run all commands in the terminal in which the venv is active!!! you should see a terminal prompt like this:

```
(.venv) stuvjordan@LAS-W10-1B3YMH3:~/blw-combined-18plus$
```

Notice the `(.venv)` at the beginning! That tells you that the vitural environment is activated.

### Step 2

Initialize the survey mapping files by running the initialization script (In the terminal with virtual environement activated!), passing it the path to the raw datafile

```
python scripts/initialize_survey_mapping.py raw-data/w18_experts.sav
```
