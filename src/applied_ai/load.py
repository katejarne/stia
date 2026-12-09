"""Build the SQLite database from the raw datasets.

    uv run build-db                    # all datasets -> data/emotion_images.db
    uv run build-db GAPED --db my.db   # only some datasets / another file

The database is rebuilt from scratch on every run: the raw files are the
source of truth, so the .db is just a derived, disposable artefact.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from .parsers import PARSERS
from .parsers.common import ParsedDataset

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
SCHEMA = Path(__file__).with_name("db") / "schema.sql"


def get_or_create(con: sqlite3.Connection, table: str, key: dict, extra: dict | None = None) -> int:
    """Return the id of the row matching `key`, inserting it (with `extra`) if absent."""
    where = " AND ".join(f"{k} = ?" for k in key)
    row = con.execute(f"SELECT id FROM {table} WHERE {where}", tuple(key.values())).fetchone()
    if row:
        return row[0]
    cols = {**key, **(extra or {})}
    cur = con.execute(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        tuple(cols.values()),
    )
    return cur.lastrowid


def insert(con: sqlite3.Connection, table: str, cols: dict) -> int:
    cur = con.execute(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        tuple(cols.values()),
    )
    return cur.lastrowid


def load_dataset(con: sqlite3.Connection, parsed: ParsedDataset) -> None:
    dataset_id = insert(con, "dataset", parsed.dataset)

    # name -> id lookups, so parsers can refer to things by name
    mtype_ids = {}
    for mt in parsed.measurement_types:
        cat_id = get_or_create(con, "category_type", {"category": mt.category})
        mtype_ids[mt.name] = get_or_create(
            con,
            "measurement_type",
            {"name": mt.name},
            {"category_type_id": cat_id, "description": mt.description, "ontology_uri": mt.ontology_uri},
        )

    smt_ids, scales = {}, {}
    for smt in parsed.study_measurement_types:
        smt_ids[smt.original_name] = insert(con, "study_measurement_type", {
            "dataset_id": dataset_id,
            "measurement_type_id": mtype_ids[smt.measurement_type],
            "original_name": smt.original_name,
            "original_description": smt.original_description,
            "scale_min": smt.scale_min,
            "scale_max": smt.scale_max,
            "scale_direction": smt.scale_direction,
            "unit": smt.unit,
            "method": smt.method,
            "normalisation_method": "min-max to [0, 1] using scale_min/scale_max"
            + (", then reversed (1 - x) so higher = more of the concept" if smt.reversed_scale else ""),
        })
        scales[smt.original_name] = (smt.scale_min, smt.scale_max, smt.reversed_scale)

    subject_ids = {s.name: insert(con, "study_subject", {"name": s.name, "sex": s.sex})
                   for s in parsed.subjects}

    for img in parsed.images:
        image_cols = {"format": img.format, "width": img.width, "height": img.height,
                      "is_ai": None if img.is_ai is None else int(img.is_ai), "note": img.note}
        if img.image_hash is None:
            # No file, so we cannot tell whether it duplicates another image.
            unique_id = insert(con, "unique_image", {"image_hash": None, **image_cols})
        else:
            # Same file bytes already loaded (from this or another dataset)? Reuse it.
            unique_id = get_or_create(con, "unique_image", {"image_hash": img.image_hash}, image_cols)
        study_image_id = insert(con, "study_image", {
            "unique_image_id": unique_id,
            "dataset_id": dataset_id,
            "original_id": img.original_id,
            "file_path": img.file_path,
            "image_category": img.image_category,
            "image_title": img.image_title,
            "image_source": img.image_source,
        })
        for m in img.measurements:
            lo, hi, reversed_scale = scales[m.original_name]
            normalised = (
                (m.mean - lo) / (hi - lo)
                if None not in (m.mean, lo, hi) and hi != lo
                else None
            )
            if normalised is not None and reversed_scale:
                normalised = 1 - normalised
            # An SD only stretches with the scale; it does not shift and has no direction.
            std_normalised = (
                m.std / (hi - lo)
                if None not in (m.std, lo, hi) and hi != lo
                else None
            )
            insert(con, "measurement", {
                "study_image_id": study_image_id,
                "study_measurement_type_id": smt_ids[m.original_name],
                "population_sex": m.population_sex,
                "mean": m.mean,
                "mean_normalised": normalised,
                "std": m.std,
                "std_normalised": std_normalised,
                "n": m.n,
                "note": m.note,
            })

        con.executemany(
            "INSERT INTO eye_tracking_data (study_image_id, study_subject_id, look_order, x, y, duration_ms) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(study_image_id, subject_ids[f.subject], f.look_order, f.x, f.y, f.duration_ms)
             for f in img.fixations],
        )

        for ob in img.objects:
            insert(con, "image_object_location", {
                "study_image_id": study_image_id,
                "identifier_person_id": ob.annotator and get_or_create(
                    con, "identifier_person", {"name": ob.annotator}),
                "object_name_id": get_or_create(con, "object_name", {"object": ob.object_name}),
                "emotion_type_id": ob.emotion and get_or_create(
                    con, "emotion_type", {"emotion": ob.emotion}),
                "focus": None if ob.focus is None else int(ob.focus),
                "deleted": None if ob.deleted is None else int(ob.deleted),
                "category_list": json.dumps(ob.category_list),
                "polygon_t": ob.polygon_t,
                "polygon_key": ob.polygon_key,
                "polygon_x": json.dumps(ob.polygon_x),
                "polygon_y": json.dumps(ob.polygon_y),
                "n_points": len(ob.polygon_x),
                "observation_date": ob.observation_date,
            })

        for v in img.emotion_votes:
            insert(con, "image_emotion_vote", {
                "study_image_id": study_image_id,
                "emotion_category_id": get_or_create(con, "emotion_category", {"name": v.emotion}),
                "n_votes": v.n_votes,
                "rank": v.rank,
            })

        for q in img.questions:
            qtype_id = get_or_create(con, "question_type", {"name": q.question_type})
            insert(con, "image_question", {
                "study_image_id": study_image_id,
                "question_id": get_or_create(con, "question", {
                    "dataset_id": dataset_id, "question_type_id": qtype_id, "question": q.question}),
                "original_id": q.original_id,
                "options": None if q.options is None else json.dumps(q.options, ensure_ascii=False),
                "correct_answer": q.correct_answer,
                "correct_answer_text": q.correct_answer_text,
                "perceptual_dimension": q.perceptual_dimension,
                "question_concern": q.question_concern,
                "describing_dimension": q.describing_dimension,
            })


def check(con: sqlite3.Connection, parsed: ParsedDataset) -> None:
    """Sanity checks after loading: counts match what the parser produced."""
    name = parsed.dataset["dataset_name"]
    (n_images,) = con.execute(
        "SELECT COUNT(*) FROM study_image JOIN dataset d ON d.id = dataset_id "
        "WHERE d.dataset_name = ?", (name,)).fetchone()
    expected = parsed.dataset.get("n_images")
    if expected is not None and n_images != expected:
        raise AssertionError(f"{name}: loaded {n_images} images, dataset says {expected}")
    counts = {}
    for table, expected_n in (
        ("measurement", sum(len(i.measurements) for i in parsed.images)),
        ("eye_tracking_data", sum(len(i.fixations) for i in parsed.images)),
        ("image_object_location", sum(len(i.objects) for i in parsed.images)),
        ("image_emotion_vote", sum(len(i.emotion_votes) for i in parsed.images)),
        ("image_question", sum(len(i.questions) for i in parsed.images)),
    ):
        (counts[table],) = con.execute(
            f"SELECT COUNT(*) FROM {table} t JOIN study_image s ON s.id = t.study_image_id "
            "JOIN dataset d ON d.id = s.dataset_id WHERE d.dataset_name = ?", (name,)).fetchone()
        if counts[table] != expected_n:
            raise AssertionError(f"{name}: {table} has {counts[table]} rows, parser gave {expected_n}")
    summary = ", ".join(f"{n} {t}" for t, n in counts.items() if n)
    print(f"  {name}: {n_images} images, {summary}")


def build(db_path: Path, datasets: list[str]) -> None:
    db_path.unlink(missing_ok=True)
    con = sqlite3.connect(db_path)
    try:
        con.executescript(SCHEMA.read_text())
        con.execute("PRAGMA foreign_keys = ON")
        for name in datasets:
            print(f"Parsing {name} ...")
            parsed = PARSERS[name](DATA_DIR)
            with con:  # one transaction per dataset: all rows or none
                load_dataset(con, parsed)
            check(con, parsed)
        (n_unique,) = con.execute("SELECT COUNT(*) FROM unique_image").fetchone()
        print(f"Done: {n_unique} unique images in {db_path}")
    finally:
        con.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("datasets", nargs="*", help=f"default: all of {', '.join(PARSERS)}")
    ap.add_argument("--db", type=Path, default=DATA_DIR / "emotion_images.db")
    args = ap.parse_args()
    unknown = set(args.datasets) - set(PARSERS)
    if unknown:
        ap.error(f"unknown dataset(s) {sorted(unknown)}; available: {list(PARSERS)}")
    build(args.db, args.datasets or list(PARSERS))


if __name__ == "__main__":
    main()
