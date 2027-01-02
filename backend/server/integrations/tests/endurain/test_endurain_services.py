import json
from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from integrations.errors import IntegrationError
from integrations.models import EndurainIntegration
from integrations.services.endurain import (
    ENDURAIN_USER_AGENT,
    export_activity_gpx,
    fetch_activity_by_id,
    fetch_user_activities,
    normalize_activity,
    normalize_server_url,
    validate_connection,
)

User = get_user_model()

SERVER = 'http://192.168.1.10:8080'
API_KEY = 'endurain_secret-key'
ACTIVITY_ID = '2f1c6a3e-8d4b-4c57-9a1e-6b0d3f5e7a12'
ENDURAIN_REQUEST = 'integrations.services.endurain.client.endurain_request'


def answer(body=b'', status=200, content_type='application/json'):
    """What Endurain sends back. Anything but bytes is sent as JSON."""
    response = requests.Response()
    response.status_code = status
    response.headers['Content-Type'] = content_type
    response._content = body if isinstance(body, bytes) else json.dumps(body).encode()
    return response


def page(*items):
    return answer({'items': list(items), 'total': len(items), 'page': 1, 'num_records': 50, 'next': None})


WEB_APP = (b'<!doctype html><html></html>', 200, 'text/html; charset=utf-8')


class EndurainServicesTest(SimpleTestCase):
    def setUp(self):
        self.integration = EndurainIntegration(server_url=SERVER, api_key=API_KEY)

    def assert_refused(self, call, response, code, status):
        with patch(ENDURAIN_REQUEST, return_value=response), self.assertRaises(IntegrationError) as ctx:
            call()
        self.assertEqual((ctx.exception.code, ctx.exception.status), (code, status))

    def test_normalize_server_url_strips_trailing_slash(self):
        self.assertEqual(
            normalize_server_url('https://example.com/'),
            'https://example.com',
        )

    def test_normalize_server_url_rejects_invalid(self):
        with self.assertRaises(IntegrationError):
            normalize_server_url('not-a-url')

    def test_normalize_server_url_rejects_credentials_and_metadata(self):
        with self.assertRaises(IntegrationError):
            normalize_server_url('https://user:pass@example.com')
        with self.assertRaises(IntegrationError):
            normalize_server_url('http://169.254.169.254')
        with self.assertRaises(IntegrationError):
            normalize_server_url('https://example.com?x=1')

    @patch(ENDURAIN_REQUEST)
    def test_the_list_is_asked_for_with_the_key_the_dates_and_the_page(self, request):
        request.return_value = page({'id': ACTIVITY_ID})

        activities = fetch_user_activities(
            self.integration,
            start_date='2026-10-25T00:00:00Z',
            end_date='2026-10-30',
            page_number=2,
            num_records=500,
        )

        self.assertEqual(activities, [{'id': ACTIVITY_ID}])
        request.assert_called_once()
        self.assertEqual(request.call_args.args, ('GET', f'{SERVER}/api/v1/activities'))
        sent = request.call_args.kwargs
        self.assertEqual(sent['headers'], {'X-API-Key': API_KEY, 'User-Agent': ENDURAIN_USER_AGENT})
        self.assertFalse(sent['allow_redirects'])
        self.assertEqual(
            sent['params'],
            {'page_number': 2, 'num_records': 200, 'start_date': '2026-10-25', 'end_date': '2026-10-30'},
        )

    def test_each_refusal_has_its_own_code_and_status(self):
        problem = {'title': 'Problem', 'detail': 'Something went wrong'}
        for response, code, status in (
            (answer(problem, 401), 'endurain.reconnect_required', 400),
            (answer(problem, 403), 'endurain.missing_scope', 400),
            (answer(problem, 503), 'endurain.unavailable', 503),
            # A proxy in front of an Endurain that is restarting.
            (answer(WEB_APP[0], 502, WEB_APP[2]), 'endurain.unavailable', 503),
            (answer(WEB_APP[0], 504, WEB_APP[2]), 'endurain.unavailable', 503),
            (answer(problem, 422), 'endurain.fetch_failed', 502),
            (answer(*WEB_APP), 'endurain.invalid_response', 400),
            (answer({'activities': []}), 'endurain.invalid_response', 400),
            (answer({'detail': 'Not Found'}, 404), 'endurain.invalid_response', 400),
        ):
            with self.subTest(code=code, answered=response.status_code):
                self.assert_refused(lambda: validate_connection(self.integration), response, code, status)

    def test_a_missing_activity_is_not_found(self):
        self.assert_refused(
            lambda: fetch_activity_by_id(self.integration, ACTIVITY_ID),
            answer({'title': 'Not found'}, 404), 'endurain.activity_not_found', 404,
        )

    @patch(ENDURAIN_REQUEST)
    def test_the_track_is_the_file_endurain_writes(self, request):
        request.return_value = answer(b'<gpx/>', content_type='application/gpx+xml')

        self.assertEqual(export_activity_gpx(self.integration, ACTIVITY_ID), b'<gpx/>')
        self.assertEqual(request.call_args.args, ('GET', f'{SERVER}/api/v1/activities/{ACTIVITY_ID}/export'))
        self.assertEqual(request.call_args.kwargs['params'], {'format': 'gpx'})

    def test_a_track_that_cannot_be_exported(self):
        problem = {'title': 'Problem'}
        for response, code, status in (
            (answer(problem, 400), 'endurain.gpx_unavailable', 404),
            (answer(problem, 404), 'endurain.gpx_unavailable', 404),
            (answer(problem, 403), 'endurain.missing_scope', 400),
            (answer(problem, 500), 'endurain.fetch_failed', 502),
            (answer(*WEB_APP), 'endurain.invalid_response', 400),
        ):
            with self.subTest(code=code, answered=response.status_code):
                self.assert_refused(
                    lambda: export_activity_gpx(self.integration, ACTIVITY_ID), response, code, status
                )

    def test_normalize_activity_maps_fields(self):
        activity = normalize_activity(
            {
                'id': ACTIVITY_ID,
                'name': 'Morning Run',
                'activity_type': 'run',
                'distance': 5000,
                'total_timer_time': 1800,
                'total_elapsed_time': 1900,
                'elevation_gain': 120,
                'elevation_loss': 80,
                'average_speed': 2.78,
                'max_speed': 4.0,
                'start_time': '2024-06-01T08:00:00Z',
                'timezone': 'Europe/Berlin',
                'calories': 400,
                'average_cad': 170,
                'average_power': 200,
                'max_power': 350,
                'tracker_model': 'Forerunner 255',
            },
            'https://endurain.example.com',
        )
        self.assertEqual(activity['id'], ACTIVITY_ID)
        self.assertEqual(activity['sport_type'], 'Run')
        self.assertEqual(activity['distance_km'], 5.0)
        self.assertEqual(activity['total_elevation_gain'], 120.0)
        self.assertEqual(activity['elevation_loss'], 80.0)
        self.assertEqual(activity['rest_time'], 100)
        self.assertEqual(activity['start_date'], '2024-06-01T08:00:00Z')
        self.assertEqual(activity['start_date_local'], '2024-06-01T10:00:00+02:00')
        self.assertEqual(activity['average_cadence'], 170)
        self.assertEqual(activity['average_watts'], 200)
        self.assertEqual(activity['device_name'], 'Forerunner 255')
        self.assertEqual(activity['calories'], 400)
        self.assertEqual(activity['provider'], 'endurain')
        self.assertEqual(
            activity['export_gpx'], f'/api/integrations/endurain/activities/{ACTIVITY_ID}/gpx/'
        )

    def test_normalize_activity_maps_the_sport(self):
        cases = {
            'run': 'Run', 'trail_run': 'TrailRun', 'track_run': 'Run', 'treadmill_run': 'Run',
            'virtual_run': 'VirtualRun', 'ride': 'Ride', 'gravel_ride': 'GravelRide',
            'mtb_ride': 'MountainBikeRide', 'commuting_ride': 'Ride', 'mixed_surface_ride': 'Ride',
            'virtual_ride': 'VirtualRide', 'indoor_ride': 'Ride', 'ebike_ride': 'EBikeRide',
            'ebike_mountain_ride': 'EMountainBikeRide', 'lap_swimming': 'Swim',
            'open_water_swimming': 'Swim', 'indoor_walk': 'Walk', 'hike': 'Hike',
            'stand_up_paddling': 'StandUpPaddling', 'surf': 'Surfing', 'windsurf': 'Windsurfing',
            'snow_shoeing': 'Snowshoe', 'table_tennis': 'TableTennis',
            'strength_training': 'WeightTraining', 'cardio_training': 'Workout',
            'jump_rope': 'Workout', 'hiit': 'HIIT', 'padel': 'General', 'transition': 'General',
            'multisport': 'General',
        }
        for endurain_type, sport in cases.items():
            with self.subTest(endurain_type):
                activity = normalize_activity({'id': ACTIVITY_ID, 'activity_type': endurain_type}, SERVER)
                self.assertEqual(activity['sport_type'], sport)


class EndurainApiTests(TestCase):
    URL = '/api/integrations/endurain/'

    def setUp(self):
        self.user = User.objects.create_user(username='runner', email='runner@example.com', password='pass12345')
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def connect(self, **changes):
        return self.client.post(
            f'{self.URL}connect/', {'server_url': f'{SERVER}/', 'api_key': API_KEY, **changes}, format='json'
        )

    @patch(ENDURAIN_REQUEST, side_effect=lambda *args, **kwargs: page())
    def test_connecting_saves_the_key_and_never_returns_it(self, _request):
        connected = self.connect()

        integration = EndurainIntegration.objects.get(user=self.user)
        self.assertEqual((integration.server_url, integration.api_key), (SERVER, API_KEY))
        self.assertEqual(connected.status_code, 201)
        expected = {'id': str(integration.id), 'server_url': SERVER}
        self.assertEqual(connected.json(), expected)
        self.assertEqual(self.client.get(self.URL).json(), expected)

    def test_a_failed_connect_saves_nothing(self):
        with patch(ENDURAIN_REQUEST, return_value=answer({'title': 'Unauthorized'}, 401)):
            response = self.connect()

        self.assertEqual(response.json()['code'], 'endurain.reconnect_required')
        self.assertNotIn(API_KEY, response.content.decode())
        self.assertFalse(EndurainIntegration.objects.exists())

    @patch(ENDURAIN_REQUEST)
    def test_a_key_that_cannot_be_a_header_is_refused_without_repeating_it(self, request):
        for bad_key in ('endurain_secret\nkey', 'endurain_secret\u2019key'):
            response = self.connect(api_key=bad_key)
            self.assertEqual(response.status_code, 400)
            self.assertNotIn('secret', response.content.decode())
        request.assert_not_called()

    @patch(ENDURAIN_REQUEST)
    def test_only_uuids_are_activity_ids(self, request):
        EndurainIntegration.objects.create(user=self.user, server_url=SERVER, api_key=API_KEY)
        for bad_id in ('7', '..%2Fprofile'):
            for suffix in ('', 'gpx/'):
                response = self.client.get(f'{self.URL}activities/{bad_id}/{suffix}')
                self.assertEqual(response.status_code, 404)
        request.assert_not_called()

        activity = answer({'id': ACTIVITY_ID, 'activity_type': 'ride'})
        request.side_effect = [activity, answer(b'<gpx/>', content_type='application/gpx+xml')]
        self.assertEqual(self.client.get(f'{self.URL}activities/{ACTIVITY_ID}/').json()['id'], ACTIVITY_ID)
        track = self.client.get(f'{self.URL}activities/{ACTIVITY_ID}/gpx/')
        self.assertEqual(track.content, b'<gpx/>')
        self.assertIn(f'endurain-{ACTIVITY_ID}.gpx', track['Content-Disposition'])


class EndurainConnectionGuardTests(SimpleTestCase):
    """The pre-call host check can be sidestepped by a name that resolves differently the second time."""

    def test_requests_refuse_to_dial_a_metadata_address(self):
        import socket

        from integrations.services.endurain.connection import endurain_request

        metadata = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('169.254.169.254', 0))]
        with patch('socket.getaddrinfo', return_value=metadata), patch('core.net.create_connection') as connect:
            with self.assertRaises(requests.exceptions.ConnectionError):
                endurain_request('GET', 'http://endurain.example/api/v1/activities')
        connect.assert_not_called()
