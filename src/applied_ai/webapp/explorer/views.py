"""Views of the read-only explorer.

    /                       datasets overview
    /images/                filterable image grid
    /images/<id>/           one image: ratings, emotion votes, questions, objects, fixations
    /images/<id>/file       the original image file
    /images/<id>/thumb      a cached JPEG thumbnail
"""

from __future__ import annotations

import os
import threading
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Q, Subquery
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from PIL import Image

from .models import Dataset, EyeTrackingData, Measurement, StudyImage

THUMB_SIZE = 320
PAGE_SIZE = 60

# Content-warning blur: an image is blurred when its normalised valence is below this
# threshold. Users can change it in the top bar (stored in their browser); this is the default.
BLUR_DEFAULTS = {"valence": 0.25}


def should_blur(valence: float | None) -> bool:
    """Server-side default, so images are blurred even before/without JavaScript."""
    return valence is not None and valence < BLUR_DEFAULTS["valence"]
SORTS = {
    "id": "id",
    "valence": "valence",
    "-valence": "-valence",
    "arousal": "arousal",
    "-arousal": "-arousal",
}


def _normalised(concept: str) -> Subquery:
    """Subquery: the image's mean_normalised for `concept` (whole population)."""
    return Subquery(
        Measurement.objects.filter(
            study_image=OuterRef("pk"),
            study_measurement_type__measurement_type__name=concept,
            population_sex="all",
        ).values("mean_normalised")[:1]
    )


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def home(request):
    datasets = Dataset.objects.annotate(
        n_loaded=Count("images", distinct=True),
        n_with_file=Count("images", filter=Q(images__file_path__isnull=False), distinct=True),
    )
    totals = {
        "images": StudyImage.objects.count(),
        "unique": StudyImage.objects.values("unique_image").distinct().count(),
        "measurements": Measurement.objects.count(),
        "fixations": EyeTrackingData.objects.count(),
    }
    return render(request, "explorer/home.html", {"datasets": datasets, "totals": totals})


def image_list(request):
    g = request.GET
    images = (
        StudyImage.objects.select_related("dataset", "unique_image")
        .annotate(valence=_normalised("valence"), arousal=_normalised("arousal"))
    )

    dataset_id = g.get("dataset") or ""
    if dataset_id.isdigit():
        images = images.filter(dataset_id=int(dataset_id))
    category = g.get("category") or ""
    if category:
        images = images.filter(image_category=category)
    q = (g.get("q") or "").strip()
    if q:
        images = images.filter(
            Q(original_id__icontains=q) | Q(image_title__icontains=q) | Q(image_category__icontains=q)
        )
    filters = {"valence__gte": "vmin", "valence__lte": "vmax", "arousal__gte": "amin", "arousal__lte": "amax"}
    for lookup, param in filters.items():
        value = _float(g.get(param))
        if value is not None:
            images = images.filter(**{lookup: value})
    if g.get("has_file") == "1":
        images = images.filter(file_path__isnull=False)

    sort = g.get("sort") if g.get("sort") in SORTS else "id"
    images = images.order_by(SORTS[sort], "id")

    page = Paginator(images, PAGE_SIZE).get_page(g.get("page"))
    for img in page:
        img.blur = should_blur(img.valence)
        img.file_status = file_status(img)
    categories = (
        StudyImage.objects.filter(dataset_id=int(dataset_id)) if dataset_id.isdigit() else StudyImage.objects
    ).exclude(image_category=None).values_list("image_category", flat=True).distinct().order_by("image_category")

    params = g.copy()
    params.pop("page", None)
    return render(request, "explorer/image_list.html", {
        "page": page,
        "datasets": Dataset.objects.all(),
        "categories": categories,
        "f": {k: g.get(k, "") for k in ("dataset", "category", "q", "vmin", "vmax", "amin", "amax", "has_file", "sort")},
        "querystring": params.urlencode(),
    })


def image_detail(request, pk: int):
    img = get_object_or_404(StudyImage.objects.select_related("dataset", "unique_image"), pk=pk)

    measurements = list(
        img.measurements.select_related(
            "study_measurement_type__measurement_type__category_type"
        ).order_by("study_measurement_type__measurement_type__category_type__category",
                   "study_measurement_type_id", "population_sex")
    )
    by_category = defaultdict(list)
    for m in measurements:
        cat = m.study_measurement_type.measurement_type.category_type
        by_category[cat.category if cat else "other"].append(m)
    # Normalised valence (higher = more positive) drives the content-warning blur.
    valence = next((m.mean_normalised for m in measurements
                    if m.study_measurement_type.measurement_type.name == "valence"
                    and m.population_sex == "all"), None)

    objects = list(img.object_locations.select_related("object_name", "emotion_type", "identifier_person"))
    fixations = list(img.fixations.select_related("study_subject").order_by("study_subject_id", "look_order"))
    width = img.unique_image.width or 1024
    height = img.unique_image.height or 768

    # Group fixations into scanpaths (one polyline per subject).
    scanpaths = defaultdict(list)
    for f in fixations:
        scanpaths[f.study_subject.name].append(f)
    scanpath_points = [" ".join(f"{f.x:.0f},{f.y:.0f}" for f in fs) for fs in scanpaths.values()]

    siblings = StudyImage.objects.filter(unique_image=img.unique_image).exclude(pk=img.pk).select_related("dataset")
    same_dataset = StudyImage.objects.filter(dataset=img.dataset)
    prev_img = same_dataset.filter(pk__lt=img.pk).order_by("-pk").first()
    next_img = same_dataset.filter(pk__gt=img.pk).order_by("pk").first()

    return render(request, "explorer/image_detail.html", {
        "img": img,
        "valence": valence,
        "blur": should_blur(valence),
        "file_status": file_status(img),
        "measurements_by_category": dict(by_category),
        "votes": img.emotion_votes.select_related("emotion_category"),
        "questions": img.questions.select_related("question__question_type").order_by("id"),
        "objects": objects,
        "fixations": fixations,
        "scanpath_points": scanpath_points,
        "n_subjects": len(scanpaths),
        "width": width,
        "height": height,
        "siblings": siblings,
        "prev_img": prev_img,
        "next_img": next_img,
    })


def local_file(img: StudyImage) -> Path | None:
    """The image's file on this computer, or None.

    None when the dataset does not distribute the file (no file_path, e.g. EMOd's IAPS
    images) or when it simply has not been downloaded: the explorer works with the
    database alone and shows placeholders instead of pictures. Paths outside data/
    are refused.
    """
    if not img.file_path:
        return None
    data_dir = settings.DATA_DIR.resolve()
    path = (data_dir / img.file_path).resolve()
    return path if path.is_relative_to(data_dir) and path.is_file() else None


def file_status(img: StudyImage) -> str:
    """'ok', 'missing' (not downloaded here) or 'not_distributed' (by the dataset)."""
    if not img.file_path:
        return "not_distributed"
    return "ok" if local_file(img) else "missing"


def _image_path(img: StudyImage) -> Path:
    path = local_file(img)
    if path is None:
        raise Http404("Image file not available on this computer.")
    return path


def image_file(request, pk: int):
    img = get_object_or_404(StudyImage, pk=pk)
    return FileResponse(open(_image_path(img), "rb"))


def image_thumb(request, pk: int):
    img = get_object_or_404(StudyImage.objects.select_related("unique_image"), pk=pk)
    source = _image_path(img)
    key = img.unique_image.image_hash or f"study{img.pk}"
    thumb = settings.THUMB_DIR / f"{key}_{THUMB_SIZE}.jpg"
    if not thumb.exists():
        settings.THUMB_DIR.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as im:
            im = im.convert("RGB")
            im.thumbnail((THUMB_SIZE, THUMB_SIZE))
            tmp = thumb.with_name(f"{thumb.stem}.{os.getpid()}.{threading.get_ident()}.tmp")
            im.save(tmp, "JPEG", quality=85)
            tmp.replace(thumb)  # atomic: no half-written thumbnails
    return FileResponse(open(thumb, "rb"), content_type="image/jpeg")
