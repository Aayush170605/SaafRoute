-- Runs every time Compose starts, and only adds what is missing. So it also works on a database from an earlier phase.
-- Each service gets its own user and its own schema. Keycloak gets a whole database, because it isn't ours.
SELECT format('CREATE USER %I PASSWORD %L', name, 'local-only') FROM unnest(ARRAY['environment', 'recommendation', 'keycloak']) AS name
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = name) \gexec
SELECT 'CREATE DATABASE keycloak OWNER keycloak' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'keycloak') \gexec

CREATE EXTENSION IF NOT EXISTS postgis;
REVOKE ALL ON DATABASE saafroute, keycloak FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE saafroute TO environment, recommendation;
