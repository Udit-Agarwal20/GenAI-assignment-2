"""Text preprocessing utilities for extracted document content."""
from __future__ import annotations
import re
import unicodedata
from dataclasses import dataclass, field


@dataclass
class ProcessedPage:
    page_number: int
    raw_text: str
    cleaned_text: str
    headings: list[str] = field(default_factory=list)
    char_start: int = 0
    char_end: int = 0
    metadata: dict = field(default_factory=dict)


class TextProcessor:
    # Patterns for heading detection
    _NUMBERED_HEADING = re.compile(r'^(?:#{1,6}\s+|\d+(?:\.\d+)*\.?\s+)[A-Z]')
    _ALLCAPS_HEADING = re.compile(r'^[A-Z][A-Z\s\-&]{4,}$')
    _COLON_HEADING = re.compile(r'^[A-Z][A-Za-z\s]{2,40}:$')
    _REPEATED_HEADER = re.compile(r'(^.{1,80}$\n){3,}', re.MULTILINE)

    def clean(self, text: str) -> str:
        if not text:
            return ""
        # Normalize unicode
        text = unicodedata.normalize("NFC", text)
        # De-hyphenate line-break hyphens: "flexi-\nble" -> "flexible"
        text = re.sub(r'\u00ad\s*\n\s*', '', text)
        # Collapse runs of whitespace to single space (preserve newlines)
        text = re.sub(r'[ \t]+', ' ', text)
        # Collapse 3+ consecutive newlines to 2
        text = re.sub(r'\n{3,}', '\n\n', text)
        # Strip leading/trailing space on each line
        lines = [line.strip() for line in text.split('\n')]
        text = '\n'.join(lines)
        return text.strip()

    def detect_headings(self, text: str) -> list[str]:
        headings = []
        for line in text.split('\n'):
            line = line.strip()
            if not line or len(line) > 120:
                continue
            if (self._NUMBERED_HEADING.match(line)
                    or self._ALLCAPS_HEADING.match(line)
                    or self._COLON_HEADING.match(line)):
                headings.append(line)
        return headings

    def extract_section_path(self, headings: list[str]) -> str:
        return " > ".join(headings[-3:]) if headings else ""

    def normalize_whitespace(self, text: str) -> str:
        return ' '.join(text.split())

    def word_count(self, text: str) -> int:
        return len(text.split())

