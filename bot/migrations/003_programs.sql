-- Programs in the shared catalog: a degree program at a university, with its deadline and requirements.
-- Entered once, reviewed once, used by everyone who tracks a professor there.

CREATE TABLE programs (
    id                   bigserial PRIMARY KEY,
    university_id        bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    name                 text NOT NULL,
    name_norm            text NOT NULL,
    track                char(1) NOT NULL CHECK (track IN ('M', 'D')),
    intake               text NOT NULL DEFAULT '',          -- e.g. 'Fall 2027'
    deadline             date,
    deadline_source_url  text,
    url                  text,
    language_test        text,
    requirements         text,
    tuition              text,
    funding_info         text,
    status               text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    created_by           bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by          bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at          timestamptz,
    review_note          text,
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX programs_identity ON programs (university_id, name_norm, track, lower(intake))
    WHERE status <> 'rejected';
CREATE INDEX programs_university ON programs (university_id);

-- A user's tracking may point at a program. The private deadline, when set, overrides the program's.
ALTER TABLE trackings ADD COLUMN program_id bigint REFERENCES programs(id) ON DELETE SET NULL;

-- Corrections and reports can now target programs too.
ALTER TABLE change_requests DROP CONSTRAINT change_requests_entity_check;
ALTER TABLE change_requests ADD CONSTRAINT change_requests_entity_check
    CHECK (entity IN ('professor', 'university', 'program'));
