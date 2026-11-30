"""Check real local generation and strict propositions on a prepared rulebook workspace."""
import argparse
import json

import httpx

from benchmark import request, wait
from smoke import ask


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/v1")
    args = parser.parse_args()
    with httpx.Client(base_url=args.url, timeout=135) as client:
        docs = request(client, "GET", "/documents")
        document = next(d for d in docs if d["filename"] == "rulebook.pdf")
        indexes = request(client, "GET", "/indexes")
        index = next(i for i in indexes if i["document_id"] == document["id"] and i["strategy_id"] == "section_aware"
                     and i["status"] == "ready")
        question = "What is the minimum number of months in the current role before an employee can apply for an internal posting?"
        answer, result = ask(client, {"index_id": index["id"], "message": question, "page_from": 8, "page_to": 8})
        cites = result["citations"]
        assert "12 months" in answer and cites and all(c["page"] == 8 for c in cites), (answer, cites)
        print(json.dumps({"rulebook_answer": answer, "pages": [c["page"] for c in cites],
                          "query_latency_ms": result["trace"]["total_duration_ms"],
                          "stages": [s["name"] for s in result["trace"]["stages"]]}, ensure_ascii=False), flush=True)

        proposition_text = "Staff badges expire after 24 months."
        preview = request(client, "POST", "/chunking/preview", json={"text": proposition_text,
                          "strategy_id": "proposition_based", "params": {"fallback_to_sentences": False}})
        assert preview["chunks"] and all(not c["metadata"]["fallback"] and c["metadata"]["proposition"]
                                         for c in preview["chunks"])
        print(json.dumps({"proposition_source_validated": True, "calls": preview["metrics"]["proposition_calls"],
                          "generation_ms": preview["metrics"]["proposition_duration_ms"]}), flush=True)
        page = request(client, "GET", f"/documents/{document['id']}/pages/8")
        full = request(client, "POST", "/chunking/preview", json={"document_id": document["id"],
                       "strategy_id": "fixed_size"})["source_text"]
        start = full.index(page["text"]) + page["text"].index("least 12 months and are in good standing")
        run = request(client, "POST", "/evaluations", json={
            "name": "Rulebook generation verification", "index_ids": [index["id"]], "top_k": 5,
            "evaluate_answers": True, "examples": [{"question": question, "expected_answer": "12 months",
            "evidence": [{"start": start, "end": start + len("least 12 months and are in good standing"), "page": 8}]}],
        })
        wait(client, run["job_id"])
        report = request(client, "GET", "/evaluations/" + run["evaluation"]["id"])
        scores = report["results"]["leaderboard"][0]["cases"][0]["answer_metrics"]
        assert scores["status"] == "scored" and scores["citation_identifiers_valid"], scores
        print(json.dumps({"answer_evaluation": scores}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
