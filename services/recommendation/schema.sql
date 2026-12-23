-- Tables that belong to the recommendation service. No other service reads them.
-- Databases from before 22 Dec 2026 also have a table `preferences`, with the four older priorities. Nothing uses it any more.
CREATE SCHEMA IF NOT EXISTS recommendation;
SET search_path = recommendation;

CREATE TABLE IF NOT EXISTS profiles (
    user_id    text PRIMARY KEY,                                            -- the user id from the token. Never the email
    name       text NOT NULL DEFAULT '' CHECK (char_length(name) <= 40),    -- what to call them. Empty if they'd rather not say
    ranking    text[] NOT NULL CHECK (
        cardinality(ranking) = 4 AND ranking @> ARRAY['fastest', 'shortest', 'quietest', 'cleanest']),
    time_limit real NOT NULL CHECK (time_limit BETWEEN 0.05 AND 0.5),
    updated_at timestamptz NOT NULL DEFAULT now()
);
