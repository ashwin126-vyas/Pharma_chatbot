from django.contrib import admin
from django.urls import path
from app.views import index, upload_pdfs, ask_pdf

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', index),
    path('upload/', upload_pdfs),
    path('ask/', ask_pdf),
]