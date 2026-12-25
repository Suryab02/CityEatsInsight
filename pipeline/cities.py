"""Cities the pipeline builds, and the subreddits each one is read from.

A city's own subreddit name is often not its official name (Hyderabad is r/hyderabad but
Bengaluru is r/bangalore), so every city lists its subreddits explicitly.
Add a city by adding an entry here; the slug becomes its URL (/city/<slug>).
"state" groups cities on the home page; "aliases" are other names people search for.
"""

CITIES = {
    "hyderabad": {"name": "Hyderabad", "subreddits": ["hyderabad"], "state": "Telangana", "aliases": ["secunderabad", "cyberabad"]},
    "bangalore": {"name": "Bengaluru", "subreddits": ["bangalore", "bengaluru"], "state": "Karnataka", "aliases": ["bangalore", "bengaluru", "blr"]},
    "chennai": {"name": "Chennai", "subreddits": ["chennai"], "state": "Tamil Nadu", "aliases": ["madras"]},
    "mumbai": {"name": "Mumbai", "subreddits": ["mumbai"], "state": "Maharashtra", "aliases": ["bombay", "navi mumbai", "thane"]},
    "delhi": {"name": "Delhi", "subreddits": ["delhi"], "state": "Delhi", "aliases": ["new delhi", "ncr", "gurgaon", "gurugram", "noida"]},
    "pune": {"name": "Pune", "subreddits": ["pune"], "state": "Maharashtra", "aliases": ["poona"]},
    "kolkata": {"name": "Kolkata", "subreddits": ["kolkata"], "state": "West Bengal", "aliases": ["calcutta"]},
    "ahmedabad": {"name": "Ahmedabad", "subreddits": ["ahmedabad"], "state": "Gujarat", "aliases": ["amdavad"]},
    "vizag": {"name": "Visakhapatnam", "subreddits": ["visakhapatnam"], "state": "Andhra Pradesh", "aliases": ["vizag", "visakhapatnam", "vishakapatnam"]},
    "kochi": {"name": "Kochi", "subreddits": ["kochi"], "state": "Kerala", "aliases": ["cochin", "ernakulam"]},
    "jaipur": {"name": "Jaipur", "subreddits": ["jaipur"], "state": "Rajasthan", "aliases": ["pink city"]},
    "lucknow": {"name": "Lucknow", "subreddits": ["lucknow"], "state": "Uttar Pradesh", "aliases": []},
    "indore": {"name": "Indore", "subreddits": ["indore"], "state": "Madhya Pradesh", "aliases": []},
    "chandigarh": {"name": "Chandigarh", "subreddits": ["chandigarh"], "state": "Chandigarh", "aliases": ["tricity", "mohali", "panchkula"]},
    "goa": {"name": "Goa", "subreddits": ["goa"], "state": "Goa", "aliases": ["panaji", "panjim", "margao"]},
    "coimbatore": {"name": "Coimbatore", "subreddits": ["coimbatore"], "state": "Tamil Nadu", "aliases": ["kovai"]},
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
