-- Timescale is available in the image; this turns it on for the gbpower database.
-- Tables are created by SQLAlchemy on API startup, then converted to hypertables.
CREATE EXTENSION IF NOT EXISTS timescaledb;
