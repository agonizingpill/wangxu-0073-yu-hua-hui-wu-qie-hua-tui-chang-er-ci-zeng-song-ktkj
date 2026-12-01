CREATE TABLE curve_groups (
    variety text NOT NULL CHECK(variety IN ('gerbera','carnation')),
    keeping text NOT NULL CHECK(keeping IN ('cool','room')),
    current_version integer NOT NULL DEFAULT 0,
    PRIMARY KEY(variety,keeping)
);
INSERT INTO curve_groups(variety,keeping) VALUES
    ('gerbera','cool'),('gerbera','room'),
    ('carnation','cool'),('carnation','room');

CREATE TABLE sample_corrections (
    code text PRIMARY KEY,
    to_variety text NOT NULL CHECK(to_variety IN ('gerbera','carnation')),
    to_keeping text NOT NULL CHECK(to_keeping IN ('cool','room')),
    moved integer NOT NULL CHECK(moved>0),
    published jsonb NOT NULL,
    created_by text NOT NULL REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE appearance_curves (
    variety text NOT NULL,
    keeping text NOT NULL,
    version integer NOT NULL,
    shape double precision NOT NULL CHECK(shape>0),
    scale_hours double precision NOT NULL CHECK(scale_hours>0),
    censored_count integer NOT NULL CHECK(censored_count>=0),
    trial_count integer NOT NULL CHECK(trial_count>=0),
    training_digest text NOT NULL CHECK(length(training_digest)=64),
    correction text REFERENCES sample_corrections(code),
    published_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(variety,keeping,version),
    FOREIGN KEY(variety,keeping) REFERENCES curve_groups(variety,keeping)
);

CREATE TABLE correction_samples (
    correction text NOT NULL REFERENCES sample_corrections(code),
    ref text NOT NULL REFERENCES appearance_trials(ref),
    from_variety text NOT NULL,
    from_keeping text NOT NULL,
    PRIMARY KEY(correction,ref)
);

ALTER TABLE donation_offers ADD COLUMN curve_version integer NOT NULL DEFAULT 0;
ALTER TABLE residual_display ADD COLUMN curve_version integer NOT NULL DEFAULT 0;
