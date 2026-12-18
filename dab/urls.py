from django.http import HttpResponse
from django.urls import path

def home(request):
    return HttpResponse("DAB initial project")

urlpatterns = [path("", home)]
