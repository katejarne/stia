"""Django models mirroring src/applied_ai/db/schema.sql.

`managed = False` tells Django the tables already exist and belong to someone else
(our loader): Django will never create, alter or migrate them. If you change
schema.sql, update the matching model here.
"""

import json

from django.db import models

FK = {"on_delete": models.DO_NOTHING}
FK_NULL = {"on_delete": models.DO_NOTHING, "null": True, "blank": True}


class Dataset(models.Model):
    dataset_name = models.TextField(unique=True)
    dataset_description = models.TextField(null=True)
    dataset_link = models.TextField(null=True)
    paper_doi = models.TextField(null=True)
    access_date = models.TextField(null=True)
    version = models.TextField(null=True)
    licence = models.TextField(null=True)
    n_images = models.IntegerField(null=True)
    rating_categories = models.TextField(null=True)
    emotion_description = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "dataset"
        ordering = ["id"]

    def __str__(self):
        return self.dataset_name


class UniqueImage(models.Model):
    width = models.IntegerField(null=True)
    height = models.IntegerField(null=True)
    format = models.TextField(null=True)
    image_hash = models.TextField(null=True, unique=True)
    is_ai = models.BooleanField(null=True)
    note = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "unique_image"


class StudyImage(models.Model):
    unique_image = models.ForeignKey(UniqueImage, related_name="appearances", **FK)
    dataset = models.ForeignKey(Dataset, related_name="images", **FK)
    original_id = models.TextField()
    file_path = models.TextField(null=True)
    image_category = models.TextField(null=True)
    image_title = models.TextField(null=True)
    image_source = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "study_image"
        ordering = ["id"]

    def __str__(self):
        return f"{self.dataset} {self.original_id}"

    @property
    def label(self):
        return self.image_title or self.original_id


class CategoryType(models.Model):
    category = models.TextField(unique=True)

    class Meta:
        managed = False
        db_table = "category_type"


class MeasurementType(models.Model):
    category_type = models.ForeignKey(CategoryType, **FK_NULL)
    name = models.TextField(unique=True)
    description = models.TextField(null=True)
    ontology_uri = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "measurement_type"


class StudyMeasurementType(models.Model):
    dataset = models.ForeignKey(Dataset, **FK)
    measurement_type = models.ForeignKey(MeasurementType, **FK)
    original_name = models.TextField()
    original_description = models.TextField(null=True)
    scale_min = models.FloatField(null=True)
    scale_max = models.FloatField(null=True)
    scale_direction = models.TextField(null=True)
    unit = models.TextField(null=True)
    method = models.TextField(null=True)
    normalisation_method = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "study_measurement_type"


class Measurement(models.Model):
    study_image = models.ForeignKey(StudyImage, related_name="measurements", **FK)
    study_measurement_type = models.ForeignKey(StudyMeasurementType, **FK)
    population_sex = models.TextField()
    mean = models.FloatField(null=True)
    mean_normalised = models.FloatField(null=True)
    std = models.FloatField(null=True)
    std_normalised = models.FloatField(null=True)
    n = models.IntegerField(null=True)
    note = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "measurement"


class StudySubject(models.Model):
    name = models.TextField(null=True)
    sex = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "study_subject"


class EyeTrackingData(models.Model):
    study_image = models.ForeignKey(StudyImage, related_name="fixations", **FK)
    study_subject = models.ForeignKey(StudySubject, **FK)
    look_order = models.IntegerField(null=True)
    x = models.FloatField(null=True)
    y = models.FloatField(null=True)
    duration_ms = models.FloatField(null=True)

    class Meta:
        managed = False
        db_table = "eye_tracking_data"


class EmotionType(models.Model):
    emotion = models.TextField(unique=True)

    class Meta:
        managed = False
        db_table = "emotion_type"


class ObjectCategory(models.Model):
    category = models.TextField(unique=True)

    class Meta:
        managed = False
        db_table = "object_category"


class ObjectName(models.Model):
    object_category = models.ForeignKey(ObjectCategory, **FK_NULL)
    object = models.TextField()

    class Meta:
        managed = False
        db_table = "object_name"


class IdentifierPerson(models.Model):
    name = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "identifier_person"


class ImageObjectLocation(models.Model):
    study_image = models.ForeignKey(StudyImage, related_name="object_locations", **FK)
    identifier_person = models.ForeignKey(IdentifierPerson, **FK_NULL)
    object_name = models.ForeignKey(ObjectName, **FK_NULL)
    emotion_type = models.ForeignKey(EmotionType, **FK_NULL)
    focus = models.BooleanField(null=True)
    deleted = models.BooleanField(null=True)
    category_list = models.TextField(null=True)
    polygon_t = models.TextField(null=True)
    polygon_key = models.TextField(null=True)
    polygon_x = models.TextField(null=True)
    polygon_y = models.TextField(null=True)
    n_points = models.IntegerField(null=True)
    observation_date = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "image_object_location"

    @property
    def tags(self):
        return json.loads(self.category_list or "[]")

    @property
    def svg_points(self):
        xs, ys = json.loads(self.polygon_x or "[]"), json.loads(self.polygon_y or "[]")
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))


class EmotionCategory(models.Model):
    name = models.TextField(unique=True)

    class Meta:
        managed = False
        db_table = "emotion_category"


class ImageEmotionVote(models.Model):
    study_image = models.ForeignKey(StudyImage, related_name="emotion_votes", **FK)
    emotion_category = models.ForeignKey(EmotionCategory, **FK)
    n_votes = models.IntegerField()
    rank = models.IntegerField(null=True)

    class Meta:
        managed = False
        db_table = "image_emotion_vote"
        ordering = ["rank"]


class QuestionType(models.Model):
    name = models.TextField(unique=True)

    class Meta:
        managed = False
        db_table = "question_type"


class Question(models.Model):
    dataset = models.ForeignKey(Dataset, **FK)
    question_type = models.ForeignKey(QuestionType, **FK)
    question = models.TextField()

    class Meta:
        managed = False
        db_table = "question"


class ImageQuestion(models.Model):
    study_image = models.ForeignKey(StudyImage, related_name="questions", **FK)
    question = models.ForeignKey(Question, **FK)
    original_id = models.TextField(null=True)
    options = models.TextField(null=True)
    correct_answer = models.TextField(null=True)
    correct_answer_text = models.TextField(null=True)
    perceptual_dimension = models.TextField(null=True)
    question_concern = models.TextField(null=True)
    describing_dimension = models.TextField(null=True)

    class Meta:
        managed = False
        db_table = "image_question"

    @property
    def option_items(self):
        """[(letter, text, is_correct), ...] for multiple-choice items."""
        opts = json.loads(self.options) if self.options else {}
        return [(k, v, k == self.correct_answer) for k, v in opts.items()]
