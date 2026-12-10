"""Parser for EEmo-Bench (benchmark of image-evoked emotion questions for MLLMs).

Raw layout (data/EEmo-Bench/):
    EEmo-Bench_28single_29.json     4421 benchmark items (one per question), see below
    EEmo-Bench_28single_29.parquet  the same 4421 items + the image bytes (Hugging Face format)
    images.rar                      the 1960 images (we cannot unpack .rar here; not needed)
    resolutions.cvs                 team-made width/height table of the .rar images (sic: .cvs)
    jpg_resolution.py               team script that produced resolutions.cvs

Each item repeats its image's metadata:
    image_url ('1.jpg'), category, emotion_dict ("{'Joy': 39, 'Neutral': 37, ...}"),
    valence, arousal, dominance (1-9), question, options ("{'A': 'No', 'B': 'Yes'}"),
    correct_answer, question_type, perceptual_dimension, question_concern,
    describing_dimension (open-ended items only)

Quirks handled here:
    * Images are taken from the parquet file and written to data/EEmo-Bench/images/
      on first run (that is where images.rar would unpack them). Every copy of an
      image in the parquet has identical bytes, and every size matches resolutions.cvs.
    * The JSON stores missing values as the string 'None' and dicts as Python
      literals (single quotes) -> parsed with ast.literal_eval, 'None' -> None.
    * Per-image fields are repeated on every item -> taken once, and we check they
      never disagree between items of the same image.
    * emotion_dict holds only the 3 most-voted emotions per image (raters could pick
      several, so votes do not sum to the number of raters). Stored as given in
      image_emotion_vote with rank 1-3.
    * Scale directions are normal (valence vs Joy votes r = +0.94, arousal vs Fear
      +0.57, dominance vs Joy +0.87); re-checked on every run.
    * WHAT/HOW QUESTION TEXTS ARE MISSING in this version of the file: for all 1960
      images the 'What/How' item repeats the text of that image's 'Yes-or-No' item,
      while its options/answer are about valence, arousal or dominance (e.g. text
      "What do you think of surprise as one of the three main emotions...?" with
      options "A strong sense of dominance / Moderate control feeling / ..."). Stored
      as distributed: for What/How items trust options, correct_answer and
      perceptual_dimension, NOT question.question. Replace if the original
      benchmark release has the real texts.
    * 9 groups of byte-identical images appear under different ids (e.g. 67 and 1436)
      with separately collected (slightly different) ratings. Each id stays its own
      study_image; they share one unique_image, so they can be found and compared.
"""

from __future__ import annotations

import ast
import csv
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from .common import (
    EmotionVote,
    ImageQuestion,
    ImageRecord,
    Measurement,
    MeasurementType,
    ParsedDataset,
    StudyMeasurementType,
    describe_image,
)

STEM = "EEmo-Bench_28single_29"
N_IMAGES = 1960
N_ITEMS = 4421

DATASET = {
    "dataset_name": "EEmo-Bench",
    "dataset_description": "Benchmark of image-evoked emotion for multimodal LLMs: 1960 "
    "images (6 categories) with valence/arousal/dominance ratings, the 3 most-voted "
    "emotions with vote counts, and question-answer pairs (yes/no, multiple choice, "
    "open-ended). This is the single-image part (4421 items); the full benchmark has "
    "6773 QA pairs including an image-pair part (Workerred/EEmo-Bench_pair), not loaded.",
    # Gao, Jia, Zeng, Sun, Zhang, Zhou, Zhai & Min (2025), ACM Multimedia (MM '25),
    # pp. 7064-7073. Preprint arXiv:2504.16405. Code: https://github.com/workerred/EEmo-Bench
    "dataset_link": "https://huggingface.co/datasets/Workerred/EEmo-Bench_single",
    "paper_doi": "10.1145/3746027.3755777",
    "access_date": "2026-12-09",
    "version": "single-image release (file EEmo-Bench_28single_29)",
    "licence": "Not stated by the authors (no licence file in the repository).",
    "n_images": N_IMAGES,
    "rating_categories": "valence, arousal, dominance; top-3 emotion votes",
    "emotion_description": "7 emotions: joy, surprise, neutral, fear, disgust, sadness, anger",
}

PER_IMAGE_FIELDS = ("category", "emotion_dict", "valence", "arousal", "dominance")
VAD = {  # source column -> (measurement_type, description of the 1-9 scale)
    "valence": ("valence", "1 = very negative/unpleasant ... 9 = very positive/pleasant"),
    "arousal": ("arousal", "1 = very calm ... 9 = very excited/aroused"),
    "dominance": ("dominance", "1 = feeling controlled ... 9 = feeling in control"),
}


def _none(x):
    return None if x in (None, "None", "") else x


def _literal(x) -> dict | None:
    x = _none(x)
    return None if x is None else ast.literal_eval(x)


def _extract_images(root: Path) -> dict[str, Path]:
    """Write each image from the parquet to images/<image_url> if not already there."""
    out_dir = root / "images"
    out_dir.mkdir(exist_ok=True)
    table = pq.read_table(root / f"{STEM}.parquet", columns=["image_url", "image"])
    written: dict[str, bytes] = {}
    for url, image in zip(table.column("image_url").to_pylist(), table.column("image").to_pylist()):
        data = image["bytes"]
        if url in written:
            if written[url] != data:
                raise ValueError(f"EEmo-Bench parquet: different bytes for {url}")
            continue
        written[url] = data
        path = out_dir / url
        if not path.exists():
            path.write_bytes(data)
    return {url: out_dir / url for url in written}


def _check_directions(per_image: dict[str, dict]) -> None:
    votes = lambda e: np.array([_literal(r["emotion_dict"]).get(e, 0) for r in per_image.values()])  # noqa: E731
    col = lambda c: np.array([r[c] for r in per_image.values()])  # noqa: E731
    checks = {
        ("valence", "Joy"): np.corrcoef(col("valence"), votes("Joy"))[0, 1],
        ("arousal", "Fear"): np.corrcoef(col("arousal"), votes("Fear"))[0, 1],
        ("dominance", "Joy"): np.corrcoef(col("dominance"), votes("Joy"))[0, 1],
    }
    if min(checks.values()) < 0.3:
        raise ValueError(f"EEmo-Bench scale directions changed? correlations: {checks}")


def parse(data_dir: Path) -> ParsedDataset:
    root = data_dir / "EEmo-Bench"
    items = json.loads((root / f"{STEM}.json").read_text(encoding="utf-8"))
    if len(items) != N_ITEMS or sorted(i["id"] for i in items) != list(range(N_ITEMS)):
        raise ValueError(f"EEmo-Bench: expected item ids 0..{N_ITEMS - 1}, got {len(items)} items")

    # Per-image metadata, checked to be identical on every item of the same image.
    per_image: dict[str, dict] = {}
    for it in items:
        fields = {f: it[f] for f in PER_IMAGE_FIELDS}
        prev = per_image.setdefault(it["image_url"], fields)
        if prev != fields:
            raise ValueError(f"EEmo-Bench {it['image_url']}: per-image fields differ between items")
    _check_directions(per_image)

    files = _extract_images(root)
    if set(files) != set(per_image) or len(files) != N_IMAGES:
        raise ValueError("EEmo-Bench: images in parquet differ from images in JSON")
    with (root / "resolutions.csv").open(newline="") as f:
        team_sizes = {r["filename"]: (int(r["width"]), int(r["height"])) for r in csv.DictReader(f)}

    by_image: dict[str, list[dict]] = {}
    for it in sorted(items, key=lambda i: i["id"]):
        by_image.setdefault(it["image_url"], []).append(it)

    images: list[ImageRecord] = []
    for url in sorted(per_image, key=lambda u: int(Path(u).stem)):
        meta = per_image[url]
        path = files[url]
        digest, fmt, width, height = describe_image(path)
        if team_sizes.get(url) != (width, height):
            raise ValueError(f"EEmo-Bench {url}: size {width}x{height} != resolutions.cvs {team_sizes.get(url)}")

        record = ImageRecord(
            original_id=Path(url).stem,
            file_path=path.relative_to(data_dir).as_posix(),
            image_hash=digest, format=fmt, width=width, height=height,
            image_category=meta["category"],
        )
        record.measurements = [Measurement(col, mean=float(meta[col])) for col in VAD]

        votes = sorted(_literal(meta["emotion_dict"]).items(), key=lambda kv: -kv[1])
        record.emotion_votes = [EmotionVote(e.lower(), int(n), rank)
                                for rank, (e, n) in enumerate(votes, start=1)]

        record.questions = [
            ImageQuestion(
                question=it["question"].strip(),
                question_type=it["question_type"],
                original_id=str(it["id"]),
                options=_literal(it.get("options")),
                correct_answer=_none(it["correct_answer"]),
                perceptual_dimension=_none(it.get("perceptual_dimension")),
                question_concern=_none(it.get("question_concern")),
                describing_dimension=_none(it.get("describing_dimension")),
            )
            for it in by_image[url]
        ]
        for q in record.questions:
            if q.options and q.correct_answer not in q.options:
                raise ValueError(f"EEmo-Bench item {q.original_id}: answer {q.correct_answer!r} "
                                 f"not among options {list(q.options)}")
        images.append(record)

    measurement_types = [
        MeasurementType("valence", "affect"),
        MeasurementType("arousal", "affect"),
        MeasurementType("dominance", "affect"),
    ]
    study_measurement_types = [
        StudyMeasurementType(
            measurement_type=mtype, original_name=col, original_description=desc,
            scale_min=1, scale_max=9,
            scale_direction="higher = more positive / more aroused / more in control",
            unit="rating", method="9-point rating, mean over raters",
        )
        for col, (mtype, desc) in VAD.items()
    ]
    return ParsedDataset(DATASET, measurement_types, study_measurement_types, images)
