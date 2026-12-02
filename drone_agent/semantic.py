"""Tiny dependency-free semantic search: synonym-expanded TF-IDF + cosine.

Why: SQLite FTS5 is exact-token. "pickup" would not find "Ford F150". Expanding both documents and
queries into shared concept tokens bridges that gap without a model download. A sentence-embedding
model (e.g. all-MiniLM-L6-v2 + FAISS/Chroma) is the drop-in upgrade path (see report).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List, Sequence, Tuple

from .extractor import ANIMAL_WORDS, MAKES, MODEL_KIND, PERSON_WORDS, VEHICLE_WORDS

_TOK = re.compile(r"[a-z0-9]+")
_CONCEPTS = {
    "pickup": ["truck"], "lorry": ["truck"], "sedan": ["car"], "hatchback": ["car"],
    "intruder": ["suspicious"], "stranger": ["suspicious"], "loitering": ["suspicious", "waiting"],
    "lingering": ["loitering", "suspicious"], "climbing": ["suspicious", "intrusion"],
    "crowbar": ["suspicious", "tool"], "fire": ["hazard", "emergency"], "smoke": ["hazard", "emergency"],
}


def expand(text: str) -> List[str]:
    toks = _TOK.findall(text.lower())
    out: List[str] = []
    for t in toks:
        out.append(t)
        out.extend(_CONCEPTS.get(t, []))
        if t in VEHICLE_WORDS or t in MAKES or t in MODEL_KIND:
            out.append("vehicle")
        if t in MODEL_KIND:
            out.append(MODEL_KIND[t])
        if t in PERSON_WORDS:
            out.append("person")
        if t in ANIMAL_WORDS:
            out.append("animal")
    return out


class SemanticIndex:
    def __init__(self) -> None:
        self.ids: List[int] = []
        self.tf: List[Counter] = []
        self.df: Counter = Counter()

    def add(self, frame_id: int, text: str) -> None:
        c = Counter(expand(text))
        self.ids.append(frame_id)
        self.tf.append(c)
        self.df.update(c.keys())

    def _vec(self, c: Counter) -> Dict[str, float]:
        n = max(len(self.ids), 1)
        return {t: (1 + math.log(f)) * (math.log((1 + n) / (1 + self.df.get(t, 0))) + 1) for t, f in c.items()}

    def search(self, query: str, k: int = 5) -> List[Tuple[int, float]]:
        q = self._vec(Counter(expand(query)))
        qn = math.sqrt(sum(v * v for v in q.values())) or 1.0
        scored = []
        for fid, c in zip(self.ids, self.tf):
            d = self._vec(c)
            dot = sum(w * d.get(t, 0.0) for t, w in q.items())
            if dot > 0:
                dn = math.sqrt(sum(v * v for v in d.values())) or 1.0
                scored.append((fid, dot / (qn * dn)))
        return sorted(scored, key=lambda s: -s[1])[:k]
