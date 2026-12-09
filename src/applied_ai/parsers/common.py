"""Shared helpers and the structure every dataset parser returns.

A parser's job is Extract + Transform: read raw files and return a
`ParsedDataset`. It never touches the database and never invents database ids;
it refers to things by name (e.g. measurement 'valence'). The loader (load.py)
turns names into ids and inserts the rows.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image


@dataclass
class MeasurementType:
    """A dataset-independent concept, e.g. valence."""

    name: str
    category: str
    description: str | None = None
    ontology_uri: str | None = None


@dataclass
class StudyMeasurementType:
    """How *this* dataset measured a concept (its column name, scale, ...)."""

    measurement_type: str  # MeasurementType.name
    original_name: str
    original_description: str | None = None
    scale_min: float | None = None
    scale_max: float | None = None
    scale_direction: str | None = None
    unit: str | None = None
    method: str | None = None
    # True when the source scale runs the "wrong" way (e.g. EMOd valence: higher = more
    # negative). `mean` stays as in the source; `mean_normalised` is flipped so that it
    # always means higher = more of the concept (more positive, more aroused, ...).
    reversed_scale: bool = False


@dataclass
class Measurement:
    original_name: str  # StudyMeasurementType.original_name
    mean: float | None
    std: float | None = None
    n: int | None = None
    population_sex: str = "all"
    note: str | None = None


@dataclass
class Fixation:
    """One eye fixation. Pixel coordinates: x = horizontal (left->right), y = vertical (top->bottom)."""

    subject: str      # StudySubject.name
    look_order: int   # 1 = first fixation of that subject on that image
    x: float
    y: float
    duration_ms: float


@dataclass
class ObjectAnnotation:
    """One annotated object (polygon) in an image."""

    object_name: str
    annotator: str | None              # identifier_person.name
    emotion: str | None                # 'negative' / 'neutral' / 'positive'
    focus: bool | None
    deleted: bool | None
    category_list: list[str]           # multi-label tags, e.g. ['Face', 'Emotion']
    polygon_x: list[float]
    polygon_y: list[float]
    polygon_t: str | None = None
    polygon_key: str | None = None
    observation_date: str | None = None  # ISO 'YYYY-MM-DD HH:MM:SS'


@dataclass
class EmotionVote:
    emotion: str   # emotion_category.name
    n_votes: int
    rank: int | None = None


@dataclass
class ImageQuestion:
    """One benchmark item: a question about an image with options and correct answer."""

    question: str
    question_type: str
    original_id: str | None = None
    options: dict[str, str] | None = None
    correct_answer: str | None = None
    perceptual_dimension: str | None = None
    question_concern: str | None = None
    describing_dimension: str | None = None

    @property
    def correct_answer_text(self) -> str | None:
        if self.options and self.correct_answer in self.options:
            return self.options[self.correct_answer]
        return self.correct_answer


@dataclass
class ImageRecord:
    original_id: str
    file_path: str | None  # relative to the data/ folder; None if the file is not distributed
    image_hash: str | None  # None only when we do not have the file
    format: str | None
    width: int | None
    height: int | None
    image_category: str | None = None
    image_title: str | None = None   # dataset's human-readable name, e.g. OASIS 'Acorns 1'
    image_source: str | None = None  # where the picture comes from, e.g. 'Pixabay'
    is_ai: bool | None = None
    note: str | None = None          # goes to unique_image.note
    measurements: list[Measurement] = field(default_factory=list)
    fixations: list[Fixation] = field(default_factory=list)
    objects: list[ObjectAnnotation] = field(default_factory=list)
    emotion_votes: list[EmotionVote] = field(default_factory=list)
    questions: list[ImageQuestion] = field(default_factory=list)


@dataclass
class StudySubject:
    name: str
    sex: str | None = None


@dataclass
class ParsedDataset:
    dataset: dict  # columns of the `dataset` table
    measurement_types: list[MeasurementType]
    study_measurement_types: list[StudyMeasurementType]
    images: list[ImageRecord]
    subjects: list[StudySubject] = field(default_factory=list)


def describe_image(path: Path) -> tuple[str, str | None, int | None, int | None]:
    """Return (sha256, format, width, height) for an image file."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with Image.open(path) as im:
        return digest, im.format, im.width, im.height
