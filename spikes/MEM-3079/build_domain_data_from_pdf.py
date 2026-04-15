from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def sentence_split(text: str) -> list[str]:
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [normalize_whitespace(part) for part in parts if normalize_whitespace(part)]


def chunk_sentences(sentences: list[str], chunk_words: int, overlap_words: int) -> list[str]:
    if not sentences:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_words = 0

    for sentence in sentences:
        sentence_words = len(sentence.split())
        if current and (current_words + sentence_words > chunk_words):
            chunk_text = normalize_whitespace(" ".join(current))
            if chunk_text:
                chunks.append(chunk_text)

            if overlap_words > 0:
                overlap: list[str] = []
                overlap_count = 0
                for old_sentence in reversed(current):
                    words = len(old_sentence.split())
                    if overlap_count + words > overlap_words and overlap:
                        break
                    overlap.append(old_sentence)
                    overlap_count += words
                current = list(reversed(overlap))
                current_words = sum(len(item.split()) for item in current)
            else:
                current = []
                current_words = 0

        current.append(sentence)
        current_words += sentence_words

    if current:
        chunk_text = normalize_whitespace(" ".join(current))
        if chunk_text:
            chunks.append(chunk_text)

    return chunks


def extract_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    page_texts = []
    for page in reader.pages:
        page_texts.append(page.extract_text() or "")
    return normalize_whitespace("\n".join(page_texts))


def infer_intent(text: str) -> str:
    lower = text.lower()

    rules = {
        "risk_management": ["risk", "exposure", "stress test", "volatility"],
        "fraud_detection": ["fraud", "suspicious", "anomaly", "aml", "kyc"],
        "compliance_privacy": ["privacy", "consent", "compliance", "regulatory", "audit"],
        "operations_workflow": ["workflow", "process", "operations", "steps", "procedure"],
        "knowledge_lookup": ["overview", "explain", "context", "background"],
    }

    for intent, keywords in rules.items():
        if any(keyword in lower for keyword in keywords):
            return intent

    return "general_information"


def make_query_from_chunk(text: str) -> str:
    snippet = text[:180].strip()
    return f"What does this section explain: {snippet}?"


def build_document_records(
    pdf_path: Path,
    journey_type: str,
    chunk_words: int,
    overlap_words: int,
    max_chunk_chars: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    text = extract_pdf_text(pdf_path)
    sentences = sentence_split(text)
    chunk_texts = chunk_sentences(sentences, chunk_words=chunk_words, overlap_words=overlap_words)

    corpus: list[dict[str, Any]] = []
    queries: list[dict[str, Any]] = []

    for idx, chunk_text in enumerate(chunk_texts, start=1):
        if len(chunk_text) > max_chunk_chars:
            chunk_text = chunk_text[:max_chunk_chars]
        chunk_id = f"chunk_{idx:04d}"
        intent = infer_intent(chunk_text)

        corpus.append(
            {
                "chunk_id": chunk_id,
                "domain": "document",
                "journey_type": journey_type,
                "intent": intent,
                "text": chunk_text,
            }
        )

        queries.append(
            {
                "query_id": f"q_{idx:04d}",
                "user_statement": make_query_from_chunk(chunk_text),
                "domain": "document",
                "journey_type": journey_type,
                "intent": intent,
                "expected_chunk_id": chunk_id,
                "relevant_chunk_ids": [chunk_id],
            }
        )

    return corpus, queries


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Create single-document corpus/query data from PDF with unique chunk_id values."
        )
    )
    parser.add_argument("--pdf", required=True, help="Source PDF path")
    parser.add_argument("--chunk-words", type=int, default=140)
    parser.add_argument("--overlap-words", type=int, default=20)
    parser.add_argument("--max-chunk-chars", type=int, default=2000)
    parser.add_argument("--journey-type", default="document_retrieval")
    parser.add_argument("--out-dir", default="data")
    args = parser.parse_args()

    base_path = Path(__file__).resolve().parent
    out_dir = (base_path / args.out_dir).resolve()

    pdf_path = Path(args.pdf).resolve()
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    corpus, queries = build_document_records(
        pdf_path=pdf_path,
        journey_type=args.journey_type,
        chunk_words=args.chunk_words,
        overlap_words=args.overlap_words,
        max_chunk_chars=args.max_chunk_chars,
    )

    write_json(out_dir / "corpus_document.json", corpus)
    write_json(out_dir / "evaluation_queries_document.json", queries)
    # Keep generic aliases used by existing scripts/tools.
    write_json(out_dir / "corpus.json", corpus)
    write_json(out_dir / "evaluation_queries.json", queries)

    print("[done] Generated document data files:")
    print(f"- {out_dir / 'corpus_document.json'} ({len(corpus)} chunks)")
    print(f"- {out_dir / 'evaluation_queries_document.json'} ({len(queries)} queries)")
    print(f"- {out_dir / 'corpus.json'} ({len(corpus)} chunks)")
    print(f"- {out_dir / 'evaluation_queries.json'} ({len(queries)} queries)")


if __name__ == "__main__":
    main()
