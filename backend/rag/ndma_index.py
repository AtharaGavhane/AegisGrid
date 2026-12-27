import logging
import os
import re
import threading
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

logging.getLogger("pypdf").setLevel(logging.ERROR)

PDF_DIR = os.path.join("data", "ndma_pdfs")


def clean_pdf_text(raw: str) -> str:
    cleaned_lines = []
    for line in raw.splitlines():
        s = line.strip()
        if not s:
            continue

        # Remove standalone page numbers or running headers like "15Hospital Safety"
        if re.fullmatch(r"\d+\s*(?:hospital\s*safety)?", s, flags=re.IGNORECASE):
            continue
        if re.fullmatch(r"hospital\s*safety", s, flags=re.IGNORECASE):
            continue

        # Drop garbled spaced-out kerning headers (e.g. "Na t i oNa l Di s a s t e r ...")
        tokens = s.split()
        if len(tokens) >= 6:
            short_tokens = sum(1 for t in tokens if len(re.sub(r"[^A-Za-z]", "", t)) <= 2)
            if (short_tokens / len(tokens)) >= 0.55:
                continue

        cleaned_lines.append(s)

    text = " ".join(cleaned_lines)
    # Remove any leftover "Hospital Safety" header merged at the start
    text = re.sub(r"^\s*\d*\s*Hospital\s+Safety\s*", "", text, flags=re.IGNORECASE)
    # Collapse multiple spaces into one
    text = re.sub(r"\s+", " ", text).strip()
    return text


class NDMARetriever:
    def __init__(self, pdf_dir: str = PDF_DIR):
        self.chunks = []
        self.vectorizer = None
        self.matrix = None
        self._load_thread = threading.Thread(
            target=self._load_pdfs, args=(pdf_dir,), daemon=True
        )
        self._load_thread.start()

    def _load_pdfs(self, pdf_dir: str):
        if not os.path.isdir(pdf_dir):
            return

        chunks = []
        for fname in sorted(os.listdir(pdf_dir)):
            if not fname.lower().endswith(".pdf"):
                continue
            path = os.path.join(pdf_dir, fname)
            try:
                reader = PdfReader(path)
                for page_idx, page in enumerate(reader.pages):
                    raw_text = (page.extract_text() or "").strip()
                    text = clean_pdf_text(raw_text)
                    if len(text) < 80:
                        continue
                    chunks.append({
                        "source": fname,
                        "page": page_idx + 1,
                        "text": text[:1600],
                    })
            except Exception:
                continue

        if chunks:
            vectorizer = TfidfVectorizer(stop_words="english", max_features=8000)
            matrix = vectorizer.fit_transform([c["text"] for c in chunks])
            self.chunks = chunks
            self.vectorizer = vectorizer
            self.matrix = matrix

    def search(self, query: str, top_k: int = 2):
        if not self.chunks or self.vectorizer is None or self.matrix is None:
            return []
        q_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.matrix).flatten()
        top_idx = sims.argsort()[::-1][:top_k]
        results = []
        for i in top_idx:
            if sims[i] > 0.05:
                item = dict(self.chunks[i])
                item["score"] = round(float(sims[i]), 3)
                results.append(item)
        return results
