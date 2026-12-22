-- Tables that belong to the recommendation service. No other service reads them.
CREATE SCHEMA IF NOT EXISTS recommendation;
SET search_path = recommendation;

CREATE TABLE IF NOT EXISTS preferences (
    user_id    text PRIMARY KEY,            -- the user id from the token. No name and no email
    ranking    text[] NOT NULL CHECK (
        cardinality(ranking) = 4 AND ranking @> ARRAY['time', 'air', 'safety', 'noise']),
    time_limit real NOT NULL CHECK (time_limit BETWEEN 0.05 AND 0.5),
    updated_at timestamptz NOT NULL DEFAULT now()
);
