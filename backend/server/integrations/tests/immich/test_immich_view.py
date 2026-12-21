from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from integrations.models import ImmichIntegration
from integrations.views.immich import ImmichViewSet

User = get_user_model()


class ImmichViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user(username='immich-user', password='test-pass')
        self.integration = ImmichIntegration.objects.create(
            user=self.user,
            server_url='http://immich.example.com/api',
            api_key='test-api-key',
        )
        self.view = ImmichViewSet.as_view({'get': 'search'})
        self.album_view = ImmichViewSet.as_view({'get': 'album'})

    @patch('integrations.views.immich.immich_post')
    def test_search_by_date_uses_iso8601_datetime_range(self, mock_post):
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.json.return_value = {
            'assets': {
                'items': [{'id': 'asset-1'}],
            }
        }
        mock_post.return_value = mock_response

        request = self.factory.get('/api/integrations/immich/search/', {'date': '2024-06-15'})
        force_authenticate(request, user=self.user)

        response = self.view(request)

        self.assertEqual(response.status_code, 200)
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs['json']['takenAfter'], '2024-06-15T00:00:00.000Z')
        self.assertEqual(kwargs['json']['takenBefore'], '2024-06-16T00:00:00.000Z')
        self.assertEqual(kwargs['json']['visibility'], 'timeline')
        self.assertEqual(kwargs['json']['page'], 1)
        self.assertEqual(kwargs['json']['size'], 1000)

    def _search_by_date(self, mock_post, params):
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.json.return_value = {'assets': {'items': [{'id': 'asset-1'}]}}
        mock_post.return_value = mock_response
        request = self.factory.get('/api/integrations/immich/search/', params)
        force_authenticate(request, user=self.user)
        return self.view(request)

    @patch('integrations.views.immich.immich_post')
    def test_immich_date_search_uses_local_day_bounds(self, mock_post):
        # 10 January 2027 in New York (UTC-5) runs from 05:00Z to 05:00Z the next day.
        response = self._search_by_date(mock_post, {'date': '2027-01-10', 'tz': 'America/New_York'})

        self.assertEqual(response.status_code, 200)
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs['json']['takenAfter'], '2027-01-10T05:00:00.000Z')
        self.assertEqual(kwargs['json']['takenBefore'], '2027-01-11T05:00:00.000Z')

    @patch('integrations.views.immich.immich_post')
    def test_immich_date_search_day_bounds_follow_daylight_saving(self, mock_post):
        # 14 March 2027 in New York is 23 hours long: it starts at 05:00Z (EST) and ends at 04:00Z (EDT).
        response = self._search_by_date(mock_post, {'date': '2027-03-14', 'tz': 'America/New_York'})

        self.assertEqual(response.status_code, 200)
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs['json']['takenAfter'], '2027-03-14T05:00:00.000Z')
        self.assertEqual(kwargs['json']['takenBefore'], '2027-03-15T04:00:00.000Z')

    @patch('integrations.views.immich.immich_post')
    def test_immich_date_search_east_of_utc_starts_the_day_before_in_utc(self, mock_post):
        response = self._search_by_date(mock_post, {'date': '2027-01-10', 'tz': 'Asia/Tokyo'})

        self.assertEqual(response.status_code, 200)
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs['json']['takenAfter'], '2027-01-09T15:00:00.000Z')
        self.assertEqual(kwargs['json']['takenBefore'], '2027-01-10T15:00:00.000Z')

    @patch('integrations.views.immich.immich_post')
    def test_immich_date_search_with_an_unknown_zone_is_400(self, mock_post):
        response = self._search_by_date(mock_post, {'date': '2027-01-10', 'tz': 'Mars/Olympus_Mons'})

        self.assertEqual(response.status_code, 400)
        mock_post.assert_not_called()

    @patch('integrations.views.immich.immich_get')
    @patch('integrations.views.immich.immich_post')
    def test_album_falls_back_to_metadata_search_without_inline_assets(self, mock_post, mock_get):
        mock_get_response = MagicMock()
        mock_get_response.json.return_value = {
            'id': 'album-1',
            'albumName': 'Trip Photos',
        }
        mock_get.return_value = mock_get_response

        mock_post_response = MagicMock()
        mock_post_response.ok = True
        mock_post_response.json.return_value = {
            'assets': {
                'items': [{'id': 'asset-1'}, {'id': 'asset-2'}],
            }
        }
        mock_post.return_value = mock_post_response

        request = self.factory.get('/api/integrations/immich/albums/album-1/')
        force_authenticate(request, user=self.user)

        response = self.album_view(request, album_id='album-1')

        self.assertEqual(response.status_code, 200)
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs['json']['albumIds'], ['album-1'])
        self.assertEqual(kwargs['json']['visibility'], 'timeline')
        self.assertEqual(len(response.data['results']), 2)

    @patch('integrations.views.immich.immich_get')
    @patch('integrations.views.immich.immich_post')
    def test_album_metadata_search_paginates_past_first_page(self, mock_post, mock_get):
        mock_get_response = MagicMock()
        mock_get_response.json.return_value = {
            'id': 'album-1',
            'albumName': 'Large Album',
        }
        mock_get.return_value = mock_get_response

        first_page_response = MagicMock()
        first_page_response.ok = True
        first_page_response.json.return_value = {
            'assets': {
                'items': [{'id': f'asset-{index}'} for index in range(1000)],
                'nextPage': '2',
            }
        }

        second_page_response = MagicMock()
        second_page_response.ok = True
        second_page_response.json.return_value = {
            'assets': {
                'items': [{'id': 'asset-1000'}, {'id': 'asset-1001'}],
                'nextPage': None,
            }
        }

        mock_post.side_effect = [first_page_response, second_page_response]

        request = self.factory.get('/api/integrations/immich/albums/album-1/')
        force_authenticate(request, user=self.user)

        response = self.album_view(request, album_id='album-1')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(mock_post.call_count, 2)
        first_call_kwargs = mock_post.call_args_list[0].kwargs
        second_call_kwargs = mock_post.call_args_list[1].kwargs
        self.assertEqual(first_call_kwargs['json']['page'], 1)
        self.assertEqual(second_call_kwargs['json']['page'], 2)
        self.assertEqual(len(response.data['results']), 25)
        self.assertEqual(response.data['count'], 1002)

    @patch('integrations.views.immich.immich_get')
    def test_album_uses_inline_assets_when_available(self, mock_get):
        mock_get_response = MagicMock()
        mock_get_response.json.return_value = {
            'id': 'album-1',
            'albumName': 'Trip Photos',
            'assets': [{'id': 'asset-legacy-1'}],
        }
        mock_get.return_value = mock_get_response

        request = self.factory.get('/api/integrations/immich/albums/album-1/')
        force_authenticate(request, user=self.user)

        with patch('integrations.views.immich.immich_post') as mock_post:
            response = self.album_view(request, album_id='album-1')

        self.assertEqual(response.status_code, 200)
        mock_post.assert_not_called()
        self.assertEqual(len(response.data['results']), 1)


class ImmichTimeoutTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user(username='immich-timeout-user', password='test-pass')
        ImmichIntegration.objects.create(
            user=self.user, server_url='http://immich.example.com/api', api_key='test-api-key'
        )

    def _call(self, action_name, url, **kwargs):
        view = ImmichViewSet.as_view({'get': action_name})
        request = self.factory.get(url)
        force_authenticate(request, user=self.user)
        return view(request, **kwargs)

    @patch('integrations.views.immich.immich_get')
    def test_albums_sets_a_timeout_and_reports_unreachable_on_timeout(self, mock_get):
        import requests

        mock_get.side_effect = requests.exceptions.ReadTimeout()

        response = self._call('albums', '/api/integrations/immich/albums/')

        self.assertEqual(response.status_code, 503)
        self.assertIsNotNone(mock_get.call_args.kwargs.get('timeout'))

    @patch('integrations.views.immich.immich_get')
    def test_album_reports_unreachable_on_timeout(self, mock_get):
        import requests

        mock_get.side_effect = requests.exceptions.ReadTimeout()

        response = self._call('album', '/api/integrations/immich/albums/abc/', album_id='abc')

        self.assertEqual(response.status_code, 503)
        self.assertIsNotNone(mock_get.call_args.kwargs.get('timeout'))

    @patch('integrations.views.immich.immich_post')
    def test_search_sets_a_timeout_and_does_not_500_on_timeout(self, mock_post):
        import requests

        mock_post.side_effect = requests.exceptions.ReadTimeout()

        response = self._call('search', '/api/integrations/immich/search/?date=2024-06-15')

        self.assertEqual(response.status_code, 503)
        self.assertIsNotNone(mock_post.call_args.kwargs.get('timeout'))
