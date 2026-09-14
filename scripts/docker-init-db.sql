-- Extensions needed by the app
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Optional: create a test DB for pytest runs inside Docker
CREATE DATABASE catenabible_test WITH ENCODING 'UTF8' TEMPLATE template0;
\connect catenabible_test
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;