from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def manifest(request):
    response = render(
        request,
        "manifest.json",
        content_type="application/manifest+json; charset=utf-8",
    )
    response["Cache-Control"] = "no-cache"
    return response


@require_GET
def service_worker(request):
    response = render(
        request,
        "sw.js",
        content_type="text/javascript; charset=utf-8",
    )
    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/"
    return response


@require_GET
def offline(request):
    response = render(
        request,
        "offline.html",
        content_type="text/html; charset=utf-8",
    )
    response["Cache-Control"] = "no-cache"
    return response
