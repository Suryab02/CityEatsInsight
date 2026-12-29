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

# Packaged food and drink brands people mention ("Amul", "Arun ice cream"). They are
# products sold everywhere, not places to eat, so they are left out of the rankings.
PACKAGED_BRANDS = {
    "amul", "arun", "kwality walls", "kwality wall", "havmor", "vadilal", "mother dairy", "aavin", "milma",
    "verka", "cadbury", "nestle", "britannia", "parle", "maggi", "lays", "kurkure", "bisleri", "coca cola",
    "coke", "pepsi", "thums up", "red bull", "hide and seek", "dairy milk", "kinley", "frooti", "maaza",
}


def is_packaged_brand(name: str) -> bool:
    f = fold(name)
    for tail in (" ice creams", " ice cream", " icecream", " milk"):
        if f.endswith(tail):
            f = f[: -len(tail)]
    return f in PACKAGED_BRANDS


# Venues people meet at, not places that serve the food: "Lulu Mall", "PVR", "Inox Cinemas".
CINEMA_CHAINS = {"pvr", "inox", "cinepolis", "carnival", "pvr inox"}
VENUE_TAILS = (" mall", " cinema", " cinemas", " multiplex")


def is_not_an_eatery(name: str) -> bool:
    """Packaged brands and malls or cinemas, which people name but which aren't restaurants."""
    f = fold(name)
    return is_packaged_brand(name) or f in CINEMA_CHAINS or f.endswith(VENUE_TAILS)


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


# Joining words kept lowercase inside a name: "B for Biriyani", "Kake da Hotel".
SMALL_WORDS = {"and", "of", "the", "for", "da", "di", "ka", "ki", "ke", "de", "la", "by", "on", "n", "&", "to", "at", "in"}


def _cap(word: str, first: bool) -> str:
    if not word[:1].isalpha():
        return word
    if not first and word.lower() in SMALL_WORDS:
        return word.lower()
    if word.isupper() and len(word) <= 4:  # KFC, MTR, RRR
        return word
    if any(c.isupper() for c in word[1:]) and not word.isupper():  # HotBox, McDonald's
        return word
    return word[0].upper() + word[1:].lower()


def tidy_name(name: str, spellings=(), city_words=frozenset()) -> str:
    """A clean display name: 'hot box' -> 'Hot Box', 'NOORIYA' -> 'Nooriya',
    'Broadway coimbatore' -> 'Broadway'. A well-written spelling people used wins."""
    words = name.split()
    while len(words) > 1 and fold(words[-1]) in city_words and name_tokens(" ".join(words[:-1])):
        words.pop()
    name = " ".join(words)
    if _well_cased(name) or (name.isupper() and len(name) <= 4):
        return name
    good = [s.strip() for s in spellings if fold(s) == fold(name) and _well_cased(s.strip())]
    if good:
        return max(set(good), key=good.count)
    return " ".join(_cap(w, i == 0) for i, w in enumerate(name.split()))


def _well_cased(name: str) -> bool:
    words = [w for w in name.split() if w[:1].isalpha()]
    return bool(words) and not name.isupper() and all(
        w[0].isupper() or w.lower() in SMALL_WORDS for w in words) and words[0][0].isupper()
