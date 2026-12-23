-- The user behind http://localhost:8000/database. It can read the tables of our three services and change nothing.
-- Only for a laptop, so this is not in setup.sql, which Kubernetes uses too. Runs every time Compose starts.
SELECT 'CREATE USER viewer PASSWORD ''local-only''' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'viewer') \gexec
ALTER USER viewer SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE saafroute TO viewer;      -- not Keycloak's database, where the passwords are

-- Tables that are here already
SELECT format('GRANT USAGE ON SCHEMA %1$I TO viewer; GRANT SELECT ON ALL TABLES IN SCHEMA %1$I TO viewer', nspname)
FROM pg_namespace WHERE nspname IN ('environment', 'recommendation', 'agents') \gexec
-- Tables that a service makes later
ALTER DEFAULT PRIVILEGES FOR ROLE environment, recommendation, agents GRANT USAGE ON SCHEMAS TO viewer;
ALTER DEFAULT PRIVILEGES FOR ROLE environment, recommendation, agents GRANT SELECT ON TABLES TO viewer;
