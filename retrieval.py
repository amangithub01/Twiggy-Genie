"""Character n-gram TF-IDF matching for typo-tolerant catalogue lookup."""

import math
import re
from collections import Counter
from functools import lru_cache

from storage import read


def grams(text):
    padded = " " + text + " "
    return Counter(
        padded[i : i + n] for n in (2, 3) for i in range(len(padded) - n + 1)
    )


def vector(features, idf):
    weighted = {k: v * idf.get(k, 4) for k, v in features.items()}
    norm = math.sqrt(sum(v * v for v in weighted.values())) or 1
    return {k: v / norm for k, v in weighted.items()}


@lru_cache(maxsize=1)
def index():
    names = sorted({d["name"].lower().split(" (")[0] for d in read("dishes")})
    docs = {name: grams(name) for name in names}
    counts = Counter(k for doc in docs.values() for k in doc)
    idf = {k: 1 + math.log((1 + len(docs)) / (1 + df)) for k, df in counts.items()}
    return {name: vector(doc, idf) for name, doc in docs.items()}, idf


def match(text):
    docs, idf = index()
    words = re.findall("[a-z]+", text)[:40]
    best, score = "", 0
    for length in (1, 2, 3, 4):
        for pos in range(len(words) - length + 1):
            segment = " ".join(words[pos : pos + length])
            if len(segment) < 6:
                continue
            if segment in docs:
                return segment
            vec = vector(grams(segment), idf)
            for name, doc in docs.items():
                if abs(len(segment) - len(name)) > 3:
                    continue
                similarity = sum(v * doc.get(k, 0) for k, v in vec.items())
                if similarity > score:
                    best, score = name, similarity
    return best if score >= 0.68 else ""
