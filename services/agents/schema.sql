-- Tables that belong to the agents service. LangGraph adds its own tables for the saved progress.
CREATE SCHEMA IF NOT EXISTS agents;
SET search_path = agents;

CREATE TABLE IF NOT EXISTS notices (
    id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    text      text NOT NULL CHECK (length(text) BETWEEN 1 AND 1000),
    sent_by   text NOT NULL,                        -- the user id from the token
    sent_at   timestamptz NOT NULL DEFAULT now(),
    status    text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'working', 'proposed', 'ignored', 'needs a person')),
    result    text NOT NULL DEFAULT '',             -- one sentence for the reviewer
    calls     integer NOT NULL DEFAULT 0 CHECK (calls <= 5),        -- questions to the model. The limit is also kept here
    try_after timestamptz NOT NULL DEFAULT now()    -- later, if the model is busy
);
CREATE INDEX IF NOT EXISTS notices_open ON notices (sent_at) WHERE status IN ('new', 'working');
