from django.urls import path

from . import views

urlpatterns = [
    path("status/", views.status),
    path("detect/", views.detect),
    path("identify/", views.identify),
    path("cows/", views.cows),
    path("cows/<str:animal_id>/", views.cow_detail),
    path("attempts/", views.attempts),
    path("samples/", views.sample_list),
    path("samples/<str:animal_id>/<str:name>", views.sample_file),
]
