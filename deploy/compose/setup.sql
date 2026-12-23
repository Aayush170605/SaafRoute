-- Runs every time Compose starts, and only adds what is missing. So it also works on a database from an earlier phase.
-- Each service gets its own user and its own schema. Keycloak gets a whole database, because it isn't ours.
-- On a laptop every password is "local-only". In Kubernetes each user has a random one (deploy/kind/up.sh).
\set environment local-only
\set recommendation local-only
\set agents local-only
\set keycloak local-only
\getenv environment ENVIRONMENT_PASSWORD
\getenv recommendation RECOMMENDATION_PASSWORD
\getenv agents AGENTS_PASSWORD
\getenv keycloak KEYCLOAK_PASSWORD
SELECT format('CREATE USER %I PASSWORD %L', name, password)
FROM (VALUES ('environment', :'environment'), ('recommendation', :'recommendation'), ('agents', :'agents'), ('keycloak', :'keycloak')) AS wanted (name, password)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = name) \gexec
SELECT 'CREATE DATABASE keycloak OWNER keycloak' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'keycloak') \gexec

CREATE EXTENSION IF NOT EXISTS postgis;
REVOKE ALL ON DATABASE saafroute, keycloak FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE saafroute TO environment, recommendation, agents;
