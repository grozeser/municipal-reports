from django.shortcuts import render
from django.urls import reverse

from .forms import UploadForm
from .workbook import MAX_UPLOAD

MAX_MULTIPART_BODY = MAX_UPLOAD + 64 * 1024


def limit_upload_body(get_response):
    def middleware(request):
        if request.method == "POST" and request.path_info == reverse("upload"):
            size = request.META.get("CONTENT_LENGTH", "")
            if size.isascii() and size.isdecimal() and (
                len(size) > 10 or int(size) > MAX_MULTIPART_BODY
            ):
                return render(request, "registry/upload.html", {
                    "form": UploadForm(), "body_too_large": True,
                }, status=413)
        return get_response(request)
    return middleware
