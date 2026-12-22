"""An unlisted trip's link: the share card's QR code carries it, the owner can reset it, and the story's visit notes."""

from datetime import datetime, timezone as dt_timezone
from unittest import mock

from adventures.models import Collection, Visit
from adventures.services.exports.pdf import build_collection_pdf, get_collection_for_pdf
from adventures.services.exports import share_image
from adventures.tests.base import AudienceTestBase
from adventures.tests.collections.test_collection_pdf import pdf_text
from core.geo import make_point


class ShareCardQrTests(AudienceTestBase):
    def qr_url(self, user=None, **params):
        self.as_user(user) if user else self.as_anonymous()
        with mock.patch.object(share_image, '_make_qr', wraps=share_image._make_qr) as make_qr:
            response = self.client.get(f'/api/collections/{self.trip.id}/share-image/square/', params)
        self.assertEqual(response.status_code, 200)
        return make_qr.call_args.args[0]

    def test_unlisted_share_image_qr_contains_secret(self):
        self.publish('unlisted')
        secret = self.trip.share_secret
        self.assertTrue(self.qr_url(self.owner).endswith(f'/collections/{self.trip.id}?s={secret}'))
        # A reader who opened the link gets the same link back.
        self.assertTrue(self.qr_url(s=secret).endswith(f'?s={secret}'))
        # Members never see the secret elsewhere, so their card links to the plain page.
        self.assertTrue(self.qr_url(self.editor).endswith(f'/collections/{self.trip.id}'))
        self.assertTrue(self.qr_url(self.editor, s=secret).endswith(f'?s={secret}'))

    def test_public_share_image_qr_has_no_secret(self):
        self.publish('public')
        self.assertTrue(self.qr_url(self.owner).endswith(f'/collections/{self.trip.id}'))


class ShareLinkResetTests(AudienceTestBase):
    def reset(self, user=None):
        self.as_user(user) if user else self.as_anonymous()
        return self.client.post(f'/api/collections/{self.trip.id}/share-link/reset/')

    def test_reset_share_link_invalidates_old(self):
        self.publish('unlisted')
        old = self.trip.share_secret

        response = self.reset(self.owner)
        self.assertEqual(response.status_code, 200)
        new = response.json()['share_secret']
        self.assertTrue(new)
        self.assertNotEqual(new, old)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.share_secret, new)

        self.as_anonymous()
        self.assertEqual(self.client.get(f'/api/collections/{self.trip.id}/', {'s': old}).status_code, 404)
        self.assertEqual(self.client.get(f'/api/collections/{self.trip.id}/', {'s': new}).status_code, 200)

    def test_only_the_owner_can_reset_the_link(self):
        self.publish('unlisted')
        old = self.trip.share_secret
        for user in (self.editor, self.viewer, self.stranger):
            self.assertEqual(self.reset(user).status_code, 404)
        self.assertEqual(self.reset().status_code, 401)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.share_secret, old)


class StoryVisitNotesTests(AudienceTestBase):
    def setUp(self):
        super().setUp()
        when = datetime(2026, 6, 1, tzinfo=dt_timezone.utc)
        self.ours = Visit.objects.create(
            location=self.hut, collection=self.trip, start_date=when, end_date=when, notes='Sunset from the ridge',
        )
        self.ours.travelers.set([self.owner, self.editor])
        self.theirs = Visit.objects.create(
            location=self.hut, collection=self.trip, start_date=when, end_date=when, notes='First date after the breakup',
        )
        self.theirs.travelers.set([self.editor])

    def story_notes(self):
        self.as_anonymous()
        response = self.client.get(f'/api/collections/{self.trip.id}/', {'s': self.trip.share_secret})
        self.assertEqual(response.status_code, 200)
        hut = next(loc for loc in response.json()['locations'] if loc['id'] == str(self.hut.id))
        return [entry['notes'] for entry in hut.get('visit_notes', [])]

    def story_pdf(self):
        return pdf_text(build_collection_pdf(get_collection_for_pdf(self.trip.id), story=True))

    def test_visit_notes_group_off_by_default(self):
        self.publish('unlisted')
        self.assertEqual(self.story_notes(), [])
        self.assertNotIn('Sunset from the ridge', self.story_pdf())

        # On: only the visits the owner, the one person the story names, went on.
        self.publish('unlisted', visit_notes=True)
        self.assertEqual(self.story_notes(), ['Sunset from the ridge'])
        pdf = self.story_pdf()
        self.assertIn('Sunset from the ridge', pdf)
        self.assertNotIn('First date after the breakup', pdf)

    def test_no_visit_notes_when_the_story_does_not_name_its_owner(self):
        self.owner.profile_visibility = 'private'
        self.owner.save()
        self.publish('unlisted', visit_notes=True)
        self.assertEqual(self.story_notes(), [])
        self.assertNotIn('Sunset from the ridge', self.story_pdf())

    def test_story_pdf_shows_the_whole_note_and_no_label_on_an_undated_visit(self):
        # Review M5: as on the web story. A long note still lays out next to the place's QR code.
        Visit.objects.filter(pk=self.ours.pk).update(notes='\n\n'.join(['Fjord light ' * 150] * 8) + 'THE-END')
        self.hut.coordinates = make_point(13.08, 67.93)
        self.hut.save()
        undated = Visit.objects.create(location=self.hut, collection=self.trip, notes='Undated memory')
        undated.travelers.set([self.owner])
        self.publish('unlisted', visit_notes=True)
        pdf = self.story_pdf()
        self.assertIn('THE-END', pdf)
        self.assertIn('Undated memory', pdf)
        self.assertNotIn('Visit', [line.strip() for line in pdf.splitlines()])

    def test_a_note_longer_than_a_page_runs_over_in_the_field_guide(self):
        # A folder's story is a Field Guide, one table row per place: the row splits instead of failing.
        Collection.objects.filter(pk=self.trip.pk).update(type='folder', start_date=None, end_date=None)
        self.trip.refresh_from_db()
        Visit.objects.filter(pk=self.ours.pk).update(notes='\n\n'.join(['Fjord light ' * 150] * 20) + 'THE-END')
        self.hut.coordinates = make_point(13.08, 67.93)
        self.hut.save()
        self.publish('unlisted', visit_notes=True)
        pdf = self.story_pdf()
        self.assertIn('FIELD GUIDE', pdf.upper())
        self.assertIn('THE-END', pdf)
