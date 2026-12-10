from django.urls import include, path

urlpatterns = [
    path("", include("applied_ai.webapp.explorer.urls")),
]
