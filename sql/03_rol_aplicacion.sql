-- Usuario de PostgreSQL con el que se conectan los puestos (no es superusuario).
-- Correr una vez en el servidor, como postgres, eligiendo la clave:
--   psql -U postgres -d gestor -v clave='LA_CLAVE' -f sql\03_rol_aplicacion.sql
-- Es seguro repetirlo: crea el rol si falta, le pone la clave y vuelve a dar los permisos.
SELECT format('CREATE ROLE gestor_app LOGIN PASSWORD %L', :'clave')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gestor_app') \gexec
ALTER ROLE gestor_app WITH LOGIN PASSWORD :'clave';
ALTER ROLE gestor_app SET search_path = gestor;
GRANT CONNECT ON DATABASE gestor TO gestor_app;
GRANT USAGE ON SCHEMA gestor TO gestor_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA gestor TO gestor_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA gestor TO gestor_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA gestor GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO gestor_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA gestor GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO gestor_app;
