"""Leitura dos documentos sintéticos (doc_id, título e seções sN)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "dataset" / "eval" / "docs"


def load_sections(docs_dir: Path = DOCS_DIR) -> list[dict]:
    sections: list[dict] = []
    for path in sorted(docs_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        doc_match = re.search(r"^doc_id:\s*(\S+)\s*$", text, re.MULTILINE)
        if not doc_match:
            raise ValueError(f"doc_id ausente em {path.name}")
        doc_id = doc_match.group(1)
        title_match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        doc_title = title_match.group(1).strip() if title_match else path.stem
        parts = re.split(r"^##\s+(s[0-9]+)\b(.*)$", text, flags=re.MULTILINE)
        for i in range(1, len(parts), 3):
            section_id = parts[i]
            heading = parts[i + 1].strip()
            body = parts[i + 2].strip()
            sections.append(
                {
                    "source": f"{doc_id}#{section_id}",
                    "doc_id": doc_id,
                    "doc_title": doc_title,
                    "heading": heading,
                    "content": body,
                }
            )
    return sections


@lru_cache(maxsize=1)
def cached_sections() -> list[dict]:
    return load_sections()


def valid_sources() -> set[str]:
    return {section["source"] for section in cached_sections()}
