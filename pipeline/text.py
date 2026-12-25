"""Small text helpers shared by the extract and combine steps."""

import re
import unicodedata

# Words that describe a kind of place rather than name one. A mention whose name is
# only these words ("a good mess", "the hotel") is dropped, and they are ignored
# when deciding whether two spellings are the same place.
GENERIC_WORDS = {
    "the", "a", "an", "and", "of", "at", "in", "near", "new", "old", "original", "famous",
    "restaurant", "restaurants", "hotel", "hotels", "cafe", "cafes", "caf", "bakery",
    "bakers", "mess", "dhaba", "kitchen", "eatery", "diner", "bar", "pub", "brewery",
    "family", "veg", "pure", "non", "biryani", "house", "point", "corner", "center",
    "centre", "joint", "stall", "shop", "store", "outlet", "branch", "foods", "food",
    "tiffin", "tiffins", "canteen", "darshini", "place", "spot", "co", "company",
    "&", "n", "s", "pvt", "ltd",
}

# Names that are never a specific place.
NOT_PLACES = {
    "zomato", "swiggy", "google", "google maps", "reddit", "instagram", "youtube",
    "home", "any", "anywhere", "none", "local favorites", "street", "roadside",
    "mom", "my place", "office", "college", "hostel",
}


def fold(text: str) -> str:
    """Lowercase, strip accents and punctuation, collapse spaces: 'Café Niloufer!' -> 'cafe niloufer'."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"['’`]", "", text.lower())
    text = re.sub(r"[^a-z0-9&]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def name_tokens(name: str) -> frozenset[str]:
    """The distinctive words of a place name, used to match spellings of the same place."""
    return frozenset(t for t in fold(name).split() if t not in GENERIC_WORDS and len(t) > 1)


def squashed(name: str) -> str:
    """Distinctive words run together, so 'Shiv Shakti Bakers' and 'Shivshakti' give the same key."""
    return "".join(t for t in fold(name).split() if t not in GENERIC_WORDS)


def appears_in(name: str, text: str) -> bool:
    """True if a distinctive word of `name` (3+ letters) occurs in `text`, so the AI can't invent places."""
    words = set(fold(text).split())
    return any(len(t) >= 3 and t in words for t in name_tokens(name))


def sentence_with(name: str, text: str, limit: int = 220) -> str:
    """The sentence of `text` that mentions `name`, trimmed: a fallback quote."""
    tokens = [t for t in name_tokens(name) if len(t) >= 3]
    for sentence in re.split(r"(?<=[.!?\n])\s+", text):
        words = set(fold(sentence).split())
        if any(t in words for t in tokens):
            s = sentence.strip()
            return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"
    return ""


def is_verbatim(quote: str, text: str) -> bool:
    q = fold(quote)
    return len(q) >= 8 and q in fold(text)
