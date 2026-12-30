"""Places with star ratings and real reviews (restaurants, cafes, shops...) from Google Places, with your own API key.

Web search can't tell you a place's rating or read its reviews (Google Maps and review sites block automated reading), so this is the
reliable route. Add a key under Connections, Places (Google Cloud, "Places API (New)"; there's a free monthly allowance)."""
import logging
import math
import re

import httpx

from . import net
from ..config import get_secret, settings

log = logging.getLogger("places")
URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = ("places.displayName,places.rating,places.userRatingCount,places.formattedAddress,places.priceLevel,places.googleMapsUri,"
          "places.currentOpeningHours.openNow,places.reviews")
PRICE = {"PRICE_LEVEL_INEXPENSIVE": "$", "PRICE_LEVEL_MODERATE": "$$", "PRICE_LEVEL_EXPENSIVE": "$$$", "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$"}


_HERE = re.compile(r"(?:near |around |close to )?(?:me|here|us|home|my (?:home|house|place|area|city|town)|by|nearby)", re.I)
_NEAR_ME = re.compile(r"\s*\b(?:nearby|(?:near|around|close to) (?:me|here|us|by|my (?:home|house|place|area)))\b", re.I)


def available():
    return bool(get_secret("google_places_key"))


def _review(r):
    text = ((r.get("text") or r.get("originalText") or {}).get("text") or "").strip().replace("\n", " ")
    return {"stars": r.get("rating"), "text": text[:280]} if text else None


def shape(place, reviews=3):
    """The parts of one Places result worth telling the user."""
    name = (place.get("displayName") or {}).get("text", "?")
    revs = [x for x in (_review(r) for r in (place.get("reviews") or [])) if x][:reviews]
    return {"name": name, "rating": place.get("rating"), "reviews_count": place.get("userRatingCount", 0),
            "price": PRICE.get(place.get("priceLevel"), ""), "address": place.get("formattedAddress", ""),
            "open_now": (place.get("currentOpeningHours") or {}).get("openNow"), "map": place.get("googleMapsUri", ""), "reviews": revs}


def rank(places, min_rating=4.0, limit=5):
    """Only places at or above min_rating, best first. A 4.8 from 12 people doesn't beat a 4.6 from 900, so the count counts too."""
    good = [p for p in places if (p.get("rating") or 0) >= min_rating]
    return sorted(good, key=lambda p: -((p.get("rating") or 0) + math.log10(1 + (p.get("reviews_count") or 0)) * 0.25))[:limit]


def search(query, near=None, min_rating=4.0, limit=5):
    """Places matching `query` (e.g. 'restaurants') near a city, rated at least min_rating, with a few reviews each."""
    key = get_secret("google_places_key")
    if not key:
        raise RuntimeError("Places search needs a Google Places key: add it under Connections, Places. Until then I can only search the web, "
                           "which can't show star ratings.")
    if _HERE.fullmatch((near or "").strip()):      # "ramen near me": that's the home city, not a place called "me"
        near = ""
    query = _NEAR_ME.sub("", query).strip() or query
    place = (near or settings.get("weather_place") or "").strip()
    if not place:
        raise RuntimeError("Tell me which city to look in, or set your home city in Settings.")
    body = {"textQuery": f"{query} in {place}", "pageSize": 20, "minRating": math.floor(max(0.0, min(5.0, float(min_rating))) * 2) / 2}      # Google rounds up to a half; rank() is exact
    with net.reach("Google Places"):
        r = httpx.post(URL, json=body, timeout=20, headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS})
    if r.status_code in (400, 403):
        msg = ""
        try:
            msg = r.json().get("error", {}).get("message", "")
        except ValueError:
            pass
        raise RuntimeError(f"Google Places refused the request ({r.status_code}): {msg[:160] or 'check the key and that Places API (New) is enabled'}")
    if r.status_code == 429:
        raise RuntimeError("You've used up what Google Places allows for now. Try again later.")
    if r.status_code >= 400:
        raise RuntimeError(f"Google Places isn't working properly right now (error {r.status_code}). Try again later.")
    found = [shape(p) for p in (net.body(r, "Google Places").get("places") or [])]
    return rank(found, min_rating, limit)
