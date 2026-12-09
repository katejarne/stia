"""Parser for GAPED (Geneva Affective PicturE Database).

Raw layout (data/GAPED/):
    <C>/<C>NNN.bmp      images, one folder per category C in {A, H, N, P, Sn, Sp}
    <C>.txt             tab-separated means, full precision:
                            <name>.jpg  Valence  Arousal  Internal norms  External norms
    <C>_with SD.txt     same means (rounded to 3 decimals) plus SDs in brackets:
                            <name>.jpg  Valence (SD)  Arousal (SD)  Internal norms (SD) ...

Quirks handled here:
    * rating files say '.jpg' but the images are '.bmp' -> match on the stem ('A001')
    * files are Windows CRLF with trailing all-tab rows -> skip rows with no name
    * SDs look like '(5.43)' -> strip brackets
    * means come from <C>.txt (more decimals); we check they agree with <C>_with SD.txt
    * internal/external norms exist only for A and H -> other images get no norm rows
    * n (raters per image) is not in the files -> left empty
"""

from __future__ import annotations

from pathlib import Path

from .common import (
    ImageRecord,
    Measurement,
    MeasurementType,
    ParsedDataset,
    StudyMeasurementType,
    describe_image,
)

# Category codes -> names (Dan-Glauser & Scherer, 2011).
CATEGORIES = {
    "A": "animal mistreatment",
    "H": "human concerns",
    "N": "neutral",
    "P": "positive",
    "Sn": "snakes",
    "Sp": "spiders",
}

# Source column name -> (measurement_type name, description of the GAPED scale)
COLUMNS = {
    "Valence": ("valence", "0 = very negative, 100 = very positive"),
    "Arousal": ("arousal", "0 = calm, 100 = very aroused"),
    "Internal norms": (
        "internal_norms",
        "compatibility of the scene with one's own moral/internal standards",
    ),
    "External norms": (
        "external_norms",
        "compatibility of the scene with legal and social norms",
    ),
}

DATASET = {
    "dataset_name": "GAPED",
    "dataset_description": "Geneva Affective PicturE Database: 730 pictures focusing on "
    "valence and normative significance (spiders, snakes, human concerns, "
    "animal mistreatment, neutral, positive).",
    # Dan-Glauser & Scherer (2011), Behavior Research Methods 43(2), 468-477.
    "dataset_link": "https://www.unige.ch/cisa/research/materials-and-online-research/research-material",
    "paper_doi": "10.3758/s13428-011-0064-1",
    "access_date": "2026-12-09",
    "version": None,
    "licence": "CC BY-NC-SA 3.0 (research use only, no public redistribution)",
    "n_images": 730,
    "rating_categories": "valence, arousal, internal norms, external norms",
    "emotion_description": None,
}

MEAN_TOLERANCE = 0.001  # the _with SD file rounds means to 3 decimals


def _read_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    """Return (header, data rows) of a GAPED tab file, skipping empty rows."""
    lines = path.read_text(encoding="latin-1").splitlines()
    header = lines[0].split("\t")
    rows = [line.split("\t") for line in lines[1:]]
    return header, [r for r in rows if r and r[0].strip()]


def _stem(name: str) -> str:
    return name.strip().rsplit(".", 1)[0]  # 'A001.jpg' -> 'A001'


def _read_means(path: Path) -> tuple[list[str], dict[str, dict[str, float]]]:
    """(columns, {'A001': {'Valence': 2.553, ...}}) from <C>.txt.

    Not every category has every column: norms were only rated for A and H.
    """
    header, rows = _read_rows(path)
    cols = [h.strip() for h in header[1:] if h.strip()]
    unknown = set(cols) - set(COLUMNS)
    if unknown:
        raise ValueError(f"{path.name}: unexpected columns {sorted(unknown)}")
    return cols, {_stem(r[0]): {c: float(v) for c, v in zip(cols, r[1:])} for r in rows}


def _read_means_and_sds(path: Path, cols: list[str]) -> dict[str, dict[str, tuple[float, float]]]:
    """{'A001': {'Valence': (2.553, 5.43), ...}} from <C>_with SD.txt.

    Columns are padded with empty cells, so we drop empties and read (mean, SD) pairs.
    """
    header, rows = _read_rows(path)
    header_cols = [h.strip() for h in header[1:] if h.strip() and h.strip() != "(SD)"]
    if header_cols != cols:
        raise ValueError(f"{path.name}: columns {header_cols} differ from {cols}")
    out = {}
    for r in rows:
        values = [v.strip() for v in r[1:] if v.strip()]
        if len(values) != 2 * len(cols):
            raise ValueError(f"{path.name}: {r[0]} has {len(values)} values: {values}")
        out[_stem(r[0])] = {
            col: (float(values[2 * i]), float(values[2 * i + 1].strip("()")))
            for i, col in enumerate(cols)
        }
    return out


def parse(data_dir: Path) -> ParsedDataset:
    root = data_dir / "GAPED"
    images: list[ImageRecord] = []

    for code, category in CATEGORIES.items():
        cols, means = _read_means(root / f"{code}.txt")
        with_sd = _read_means_and_sds(root / f"{code}_with SD.txt", cols)
        files = {p.stem: p for p in sorted((root / code).glob("*.bmp"))}

        # Validation: every image has ratings and vice versa, in both files.
        if not (set(files) == set(means) == set(with_sd)):
            raise ValueError(
                f"GAPED {code}: images/ratings mismatch: "
                f"no ratings for {sorted(set(files) - set(means))}, "
                f"no image for {sorted(set(means) - set(files))}, "
                f"missing in SD file {sorted(set(means) ^ set(with_sd))}"
            )

        for stem, path in files.items():
            digest, fmt, width, height = describe_image(path)
            record = ImageRecord(
                original_id=stem,
                file_path=path.relative_to(data_dir).as_posix(),
                image_hash=digest,
                format=fmt,
                width=width,
                height=height,
                image_category=category,
                is_ai=False,
            )
            for col in cols:
                mean = means[stem][col]
                mean_rounded, sd = with_sd[stem][col]
                if abs(mean - mean_rounded) > MEAN_TOLERANCE:
                    raise ValueError(
                        f"GAPED {stem} {col}: {code}.txt says {mean}, "
                        f"SD file says {mean_rounded}"
                    )
                record.measurements.append(Measurement(col, mean=mean, std=sd))
            images.append(record)

    measurement_types = [
        MeasurementType("valence", "affect", "Pleasantness of the emotional reaction"),
        MeasurementType("arousal", "affect", "Intensity / activation of the emotional reaction"),
        MeasurementType("internal_norms", "norm", "Compatibility with internal (moral) standards"),
        MeasurementType("external_norms", "norm", "Compatibility with external (legal/social) norms"),
    ]
    study_measurement_types = [
        StudyMeasurementType(
            measurement_type=mtype,
            original_name=col,
            original_description=desc,
            scale_min=0,
            scale_max=100,
            scale_direction="higher = more positive / more aroused / more compatible",
            unit="rating",
            method="continuous scale, mean over raters",
        )
        for col, (mtype, desc) in COLUMNS.items()
    ]
    return ParsedDataset(DATASET, measurement_types, study_measurement_types, images)
