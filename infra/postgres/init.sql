-- Runs once when the PostgreSQL container is first created.
-- The application role cannot bypass row-level security and is not a superuser.
CREATE ROLE opspilot_app LOGIN PASSWORD 'opspilot_app' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO opspilot_app;
