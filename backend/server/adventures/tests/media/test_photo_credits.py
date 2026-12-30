"""A photo from Wikimedia Commons keeps its author and license wherever it goes."""

import io
from datetime import date
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command

from adventures.models import Collection, ContentImage, Location
from adventures.services.backup.restorer import _credit
from adventures.services.day_plan.files import _duplicate_image
from adventures.services.exports.pdf import build_collection_pdf
from adventures.services.exports.pdf.components import link, photo_credits as credits_section
from adventures.services.locations.copy import copy_location
from adventures.tests.factories import PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase

COMMONS = 'https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b3/Tower.jpg/960px-Tower.jpg'
GONE = 'https://upload.wikimedia.org/wikipedia/commons/b/b3/Gone.jpg'
ELSEWHERE = 'https://example.com/a.png'
CREDIT = {
    'author': 'Ana & Bo', 'license': 'CC BY-SA 4.0', 'license_url': 'https://cc.example/by-sa',
    'page_url': 'https://commons.wikimedia.org/wiki/File:Tower.jpg',
}


def download(url, **_):
    return {'content': PNG, 'filename': 'a.png', 'content_type': 'image/png', 'source_url': url}


class PhotoCreditTests(TempMedia, TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.commons = self.enterContext(patch(
            'adventures.providers.wikimedia.fetch_photos', return_value={'Tower.jpg': {'url': COMMONS, 'credit': CREDIT}}
        ))
        self.enterContext(patch('adventures.services.images.fetch.download_remote_image', side_effect=download))
        self.as_user(self.owner)
        self.place = Location.objects.create(user=self.owner, name='Tower')

    def photo(self, target=None, **extra):
        image = SimpleUploadedFile('a.png', PNG, content_type='image/png')
        return ContentImage.objects.create(
            user=self.owner, content_object=target or self.place, image=image,
            **{'source': 'wikipedia', 'source_url': COMMONS, 'credit': CREDIT, **extra},
        )

    def test_an_import_looks_the_credit_up_itself(self):
        response = self.client.post('/api/images/import-from-urls/', {
            'content_type': 'location', 'object_id': str(self.place.id), 'urls': [COMMONS, GONE, ELSEWHERE],
            'source': 'google', 'credit': {'author': 'Me'},
        }, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        tower, other = response.data['created']
        self.assertEqual((tower['credit'], tower['source']), (CREDIT, 'wikipedia'))
        self.assertEqual((other['credit'], other['source']), (None, 'google'))
        self.assertEqual(response.data['results'][1], {
            'url': GONE, 'status': 'failed', 'error': 'Photo credit could not be loaded',
        })
        self.commons.assert_called_once()

    def test_an_upload_from_the_wikipedia_picker_gets_it_too(self):
        response = self.client.post('/api/images/', {
            'content_type': 'location', 'object_id': str(self.place.id), 'source': 'wikipedia', 'source_url': COMMONS,
            'image': SimpleUploadedFile('a.png', PNG, content_type='image/png'),
        }, format='multipart')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.data['credit'], CREDIT)

    def test_an_upload_without_its_credit_is_refused_too(self):
        response = self.client.post('/api/images/', {
            'content_type': 'location', 'object_id': str(self.place.id), 'source': 'wikipedia', 'source_url': GONE,
            'image': SimpleUploadedFile('a.png', PNG, content_type='image/png'),
        }, format='multipart')
        self.assertEqual(response.status_code, 502, response.content)
        self.assertFalse(self.place.images.exists())

    def test_nobody_can_change_it(self):
        photo = self.photo()
        self.client.patch(f'/api/images/{photo.id}/', {'credit': None}, format='json')
        photo.refresh_from_db()
        self.assertEqual(photo.credit, CREDIT)

    def test_a_quick_add_takes_photos_of_both_kinds(self):
        google = 'https://places.googleapis.com/v1/places/a/photos/b/media'
        with patch('adventures.services.quick_add.engine'):
            from adventures.services.quick_add import import_quick_add_photos
            import_quick_add_photos(self.place, {'photos': [COMMONS, google]})
        self.assertEqual(
            {(photo.source, photo.credit and photo.credit['license']) for photo in self.place.images.all()},
            {('wikipedia', 'CC BY-SA 4.0'), ('google', None)},
        )

    def test_every_copy_keeps_it(self):
        photo = self.photo()
        self.assertEqual(copy_location(self.place, self.owner).images.get().credit, CREDIT)
        self.assertEqual(_duplicate_image(photo, self.hut, self.owner).credit, CREDIT)
        self.trip.locations.add(self.place)
        response = self.client.post(f'/api/collections/{self.trip.id}/duplicate/')
        self.assertEqual(response.status_code, 201, response.content)
        copies = ContentImage.objects.exclude(pk=photo.pk).filter(source_url=COMMONS)
        self.assertEqual({copy.credit == CREDIT for copy in copies}, {True})

    def test_what_a_backup_file_may_say(self):
        self.assertEqual(_credit({**CREDIT, 'more': 'x'}), CREDIT)
        self.assertEqual(_credit({**CREDIT, 'license_url': 'javascript:x'})['license_url'], '')
        self.assertEqual(_credit({**CREDIT, 'author': 'A\x00na'})['author'], 'Ana')
        for value in ({**CREDIT, 'page_url': 'http://['}, {**CREDIT, 'page_url': 'https://x/a" href="javascript:x'}, None, 'x', [], {}, {**CREDIT, 'page_url': 'javascript:x'}, {**CREDIT, 'license': None}):
            self.assertIsNone(_credit(value))

    def test_a_book_names_who_made_its_photos(self):
        for kind in ('trip', 'folder'):
            with self.subTest(kind=kind):
                book = Collection.objects.create(
                    user=self.owner, name=kind, type=kind,
                    **({'start_date': date(2027, 6, 1), 'end_date': date(2027, 6, 2)} if kind == 'trip' else {}),
                )
                place = Location.objects.create(user=self.owner, name='Tower')
                book.locations.add(place)
                self.photo(place)
                self.photo(place, credit={**CREDIT, 'page_url': 'https://commons.wikimedia.org/wiki/File:Unprinted.jpg'})
                sections = []
                with patch(
                    f'adventures.services.exports.pdf.{kind}.photo_credits',
                    side_effect=lambda ctx: sections.append(credits_section(ctx)) or sections[-1],
                ):
                    self.assertTrue(build_collection_pdf(book).startswith(b'%PDF'))
                text = ' '.join(row.getPlainText() for row in sections[-1])
                self.assertIn('Tower.jpg, Ana & Bo, CC BY-SA 4.0', text)
                self.assertNotIn('Unprinted', text)

    def test_a_quote_cannot_leave_its_link(self):
        self.assertIn('href="https://x/a&quot;b"', link('https://x/a"b', 'x'))

    def test_the_command_stops_when_commons_is_down(self):
        self.photo(credit=None)
        out = io.StringIO()
        with patch('adventures.providers.wikimedia.is_paused', return_value=True):
            call_command('backfill_image_credits', stdout=out, stderr=out)
        self.assertIn('Run this again later', out.getvalue())
        self.assertIn('Filled in 0. No credit found for 0.', out.getvalue())

    def test_the_command_fills_in_older_photos(self):
        old, gone, mine = self.photo(credit=None), self.photo(credit=None, source_url=GONE), self.photo(credit=None, source_url=None)
        out = io.StringIO()
        call_command('backfill_image_credits', '--dry-run', stdout=out)
        self.assertIn('Would fill in 1. No credit found for 1.', out.getvalue())
        old.refresh_from_db()
        self.assertIsNone(old.credit)
        call_command('backfill_image_credits', stdout=out)
        for photo, credit in ((old, CREDIT), (gone, None), (mine, None)):
            photo.refresh_from_db()
            self.assertEqual(photo.credit, credit)
