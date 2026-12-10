"""Parser for OASIS (Open Affective Standardized Image Set).

Raw layout (data/OASIS/):
    images/<Theme>.jpg      900 images, named after the 'Theme' column
    OASIS.csv               id, Theme, Category, Source, Valence_mean/SD/N, Arousal_mean/SD/N
    OASIS_bygender.csv      same images, means/SD/N split by participant gender
    OASIS_Inpress.pdf       Kurdi, Lozano & Banaji (2017), Behavior Research Methods

Quirks handled here:
    * Two Theme values have a trailing space ('Crosswalk 1 ', 'War 2 ') while the
      files do not -> strip.
    * OASIS_bygender.csv has Category as a number (1-4) instead of a name -> we take
      the name from OASIS.csv and check the codes agree.
    * OASIS_bygender.csv HEADER IS MISLABELLED. The data columns are, in order:
          valence men | valence women | arousal men | arousal women   (mean, SD, N each)
      but the header says
          valence men | arousal men   | valence women | arousal women
      Evidence (checked against the paper):
          - corr(block1, block2) = .951 and corr(block3, block4) = .826, matching the
            paper's men-vs-women correlations (valence r = .95, arousal r = .83);
          - sum of N over blocks 1+3 / 225 images per participant = 398.0 = n men,
            blocks 2+4 = 420.0 = n women (paper: 398 male, 420 female);
          - N-weighted means of men+women reproduce OASIS.csv overall means.
      We therefore read the file by POSITION, not by header name, and re-run the
      weighted-mean check on every image (see _check_gender_split).
    * Overall N can exceed N_men + N_women by up to 2: 4 participants did not report
      gender. Their ratings are only in the 'all' rows.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .common import (
    ImageRecord,
    Measurement,
    MeasurementType,
    ParsedDataset,
    StudyMeasurementType,
    describe_image,
)

CATEGORY_CODES = {"1": "Animal", "2": "Object", "3": "Person", "4": "Scene"}

# Real meaning of the 12 data columns of OASIS_bygender.csv (after id, Theme, Category, Source).
GENDER_BLOCKS = [  # (original_name, population_sex)
    ("Valence", "male"),
    ("Valence", "female"),
    ("Arousal", "male"),
    ("Arousal", "female"),
]
EXPECTED_GENDER_HEADER = [
    "", "Theme", "Category", "Source",
    "Valence_mean_men", "Valence_SD_men", "Valence_N_men",
    "Arousal_mean_men", "Arousal_SD_men", "Arousal_N_men",
    "Valence_mean_women", "Valence_SD_women", "Valence_N_women",
    "Arousal_mean_women", "Arousal_SD_women", "Arousal_N_women",
]

# How far the N-weighted men/women mean may drift from the overall mean
# (the overall mean also includes up to 2 raters with undisclosed gender).
WEIGHTED_MEAN_TOLERANCE = 0.1

DATASET = {
    "dataset_name": "OASIS",
    "dataset_description": "Open Affective Standardized Image Set: 900 colour images "
    "(animals, objects, people, scenes) rated online for valence and arousal by "
    "822 US participants (MTurk).",
    # Kurdi, Lozano & Banaji (2017), Behavior Research Methods 49(2), 457-470
    # (online 2016). Ratings data and R code also on OSF: https://osf.io/6pnd7
    "dataset_link": "http://www.benedekkurdi.com/#oasis",
    "paper_doi": "10.3758/s13428-016-0715-3",
    "access_date": "2026-12-09",
    "version": None,
    "licence": "Free for research use, online and offline; images from Pixabay, "
    "Wikipedia and others (per-image source in study_image.image_source)",
    "n_images": 900,
    "rating_categories": "valence, arousal (overall and by participant gender)",
    "emotion_description": None,
}


def _read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def _float(x: str) -> float | None:
    return float(x) if x.strip() not in ("", "NA") else None


def _int(x: str) -> int | None:
    return int(float(x)) if x.strip() not in ("", "NA") else None


def _check_gender_split(oid: str, overall: Measurement, men: Measurement, women: Measurement) -> None:
    """The gendered means, weighted by N, must reproduce the overall mean."""
    if None in (overall.mean, men.mean, women.mean, men.n, women.n):
        return
    weighted = (men.mean * men.n + women.mean * women.n) / (men.n + women.n)
    if abs(weighted - overall.mean) > WEIGHTED_MEAN_TOLERANCE:
        raise ValueError(
            f"OASIS {oid} {overall.original_name}: men/women weighted mean {weighted:.3f} "
            f"!= overall {overall.mean:.3f}; has the by-gender column order changed?"
        )
    if overall.n is not None and not 0 <= overall.n - (men.n + women.n) <= 4:
        raise ValueError(
            f"OASIS {oid} {overall.original_name}: overall N {overall.n} vs "
            f"men {men.n} + women {women.n}"
        )


def parse(data_dir: Path) -> ParsedDataset:
    root = data_dir / "OASIS"

    header, overall_rows = _read_csv(root / "OASIS.csv")
    expected = ["", "Theme", "Category", "Source",
                "Valence_mean", "Valence_SD", "Valence_N",
                "Arousal_mean", "Arousal_SD", "Arousal_N"]
    if header != expected:
        raise ValueError(f"OASIS.csv: unexpected header {header}")

    g_header, gender_rows = _read_csv(root / "OASIS_bygender.csv")
    if g_header != EXPECTED_GENDER_HEADER:
        raise ValueError(
            f"OASIS_bygender.csv: header changed ({g_header}); re-check the column "
            "mapping documented at the top of oasis.py"
        )
    gender_by_id = {r[0]: r for r in gender_rows}
    if set(gender_by_id) != {r[0] for r in overall_rows}:
        raise ValueError("OASIS.csv and OASIS_bygender.csv list different image ids")

    files = {p.stem: p for p in (root / "images").glob("*.jpg")}
    themes = {r[1].strip() for r in overall_rows}
    if themes != set(files):
        raise ValueError(
            f"OASIS images/ratings mismatch: no image for {sorted(themes - set(files))}, "
            f"no ratings for {sorted(set(files) - themes)}"
        )

    images: list[ImageRecord] = []
    for row in overall_rows:
        oid, theme, category, source = row[0], row[1].strip(), row[2], row[3]
        g = gender_by_id[oid]
        if g[1].strip() != theme or CATEGORY_CODES.get(g[2]) != category:
            raise ValueError(f"OASIS {oid}: by-gender row disagrees on theme/category: {g[:4]}")

        path = files[theme]
        digest, fmt, width, height = describe_image(path)
        record = ImageRecord(
            original_id=oid,
            file_path=path.relative_to(data_dir).as_posix(),
            image_hash=digest,
            format=fmt,
            width=width,
            height=height,
            image_category=category,
            image_title=theme,
            image_source=source,
            is_ai=False,
        )

        overall = {
            "Valence": Measurement("Valence", _float(row[4]), _float(row[5]), _int(row[6])),
            "Arousal": Measurement("Arousal", _float(row[7]), _float(row[8]), _int(row[9])),
        }
        by_gender: dict[tuple[str, str], Measurement] = {}
        for i, (name, sex) in enumerate(GENDER_BLOCKS):
            mean, sd, n = g[4 + 3 * i: 7 + 3 * i]
            by_gender[name, sex] = Measurement(
                name, _float(mean), _float(sd), _int(n), population_sex=sex
            )
        for name in ("Valence", "Arousal"):
            _check_gender_split(oid, overall[name], by_gender[name, "male"], by_gender[name, "female"])

        record.measurements = [*overall.values(), *by_gender.values()]
        images.append(record)

    measurement_types = [
        MeasurementType("valence", "affect", "Pleasantness of the emotional reaction"),
        MeasurementType("arousal", "affect", "Intensity / activation of the emotional reaction"),
    ]
    study_measurement_types = [
        StudyMeasurementType(
            measurement_type="valence",
            original_name="Valence",
            original_description="1 = Very negative ... 4 = Neutral ... 7 = Very positive",
            scale_min=1, scale_max=7,
            scale_direction="higher = more positive",
            unit="Likert",
            method="7-point verbal Likert scale, online (MTurk), mean over raters",
        ),
        StudyMeasurementType(
            measurement_type="arousal",
            original_name="Arousal",
            original_description="1 = Very low ... 4 = Neither low nor high ... 7 = Very high",
            scale_min=1, scale_max=7,
            scale_direction="higher = more aroused",
            unit="Likert",
            method="7-point verbal Likert scale, online (MTurk), mean over raters",
        ),
    ]
    return ParsedDataset(DATASET, measurement_types, study_measurement_types, images)
