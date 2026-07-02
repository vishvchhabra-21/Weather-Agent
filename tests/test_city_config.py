"""Validate the city configuration (TR-01 / FR-CONFIG-03/04, RULE 4)."""
from data.city_config import CITIES, REQUIRED_FIELDS, get_city


def test_minimum_city_count():
    # SRS requires ≥5; we ship the 8 required + 5 bonus = 13.
    assert len(CITIES) >= 8


def test_all_cities_have_required_fields():
    for city in CITIES:
        for field in REQUIRED_FIELDS:
            assert field in city, f"{city.get('id')} missing field {field}"
            assert city[field] not in (None, ""), f"{city.get('id')} empty {field}"


def test_coordinates_are_valid():
    for city in CITIES:
        assert -90.0 <= city["lat"] <= 90.0, f"{city['id']} bad lat"
        assert -180.0 <= city["lon"] <= 180.0, f"{city['id']} bad lon"


def test_station_codes_are_icao_like():
    for city in CITIES:
        assert isinstance(city["station"], str) and len(city["station"]) == 4


def test_ids_are_unique():
    ids = [c["id"] for c in CITIES]
    assert len(ids) == len(set(ids))


def test_required_eight_cities_present():
    for cid in ("nyc", "chi", "mia", "hkg", "lon", "par", "lax", "tok"):
        assert get_city(cid) is not None, f"required city {cid} missing"


def test_each_city_has_aliases_for_matching():
    for city in CITIES:
        assert city.get("aliases"), f"{city['id']} has no aliases"
        assert city["id"] in city["aliases"] or any(
            city["name"].lower() in a or a in city["name"].lower() for a in city["aliases"]
        )
