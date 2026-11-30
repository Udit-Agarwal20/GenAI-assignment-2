#!/usr/bin/env python3
"""Import a permitted local rulebook and benchmark all strategies against ordinal source offsets."""
import argparse
import json
from pathlib import Path
from time import sleep

import httpx

ROOT = Path(__file__).resolve().parents[1]


def request(client, method, path, **kwargs):
    response = client.request(method, path, **kwargs)
    if response.is_error:
        raise RuntimeError(f"{method} {path} returned {response.status_code}: {response.text[:300]}")
    return response.json()


def wait(client, job_id):
    for _ in range(2400):
        status = request(client, "GET", f"/jobs/{job_id}")
        if status["status"] in ("failed", "completed", "cancelled"):
            if status["status"] != "completed":
                raise RuntimeError(status["error_message"] or "Job did not complete.")
            return
        sleep(.5)
    raise TimeoutError("Benchmark job timed out.")


def examples(client, document, source):
    questions = json.loads((ROOT / "evaluation/rulebook_questions.json").read_text())
    pages = {number: request(client, "GET", f"/documents/{document}/pages/{number}")["text"]
             for number in range(1, 9)}
    offsets = {}
    cursor = 0
    for page, text in pages.items():
        offsets[page] = cursor
        cursor += len(text) + 1
    if "\n".join(pages.values()) != source:
        raise ValueError("The pages and extracted source use different offsets.")
    dataset = []
    for question in questions:
        evidence = []
        for page, needle in question.get("anchors", [(question["p"], question["anchor"])] if "p" in question else []):
            offset = pages[page].find(needle)
            if offset < 0:
                raise ValueError(f"Missing ground-truth anchor on page {page}: {question['q']}")
            start = offsets[page] + offset
            evidence.append({"page": page, "start": start, "end": start + len(needle)})
        dataset.append({"question": question["q"], "expected_answer": question["answer"], "review_required": True,
                        "category": question.get("category", "factual"), "history": question.get("history", []),
                        "evidence": evidence})
    return dataset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rulebook", type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/v1")
    parser.add_argument("--output", type=Path, default=ROOT / "output/benchmark")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=args.url, timeout=150) as client:
        with args.rulebook.open("rb") as pdf:
            result = client.post("/documents", files={"file": (args.rulebook.name, pdf, "application/pdf")})
        if result.status_code == 409:
            import hashlib
            digest = hashlib.sha256(args.rulebook.read_bytes()).hexdigest()
            document = next(d["id"] for d in request(client, "GET", "/documents") if d["sha256_hash"] == digest)
        else:
            result.raise_for_status()
            created = result.json()
            document = created["document"]["id"]
            wait(client, created["job_id"])
        print("Document ingested", flush=True)
        source = request(client, "POST", "/chunking/preview", json={"document_id": document,
                         "strategy_id": "fixed_size"})["source_text"]
        dataset = examples(client, document, source)
        (args.output / "rulebook-dataset.json").write_text(json.dumps(dataset, indent=2, ensure_ascii=False))
        indexes = []
        deviations = []
        existing = request(client, "GET", "/indexes")
        settings = request(client, "GET", "/settings")
        for strategy in request(client, "GET", "/chunking/strategies"):
            sid = strategy["id"]
            defaults = {param["name"]: param["default"] for param in strategy["params"]}
            try:
                found = next((i for i in existing if i["strategy_id"] == sid and i["document_id"] == document
                              and i["status"] == "ready" and i["strategy_config"] == defaults
                              and i["manifest"].get("embedding_provider") == settings["embedding_provider"]
                              and i["manifest"].get("embedding_model") == settings["embedding_model"]), None)
                if found is None:
                    result = request(client, "POST", "/indexes", json={"document_id": document, "strategy_id": sid})
                    wait(client, result["job_id"])
                    found = result["index"]
                indexes.append(found["id"])
                print(f"Indexed {sid}", flush=True)
            except (RuntimeError, TimeoutError) as exc:
                deviations.append({"strategy": sid, "error": str(exc)})
                print(deviations[-1], flush=True)
        if not indexes:
            (args.output / "rulebook-results.json").write_text(json.dumps({"index_build_failures": deviations}, indent=2))
            raise RuntimeError("All index builds failed.")
        result = request(client, "POST", "/evaluations", json={"name": "Rulebook · ten-strategy retrieval",
                         "index_ids": indexes, "examples": dataset, "top_k": args.top_k, "mode": "hybrid"})
        wait(client, result["job_id"])
        run = request(client, "GET", "/evaluations/" + result["evaluation"]["id"])
        run["index_build_failures"] = deviations
        (args.output / "rulebook-results.json").write_text(json.dumps(run, indent=2, ensure_ascii=False))
        for row in run["results"]["leaderboard"]:
            print(row["strategy_id"], row["metrics"], "p50", row["p50_ms"], "p95", row["p95_ms"], flush=True)


if __name__ == "__main__":
    main()
