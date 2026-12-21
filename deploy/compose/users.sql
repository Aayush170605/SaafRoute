-- Runs once, when the database is first created. Each service gets its own user and its own schema.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE USER environment PASSWORD 'local-only';
GRANT CREATE ON DATABASE saafroute TO environment;
