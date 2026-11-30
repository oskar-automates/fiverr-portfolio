"""Chunking, the search index and incremental updates.

Search is hybrid:
- BM25 finds exact words (product names, order numbers, "30 days").
- Vector search (LSA embeddings computed locally with numpy) finds passages that use
  different words for the same thing ("send back" vs "return").
Both rankings are merged with reciprocal rank fusion.

The index is one file, `index_dir/chunks.json`: every passage with the file, page and
heading it came from, plus a SHA-256 per document. An update only re-reads files whose
hash changed. The vectors are recomputed from the passages when the bot starts, which
takes well under a second for a few hundred pages.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .loaders import DocumentError, Section, list_documents, load_file
from .textproc import split_sentences, tokenize

INDEX_VERSION = 2


@dataclass
class Chunk:
    id: str
    file: str
    title: str
    heading: str
    page: int | None
    text: str

    def source_label(self) -> str:
        parts = [self.title]
        if self.page:
            parts.append(f"p. {self.page}")
        if self.heading:
            parts.append(self.heading)
        return ", ".join(parts)


@dataclass
class Hit:
    chunk: Chunk
    score: float
    bm25: float
    cosine: float
    coverage: float = 0.0  # share of the question's words (weighted by rarity) found in the passage


@dataclass
class UpdateReport:
    files: int = 0
    pages: int = 0
    chunks: int = 0
    new: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    problems: list[tuple[str, str]] = field(default_factory=list)
    seconds: float = 0.0

    def summary(self) -> str:
        parts = [f"{self.files} files ({self.pages} pages) -> {self.chunks} passages."]
        changes = []
        for label, items in (("new", self.new), ("changed", self.changed),
                             ("removed", self.removed), ("unchanged", self.unchanged)):
            if items:
                changes.append(f"{len(items)} {label}")
        if changes:
            parts.append("Files: " + ", ".join(changes) + ".")
        if self.problems:
            parts.append(f"{len(self.problems)} file(s) skipped.")
        return " ".join(parts)


def chunk_sections(sections: list[Section], max_words: int = 140, overlap_words: int = 25) -> list[Chunk]:
    """Split sections into passages of about `max_words`, never across a heading."""
    chunks: list[Chunk] = []
    for sec_no, sec in enumerate(sections):
        sentences = split_sentences(sec.text.replace("\n", " "))
        current: list[str] = []
        count = 0
        part = 0

        def emit():
            nonlocal part
            text = " ".join(current).strip()
            if text:
                cid = f"{sec.file}#{sec_no}.{part}"
                chunks.append(Chunk(cid, sec.file, sec.title, sec.heading, sec.page, text))
                part += 1

        for sentence in sentences:
            n = len(sentence.split())
            if current and count + n > max_words:
                emit()
                tail: list[str] = []
                tail_words = 0
                for s in reversed(current):
                    tail_words += len(s.split())
                    if tail_words > overlap_words:
                        break
                    tail.insert(0, s)
                current, count = tail, sum(len(s.split()) for s in tail)
            current.append(sentence)
            count += n
        emit()
    return chunks


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def _search_text(chunk: Chunk) -> str:
    # The title and heading are searched too, so "warranty" finds the warranty page
    # even when the passage itself only says "guarantee".
    return f"{chunk.title} {chunk.heading} {chunk.heading} {chunk.text}"


class Index:
    def __init__(self, chunks: list[Chunk], dims: int = 128):
        self.chunks = chunks
        self.dims = dims
        self._build()

    # ---------------------------------------------------------------- building

    def _build(self):
        docs = [tokenize(_search_text(c)) for c in self.chunks]
        # Bigrams help phrases such as "gift card" or "sick leave".
        docs = [d + [f"{a}_{b}" for a, b in zip(d, d[1:])] for d in docs]
        self.doc_tokens = docs
        self.doc_len = np.array([len(d) for d in docs], dtype=float)
        self.avg_len = float(self.doc_len.mean()) if len(docs) else 0.0
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        self.vocab = {t: i for i, t in enumerate(sorted(df))}
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in docs]

        # LSA: tf-idf matrix -> truncated SVD -> dense vectors for every passage.
        if n == 0:
            self.term_basis = np.zeros((0, 0))
            self.doc_vectors = np.zeros((0, 0))
            return
        m = np.zeros((len(self.vocab), n), dtype=np.float32)
        for j, counts in enumerate(self.tf):
            for t, c in counts.items():
                m[self.vocab[t], j] = (1 + math.log(c)) * self.idf[t]
        norms = np.linalg.norm(m, axis=0)
        norms[norms == 0] = 1
        m /= norms
        k = max(1, min(self.dims, n - 1, len(self.vocab) - 1)) if n > 1 else 1
        u, s, vt = np.linalg.svd(m, full_matrices=False)
        self.term_basis = u[:, :k].astype(np.float32)
        vecs = (vt[:k, :].T * s[:k]).astype(np.float32)
        vnorm = np.linalg.norm(vecs, axis=1, keepdims=True)
        vnorm[vnorm == 0] = 1
        self.doc_vectors = vecs / vnorm

    # ---------------------------------------------------------------- search

    def _query_terms(self, query: str) -> list[str]:
        q = tokenize(query)
        return q + [f"{a}_{b}" for a, b in zip(q, q[1:])]

    def bm25_scores(self, terms: list[str], k1: float = 1.4, b: float = 0.75) -> np.ndarray:
        scores = np.zeros(len(self.chunks))
        for t in set(terms):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for j, counts in enumerate(self.tf):
                f = counts.get(t)
                if f:
                    denom = f + k1 * (1 - b + b * self.doc_len[j] / self.avg_len)
                    scores[j] += idf * f * (k1 + 1) / denom
        return scores

    def query_vector(self, terms: list[str]) -> np.ndarray | None:
        counts = Counter(t for t in terms if t in self.vocab)
        if not counts:
            return None
        q = np.zeros(len(self.vocab), dtype=np.float32)
        for t, c in counts.items():
            q[self.vocab[t]] = (1 + math.log(c)) * self.idf[t]
        q /= np.linalg.norm(q) or 1
        v = q @ self.term_basis
        norm = np.linalg.norm(v)
        return v / norm if norm else None

    def search(self, query: str, k: int = 5) -> list[Hit]:
        if not self.chunks:
            return []
        terms = self._query_terms(query)
        bm25 = self.bm25_scores(terms)
        qv = self.query_vector(terms)
        cos = self.doc_vectors @ qv if qv is not None else np.zeros(len(self.chunks))

        # Reciprocal rank fusion: robust to the two scores being on different scales.
        rrf = np.zeros(len(self.chunks))
        for scores in (bm25, cos):
            order = np.argsort(-scores)
            for rank, j in enumerate(order):
                if scores[j] > 0:
                    rrf[j] += 1.0 / (60 + rank)
        order = [j for j in np.argsort(-rrf) if rrf[j] > 0][:k]
        words = set(tokenize(query))
        return [Hit(self.chunks[j], float(rrf[j]), float(bm25[j]), float(cos[j]), self.coverage(words, j))
                for j in order]

    def coverage(self, words: set[str], j: int) -> float:
        """How much of the question passage j answers: 1.0 = every word is in it.

        Words are weighted by how rare they are, and a word that appears in no document
        at all counts as the rarest. "What is the weather in Utrecht tomorrow?" only
        matches "Utrecht", so it scores low even though Utrecht is in the documents.
        """
        if not words:
            return 0.0
        unknown = math.log(1 + (len(self.chunks) + 0.5) / 0.5)
        total = sum(self.idf.get(w, unknown) for w in words)
        found = sum(self.idf[w] for w in words if w in self.tf[j])
        return found / total if total else 0.0

    # ---------------------------------------------------------------- persistence

    def save(self, folder: Path, manifest: dict):
        folder.mkdir(parents=True, exist_ok=True)
        data = {
            "version": INDEX_VERSION,
            "dims": self.dims,
            "chunks": [asdict(c) for c in self.chunks],
            "manifest": manifest,
        }
        (folder / "chunks.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> tuple["Index", dict]:
        path = folder / "chunks.json"
        if not path.exists():
            raise FileNotFoundError(f"No index in {folder}. Run 'python main.py build' first.")
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") != INDEX_VERSION:
            raise FileNotFoundError(f"The index in {folder} is from an older version. Run 'python main.py build --rebuild'.")
        chunks = [Chunk(**c) for c in data["chunks"]]
        return cls(chunks, dims=data.get("dims", 128)), data.get("manifest", {})


def build_index(docs_dir: Path, index_dir: Path, rebuild: bool = False,
                max_words: int = 140, dims: int = 128) -> tuple[Index, UpdateReport]:
    """Build or update the index. Only new or changed files are read again."""
    started = time.perf_counter()
    docs_dir = Path(docs_dir)
    if not docs_dir.is_dir():
        raise FileNotFoundError(f"Folder not found: {docs_dir}. Put the documents there or change 'docs_dir'.")

    old_manifest: dict = {}
    old_chunks: dict[str, list[Chunk]] = {}
    if not rebuild:
        try:
            old_index, old_manifest = Index.load(index_dir)
            for c in old_index.chunks:
                old_chunks.setdefault(c.file, []).append(c)
        except FileNotFoundError:
            old_manifest = {}

    report = UpdateReport()
    manifest: dict = {}
    chunks: list[Chunk] = []
    files = list_documents(docs_dir)
    if not files:
        raise FileNotFoundError(f"No documents in {docs_dir}. Supported: PDF, DOCX, MD, TXT, HTML.")

    for path in files:
        rel = path.relative_to(docs_dir).as_posix()
        digest = _sha256(path)
        previous = old_manifest.get(rel)
        if previous and previous.get("sha256") == digest and rel in old_chunks:
            chunks.extend(old_chunks[rel])
            manifest[rel] = previous
            report.unchanged.append(rel)
            report.pages += previous.get("pages", 0)
            continue
        try:
            sections, pages = load_file(path, rel)
        except DocumentError as exc:
            report.problems.append((rel, str(exc)))
            continue
        file_chunks = chunk_sections(sections, max_words=max_words)
        chunks.extend(file_chunks)
        manifest[rel] = {"sha256": digest, "pages": pages, "chunks": len(file_chunks)}
        report.pages += pages
        (report.changed if previous else report.new).append(rel)

    report.removed = sorted(set(old_manifest) - {p.relative_to(docs_dir).as_posix() for p in files})
    report.files = len(manifest)
    report.chunks = len(chunks)
    if not chunks:
        raise FileNotFoundError(f"None of the documents in {docs_dir} could be read: " +
                                "; ".join(f"{f}: {r}" for f, r in report.problems))
    index = Index(chunks, dims=dims)
    index.save(Path(index_dir), manifest)
    report.seconds = time.perf_counter() - started
    return index, report
