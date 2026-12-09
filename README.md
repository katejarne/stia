# STIA

## Emotion-image database

One SQLite database combining four affective image datasets: GAPED, OASIS, EMOd, EEmo-Bench.

### Build it

Put the raw datasets in `data/` (`data/GAPED`, `data/OASIS`, `data/EMOd`, `data/EEmo-Bench`), then:

```bash
uv run build-db                 # all datasets -> data/emotion_images.db (about 6 s)
uv run build-db GAPED OASIS     # only some datasets
```

The database is rebuilt from scratch every time: the raw files are the source of truth.
Open it with Python's `sqlite3`, pandas (`pd.read_sql`), or a GUI such as DB Browser for SQLite.

### How it is organised

| Code | Role |
|---|---|
| `src/applied_ai/db/schema.sql` | all tables (`CREATE TABLE`), commented |
| `src/applied_ai/parsers/<dataset>.py` | read one dataset's raw files, clean them, return Python objects. The top of each file documents that dataset's quirks |
| `src/applied_ai/parsers/common.py` | the structure every parser returns |
| `src/applied_ai/load.py` | creates the database, inserts the parsers' output, checks row counts |

Core tables: `dataset`, `unique_image` (one row per distinct picture, by SHA-256 of the file),
`study_image` (one row per picture *per dataset*), `measurement` (valence, arousal, ... in long
format: one row per image × measurement × population), with `study_measurement_type`
(how a dataset measured it: column name, scale) and `measurement_type` (the concept).
Plus `eye_tracking_data` and `image_object_location` (EMOd), `image_emotion_vote` and
`image_question` (EEmo-Bench).

### Things to know before analysing

- **Compare datasets with `measurement.mean_normalised`, not `mean`.** `mean` is the raw value
  on each dataset's own scale (GAPED 0–100, OASIS 1–7, EEmo-Bench 1–9, EMOd 0–1).
  `mean_normalised` is rescaled to 0–1 with higher = more positive / more aroused everywhere.
  Likewise `std_normalised` (= std / scale range) compares rater disagreement; only GAPED
  and OASIS provide SDs.
- **EMOd valence and arousal are reversed in the source** (higher = more negative / calmer);
  `mean_normalised` corrects this. See `parsers/emod.py`.
- **EMOd fixations:** the source swaps x and y; the database stores x = horizontal, y = vertical.
  Subject ids (`EMOd_s01`…) are list positions, not guaranteed to be the same person across images.
- **EMOd's 321 IAPS images have no file** (copyright): `file_path` and `image_hash` are NULL,
  but their ratings, fixations and objects are present.
- **OASIS by-gender CSV has a mislabelled header**; the parser reads it by position. See `parsers/oasis.py`.
- **EEmo-Bench What/How question texts are wrong in the source** (copies of the yes/no question);
  use their options, answer and `perceptual_dimension`.
- GAPED internal/external norms exist only for categories A and H.

### Example query

```sql
-- Average normalised valence per dataset
SELECT d.dataset_name, AVG(m.mean_normalised) AS valence
FROM measurement m
JOIN study_measurement_type smt ON smt.id = m.study_measurement_type_id
JOIN measurement_type mt        ON mt.id  = smt.measurement_type_id
JOIN dataset d                  ON d.id   = smt.dataset_id
WHERE mt.name = 'valence' AND m.population_sex = 'all'
GROUP BY d.dataset_name;
```
