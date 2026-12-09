"""Parser for EMOd (EMOtional attention dataset; Fan et al., CVPR 2018).

Raw layout (data/EMOd/):
    EMOdImages1019.zip          698 author-collected images (0001.jpg ... 0698.jpg),
                                ReadMe.txt, IAPSImageIndex.xlsx (names of 321 IAPS images)
    allfindata1019_renamed.mat  1019 x 36 matrix of image-level scores + column names
    fixations1019_renamed.mat   eye tracking: per image, 14-16 subjects, each a fixation sequence
    AllLabelData1019.mat        LabelMe object annotations (polygon, emotion, focus, tags)
    FixationMap.zip             fixation maps derived from the fixations (only used to validate)
    code.zip, metrics_python.zip  authors' model / metric code (not data)

Quirks handled here:
    * Only 698 of the 1019 images are distributed: the other 321 are IAPS pictures
      (copyright; request from CSEA). Their ratings, fixations and objects ARE in the
      .mat files, so we keep them: study_image.file_path and unique_image.image_hash
      are NULL, and unique_image.note says which IAPS picture it is.
    * The images zip is extracted to data/EMOd/EMOdImages1019/ on first run
      (skipping macOS '__MACOSX' / '.DS_Store' junk).
    * FIXATION AXES ARE SWAPPED in fixations1019: 'fix_x' is the ROW (vertical,
      0-767) and 'fix_y' the COLUMN (horizontal, 0-1023) of the 1024x768 image.
      Evidence: placed that way, 100% of fixations land on a marked pixel of the
      authors' own Binary_map, versus 0.5% the other way round. We store
      x = horizontal, y = vertical, and re-check against Binary_map on every run.
      (Polygon coordinates in AllLabelData are NOT swapped: x is horizontal.)
    * Eye-tracking subjects are not identified across images: each image just has
      a list of 14-16 subject records. We name them by list position (EMOd_s01 ...),
      which is NOT guaranteed to be the same person on every image.
    * VALENCE AND AROUSAL ARE REVERSED in allfindata1019 (higher = more NEGATIVE,
      higher = CALMER); dominance is not. Evidence:
          - valence vs happy r = -0.92, vs contentment -0.88, vs sad +0.84;
          - IAPS pictures with known norms: bunnies (1750) 0.19, mutilations
            (3000-3071) 0.74-0.95 on 'valence'; mutilations score 0.25 on 'arousal'
            although they are among the most arousing IAPS pictures;
          - arousal vs fear r = -0.51, vs surprise -0.52, vs dynamic -0.46;
          - only (1 - arousal) shows the usual U-shape (highest at both valence extremes).
      A likely cause is SAM-style scoring by position (SAM rows run happy->unhappy
      and excited->calm), but that is a guess. We keep the source value in `mean`,
      flag the scale as reversed, and the loader flips `mean_normalised`. The
      correlations are re-checked on every run (_check_directions).
    * allfindata1019 scores are already in [0, 1]. NaN (e.g. 'eye contact' when there
      is no person) -> no measurement row. Columns 'emo cause' and 'tmp emo' are
      codes whose meaning is not documented in the files (999 = missing, all IAPS
      images) -> not loaded until we know what they mean.
    * Object names are free text typed by annotators (817 distinct: 'face', 'human',
      'humans', ...). Stored as typed (lower-cased, trimmed); grouping them into
      object_category is left for later.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import scipy.io as sio
from PIL import Image

from .common import (
    Fixation,
    ImageRecord,
    Measurement,
    MeasurementType,
    ObjectAnnotation,
    ParsedDataset,
    StudyMeasurementType,
    StudySubject,
    describe_image,
)

N_IMAGES = 1019
N_OWN_IMAGES = 698
IMAGE_W, IMAGE_H = 1024, 768

# allfindata1019 column name -> (measurement_type name, category). Skipped columns are absent.
SCORE_COLUMNS = {
    "valence": ("valence", "affect"),
    "arousal": ("arousal", "affect"),
    "dominance": ("dominance", "affect"),
    **{e: (e, "emotion") for e in (
        "happy", "surprise", "awe", "amusement", "contentment",
        "sad", "anger", "fear", "disgust",
    )},
    "excitment": ("excitement", "emotion"),  # sic in the source
    **{a: (a.replace(" ", "_").replace("-", "_"), "image_attribute") for a in (
        "familiar", "aesthetic", "unusual", "dynamic", "informative", "natural objects",
        "colorful", "color combo natural", "sharp", "high quality", "having focused object",
        "single focused", "centered", "symmetrical", "close-up shot", "photorealistic",
        "attractive person", "posing", "eye contact", "positive expression",
    )},
}
SKIPPED_COLUMNS = {"image name", "emo cause", "tmp emo"}
REVERSED_COLUMNS = {
    "valence": "higher = more NEGATIVE (reversed; see parser notes)",
    "arousal": "higher = CALMER (reversed; see parser notes)",
}

DATASET = {
    "dataset_name": "EMOd",
    "dataset_description": "EMOtional attention dataset: 1019 emotional images (698 "
    "author-collected + 321 IAPS) with eye-tracking fixations (14-16 viewers per image), "
    "LabelMe object polygons tagged with emotion, and image-level valence/arousal/"
    "dominance, emotion and attribute scores. Fan et al., 'Emotional Attention: A Study "
    "of Image Sentiment and Visual Attention', CVPR 2018.",
    # Fan, Shen, Jiang, Koenig, Xu, Kankanhalli & Zhao (2018), CVPR, pp. 7521-7531.
    # Images zip: https://ncript.comp.nus.edu.sg/site/nus-files/emotionattention/CVPR2018/EMOdImages1019.zip
    "dataset_link": "https://github.com/Fanshaojing/emotionalattention",
    "paper_doi": "10.1109/CVPR.2018.00785",
    "access_date": "2026-12-09",
    "version": "1019",
    "licence": "Not stated by the authors (no licence file). The 321 IAPS images are "
    "excluded and governed by the IAPS terms of use.",
    "n_images": N_IMAGES,
    "rating_categories": "valence, arousal, dominance; 10 emotions; 20 image attributes",
    "emotion_description": "object-level emotion: negative / neutral / positive",
}


# --- small helpers to unwrap MATLAB structures loaded by scipy -----------------------

def _scalar(x):
    """Unwrap nested 1x1 MATLAB cells/arrays down to a Python value ('' if empty)."""
    while isinstance(x, np.ndarray):
        if x.size == 0:
            return ""
        if x.size > 1 and x.dtype.kind != "U":
            return x
        x = x.flat[0]
    return x.item() if isinstance(x, np.generic) else x


def _str(x) -> str:
    return str(_scalar(x)).strip()


def _tags(category) -> list[str]:
    """Object 'category' field -> list of tags. Absent/empty -> []."""
    if not isinstance(category, np.ndarray) or category.size == 0 or not category.dtype.names:
        return []
    selected = category.flat[0]["selected"]
    return [_str(t) for t in np.asarray(selected).ravel()]


def _date(s: str) -> str | None:
    try:
        return datetime.strptime(s, "%d-%b-%Y %H:%M:%S").isoformat(sep=" ")
    except ValueError:
        return None


# --- extract steps -------------------------------------------------------------------

def _extract_images(root: Path) -> Path:
    out = root / "EMOdImages1019"
    if not out.is_dir():
        with zipfile.ZipFile(root / "EMOdImages1019.zip") as z:
            members = [m for m in z.namelist()
                       if not m.startswith("__MACOSX/") and not m.endswith(".DS_Store")]
            z.extractall(root, members)
    return out


def _iaps_names(images_dir: Path) -> list[str]:
    """IAPS picture names from IAPSImageIndex.xlsx (single column, values like "'1019'")."""
    with zipfile.ZipFile(images_dir / "IAPSImageIndex.xlsx") as z:
        xml = z.read("xl/sharedStrings.xml").decode()
    values = re.findall(r"<t[^>]*>([^<]*)</t>", xml)
    return [v.strip("'") for v in values[1:]]  # skip header 'IAPS Image Name'


def _read_scores(root: Path) -> dict[str, dict[str, float]]:
    m = sio.loadmat(root / "allfindata1019_renamed.mat")
    data = m["allfindata1019"]
    names = [_str(c) for c in m["annotation_list"].ravel()]
    unknown = set(names) - set(SCORE_COLUMNS) - SKIPPED_COLUMNS
    if unknown or data.shape != (N_IMAGES, len(names)):
        raise ValueError(f"allfindata1019: unexpected columns {sorted(unknown)} / shape {data.shape}")
    out = {}
    for row in data:
        oid = f"{int(row[0]):04d}"
        out[oid] = {
            col: float(v) for col, v in zip(names, row)
            if col in SCORE_COLUMNS and not np.isnan(v)
        }
        bad = {c: v for c, v in out[oid].items() if not 0 <= v <= 1}
        if bad:
            raise ValueError(f"EMOd {oid}: scores outside [0, 1]: {bad}")
    return out


def _check_directions(scores: dict[str, dict[str, float]]) -> None:
    """Valence must run opposite to 'happy', arousal opposite to 'fear' (see module notes)."""
    def corr(a: str, b: str) -> float:
        pairs = [(s[a], s[b]) for s in scores.values() if a in s and b in s]
        return float(np.corrcoef(np.array(pairs).T)[0, 1])

    checks = {("valence", "happy"): corr("valence", "happy"),
              ("arousal", "fear"): corr("arousal", "fear")}
    if not (checks["valence", "happy"] < -0.5 and checks["arousal", "fear"] < -0.3):
        raise ValueError(f"EMOd scale directions changed? correlations: {checks}")


def _read_fixations(root: Path) -> dict[str, list[Fixation]]:
    cells = sio.loadmat(root / "fixations1019_renamed.mat")["fixations1019"].ravel()
    out = {}
    for cell in cells:
        rec = cell.flat[0]
        oid = _str(rec["img"]).removesuffix(".jpg")
        fixations = []
        for k, subj in enumerate(rec["subjects"].ravel(), start=1):
            s = subj.flat[0]
            rows, cols = s["fix_x"].ravel(), s["fix_y"].ravel()  # swapped in the source!
            for order, (r, c, d) in enumerate(zip(rows, cols, s["fix_duration"].ravel()), start=1):
                fixations.append(Fixation(f"EMOd_s{k:02d}", order, x=float(c), y=float(r),
                                          duration_ms=float(d)))
        out[oid] = fixations
    return out


def _check_fixation_axes(root: Path, fixations: dict[str, list[Fixation]], sample: int = 25) -> None:
    """Fixations must land on the authors' Binary_map (allowing 1 px of JPEG blur)."""
    hits = []
    with zipfile.ZipFile(root / "FixationMap.zip") as z:
        for oid in sorted(fixations)[:: max(1, len(fixations) // sample)]:
            img = Image.open(io.BytesIO(z.read(f"FixationMap/Binary_map/{oid}.jpg")))
            marked = np.array(img.convert("L")) > 60
            grown = marked.copy()
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    grown |= np.roll(np.roll(marked, dr, 0), dc, 1)
            for f in fixations[oid]:
                r = min(max(round(f.y), 0), IMAGE_H - 1)
                c = min(max(round(f.x), 0), IMAGE_W - 1)
                hits.append(grown[r, c])
    rate = float(np.mean(hits))
    if rate < 0.95:
        raise ValueError(f"EMOd fixations match Binary_map for only {rate:.0%}: axes changed?")


def _read_objects(root: Path) -> dict[str, tuple[str, list[ObjectAnnotation]]]:
    """{oid: (labelme folder, [objects])}."""
    cells = sio.loadmat(root / "AllLabelData1019.mat")["AllLabelData"].ravel()
    out = {}
    for cell in cells:
        ann = cell.flat[0]["annotation"].flat[0]
        oid = _str(ann["filename"]).removesuffix(".jpg")
        objects = []
        for ob in ann["object"].ravel():
            poly = ob["polygon"].flat[0]
            xs = [float(v) for v in poly["x"].ravel()]
            ys = [float(v) for v in poly["y"].ravel()]
            focus = _str(ob["focus"]).lower()
            objects.append(ObjectAnnotation(
                object_name=_str(ob["name"]).lower(),
                annotator=_str(poly["username"]) or None,
                emotion=_str(ob["emotion"]).lower() or None,
                focus={"yes": True, "no": False}.get(focus),
                deleted={"1": True, "0": False}.get(_str(ob["deleted"])),
                category_list=_tags(ob["category"]) if "category" in ob.dtype.names else [],
                polygon_x=xs,
                polygon_y=ys,
                polygon_t=_str(poly["t"]) or None,
                polygon_key=_str(poly["key"]) or None,
                observation_date=_date(_str(ob["date"])),
            ))
        out[oid] = (_str(ann["folder"]), objects)
    return out


# --- main ----------------------------------------------------------------------------

def parse(data_dir: Path) -> ParsedDataset:
    root = data_dir / "EMOd"
    images_dir = _extract_images(root)

    own_files = {p.stem: p for p in images_dir.glob("*.jpg")}
    iaps = _iaps_names(images_dir)
    scores = _read_scores(root)
    fixations = _read_fixations(root)
    objects = _read_objects(root)

    # Validation: every source agrees on the same 1019 image ids.
    expected = set(own_files) | set(iaps)
    if len(own_files) != N_OWN_IMAGES or len(expected) != N_IMAGES:
        raise ValueError(f"EMOd: {len(own_files)} own images + {len(iaps)} IAPS != {N_IMAGES}")
    for name, ids in (("scores", scores), ("fixations", fixations), ("objects", objects)):
        if set(ids) != expected:
            raise ValueError(f"EMOd {name}: ids differ from images+IAPS list: "
                             f"{sorted(set(ids) ^ expected)[:10]}")
    _check_fixation_axes(root, fixations)
    _check_directions(scores)

    images: list[ImageRecord] = []
    for oid in sorted(expected):
        folder, objs = objects[oid]
        if oid in own_files:
            path = own_files[oid]
            digest, fmt, width, height = describe_image(path)
            record = ImageRecord(
                original_id=oid, file_path=path.relative_to(data_dir).as_posix(),
                image_hash=digest, format=fmt, width=width, height=height,
                image_source="EMOd authors' collection", is_ai=False,
            )
        else:
            record = ImageRecord(
                original_id=oid, file_path=None, image_hash=None, format=None,
                width=IMAGE_W, height=IMAGE_H, image_source="IAPS", is_ai=False,
                note=f"IAPS picture {oid}; not distributed with EMOd "
                     "(request from https://csea.phhp.ufl.edu/media.html)",
            )
        record.image_category = folder  # LabelMe folder: own700part1..3, owncollectionextra160, IAPSsub
        record.measurements = [Measurement(col, mean=v) for col, v in scores[oid].items()]
        record.fixations = fixations[oid]
        record.objects = objs
        images.append(record)

    measurement_types, study_measurement_types = [], []
    for col, (mtype, category) in SCORE_COLUMNS.items():
        measurement_types.append(MeasurementType(mtype, category))
        study_measurement_types.append(StudyMeasurementType(
            measurement_type=mtype,
            original_name=col,
            original_description=f"'{col}' column of allfindata1019, provided in [0, 1]",
            scale_min=0, scale_max=1,
            scale_direction=REVERSED_COLUMNS.get(col, "higher = more"),
            unit="score",
            method="image-level score as distributed by the authors; see Fan et al. 2018",
            reversed_scale=col in REVERSED_COLUMNS,
        ))

    n_subjects = max(int(f.subject.removeprefix("EMOd_s")) for fs in fixations.values() for f in fs)
    subjects = [StudySubject(f"EMOd_s{k:02d}") for k in range(1, n_subjects + 1)]
    return ParsedDataset(DATASET, measurement_types, study_measurement_types, images, subjects)
