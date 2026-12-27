from unittest.mock import patch

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings

from adventures.services.geocoding.reverse import UNAVAILABLE_MESSAGE, reverse_geocode
from adventures.services.places.search import search_places
from core.geo import make_point
from core.testing import make_user
from worldtravel.models import City, Country, Region


def point(**properties):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [2.2945, 48.8584]},
        "properties": properties,
    }


@override_settings(PHOTON_URL="http://photon:2322/", GOOGLE_MAPS_API_KEY="also-configured")
class PhotonTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("photon")
        country = Country.objects.create(name="France", country_code="FR", coordinates=make_point(2.2, 46.2))
        region = Region.objects.create(id="FR-IDF", name="Ile-de-France", country=country)
        cls.city = City.objects.create(id="FR-IDF-1", name="Paris", region=region)

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client.force_login(self.user)
        session = self.enterContext(patch("adventures.providers.photon.self_hosted_session"))
        self.get = session.return_value.__enter__.return_value.get
        self.get.return_value.status_code = 200
        self.get.return_value.json.return_value = {"features": [
            point(name="Tour Eiffel", city="Paris", countrycode="FR", state_code="FR-IDF", country="France"),
        ]}
        for path in ("places.search.google_search", "places.search.osm_search",
                     "geocoding.reverse.google_reverse", "geocoding.reverse.osm_reverse"):
            self.enterContext(patch("adventures.services." + path, side_effect=AssertionError("unexpected fallback")))

    @override_settings(PHOTON_URL="https://private.example.org", PHOTON_API_KEY="test-key")
    def test_status_only_exposes_whether_photon_is_enabled(self):
        response = self.client.get("/api/integrations/")
        self.assertIs(response.json()["photon"], True)
        self.assertNotContains(response, "private.example.org")
        self.assertNotContains(response, "test-key")

    def test_self_hosted_search_handles_addresses_without_names(self):
        self.get.return_value.json.return_value = {"features": [
            None, point(street="Rue de Rivoli", housenumber="10", city="Paris", country="France"),
        ]}
        result = self.client.get("/api/places/search/", {"q": "Rivoli", "lang": "fr-FR"}).json()
        self.assertEqual(result["providers_attempted"], ["photon"])
        self.assertEqual(result["provider_used"], "photon")
        place, = result["results"]
        self.assertEqual((place["lat"], place["lon"]), (48.8584, 2.2945))
        self.assertEqual(place["name"], "Rue de Rivoli 10")
        self.assertEqual(place["display_name"], "Rue de Rivoli 10, Paris, France")
        self.assertIsNone(place["place_id"])
        self.assertEqual(self.get.call_args.args[0], "http://photon:2322/api")
        self.assertEqual(self.get.call_args.kwargs["params"], {"q": "Rivoli", "lang": "fr", "limit": 20})
        self.assertNotIn("X-Api-Key", self.get.call_args.kwargs["headers"])

    @override_settings(PHOTON_URL="https://example.org/v1/photon", PHOTON_API_KEY="test-key")
    def test_hosted_reverse_matches_local_geography_and_reuses_coordinate_search(self):
        result = self.client.get("/api/places/reverse/", {"lat": 48.8584, "lon": 2.2945, "lang": "fr"}).json()
        self.assertEqual(result["provider_used"], "photon")
        self.assertEqual(result["location_name"], "Tour Eiffel")
        self.assertEqual((result["country_id"], result["region_id"], result["city_id"]), ("FR", "FR-IDF", self.city.id))
        self.assertEqual(self.get.call_args.args[0], "https://example.org/v1/photon/reverse")
        args = self.get.call_args.kwargs
        self.assertEqual(args["params"], {"lat": 48.8584, "lon": 2.2945, "lang": "fr", "limit": 1})
        self.assertEqual(args["headers"]["X-Api-Key"], "test-key")
        self.assertFalse(args["allow_redirects"])
        self.assertEqual(search_places("48.8584, 2.2945", language="fr").results[0]["name"], "Tour Eiffel")
        self.get.assert_called_once()

    def test_map_point_and_area_only_lookup_use_the_same_photon_feature(self):
        self.get.return_value.json.return_value = {"features": [
            point(name="Cafe", street="Rue Cler", housenumber="7", postcode="75007",
                  city="Paris", countrycode="FR", state_code="FR-IDF", country="France"),
        ]}
        result = reverse_geocode(48.8584, 2.2945, self.user).data
        self.assertEqual(result["address"], "7 Rue Cler, 75007 Paris, France")
        self.assertEqual(result["place"]["provider"], "photon")
        self.assertEqual(result["place"]["powered_by"], "photon")
        self.assertNotIn("whole_city", result)
        area = reverse_geocode(48.8584, 2.2945, self.user, with_place=False).data
        self.assertIsNone(area["place"])
        self.assertEqual(area["city_id"], self.city.id)
        self.get.assert_called_once()

    def test_city_feature_can_be_its_own_locality(self):
        self.get.return_value.json.return_value = {"features": [
            point(name="Paris", type="city", state="Ile-de-France", countrycode="fr"),
        ]}
        result = reverse_geocode(48.8584, 2.2945, self.user)
        self.assertEqual(result.data["city_id"], self.city.id)

    def test_nearby_city_settles_the_region_when_photon_only_names_the_state(self):
        # Photon has no ids below the state, but the dataset files Lyon under a region of its own.
        country = Country.objects.get(country_code="FR")
        metropole = Region.objects.create(id="FR-69M", name="Metropole de Lyon", country=country)
        Region.objects.create(id="FR-ARA", name="Auvergne-Rhone-Alpes", country=country)
        south = Region.objects.create(id="FR-83", name="Var", country=country)
        City.objects.create(id="FR-83-1", name="Lyon", region=south, coordinates=make_point(6.0, 43.4))
        lyon = City.objects.create(id="FR-69M-1", name="Lyon", region=metropole, coordinates=make_point(4.84, 45.75))
        district = City.objects.create(
            id="FR-69M-2", name="Villeurbanne", region=metropole, coordinates=make_point(4.88, 45.77),
        )
        for city, expected in (("Lyon", lyon), ("Grand Lyon", district)):
            with self.subTest(city=city):
                cache.clear()
                self.get.return_value.json.return_value = {"features": [point(
                    name="Place", district="Villeurbanne", city=city, state="Auvergne-Rhone-Alpes", countrycode="FR",
                )]}
                result = reverse_geocode(45.764, 4.8357, self.user).data
                self.assertEqual((result["region_id"], result["city_id"]), ("FR-69M", expected.id))

    def test_cache_separates_servers_and_languages(self):
        for language in ("fr", "fr", "de"):
            search_places("Tour", language=language)
        with override_settings(PHOTON_URL="http://other:2322"):
            search_places("Tour", language="de")
        self.assertEqual(self.get.call_count, 3)

    def test_empty_is_not_an_outage(self):
        self.get.return_value.json.return_value = {"features": []}
        self.assertEqual(search_places("unknown").results, [])
        self.assertNotEqual(reverse_geocode(1, 2, self.user).data["error"], UNAVAILABLE_MESSAGE)

    def test_failures_are_retryable_and_never_sent_to_other_providers(self):
        self.get.return_value.json.return_value = {"features": [{"geometry": None}]}
        self.assertEqual(reverse_geocode(1, 2, self.user).data["error"], UNAVAILABLE_MESSAGE)
        self.get.return_value.status_code = 429
        self.assertEqual(reverse_geocode(1, 2, self.user).data["error"], UNAVAILABLE_MESSAGE)
        self.get.side_effect = requests.Timeout("private detail")
        self.assertEqual(search_places("Paris").error, "Photon service error")
        self.assertEqual(self.get.call_count, 3)

    @override_settings(PHOTON_API_KEY="test-key")
    def test_key_requires_https(self):
        self.assertIn("HTTPS", search_places("Paris").error)
        self.get.assert_not_called()
