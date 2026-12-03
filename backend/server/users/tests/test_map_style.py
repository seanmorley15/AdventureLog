from importlib import import_module

from django.apps import apps
from rest_framework.test import APITestCase

from users.models import CustomUser


class MapStyleTests(APITestCase):
    """The API accepts the basemaps in ``users.basemaps``; the model has no choices."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='traveler', email='traveler@example.com', password='testpassword'
        )
        self.client.force_authenticate(self.user)

    def test_a_listed_basemap_can_be_the_default(self):
        response = self.client.patch('/api/account/', {'map_style': 'openfreemap-bright'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.map_style, 'openfreemap-bright')

    def test_an_unlisted_basemap_is_rejected(self):
        for value in ('banana', 'usgs-imagery-topo'):
            with self.subTest(value=value):
                response = self.client.patch('/api/account/', {'map_style': value}, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertIn('map_style', response.data['fields'])
        self.user.refresh_from_db()
        self.assertEqual(self.user.map_style, 'default')

    def test_the_retired_usgs_style_is_moved_to_usgs_imagery(self):
        migration = import_module('users.migrations.0020_map_style_without_choices')
        CustomUser.objects.filter(pk=self.user.pk).update(map_style='usgs-imagery-topo')
        other = CustomUser.objects.create_user(username='other', password='testpassword', map_style='usgs-topo')

        migration.replace_retired_map_style(apps, None)

        self.user.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(self.user.map_style, 'usgs-imagery')
        self.assertEqual(other.map_style, 'usgs-topo')
