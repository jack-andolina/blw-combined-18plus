-- Enable extensions for search functionality
-- pg_trgm: provides fuzzy text matching and similarity search (e.g., variable_name % 'search_term')
-- Note: This may require superuser privileges. If this script fails, run 01a_enable_extensions.py instead.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE battery_groups (
  group_name text PRIMARY KEY,
  group_description text NOT NULL,
  parent_battery_group text REFERENCES battery_groups (group_name)
);
CREATE TABLE batteries (
  battery_name text PRIMARY KEY,
  description text NOT NULL,
  question_prefix text,
  description_prefix text,
  battery_group text REFERENCES battery_groups (group_name)
);
CREATE TYPE datatype as ENUM ('text','integer','timestamp','numeric');
CREATE TABLE variables (
  variable_name text PRIMARY KEY,
  question_text text NOT NULL,
  description text NOT NULL,
  quirks text,
  battery_name text NOT NULL REFERENCES batteries (battery_name),
  type datatype NOT NULL
);
CREATE TABLE variables_values_labels (
  variable_name text REFERENCES variables (variable_name),
  value integer,
  label text,
  PRIMARY KEY (variable_name, value, label)
);
CREATE TABLE raw_data_transformers (
  transformer_object bytea
);
CREATE TABLE surveys (
  survey_id SERIAL UNIQUE,
  wave integer,
  population text,
  survey_type text,
  raw_data_file bytea,
  raw_data_file_type text,
  raw_data_transformer text,
  raw_data_row_dropper text,
  id_column_name text,
  PRIMARY KEY (survey_id, wave, population, survey_type)
);
CREATE TABLE variable_name_map (
  variable_name text REFERENCES variables (variable_name),
  survey_id integer REFERENCES surveys (survey_id),
  survey_specific_name text,
  PRIMARY KEY (variable_name, survey_id, survey_specific_name)
);
CREATE TABLE responses (
  identifier text,
  survey_id integer REFERENCES surveys (survey_id),
  variable_name text REFERENCES variables (variable_name),
  response text NOT NULL,
  PRIMARY KEY (identifier, survey_id, variable_name)
);

-- Create indexes for search optimization
-- GIN indexes using pg_trgm for fuzzy text matching
-- These enable fast similarity queries like: WHERE variable_name % 'search_term'
CREATE INDEX IF NOT EXISTS idx_variables_name_trgm 
  ON variables USING GIN (variable_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_variables_question_trgm 
  ON variables USING GIN (question_text gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_variables_description_trgm 
  ON variables USING GIN (description gin_trgm_ops);

-- Regular B-tree indexes on foreign keys for fast JOINs
CREATE INDEX IF NOT EXISTS idx_variables_battery 
  ON variables(battery_name);
CREATE INDEX IF NOT EXISTS idx_batteries_group 
  ON batteries(battery_group);
CREATE INDEX IF NOT EXISTS idx_battery_groups_parent 
  ON battery_groups(parent_battery_group);

