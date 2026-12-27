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


def normalized(text):
    import unicodedata

    plain = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(
        re.findall(
            r"[^\W\d_]+", "".join(c for c in plain if not unicodedata.combining(c))
        )
    )


@lru_cache(maxsize=1)
def place_names():
    """Offline GeoNames cities and ISO country/subdivision names."""
    import geonamescache
    import pycountry

    cache = geonamescache.GeonamesCache()
    names = {normalized(c["name"]) for c in cache.get_cities().values()}
    names.update(normalized(c["name"]) for c in cache.get_countries().values())
    names.update(normalized(s.name) for s in pycountry.subdivisions)
    names.update({"usa", "uk", "uae", "us", "united states of america"})
    return names


def destination(text):
    from storage import CITIES

    aliases = {
        "bangalore": "Bengaluru",
        "bombay": "Mumbai",
        "madras": "Chennai",
        "new delhi": "Delhi",
    }
    aliases.update({name.lower(): name for name in CITIES})
    words = normalized(text).split()
    names = place_names()
    # Place names can also be food names, adjectives or ordinary verbs.
    ambiguous = {
        "best",
        "than",
        "time",
        "haan",
        "buy",
        "same",
        "nice",
        "vada",
        "puri",
        "south",
        "north",
        "can",
        "union",
        "pop",
        "split",
        "us",
        "orange",
        "mobile",
        "reading",
        "bath",
        "turkey",
    }
    supported = None
    for pos in range(len(words)):
        for size in range(min(6, len(words) - pos), 0, -1):
            name = " ".join(words[pos : pos + size])
            if name in aliases:
                if supported and supported != aliases[name]:
                    return "multiple locations"
                supported = aliases[name]
                break
            explicit = pos and words[pos - 1] in {
                "in",
                "near",
                "around",
                "to",
                "from",
                "at",
            }
            if len(name) < 3 and name not in {"uk", "us"}:
                continue
            if name in ambiguous and not explicit and words != [name]:
                continue
            if name in names:
                return name.title()
    if not supported:
        # Catch small towns absent from the gazetteer in explicit delivery phrases.
        loc = re.search(r"\b(?:in|near|deliver(?:y)? to|located at)\s+([a-z]+)\b", text)
        if loc and loc[1] not in {
            "a",
            "an",
            "the",
            "my",
            "this",
            "your",
            "our",
            "any",
            "under",
            "less",
            "about",
            "half",
            "r",
            "me",
            "veg",
            "non",
            "budget",
            "minutes",
            "cart",
            "stock",
            "mind",
            "total",
            "rupees",
            "rs",
        }:
            return loc[1].title()
    return supported


def food_transcript(text):
    """Resolve common en-IN food homophones without guessing approvals or numbers."""
    text = re.sub(
        r"\bdess?erts?\b|\b(?:dess?art|dessertt|desseret|desertt)s?\b", "dessert", text
    )
    text = re.sub(r"\b(?:chhole|choley|chholay) bhatur[ae]y?\b", "chole bhature", text)
    text = re.sub(r"\b(?:pow|pao|pav) (?:bhaji|baji|bhajji)\b", "pav bhaji", text)
    return re.sub(
        r"\b((?:in|to|review|show|view) (?:the |my )?)card\b", r"\1cart", text
    )
