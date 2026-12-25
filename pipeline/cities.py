"""Cities the pipeline builds, and the subreddits each one is read from.

A city's own subreddit name is often not its official name (Visakhapatnam is r/vizag,
Bengaluru is r/bangalore), so every city lists its subreddits explicitly.
Add a city by adding an entry here; the slug becomes its URL (/city/<slug>).
"""

CITIES = {
    "hyderabad": {"name": "Hyderabad", "subreddits": ["hyderabad"]},
    "bangalore": {"name": "Bengaluru", "subreddits": ["bangalore", "bengaluru"]},
    "chennai": {"name": "Chennai", "subreddits": ["chennai"]},
    "mumbai": {"name": "Mumbai", "subreddits": ["mumbai"]},
    "delhi": {"name": "Delhi", "subreddits": ["delhi"]},
    "pune": {"name": "Pune", "subreddits": ["pune"]},
    "kolkata": {"name": "Kolkata", "subreddits": ["kolkata"]},
    "ahmedabad": {"name": "Ahmedabad", "subreddits": ["ahmedabad"]},
    "vizag": {"name": "Visakhapatnam", "subreddits": ["vizag"]},
    "kochi": {"name": "Kochi", "subreddits": ["kochi"]},
    "jaipur": {"name": "Jaipur", "subreddits": ["jaipur"]},
    "lucknow": {"name": "Lucknow", "subreddits": ["lucknow"]},
    "indore": {"name": "Indore", "subreddits": ["indore"]},
    "chandigarh": {"name": "Chandigarh", "subreddits": ["chandigarh"]},
    "goa": {"name": "Goa", "subreddits": ["goa"]},
    "coimbatore": {"name": "Coimbatore", "subreddits": ["coimbatore"]},
}

# Searched in every subreddit; one search per query, results merged and de-duplicated.
SEARCH_QUERIES = [
    "food recommendations",
    "best restaurant",
    "where to eat",
    "biryani",
    "breakfast",
    "cafe",
    "street food",
    "budget food",
    "dessert",
    "veg restaurant",
    "late night food",
    "hidden gem food",
]


def get_city(slug: str) -> dict:
    slug = slug.lower().strip()
    if slug not in CITIES:
        known = ", ".join(sorted(CITIES))
        raise KeyError(f"Unknown city '{slug}'. Known cities: {known}")
    return {"slug": slug, **CITIES[slug]}
