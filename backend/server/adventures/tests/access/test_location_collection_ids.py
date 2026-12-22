"""
A location names only the collections holding it that the reader may know about: their own, the
ones they belong to, the one their guest link opens, and public ones. An unlisted trip opens by its
id, so a reader of a public location is not told it holds the place.
"""
from adventures.models import Collection, CollectionGuestLink, Location
from adventures.tests.base import AudienceTestBase


class LocationCollectionIdsTests(AudienceTestBase):
    """The hut is public. It is in the unlisted trip (owner, editor, viewer), a private folder and a public list."""

    def setUp(self):
        super().setUp()
        Location.objects.filter(pk=self.hut.pk).update(is_public=True)
        self.trip.visibility = Collection.Visibility.UNLISTED
        self.trip.save()
        self.folder = Collection.objects.create(user=self.owner, name='Ideas')
        self.listed = Collection.objects.create(user=self.owner, name='Best huts', visibility=Collection.Visibility.PUBLIC)
        self.hut.collections.add(self.folder, self.listed)

    def named(self, **headers):
        detail = self.client.get(f'/api/locations/{self.hut.id}/', **headers)
        self.assertEqual(detail.status_code, 200, detail.content)
        return set(detail.json()['collections'])

    def ids(self, *collections):
        return {str(c.id) for c in collections}

    def test_a_stranger_and_a_signed_out_reader_are_told_only_the_public_one(self):
        self.as_user(self.stranger)
        self.assertEqual(self.named(), self.ids(self.listed))
        self.as_anonymous()
        self.assertEqual(self.named(), self.ids(self.listed))

    def test_a_member_of_the_trip_is_told_the_trip(self):
        self.as_user(self.viewer)
        self.assertEqual(self.named(), self.ids(self.trip, self.listed))

    def test_a_guest_link_is_told_its_own_trip(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer', label='Family')
        self.as_anonymous()
        self.assertEqual(self.named(HTTP_X_GUEST_TOKEN=link.token), self.ids(self.trip, self.listed))

    def test_the_owner_is_told_all(self):
        self.as_user(self.owner)
        self.assertEqual(self.named(), self.ids(self.trip, self.folder, self.listed))

    def test_the_public_profile_list_names_only_the_public_one(self):
        self.as_user(self.stranger)
        page = self.client.get(f'/api/users/{self.owner.username}/locations/')
        self.assertEqual(page.status_code, 200, page.content)
        [hut] = [row for row in page.json()['results'] if row['id'] == str(self.hut.id)]
        self.assertEqual(set(hut['collections']), self.ids(self.listed))

    def test_an_editor_saving_the_list_they_are_told_keeps_every_link(self):
        everyone = Collection.objects.create(
            user=self.owner, name='Club', visibility=Collection.Visibility.SIGNED_IN
        )
        self.hut.collections.add(everyone)
        self.as_user(self.editor)
        told = self.named()
        self.assertEqual(told, self.ids(self.trip, self.listed))

        response = self.client.patch(f'/api/locations/{self.hut.id}/', {'collections': sorted(told)}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            set(self.hut.collections.values_list('name', flat=True)), {'Lofoten', 'Ideas', 'Best huts', 'Club'}
        )
