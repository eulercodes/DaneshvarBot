-- OpenAlex enrichment: a moderator links a catalog professor to an OpenAlex author, after which
-- metrics and top papers refresh automatically from the open API.

ALTER TABLE professors
    ADD COLUMN openalex_id         text CHECK (openalex_id ~ '^A[0-9]+$'),
    ADD COLUMN openalex_checked_at timestamptz,
    ADD COLUMN metrics_source      text CHECK (metrics_source IN ('openalex', 'user'));

-- Existing metrics came from approved user corrections.
UPDATE professors SET metrics_source = 'user'
 WHERE h_index IS NOT NULL OR citations IS NOT NULL OR i10_index IS NOT NULL;

CREATE INDEX professors_openalex_due ON professors (openalex_checked_at) WHERE openalex_id IS NOT NULL;

-- Public papers. Rows are written only by the enrichment job for moderator-linked professors.
CREATE TABLE papers (
    id            bigserial PRIMARY KEY,
    professor_id  bigint NOT NULL REFERENCES professors(id) ON DELETE CASCADE,
    work_id       text NOT NULL,                 -- OpenAlex work id, e.g. W123
    title         text NOT NULL,
    year          integer,
    citations     integer NOT NULL DEFAULT 0,
    url           text,
    fetched_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (professor_id, work_id)
);
CREATE INDEX papers_professor ON papers (professor_id, citations DESC);
