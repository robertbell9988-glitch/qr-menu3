from django.urls import path

from . import views

app_name = "restaurants"

# Public menu routes live in the menus app; this app currently exposes no
# routes of its own but is referenced by the root URL configuration.
urlpatterns = []
