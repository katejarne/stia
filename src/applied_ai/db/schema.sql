-- Schema for the emotion-image database (SQLite).
-- Mirrors the team diagram (diagram.png). Deviations are marked "NOTE:".
--
-- Conventions:
--   * every table has an INTEGER PRIMARY KEY called `id` (SQLite auto-numbers it)
--   * foreign keys are named <table>_id and declared with REFERENCES
--   * SQLite only enforces foreign keys after `PRAGMA foreign_keys = ON` (load.py does this)

PRAGMA foreign_keys = ON;

------------------------------------------------------------------------------
-- Core: datasets and images
------------------------------------------------------------------------------

CREATE TABLE dataset (
    id                  INTEGER PRIMARY KEY,
    dataset_name        TEXT NOT NULL UNIQUE,
    dataset_description TEXT,
    dataset_link        TEXT,
    paper_doi           TEXT,
    access_date         TEXT,      -- ISO date 'YYYY-MM-DD' (SQLite has no DATE type)
    version             TEXT,
    licence             TEXT,
    n_images            INTEGER,
    rating_categories   TEXT,
    emotion_description TEXT
);

-- One row per distinct picture (by file content), whichever datasets contain it.
CREATE TABLE unique_image (
    id         INTEGER PRIMARY KEY,
    width      INTEGER,            -- NOTE: diagram has `resolution`; stored as width/height
    height     INTEGER,            --       so it can be filtered/sorted numerically
    format     TEXT,               -- e.g. 'BMP', 'JPEG'
    image_hash TEXT UNIQUE,    -- sha256 of the file bytes; detects the same file in two datasets.
                               -- NULL when we lack the file (e.g. EMOd's IAPS images); see note.
    is_ai      INTEGER CHECK (is_ai IN (0, 1)),  -- SQLite booleans are 0/1
    note       TEXT
);

-- One row per (dataset, image) appearance.
CREATE TABLE study_image (
    id              INTEGER PRIMARY KEY,
    unique_image_id INTEGER NOT NULL REFERENCES unique_image(id),
    dataset_id      INTEGER NOT NULL REFERENCES dataset(id),
    -- NOTE: the columns below are not in the diagram. Without them we cannot
    -- find the file on disk or trace a row back to the original dataset.
    original_id     TEXT NOT NULL,  -- the dataset's own identifier, e.g. 'A001' (GAPED), 'I1' (OASIS)
    file_path       TEXT,           -- relative to the data/ folder, e.g. 'GAPED/A/A001.bmp';
                                    -- NULL when the dataset does not distribute the file
    image_category  TEXT,           -- the dataset's own category, e.g. 'Animal', 'Snakes'
    image_title     TEXT,           -- the dataset's human-readable name, e.g. 'Acorns 1' (OASIS)
    image_source    TEXT,           -- provenance as given by the dataset, e.g. 'Pixabay' (OASIS)
    UNIQUE (dataset_id, original_id)
);

CREATE TABLE image_description (
    id                INTEGER PRIMARY KEY,   -- diagram: description_id
    study_image_id    INTEGER NOT NULL REFERENCES study_image(id),
    ai_description    TEXT,
    is_distributable  INTEGER CHECK (is_distributable IN (0, 1)),
    human_label       TEXT,
    ai_label          TEXT,
    file_name         TEXT
);

------------------------------------------------------------------------------
-- Measurements (valence, arousal, norms, ...), in "long" format:
-- one row per image x measurement x population group.
------------------------------------------------------------------------------

CREATE TABLE category_type (
    id       INTEGER PRIMARY KEY,
    category TEXT NOT NULL UNIQUE           -- e.g. 'affect', 'norm'
);

-- Dataset-independent concept, e.g. 'valence'.
CREATE TABLE measurement_type (
    id               INTEGER PRIMARY KEY,
    category_type_id INTEGER REFERENCES category_type(id),
    name             TEXT NOT NULL UNIQUE,
    description      TEXT,
    ontology_uri     TEXT
);

-- How one dataset measured a concept: its own column name, scale, method.
CREATE TABLE study_measurement_type (
    id                   INTEGER PRIMARY KEY,
    dataset_id           INTEGER NOT NULL REFERENCES dataset(id),
    measurement_type_id  INTEGER NOT NULL REFERENCES measurement_type(id),
    original_name        TEXT NOT NULL,     -- column name in the source file, e.g. 'Valence'
    original_description TEXT,
    scale_min            REAL,
    scale_max            REAL,
    scale_direction      TEXT,              -- e.g. 'higher = more positive'
    unit                 TEXT,
    method               TEXT,
    normalisation_method TEXT,
    UNIQUE (dataset_id, original_name)
);

CREATE TABLE measurement (
    id                        INTEGER PRIMARY KEY,
    study_image_id            INTEGER NOT NULL REFERENCES study_image(id),
    study_measurement_type_id INTEGER NOT NULL REFERENCES study_measurement_type(id),
    population_sex            TEXT NOT NULL DEFAULT 'all'
                              CHECK (population_sex IN ('all', 'male', 'female', 'not_disclosed')),
    mean                      REAL,
    mean_normalised           REAL,         -- mean rescaled to [0, 1] using scale_min/scale_max
    std                       REAL,
    std_normalised            REAL,         -- std / (scale_max - scale_min): same units as mean_normalised.
                                            -- Not flipped for reversed scales (spread has no direction).
    n                         INTEGER,
    note                      TEXT,
    UNIQUE (study_image_id, study_measurement_type_id, population_sex)
);

------------------------------------------------------------------------------
-- Emotion votes (EEmo-Bench). NOTE: not in the diagram yet.
------------------------------------------------------------------------------

CREATE TABLE emotion_category (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE               -- 'joy', 'surprise', 'neutral', 'fear', ...
);

-- How many raters picked each emotion for an image (EEmo-Bench gives the top 3).
CREATE TABLE image_emotion_vote (
    id                  INTEGER PRIMARY KEY,
    study_image_id      INTEGER NOT NULL REFERENCES study_image(id),
    emotion_category_id INTEGER NOT NULL REFERENCES emotion_category(id),
    n_votes             INTEGER NOT NULL,
    rank                INTEGER,            -- 1 = most voted for this image
    UNIQUE (study_image_id, emotion_category_id)
);

------------------------------------------------------------------------------
-- Questions / benchmark items (EEmo-Bench). NOTE: not in the diagram yet.
------------------------------------------------------------------------------

CREATE TABLE question_type (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE               -- 'Yes-or-No', 'What/How', 'Open_ended'
);

-- Each distinct question text once per dataset.
CREATE TABLE question (
    id               INTEGER PRIMARY KEY,
    dataset_id       INTEGER NOT NULL REFERENCES dataset(id),
    question_type_id INTEGER NOT NULL REFERENCES question_type(id),
    question         TEXT NOT NULL,
    UNIQUE (dataset_id, question_type_id, question)
);

-- One benchmark item: a question asked about an image, with its options and answer.
CREATE TABLE image_question (
    id                   INTEGER PRIMARY KEY,
    study_image_id       INTEGER NOT NULL REFERENCES study_image(id),
    question_id          INTEGER NOT NULL REFERENCES question(id),
    original_id          TEXT,          -- the dataset's own item id
    options              TEXT,          -- JSON object {"A": "No", "B": "Yes"}; NULL for open-ended
    correct_answer       TEXT,          -- as given: a letter ('B') or, for open-ended, the reference text
    correct_answer_text  TEXT,          -- the answer spelled out ('Yes'), for convenience
    perceptual_dimension TEXT,          -- e.g. 'Valence perception'
    question_concern     TEXT,          -- e.g. 'Attributes perception'
    describing_dimension TEXT           -- open-ended only, e.g. 'Reasoning description'
);

------------------------------------------------------------------------------
-- Eye tracking (EMOd)
------------------------------------------------------------------------------

CREATE TABLE study_subject (
    id   INTEGER PRIMARY KEY,
    name TEXT,
    sex  TEXT
);

CREATE TABLE eye_tracking_data (
    id               INTEGER PRIMARY KEY,
    study_image_id   INTEGER NOT NULL REFERENCES study_image(id),
    study_subject_id INTEGER NOT NULL REFERENCES study_subject(id),
    look_order       INTEGER,
    x                REAL,
    y                REAL,
    duration_ms      REAL
);

------------------------------------------------------------------------------
-- Object annotations (EMOd)
------------------------------------------------------------------------------

CREATE TABLE emotion_type (
    id      INTEGER PRIMARY KEY,
    emotion TEXT NOT NULL UNIQUE            -- 'negative', 'positive', 'neutral'
);

CREATE TABLE object_category (
    id       INTEGER PRIMARY KEY,
    category TEXT NOT NULL UNIQUE
);

CREATE TABLE object_name (
    id                 INTEGER PRIMARY KEY,
    object_category_id INTEGER REFERENCES object_category(id),
    object             TEXT NOT NULL
);

CREATE TABLE identifier_person (
    id   INTEGER PRIMARY KEY,
    name TEXT
);

CREATE TABLE image_object_location (
    id                   INTEGER PRIMARY KEY,
    study_image_id       INTEGER NOT NULL REFERENCES study_image(id),
    identifier_person_id INTEGER REFERENCES identifier_person(id),
    object_name_id       INTEGER REFERENCES object_name(id),
    emotion_type_id      INTEGER REFERENCES emotion_type(id),
    focus                INTEGER,
    deleted              INTEGER,
    category_list        TEXT,
    polygon_t            TEXT,
    polygon_key          TEXT,
    polygon_x            TEXT,   -- list of coordinates, stored as JSON text
    polygon_y            TEXT,
    n_points             INTEGER,
    observation_date     TEXT
);
