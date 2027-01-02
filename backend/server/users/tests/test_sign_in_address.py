"""The address a sign-in is recorded with, for what proxies send in X-Forwarded-For."""

from allauth.usersessions.models import UserSession
from django.test import Client, TestCase

from users.models import CustomUser


class SignInAddressTests(TestCase):
    def test_every_forwarded_value_signs_in_with_a_usable_address(self):
        CustomUser.objects.create_user(username='ip-user', email='ip@example.com', password='testpassword123')
        proxy = '172.18.0.3'
        for forwarded, recorded in (
            ('203.0.113.9', '203.0.113.9'),
            ('203.0.113.9, 172.18.0.5', '203.0.113.9'),
            ('203.0.113.9:51234, 172.18.0.5', '203.0.113.9'),
            ('2001:db8::1', '2001:db8::1'),
            ('[2001:db8::1]:443', '2001:db8::1'),
            ('fe80::1%eth0', 'fe80::1'),
            ('unknown', proxy),
            ('[broken', proxy),
            ('', proxy),
        ):
            with self.subTest(forwarded):
                UserSession.objects.all().delete()
                response = Client(REMOTE_ADDR=proxy).post(
                    '/api/auth/browser/v1/auth/login',
                    {'username': 'ip-user', 'password': 'testpassword123'},
                    content_type='application/json',
                    HTTP_X_FORWARDED_FOR=forwarded,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(UserSession.objects.get().ip, recorded)
