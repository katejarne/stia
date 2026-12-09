from django.urls import path

from . import views

app_name = "explorer"

urlpatterns = [
    path("", views.home, name="home"),
    path("images/", views.image_list, name="image_list"),
    path("images/<int:pk>/", views.image_detail, name="image_detail"),
    path("images/<int:pk>/file", views.image_file, name="image_file"),
    path("images/<int:pk>/thumb", views.image_thumb, name="image_thumb"),
]
