"""Verify the hosted frontend, API authentication and cross-origin boundary."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_hosted_routes_require_authentication(tmp_path):
    site = tmp_path / "site"
    assets = site / "assets"
    assets.mkdir(parents=True)
    (site / "index.html").write_text("<title>AXIOM hosted fixture</title>")
    (site / "axiom.svg").write_text("<svg/>")
    (assets / "fixture.js").write_text("console.log('fixture')")
    env = {
        **os.environ,
        "AXIOM_HOSTED": "true",
        "RENDER_EXTERNAL_HOSTNAME": "axiom-test.onrender.com",
        "HOSTED_PASSWORD": "disposable-test-password",
        "GOOGLE_API_KEY": "disposable-test-key",
        "EMBEDDING_PROVIDER": "gemini",
        "LLM_PROVIDER": "gemini",
        "FRONTEND_DIST": str(site),
        "UPLOAD_DIR": str(tmp_path / "upload"),
        "QDRANT_PATH": str(tmp_path / "qdrant"),
        "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path / 'workspace.db'}",
    }
    code = textwrap.dedent("""
        from fastapi.testclient import TestClient
        from app.main import app

        origin = "https://axiom-test.onrender.com"
        auth = ("axiom", "disposable-test-password")
        with TestClient(app, base_url=origin) as client:
            assert client.get("/api/v1/ready").status_code == 200
            for path in ("/", "/workspace/assistant", "/assets/fixture.js", "/api/v1/documents"):
                assert client.get(path).status_code == 401
            assert client.get("/", auth=("axiom", "incorrect")).status_code == 401
            assert client.get("/", headers={"Authorization": "Basic invalid!!!"}).status_code == 401
            assert client.get("/", headers={"Host": "other.example"}, auth=auth).status_code == 400
            assert "AXIOM hosted fixture" in client.get("/workspace/assistant", auth=auth).text
            assert client.get("/assets/fixture.js", auth=auth).status_code == 200
            assert client.get("/api/v1/documents", auth=auth).json() == []
            assert client.get("/api/v1/settings", auth=auth).json()["external_document_processing"] is True
            assert client.post("/api/v1/documents", auth=auth, headers={"Origin": "https://outside.example"},
                               files={"file": ("fixture.txt", b"test")}).status_code == 403
            assert client.post("/api/v1/documents", auth=auth, headers={"Origin": origin},
                               files={"file": ("fixture.txt", b"test")}).status_code == 202
    """)
    subprocess.run([sys.executable, "-c", code], env=env, cwd=Path(__file__).resolve().parents[1],
                   check=True, timeout=40)
