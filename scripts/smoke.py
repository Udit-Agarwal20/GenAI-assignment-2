"""Verified real-provider RAG flow using a synthetic two-page PDF."""
import argparse
import json
from time import time_ns

import fitz
import httpx

from benchmark import request, wait


def ask(client, payload):
    out = []
    with client.stream("POST", "/chat/stream", json=payload) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            item = json.loads(line[6:])
            if item["type"] == "error":
                raise RuntimeError(item["content"])
            out.append(item)
    assert out[-1]["type"] == "done", out
    answer = "".join(e["content"] for e in out if e["type"] == "chunk")
    return answer, out[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/v1")
    args = parser.parse_args()
    with fitz.open() as pdf:
        pdf.new_page().insert_text((44, 55), f"1. Equipment policy\nGloves are issued each shift. Fixture {time_ns()}.")
        pdf.new_page().insert_text((44, 55), "2. Badge expiry\nStaff badges expire after 24 months.\n"
                                  "Staff must renew badges through the Security office.")
        original = pdf.tobytes()
    with httpx.Client(base_url=args.url, timeout=140) as client:
        settings = request(client, "GET", "/settings")
        assert settings["generation_enabled"], settings
        upload = request(client, "POST", "/documents", files={"file": ("provider-smoke.pdf", original)})
        doc = upload["document"]["id"]
        try:
            wait(client, upload["job_id"])
            idx = request(client, "POST", "/indexes", json={"document_id": doc, "strategy_id": "section_aware"})
            wait(client, idx["job_id"])
            index_id = idx["index"]["id"]
            answer, final = ask(client, {"index_id": index_id, "message": "After how many months do staff badges expire?",
                                          "page_from": 2, "page_to": 2, "retrieval_mode": "hybrid",
                                          "rerank": bool(settings["reranker_model"])})
            assert "24 months" in answer, answer
            cited = final["citations"]
            assert cited and cited[0]["page"] == 2 and cited[0]["document_id"] == doc, cited
            page = request(client, "GET", f"/documents/{doc}/pages/{cited[0]['page']}")
            assert "24 months" in page["text"]
            png = client.get(f"/documents/{doc}/pages/2/image")
            assert png.status_code == 200 and png.content.startswith(b"\x89PNG")
            print(json.dumps({"provider": settings["generation_model"], "answer": answer, "citation_page": cited[0]["page"],
                              "stages": final["trace"]["stages"], "total_ms": final["trace"]["total_duration_ms"]},
                             ensure_ascii=False), flush=True)
            abstained, _ = ask(client, {"index_id": index_id, "message": "What is the vacation allowance?"})
            assert "not available" in abstained, abstained
            print("Insufficient evidence response verified.", flush=True)
        finally:
            response = client.delete(f"/documents/{doc}")
            assert response.status_code == 200, response.text
        assert client.get(f"/documents/{doc}/file").status_code == 404
        assert client.get(f"/indexes/{index_id}").status_code == 404
        print("Document, source file, and index removal verified.", flush=True)


if __name__ == "__main__":
    main()
