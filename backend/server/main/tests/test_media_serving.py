"""Which stored files a browser may open on this site, and which it downloads."""

from unittest import mock

from django.test import RequestFactory, SimpleTestCase, override_settings

from main.views import _serve_media_file


class MediaServingTests(SimpleTestCase):
    def serve(self, path):
        return _serve_media_file(RequestFactory().get('/'), path)

    # GHSA-vr7m-q5hr-xx4c
    @override_settings(DEBUG=False, USE_S3_MEDIA=False)
    def test_a_page_is_downloaded_and_a_picture_opens(self):
        for name in ('a.html', 'a.HTM', 'a.svg', 'a.xhtml', 'a', 'a.gpx'):
            self.assertEqual(self.serve(f'attachments/{name}')['Content-Disposition'], 'attachment', name)
        for name in ('a.webp', 'a.PDF', 'a.txt', 'a.mp4'):
            self.assertNotIn('Content-Disposition', self.serve(f'attachments/{name}'), name)

    @override_settings(USE_S3_MEDIA=True, AWS_S3_CUSTOM_DOMAIN=None)
    def test_only_a_signed_bucket_address_asks_for_a_download(self):
        with mock.patch('main.views.default_storage') as storage:
            storage.url.return_value = 'https://bucket.example/a'
            with override_settings(AWS_QUERYSTRING_AUTH=True):
                self.serve('attachments/a.html')
                self.assertEqual(storage.url.call_args.kwargs, {'parameters': {'ResponseContentDisposition': 'attachment'}})
            with override_settings(AWS_QUERYSTRING_AUTH=False):
                self.serve('attachments/a.html')
                self.assertEqual(storage.url.call_args.kwargs, {})
