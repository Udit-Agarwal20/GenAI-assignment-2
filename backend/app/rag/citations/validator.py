"""Resolve citation identifiers and conservatively check quotations."""
import re

from app.rag.generation.generator import ABSTENTION

CITATIONS = re.compile(r"\[E(\d+)\]")
QUOTES = re.compile(r'["“]([^"”\n]{18,})["”]')


class CitationValidator:
    def validate(self, response, evidence):
        ids = set(CITATIONS.findall(response))
        valid = {str(n) for n in range(1, len(evidence) + 1)}
        cited = ids & valid
        invalid = ids - valid
        quotations = [" ".join(q.split()) for q in QUOTES.findall(response)]
        sources = [" ".join(evidence[int(n) - 1]["original_text"].split()) for n in cited]
        unsupported = sum(not any(quote in source for source in sources) for quote in quotations)
        abstained = response.strip() == ABSTENTION
        citations = []
        for n in sorted(cited, key=int):
            item = evidence[int(n) - 1]
            citations.append({"id": f"E{n}", "chunk_id": item["chunk_id"], "document_id": item["document_id"],
                              "page": item["page_start"], "section": item.get("section_title"),
                              "filename": item.get("filename"), "text_snippet": item["original_text"][:320],
                              "source_start_offset": item["source_start_offset"],
                              "source_end_offset": item["source_end_offset"]})
        return {"citations": citations, "invalid_citations": sorted(invalid), "unsupported_quotes": unsupported,
                "valid": bool(abstained or (cited and not invalid and not unsupported)),
                "abstained": abstained, "cited_count": len(cited), "evidence_count": len(evidence)}
