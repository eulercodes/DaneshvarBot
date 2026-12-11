-- Daneshvar schema v1.
-- Public catalog: universities, professors (only approved rows are visible to everyone).
-- Private layer: trackings (one row per user and professor), visible only to its owner.

CREATE TABLE users (
    id              bigint PRIMARY KEY,                 -- Telegram user id
    chat_id         bigint NOT NULL,
    username        text,
    role            text NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'moderator', 'admin')),
    banned          boolean NOT NULL DEFAULT false,
    timezone        text NOT NULL DEFAULT 'UTC',
    digest_enabled  boolean NOT NULL DEFAULT true,
    digest_hour     smallint NOT NULL DEFAULT 8 CHECK (digest_hour BETWEEN 0 AND 23),
    digest_minute   smallint NOT NULL DEFAULT 0 CHECK (digest_minute BETWEEN 0 AND 59),
    weights         jsonb,                              -- null = default scoring weights
    consented_at    timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    last_seen_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE universities (
    id           bigserial PRIMARY KEY,
    name         text NOT NULL,
    name_norm    text NOT NULL,
    country      text NOT NULL DEFAULT '',
    website      text,
    status       text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    created_by   bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by  bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at  timestamptz,
    review_note  text,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX universities_identity ON universities (name_norm, lower(country))
    WHERE status <> 'rejected';

CREATE TABLE professors (
    id                 bigserial PRIMARY KEY,
    university_id      bigint NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
    name               text NOT NULL,
    name_norm          text NOT NULL,
    title              text,
    faculty            text,
    department         text,
    eng_field          text CHECK (eng_field IN ('CE', 'EE', 'CE / EE', 'Other')),
    research_area      text,
    keywords           text,
    profile_url        text,
    lab_url            text,
    scholar_url        text,
    email              text,
    email_source_url   text,
    email_verified     boolean NOT NULL DEFAULT false,
    citations          integer CHECK (citations >= 0),
    h_index            integer CHECK (h_index >= 0),
    i10_index          integer CHECK (i10_index >= 0),
    metrics_checked_on date,
    funding_available  text CHECK (funding_available IN ('Yes', 'No', 'Unknown')),
    fully_funded       text CHECK (fully_funded IN ('Yes', 'No', 'Unknown')),
    ra                 text CHECK (ra IN ('Yes', 'No', 'Unknown')),
    ta                 text CHECK (ta IN ('Yes', 'No', 'Unknown')),
    fellowship         text CHECK (fellowship IN ('Yes', 'No', 'Unknown')),
    position_available text CHECK (position_available IN ('Yes', 'No', 'Unknown')),
    status             text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    created_by         bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by        bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at        timestamptz,
    review_note        text,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    search_text        text GENERATED ALWAYS AS (
        lower(name || ' ' || coalesce(research_area, '') || ' ' || coalesce(keywords, '') || ' '
              || coalesce(department, '') || ' ' || coalesce(faculty, ''))
    ) STORED
);
CREATE UNIQUE INDEX professors_identity ON professors (university_id, name_norm)
    WHERE status <> 'rejected';
CREATE INDEX professors_status ON professors (status);

-- Private: one row per user, professor and degree track. Never joined across users.
CREATE TABLE trackings (
    id                 bigserial PRIMARY KEY,
    user_id            bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    professor_id       bigint NOT NULL REFERENCES professors(id) ON DELETE CASCADE,
    track              char(1) NOT NULL CHECK (track IN ('M', 'D')),
    selected           text NOT NULL DEFAULT 'Not Reviewed'
                           CHECK (selected IN ('Yes', 'Maybe', 'No', 'Not Reviewed')),
    priority           text NOT NULL DEFAULT 'Not Reviewed'
                           CHECK (priority IN ('High', 'Medium', 'Low', 'Not Reviewed')),
    fit_score          numeric(3, 1) CHECK (fit_score BETWEEN 0 AND 10),
    paper_score        numeric(3, 1) CHECK (paper_score BETWEEN 0 AND 10),
    best_paper         text,
    contacted          text NOT NULL DEFAULT 'No' CHECK (contacted IN ('Yes', 'No')),
    contact_date       date,
    contact_method     text,
    response_received  text NOT NULL DEFAULT 'Unknown' CHECK (response_received IN ('Yes', 'No', 'Unknown')),
    response_date      date,
    response_status    text NOT NULL DEFAULT 'No Contact',
    reminder_needed    text NOT NULL DEFAULT 'No' CHECK (reminder_needed IN ('Yes', 'No')),
    reminder_date      date,
    followup_count     integer NOT NULL DEFAULT 0 CHECK (followup_count >= 0),
    last_followup_date date,
    next_action        text,
    app_status         text NOT NULL DEFAULT 'Researching',
    deadline           date,
    submitted          text NOT NULL DEFAULT 'No' CHECK (submitted IN ('Yes', 'No')),
    submission_date    date,
    interview          text NOT NULL DEFAULT 'No' CHECK (interview IN ('Yes', 'No', 'Pending')),
    interview_date     date,
    result             text NOT NULL DEFAULT 'Pending',
    notes              text NOT NULL DEFAULT '',
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, professor_id, track)
);
CREATE INDEX trackings_user ON trackings (user_id);
CREATE INDEX trackings_professor ON trackings (professor_id);

-- Suggested corrections to approved public data, and reports. field IS NULL means a report.
CREATE TABLE change_requests (
    id            bigserial PRIMARY KEY,
    entity        text NOT NULL CHECK (entity IN ('professor', 'university')),
    entity_id     bigint NOT NULL,
    field         text,
    new_value     text,
    source_url    text,
    reason        text,
    status        text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    submitted_by  bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by   bigint REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at   timestamptz,
    review_note   text,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX change_requests_status ON change_requests (status);

CREATE TABLE audit_log (
    id        bigserial PRIMARY KEY,
    at        timestamptz NOT NULL DEFAULT now(),
    actor     bigint,
    action    text NOT NULL,
    entity    text,
    entity_id bigint,
    detail    jsonb
);
