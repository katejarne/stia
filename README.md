# STIA

## Emotion-image database

One SQLite database that combines four affective image datasets (GAPED, OASIS, EMOd and
EEmo-Bench) into a common schema, plus a small web interface to explore it.

- [Getting started](#getting-started): set up the project step by step (uv or pip)
- [Data sources and provenance](#data-sources-and-provenance): where each dataset comes from, its licence and the files we use
- [How it is organised](#how-it-is-organised)
- [Things to know before analysing](#things-to-know-before-analysing)

---

## Getting started

### 1. Prerequisites

- **Python 3.12 or newer**: check with `python3 --version` (Windows: `py --version`).
- **git**
- *Optional:* [uv](https://docs.astral.sh/uv/getting-started/installation/), a fast
  Python package manager. If you prefer plain `pip`, skip it and follow the pip steps below.

### 2. Get the code

```bash
git clone https://github.com/nikolaholodkov/stia.git
cd stia
```

### 3. Install the dependencies

Pick **one** of the two options. Both install the same packages (Django, Pillow, SciPy and
PyArrow, listed in `pyproject.toml`) plus this project's own code and its `build-db` command.

**Option A: uv**

```bash
uv sync          # creates .venv/ and installs everything from uv.lock
```

With uv you prefix commands with `uv run` (e.g. `uv run build-db`); there is no need to activate anything.

**Option B: pip**

```bash
python3 -m venv .venv                # create a virtual environment (Windows: py -m venv .venv)
source .venv/bin/activate            # activate it  (Windows: .venv\Scripts\activate)
python -m pip install --upgrade pip
pip install -e .                     # install the project and its dependencies
```

With pip, **activate the environment in every new terminal** (`source .venv/bin/activate`),
then run commands without the `uv run` prefix (e.g. `build-db`).

> On Debian/Ubuntu, if `python3 -m venv` fails with *"ensurepip is not available"*, install
> the venv package first: `sudo apt install python3-venv` (or `python3.X-venv` for your version).

### 4. Download the data

The raw data is **not** in the repository: the licences of some datasets forbid
redistribution (see [Data sources](#data-sources-and-provenance)). Download each dataset from
its official source and arrange the files **exactly** like this inside the project:

```
data/
├── GAPED/
│   ├── A/  H/  N/  P/  Sn/  Sp/          image folders (.bmp)
│   ├── A.txt  H.txt  N.txt  P.txt  Sn.txt  Sp.txt
│   ├── A_with SD.txt  ...  Sp_with SD.txt
│   └── readme.txt
├── OASIS/
│   ├── images/                           900 .jpg, named after the "Theme" column
│   ├── OASIS.csv
│   ├── OASIS_bygender.csv
│   └── OASIS_Inpress.pdf                 (the paper, optional)
├── EMOd/
│   ├── EMOdImages1019.zip                keep zipped: the parser extracts it
│   ├── allfindata1019_renamed.mat
│   ├── fixations1019_renamed.mat
│   ├── AllLabelData1019.mat
│   └── FixationMap.zip                   used to validate the fixations
└── EEmo-Bench/
    ├── EEmo-Bench_28single_29.json
    ├── EEmo-Bench_28single_29.parquet    contains the images: images.rar is NOT needed
    └── resolutions.cvs                   team-made size table, used as a cross-check
```

Team copy: *add the link to the team's shared folder here.* (The local zips are named like
`GAPED-20261209T101234Z-1-001.zip`, which is how Google Drive exports folders.)

The parsers check file names, columns and image counts, and stop with an explicit
message if something is missing or different.

### 5. Build the database

```bash
uv run build-db                 # with uv
build-db                        # with pip (environment activated)
```

The command parses all four datasets and writes `data/emotion_images.db` in about 6 seconds:

```
Parsing GAPED ...
  GAPED: 730 images, 1918 measurement
Parsing OASIS ...
  OASIS: 900 images, 5400 measurement
Parsing EMOd ...
  EMOd: 1019 images, 32214 measurement, 155113 eye_tracking_data, 3627 image_object_location
Parsing EEmo-Bench ...
  EEmo-Bench: 1960 images, 5880 measurement, 5880 image_emotion_vote, 4421 image_question
Done: 4599 unique images in .../data/emotion_images.db
```

You can also build only some datasets (`build-db GAPED OASIS`) or write elsewhere (`--db my.db`).
The database is rebuilt from scratch every time, because the raw files are the source of truth.
Open it with Python's `sqlite3`, pandas (`pd.read_sql`), or a GUI such as
[DB Browser for SQLite](https://sqlitebrowser.org/).

### 6. Explore it in the browser

```bash
uv run python manage.py runserver        # with uv
python manage.py runserver               # with pip (environment activated)
```

Open <http://127.0.0.1:8000/> and stop the server with `Ctrl+C`. The explorer has:

- **Datasets:** one card per dataset with its paper, source and licence.
- **Images:** a grid you can filter by dataset, category and valence/arousal range, and sort.
- **Image pages:** ratings (raw and normalised), emotion votes and benchmark questions.
  For EMOd, the eye fixations, scanpaths and annotated object polygons are drawn over the picture.

**Content warning:** some images are violent or disturbing. By default, images with a
normalised valence below **0.25** are blurred (about 14% of all images). Click one to reveal it.
The *Blur distressing images* control in the top bar changes the threshold or turns blurring
off, and your browser remembers the setting. Valence is only a proxy: some images
may still upset you (e.g. spiders or snakes for phobic viewers).

The explorer opens the database **read-only**: it cannot modify your data. Thumbnails are
cached in `data/.thumbs/` (safe to delete).

**Database only, no images?** The explorer also works with just `data/emotion_images.db`
(e.g. a copy shared privately within the team). All ratings, votes, questions, objects and
fixations are browsable; pictures that are not on your computer show an
"image not downloaded" placeholder, with the path where the file is expected.

---

## Data sources and provenance

All four datasets were accessed on **2026-12-09**. The same metadata is stored in the
`dataset` table and shown in the explorer.

| Dataset | Content | Paper | Official source | Licence / terms |
|---|---|---|---|---|
| **GAPED**: Geneva Affective PicturE Database | 730 pictures in 6 categories (spiders, snakes, human concerns, animal mistreatment, neutral, positive); valence, arousal, internal and external norms (0–100) | Dan-Glauser & Scherer (2011), *Behavior Research Methods* 43(2), 468–477. [doi:10.3758/s13428-011-0064-1](https://doi.org/10.3758/s13428-011-0064-1) | [UNIGE CISA research material](https://www.unige.ch/cisa/research/materials-and-online-research/research-material) | CC BY-NC-SA 3.0; research use only; **must not be broadcast or uploaded publicly** (see `readme.txt`) |
| **OASIS**: Open Affective Standardized Image Set | 900 images (animals, objects, people, scenes); valence and arousal (1–7), overall and by gender; 822 MTurk raters | Kurdi, Lozano & Banaji (2017), *Behavior Research Methods* 49(2), 457–470. [doi:10.3758/s13428-016-0715-3](https://doi.org/10.3758/s13428-016-0715-3) | [benedekkurdi.com/#oasis](http://www.benedekkurdi.com/#oasis); ratings and R code on [OSF](https://osf.io/6pnd7) | Free for research use, online and offline; images from Pixabay, Wikipedia and others (per-image source in the data) |
| **EMOd**: EMOtional attention dataset | 1019 images (698 distributed + 321 IAPS, not distributed); eye tracking (≈16 viewers per image); object polygons with emotion; valence/arousal/dominance, 10 emotion and 20 attribute scores | Fan et al. (2018), *CVPR*, 7521–7531. [doi:10.1109/CVPR.2018.00785](https://doi.org/10.1109/CVPR.2018.00785) | [github.com/Fanshaojing/emotionalattention](https://github.com/Fanshaojing/emotionalattention) (links the [images zip](https://ncript.comp.nus.edu.sg/site/nus-files/emotionattention/CVPR2018/EMOdImages1019.zip)) | Not stated by the authors. The IAPS images are governed by the [IAPS terms](https://csea.phhp.ufl.edu/media.html) |
| **EEmo-Bench** | 1960 images (6 categories); valence/arousal/dominance (1–9); top-3 emotion votes; 4421 single-image question-answer items | Gao et al. (2025), *ACM Multimedia (MM '25)*, 7064–7073. [doi:10.1145/3746027.3755777](https://doi.org/10.1145/3746027.3755777), preprint [arXiv:2504.16405](https://arxiv.org/abs/2504.16405) | [Hugging Face: Workerred/EEmo-Bench_single](https://huggingface.co/datasets/Workerred/EEmo-Bench_single); code on [GitHub](https://github.com/workerred/EEmo-Bench) | Not stated by the authors |

**Notes on the copies we use**

- **EMOd:** the `.mat` files carry the suffix `_renamed` in our copy. If you download fresh
  files with other names, rename them or update the names in `src/applied_ai/parsers/emod.py`.
- **EEmo-Bench:** we use the single-image part only (4421 of the paper's 6773 QA pairs). The
  image-pair part ([Workerred/EEmo-Bench_pair](https://huggingface.co/datasets/Workerred/EEmo-Bench_pair))
  is not loaded. Our files are named `EEmo-Bench_28single_29.*`; files downloaded from Hugging
  Face may be named differently (update `STEM` in `src/applied_ai/parsers/eemo_bench.py`).
- **Do not commit the raw data or the database to a public repository.** `data/` is
  gitignored for this reason (GAPED forbids public upload).

---

## How it is organised

| Code | Role |
|---|---|
| `src/applied_ai/db/schema.sql` | all tables (`CREATE TABLE`), commented |
| `src/applied_ai/parsers/<dataset>.py` | read one dataset's raw files, clean them, return Python objects. The top of each file documents that dataset's quirks |
| `src/applied_ai/parsers/common.py` | the structure every parser returns |
| `src/applied_ai/load.py` | creates the database, inserts the parsers' output, checks row counts |
| `src/applied_ai/webapp/` | the Django explorer (read-only models mirroring `schema.sql`, views, templates) |
| `manage.py` | Django's command-line entry point (`runserver`) |

Core tables: `dataset`, `unique_image` (one row per distinct picture, by SHA-256 of the file),
`study_image` (one row per picture *per dataset*), `measurement` (valence, arousal, ... in long
format: one row per image × measurement × population), with `study_measurement_type`
(how a dataset measured it: column name, scale) and `measurement_type` (the concept).
Plus `eye_tracking_data` and `image_object_location` (EMOd), `image_emotion_vote` and
`image_question` (EEmo-Bench).

## Things to know before analysing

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
- **EEmo-Bench contains 9 groups of identical images** rated separately under different ids;
  they share one `unique_image`.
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
