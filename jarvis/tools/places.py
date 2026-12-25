"""Places with star ratings and real reviews (restaurants, cafes, shops...) from Google Places, with your own API key.

Web search can't tell you a place's rating or read its reviews (Google Maps and review sites block automated reading), so this is the
reliable route. Add a key under Connections, Places (Google Cloud, "Places API (New)"; there's a free monthly allowance)."""
import logging
import math

import httpx

from ..config import get_secret, settings

log = logging.getLogger("places")
URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = ("places.displayName,places.rating,places.userRatingCount,places.formattedAddress,places.priceLevel,places.googleMapsUri,"
          "places.currentOpeningHours.openNow,places.reviews")
PRICE = {"PRICE_LEVEL_INEXPENSIVE": "$", "PRICE_LEVEL_MODERATE": "$$", "PRICE_LEVEL_EXPENSIVE": "$$$", "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$"}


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
    place = (near or settings.get("weather_place") or "").strip()
    if not place:
        raise RuntimeError("Tell me which city to look in, or set your home city in Settings.")
    body = {"textQuery": f"{query} in {place}", "pageSize": 20, "minRating": max(0.0, min(5.0, float(min_rating)))}
    try:
        r = httpx.post(URL, json=body, timeout=20, headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS})
    except httpx.HTTPError as e:
        raise RuntimeError(f"I couldn't reach Google Places: {e}") from e
    if r.status_code in (400, 403):
        msg = ""
        try:
            msg = r.json().get("error", {}).get("message", "")
        except ValueError:
            pass
        raise RuntimeError(f"Google Places refused the request ({r.status_code}): {msg[:160] or 'check the key and that Places API (New) is enabled'}")
    r.raise_for_status()
    found = [shape(p) for p in (r.json().get("places") or [])]
    return rank(found, min_rating, limit)
