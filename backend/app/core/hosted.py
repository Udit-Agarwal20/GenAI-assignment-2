"""Access boundary for the hosted single-owner workspace."""
from base64 import b64decode
from binascii import Error
from secrets import compare_digest

from fastapi import Request
from fastapi.responses import JSONResponse

PUBLIC_PROBES = {"/api/v1/health", "/api/v1/ready"}


def hosted_boundary(request: Request, settings):
    expected_host = settings.render_external_hostname
    if request.headers.get("host", "").split(":", 1)[0].lower() != expected_host:
        return JSONResponse({"detail": "Invalid host."}, status_code=400)
    if request.method in ("GET", "HEAD") and request.url.path in PUBLIC_PROBES:
        return None
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        fetch_site = request.headers.get("sec-fetch-site")
        if (origin and origin != f"https://{expected_host}") or (fetch_site and fetch_site != "same-origin"):
            return JSONResponse({"detail": "Use the hosted workspace origin."}, status_code=403)

    scheme, _, credentials = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "basic" and len(credentials) <= 8192:
        try:
            supplied = b64decode(credentials, validate=True)
        except (Error, ValueError):
            supplied = b""
        expected = ("axiom:" + settings.hosted_password.get_secret_value()).encode()
        if compare_digest(supplied, expected):
            return None

    return JSONResponse(
        {"detail": "Sign in to the AXIOM workspace."}, status_code=401,
        headers={"WWW-Authenticate": 'Basic realm="AXIOM", charset="UTF-8"', "Cache-Control": "no-store"},
    )
