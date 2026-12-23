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

CREATE TABLE IF NOT EXISTS places (
    id    integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name  text NOT NULL,
    kind  text NOT NULL,
    place geometry(Point, 4326) NOT NULL
);

-- Costs made because of this message. The same message twice then can't make new costs twice.
ALTER TABLE cost_versions ADD COLUMN IF NOT EXISTS made_for uuid UNIQUE;

-- News for the other services, waiting to be sent to Kafka. It is saved in the same transaction as the change it is about,
-- so a crash can't leave a change without its news, or news about a change that didn't happen. This is the outbox pattern.
CREATE TABLE IF NOT EXISTS outbox (
    id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,      -- the order to send in
    event uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),       -- how a receiver notices the same message twice
    topic text NOT NULL,
    data  jsonb NOT NULL,
    trace text NOT NULL DEFAULT '',                             -- joins the receiver's work to ours in Grafana
    made  timestamptz NOT NULL DEFAULT now(),
    sent  timestamptz                                           -- empty until Kafka has confirmed it
);
CREATE INDEX IF NOT EXISTS outbox_waiting ON outbox (id) WHERE sent IS NULL;

-- Problems people report. Only approved ones are shown to others, and never with who reported them.
CREATE TABLE IF NOT EXISTS incidents (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    status      text NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'approved', 'rejected')),
    kind        text NOT NULL CHECK (kind IN ('closed', 'flooded', 'roadwork', 'crash', 'slow')),
    note        text NOT NULL DEFAULT '' CHECK (length(note) <= 200),   -- only reviewers see this
    road_name   text NOT NULL,
    place       geometry(Point, 4326) NOT NULL,
    reported_by text NOT NULL,              -- the user id from the token
    reported_at timestamptz NOT NULL DEFAULT now(),
    decided_by  text,
    decided_at  timestamptz,
    ends_at     timestamptz,
    CHECK (status <> 'approved' OR (decided_by IS NOT NULL AND ends_at <= decided_at + interval '24 hours'))
);
CREATE INDEX IF NOT EXISTS incidents_status ON incidents (status, ends_at);

-- Phase 5: what a problem does to the roads, and proposals from the incident agent.
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS severity text NOT NULL DEFAULT 'slow' CHECK (severity IN ('closed', 'slow'));
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS starts_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS metres real NOT NULL DEFAULT 150 CHECK (metres BETWEEN 10 AND 1500);     -- how far it reaches along the road, each way
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS notice text NOT NULL DEFAULT '' CHECK (length(notice) <= 1000);          -- what the agent read. Only reviewers see it
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS notice_id uuid UNIQUE;                   -- the same notice can't be proposed twice
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS remark text NOT NULL DEFAULT '';         -- what the reviewer should know, for example "the end was cut to 24 hours"
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS decided_how text CHECK (decided_how IN ('reviewer', 'two people'));
-- The most important rule, also kept by the database itself: only a reviewer can close a road.
ALTER TABLE incidents DROP CONSTRAINT IF EXISTS only_a_reviewer_closes_a_road;
ALTER TABLE incidents ADD CONSTRAINT only_a_reviewer_closes_a_road CHECK (status <> 'approved' OR severity = 'slow' OR decided_how IS NOT DISTINCT FROM 'reviewer');

-- The pieces of one road within `reach` metres of a point, both directions.
CREATE OR REPLACE FUNCTION pieces(wanted text, at geometry, reach real) RETURNS SETOF roads LANGUAGE sql STABLE SET search_path = environment, public AS $$
    SELECT * FROM roads
    WHERE line && ST_Expand(at, reach / 100000)         -- a quick first look with the index. This many degrees is a little more than `reach` metres
      AND name = CASE wanted WHEN 'Unnamed road' THEN '' ELSE wanted END
      AND ST_DWithin(line::geography, at::geography, reach)
$$;

-- The newest PM2.5 forecast (CP-27): {"2026-12-22T15:00:00+05:30": 38.2, ...}
CREATE TABLE IF NOT EXISTS air_forecast (
    only_row boolean PRIMARY KEY CHECK (only_row),
    made     timestamptz NOT NULL,
    hours    jsonb NOT NULL
);
