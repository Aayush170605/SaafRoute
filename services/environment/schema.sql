-- Tables that belong to the environment service. No other service reads them.
-- Safe to run again: it only creates what is missing.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS environment;
SET search_path = environment, public;

CREATE TABLE IF NOT EXISTS roads (
    map_id   text NOT NULL,
    road_id  integer NOT NULL,              -- the road number the routing service uses
    name     text NOT NULL,
    kind     text NOT NULL CHECK (kind IN ('major', 'arterial', 'residential')),
    metres   real NOT NULL CHECK (metres >= 0),
    crashes_per_year real NOT NULL CHECK (crashes_per_year >= 0),
    noisy    boolean NOT NULL,
    line     geometry(LineString, 4326) NOT NULL,
    PRIMARY KEY (map_id, road_id)
);
CREATE INDEX IF NOT EXISTS roads_line ON roads USING gist (line);

CREATE TABLE IF NOT EXISTS air_readings (
    station     integer NOT NULL,           -- OpenAQ location number
    measured_at timestamptz NOT NULL,
    pm25        real NOT NULL CHECK (pm25 > 0 AND pm25 <= 500),
    source      text NOT NULL,
    PRIMARY KEY (station, measured_at)      -- the same reading twice is stored once
);

CREATE TABLE IF NOT EXISTS blackspots (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    road_name  text NOT NULL,
    crashes    integer NOT NULL,            -- injury crashes within 250 m
    deaths     integer NOT NULL,            -- fatal crashes among them
    first_year integer NOT NULL,
    last_year  integer NOT NULL,
    source     text NOT NULL,
    place      geometry(Point, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS noise_levels (
    kind   text PRIMARY KEY CHECK (kind IN ('major', 'arterial', 'residential')),
    noisy  boolean NOT NULL,                -- 70 dB(A) or more by day
    source text NOT NULL
);

CREATE TABLE IF NOT EXISTS cost_versions (
    version bigint PRIMARY KEY,
    created timestamptz NOT NULL DEFAULT now(),
    map_id  text NOT NULL,
    pm25    real NOT NULL,
    pm25_measured_at timestamptz,           -- empty if there was never a real reading
    sources jsonb NOT NULL                  -- where each of the costs came from
);
