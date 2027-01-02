from django.contrib.contenttypes.models import ContentType
from rest_framework.test import APITestCase

from adventures.models import (
    Collection,
    CollectionItineraryItem,
    CollectionMember,
    Location,
)
from users.models import CustomUser


def make_user(name):
    return CustomUser.objects.create_user(
        username=name, email=f'{name}@example.com', password='testpassword123'
    )


class LocationCollectionMembershipTests(APITestCase):
    def setUp(self):
        self.owner = make_user('lc-owner')
        self.editor = make_user('lc-editor')
        self.viewer = make_user('lc-viewer')
        self.outsider = make_user('lc-outsider')

        self.trip_a = Collection.objects.create(user=self.owner, name='Trip A')
        self.trip_b = Collection.objects.create(user=self.owner, name='Trip B')
        self.trip_a.shared_with.add(self.editor, self.viewer)
        CollectionMember.objects.filter(collection=self.trip_a, user=self.viewer).update(role='viewer')

        self.location = Location.objects.create(user=self.owner, name='Place')
        self.location.collections.add(self.trip_a, self.trip_b)

    def url(self, collection=None):
        base = f'/api/locations/{self.location.id}/collections/'
        return f'{base}{collection.id}/' if collection else base

    def place(self, collection):
        return CollectionItineraryItem.objects.create(
            collection=collection,
            content_type=ContentType.objects.get_for_model(Location),
            object_id=self.location.id,
            order=0,
            is_global=True,
        )

    def test_owner_unlinks_one_collection_and_keeps_the_other(self):
        self.client.force_authenticate(user=self.owner)
        self.place(self.trip_a)
        response = self.client.delete(self.url(self.trip_a))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['removed_placements'], 1)
        self.assertEqual(list(self.location.collections.all()), [self.trip_b])
        self.assertFalse(CollectionItineraryItem.objects.filter(collection=self.trip_a).exists())

    def test_unlink_is_idempotent(self):
        self.client.force_authenticate(user=self.owner)
        self.assertEqual(self.client.delete(self.url(self.trip_a)).status_code, 200)
        self.assertEqual(self.client.delete(self.url(self.trip_a)).status_code, 200)

    def test_link_is_idempotent(self):
        self.location.collections.remove(self.trip_b)
        self.client.force_authenticate(user=self.owner)
        self.assertEqual(self.client.post(self.url(self.trip_b)).status_code, 200)
        self.assertEqual(self.client.post(self.url(self.trip_b)).status_code, 200)
        self.assertEqual(self.location.collections.count(), 2)

    def test_linking_a_place_whose_owner_is_not_in_the_collection_says_why(self):
        # The owner reaches it through the outsider's trip, which they belong to.
        theirs_trip = Collection.objects.create(user=self.outsider, name='Their trip')
        theirs_trip.shared_with.add(self.owner)
        theirs = Location.objects.create(user=self.outsider, name='Theirs')
        theirs.collections.add(theirs_trip)
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(f'/api/locations/{theirs.id}/collections/{self.trip_a.id}/')
        self.assertEqual((response.status_code, response.json()['code']), (400, 'owner_not_in_collection'))
        self.assertFalse(theirs.collections.filter(pk=self.trip_a.pk).exists())

    def test_editor_who_does_not_own_the_place_cannot_unlink(self):
        self.client.force_authenticate(user=self.editor)
        self.place(self.trip_a)
        response = self.client.delete(self.url(self.trip_a))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.location.collections.filter(pk=self.trip_a.pk).exists())
        self.assertTrue(CollectionItineraryItem.objects.filter(collection=self.trip_a).exists())

    def test_place_owner_who_is_an_editor_can_unlink_their_own_place(self):
        own = Location.objects.create(user=self.editor, name='Mine')
        own.collections.add(self.trip_a)
        self.client.force_authenticate(user=self.editor)
        response = self.client.delete(f'/api/locations/{own.id}/collections/{self.trip_a.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(own.collections.filter(pk=self.trip_a.pk).exists())

    def test_editor_can_still_remove_the_placement_only(self):
        item = self.place(self.trip_a)
        self.client.force_authenticate(user=self.editor)
        response = self.client.delete(f'/api/collections/{self.trip_a.id}/itinerary-items/{item.id}/')
        self.assertIn(response.status_code, (200, 204))
        self.assertFalse(CollectionItineraryItem.objects.filter(pk=item.pk).exists())
        self.assertTrue(self.location.collections.filter(pk=self.trip_a.pk).exists())

    def test_can_unlink_is_owner_only_in_the_list(self):
        own = Location.objects.create(user=self.editor, name='Mine')
        own.collections.add(self.trip_a)
        self.client.force_authenticate(user=self.editor)
        row = next(r for r in self.client.get(self.url()).json() if r['name'] == 'Trip A')
        self.assertFalse(row['can_unlink'])
        own_rows = self.client.get(f'/api/locations/{own.id}/collections/').json()
        self.assertTrue(next(r for r in own_rows if r['name'] == 'Trip A')['can_unlink'])
        self.client.force_authenticate(user=self.owner)
        row = next(r for r in self.client.get(self.url()).json() if r['name'] == 'Trip A')
        self.assertTrue(row['can_unlink'])

    def test_viewer_cannot_unlink(self):
        self.client.force_authenticate(user=self.viewer)
        response = self.client.delete(self.url(self.trip_a))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.location.collections.filter(pk=self.trip_a.pk).exists())

    def test_outsider_cannot_see_collection(self):
        self.client.force_authenticate(user=self.outsider)
        self.assertIn(self.client.delete(self.url(self.trip_b)).status_code, (403, 404))
        self.assertTrue(self.location.collections.filter(pk=self.trip_b.pk).exists())

    def test_viewer_cannot_link(self):
        self.client.force_authenticate(user=self.viewer)
        response = self.client.post(self.url(self.trip_a))
        self.assertEqual(response.status_code, 403)

    def test_list_reports_linked_first_with_placements_and_permissions(self):
        self.place(self.trip_b)
        self.client.force_authenticate(user=self.owner)
        rows = self.client.get(self.url()).json()
        self.assertEqual({r['name'] for r in rows}, {'Trip A', 'Trip B'})
        self.assertTrue(all(r['is_linked'] for r in rows))
        by_name = {r['name']: r for r in rows}
        self.assertEqual(by_name['Trip B']['placements'], [{'day_index': None, 'is_global': True}])
        self.assertEqual(by_name['Trip A']['placements'], [])

    def test_list_includes_unlinked_editable_collections_and_search(self):
        self.location.collections.remove(self.trip_b)
        self.client.force_authenticate(user=self.owner)
        rows = self.client.get(self.url()).json()
        self.assertEqual([r['name'] for r in rows], ['Trip A', 'Trip B'])
        self.assertFalse(rows[1]['is_linked'])
        self.assertTrue(rows[1]['can_link'])
        filtered = self.client.get(self.url(), {'q': 'trip b'}).json()
        self.assertEqual([r['name'] for r in filtered], ['Trip B'])

    def test_list_marks_viewer_role_as_not_linkable(self):
        self.client.force_authenticate(user=self.viewer)
        rows = self.client.get(self.url()).json()
        row = next(r for r in rows if r['name'] == 'Trip A')
        self.assertFalse(row['can_link'])
        self.assertFalse(row['can_unlink'])

    def _public_place_in_a_public_trip_and_a_club(self):
        """The place is public; Trip B is public; a signed-in-only club (not anyone's here) holds it too."""
        Location.objects.filter(pk=self.location.pk).update(is_public=True)
        Collection.objects.filter(pk=self.trip_b.pk).update(visibility=Collection.Visibility.PUBLIC, is_public=True)
        club = Collection.objects.create(user=self.owner, name='Club', visibility=Collection.Visibility.SIGNED_IN)
        self.location.collections.add(club)

    def listed(self, user):
        self.client.force_authenticate(user=user)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.content)
        shown = {row['name'] for row in response.json() if row['is_linked']}
        told = {str(pk) for pk in self.client.get(f'/api/locations/{self.location.id}/').json()['collections']}
        # Never a collection the location's own `collections` would not name.
        self.assertEqual({str(c.pk) for c in Collection.objects.filter(name__in=shown)}, told)
        return response.json()

    def test_a_stranger_reading_a_public_place_lists_what_its_collections_name(self):
        self._public_place_in_a_public_trip_and_a_club()
        rows = self.listed(self.outsider)
        self.assertEqual(
            [(r['name'], r['is_linked'], r['can_link'], r['can_unlink']) for r in rows], [('Trip B', True, False, False)]
        )
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_a_view_only_member_and_the_owner_list_what_its_collections_name(self):
        self._public_place_in_a_public_trip_and_a_club()
        self.assertEqual({r['name'] for r in self.listed(self.viewer) if r['is_linked']}, {'Trip A', 'Trip B'})
        self.assertEqual({r['name'] for r in self.listed(self.owner) if r['is_linked']}, {'Trip A', 'Trip B', 'Club'})

    def test_patch_keeps_links_the_requester_cannot_open(self):
        self.client.force_authenticate(user=self.editor)
        response = self.client.patch(
            f'/api/locations/{self.location.id}/',
            {'collections': [str(self.trip_a.id)]},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.location.collections.filter(pk=self.trip_b.pk).exists())

    def test_patch_unlink_by_non_owner_editor_is_refused(self):
        self.client.force_authenticate(user=self.editor)
        self.place(self.trip_a)
        response = self.client.patch(
            f'/api/locations/{self.location.id}/', {'collections': []}, format='json'
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.location.collections.filter(pk=self.trip_a.pk).exists())
        self.assertTrue(CollectionItineraryItem.objects.filter(collection=self.trip_a).exists())

    def test_patch_unlink_by_collection_owner_removes_plan_rows(self):
        self.client.force_authenticate(user=self.owner)
        self.place(self.trip_a)
        response = self.client.patch(
            f'/api/locations/{self.location.id}/', {'collections': []}, format='json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.location.collections.filter(pk=self.trip_a.pk).exists())
        self.assertFalse(CollectionItineraryItem.objects.filter(collection=self.trip_a).exists())


class CreatorUnlinkTests(APITestCase):
    """A collaborator may take out of a trip what they added to it."""

    def setUp(self):
        self.owner = make_user('cu-owner')
        self.editor = make_user('cu-editor')
        self.other_editor = make_user('cu-other')
        self.trip = Collection.objects.create(user=self.owner, name='Trip')
        self.trip.shared_with.add(self.editor, self.other_editor)

    def create_in_trip(self, user, name='Added'):
        self.client.force_authenticate(user=user)
        response = self.client.post(
            '/api/locations/', {'name': name, 'collections': [str(self.trip.id)]}, format='json'
        )
        self.assertEqual(response.status_code, 201, response.content)
        return Location.objects.get(pk=response.json()['id'])

    def unlink(self, location, user):
        self.client.force_authenticate(user=user)
        return self.client.delete(f'/api/locations/{location.id}/collections/{self.trip.id}/')

    def test_created_by_is_set_on_create_inside_a_collection(self):
        location = self.create_in_trip(self.editor)
        self.assertEqual(location.user_id, self.owner.id)
        self.assertEqual(location.created_by_id, self.editor.id)

    def test_collaborator_create_with_a_category_uses_the_owners_category(self):
        # The UI sends the collaborator's own category; the place belongs to the owner,
        # so it must end up on the owner's category of that name, not fail validation.
        from adventures.models import Category
        mine = Category.objects.create(user=self.editor, name='hike', display_name='Hike', icon='x')
        self.client.force_authenticate(user=self.editor)
        for category in ({'name': 'hike'}, {'name': 'museum', 'display_name': 'Museum', 'icon': 'm'}):
            response = self.client.post(
                '/api/locations/',
                {'name': 'Cat', 'category': category, 'collections': [str(self.trip.id)]},
                format='json',
            )
            self.assertEqual(response.status_code, 201, response.content)
            location = Location.objects.get(pk=response.json()['id'])
            self.assertEqual(location.category.user_id, self.owner.id)
            self.assertEqual(location.category.name, category['name'])
        self.assertNotEqual(location.category_id, mine.id)

    def test_creator_may_delete_a_place_that_is_only_theirs(self):
        location = self.create_in_trip(self.editor)
        self.client.force_authenticate(user=self.editor)
        self.assertTrue(self.client.get(f'/api/locations/{location.id}/').json()['can_delete'])
        self.assertEqual(self.client.delete(f'/api/locations/{location.id}/').status_code, 204)
        self.assertFalse(Location.objects.filter(pk=location.pk).exists())

    def test_creator_may_not_delete_once_someone_else_is_involved(self):
        from adventures.models import Visit
        location = self.create_in_trip(self.editor)
        visit = Visit.objects.create(location=location, start_date='2026-01-01', end_date='2026-01-02')
        visit.travelers.set([self.editor, self.other_editor])
        self.client.force_authenticate(user=self.editor)
        self.assertFalse(self.client.get(f'/api/locations/{location.id}/').json()['can_delete'])
        self.assertEqual(self.client.delete(f'/api/locations/{location.id}/').status_code, 403)
        self.assertTrue(Location.objects.filter(pk=location.pk).exists())

    def test_creator_may_not_delete_a_place_in_two_trips_or_that_others_added(self):
        location = self.create_in_trip(self.editor)
        other_trip = Collection.objects.create(user=self.owner, name='Other')
        other_trip.shared_with.add(self.editor)
        location.collections.add(other_trip)
        self.client.force_authenticate(user=self.editor)
        self.assertEqual(self.client.delete(f'/api/locations/{location.id}/').status_code, 403)
        # a different editor who did not add it
        solo = self.create_in_trip(self.editor, 'Solo')
        self.client.force_authenticate(user=self.other_editor)
        self.assertEqual(self.client.delete(f'/api/locations/{solo.id}/').status_code, 403)

    def test_added_by_is_shown_to_members_and_never_to_the_public(self):
        location = self.create_in_trip(self.editor)
        for viewer in (self.editor, self.owner, self.other_editor):
            self.client.force_authenticate(user=viewer)
            added_by = self.client.get(f'/api/locations/{location.id}/').json()['added_by']
            self.assertEqual(added_by['username'], self.editor.username)
        Location.objects.filter(pk=location.pk).update(is_public=True)
        self.client.force_authenticate(user=make_user('cu-stranger'))
        body = self.client.get(f'/api/locations/{location.id}/').json()
        self.assertIsNone(body.get('added_by'))
        self.assertFalse(body['can_delete'])

    def test_created_by_is_set_on_create_outside_a_collection(self):
        self.client.force_authenticate(user=self.editor)
        response = self.client.post('/api/locations/', {'name': 'Solo'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Location.objects.get(pk=response.json()['id']).created_by_id, self.editor.id)

    def test_creator_editor_can_unlink_their_addition(self):
        location = self.create_in_trip(self.editor)
        self.assertEqual(self.unlink(location, self.editor).status_code, 200)
        self.assertFalse(location.collections.filter(pk=self.trip.pk).exists())

    def test_creator_cannot_unlink_someone_elses_place(self):
        theirs = self.create_in_trip(self.other_editor, 'Theirs')
        mine = self.create_in_trip(self.editor, 'Mine')
        self.assertEqual(self.unlink(theirs, self.editor).status_code, 403)
        self.assertTrue(theirs.collections.filter(pk=self.trip.pk).exists())
        self.assertEqual(self.unlink(mine, self.editor).status_code, 200)

    def test_creator_who_is_now_a_viewer_cannot_unlink(self):
        location = self.create_in_trip(self.editor)
        CollectionMember.objects.filter(collection=self.trip, user=self.editor).update(role='viewer')
        self.assertEqual(self.unlink(location, self.editor).status_code, 403)
        self.assertTrue(location.collections.filter(pk=self.trip.pk).exists())

    def test_creator_who_was_removed_from_the_trip_cannot_unlink(self):
        location = self.create_in_trip(self.editor)
        self.trip.shared_with.remove(self.editor)
        self.assertIn(self.unlink(location, self.editor).status_code, (403, 404))
        self.assertTrue(location.collections.filter(pk=self.trip.pk).exists())

    def test_owner_and_place_owner_are_unchanged(self):
        location = self.create_in_trip(self.editor)
        self.assertEqual(self.unlink(location, self.owner).status_code, 200)
        own = Location.objects.create(user=self.other_editor, name='Own')
        own.collections.add(self.trip)
        self.assertEqual(self.unlink(own, self.other_editor).status_code, 200)

    def test_can_unlink_in_the_list_follows_the_creator_rule(self):
        mine = self.create_in_trip(self.editor, 'Mine')
        theirs = self.create_in_trip(self.other_editor, 'Theirs')
        self.client.force_authenticate(user=self.editor)

        def row(location):
            rows = self.client.get(f'/api/locations/{location.id}/collections/').json()
            return next(r for r in rows if r['name'] == 'Trip')

        self.assertTrue(row(mine)['can_unlink'])
        self.assertFalse(row(theirs)['can_unlink'])

    def test_patch_dropping_the_collection_follows_the_creator_rule(self):
        mine = self.create_in_trip(self.editor, 'Mine')
        theirs = self.create_in_trip(self.other_editor, 'Theirs')
        self.client.force_authenticate(user=self.editor)
        self.assertEqual(
            self.client.patch(f'/api/locations/{theirs.id}/', {'collections': []}, format='json').status_code, 403
        )
        self.assertEqual(
            self.client.patch(f'/api/locations/{mine.id}/', {'collections': []}, format='json').status_code, 200
        )
        self.assertFalse(mine.collections.exists())

    def test_created_by_is_not_writable(self):
        location = self.create_in_trip(self.editor)
        self.client.force_authenticate(user=self.owner)
        for field in ('created_by', 'created_by_you'):
            response = self.client.patch(
                f'/api/locations/{location.id}/', {field: str(self.other_editor.uuid)}, format='json'
            )
            self.assertEqual(response.status_code, 200)
        location.refresh_from_db()
        self.assertEqual(location.created_by_id, self.editor.id)

    def test_created_by_you_is_true_only_for_the_creator(self):
        location = self.create_in_trip(self.editor)
        for user, expected in ((self.editor, True), (self.owner, False), (self.other_editor, False)):
            self.client.force_authenticate(user=user)
            body = self.client.get(f'/api/locations/{location.id}/').json()
            self.assertIs(body['created_by_you'], expected)
            self.assertNotIn('created_by', body)
        self.client.force_authenticate(user=self.owner)
        listed = self.client.get('/api/locations/').json()
        rows = listed['results'] if isinstance(listed, dict) else listed
        row = next(r for r in rows if r['id'] == str(location.id))
        self.assertNotIn('created_by', row)

    def test_a_public_view_never_reveals_who_created_it(self):
        location = self.create_in_trip(self.editor)
        Location.objects.filter(pk=location.pk).update(is_public=True)
        self.trip.is_public = True
        self.trip.save()
        for user in (None, make_user('cu-public')):
            self.client.force_authenticate(user=user)
            response = self.client.get(f'/api/locations/{location.id}/')
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertIsNone(body['added_by'])
            self.assertIs(body['created_by_you'], False)
            self.assertNotIn(self.editor.username, str(body))

    def test_a_member_of_another_trip_holding_it_is_not_told_who_added_it(self):
        location = self.create_in_trip(self.editor)
        carol = make_user('cu-carol')
        trip_b = Collection.objects.create(user=self.owner, name='Trip B')
        trip_b.shared_with.add(carol)
        location.collections.add(trip_b)
        self.client.force_authenticate(user=carol)
        detail = self.client.get(f'/api/locations/{location.id}/')
        self.assertEqual(detail.status_code, 200, detail.content)
        self.assertIsNone(detail.json()['added_by'])
        self.assertNotIn(self.editor.username, str(detail.json()))
        collection = self.client.get(f'/api/collections/{trip_b.id}/').json()
        row = next(r for r in collection['locations'] if r['id'] == str(location.id))
        self.assertIsNone(row['added_by'])
        # The owner and the creator's own trip-mates still see it.
        for viewer in (self.owner, self.other_editor, self.editor):
            self.client.force_authenticate(user=viewer)
            self.assertEqual(
                self.client.get(f'/api/locations/{location.id}/').json()['added_by']['username'], self.editor.username
            )

    def test_created_by_is_null_for_old_places(self):
        old = Location.objects.create(user=self.owner, name='Old')
        self.client.force_authenticate(user=self.owner)
        self.assertIs(self.client.get(f'/api/locations/{old.id}/').json()['created_by_you'], False)

    def test_a_copy_has_no_creator_unless_the_copier_made_it(self):
        from adventures.services.locations.copy import copy_location

        location = self.create_in_trip(self.editor)
        self.assertIsNone(copy_location(location, self.other_editor).created_by_id)


class BulkUnlinkTests(APITestCase):
    """POST /api/collections/{id}/locations/unlink/ takes several locations out of a collection at once."""

    def setUp(self):
        self.owner = make_user('bu-owner')
        self.editor = make_user('bu-editor')
        self.viewer = make_user('bu-viewer')
        self.outsider = make_user('bu-outsider')
        self.trip = Collection.objects.create(user=self.owner, name='Trip')
        self.other = Collection.objects.create(user=self.owner, name='Other')
        self.trip.shared_with.add(self.editor, self.viewer)
        CollectionMember.objects.filter(collection=self.trip, user=self.viewer).update(role='viewer')
        self.places = [Location.objects.create(user=self.owner, name=f'Place {i}') for i in range(3)]
        for place in self.places:
            place.collections.add(self.trip)
        self.places[0].collections.add(self.other)
        self.url = f'/api/collections/{self.trip.id}/locations/unlink/'

    def post(self, user, ids=None, **extra):
        self.client.force_authenticate(user=user)
        body = {'location_ids': [str(p.id) for p in (self.places if ids is None else ids)], **extra}
        return self.client.post(self.url, body, format='json')

    def test_owner_unlinks_them_all_and_other_collections_keep_theirs(self):
        response = self.post(self.owner)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['unlinked'], 3)
        self.assertEqual(self.trip.locations.count(), 0)
        self.assertEqual(list(self.other.locations.all()), [self.places[0]])

    def test_removes_their_placements_and_says_how_many(self):
        ct = ContentType.objects.get_for_model(Location)
        for order, place in enumerate(self.places[:2]):
            CollectionItineraryItem.objects.create(
                collection=self.trip, content_type=ct, object_id=place.id, order=order, is_global=True
            )
        response = self.post(self.owner)
        self.assertEqual(response.json()['removed_placements'], 2)
        self.assertFalse(CollectionItineraryItem.objects.filter(collection=self.trip).exists())

    def test_preview_changes_nothing_and_sums_placements(self):
        ct = ContentType.objects.get_for_model(Location)
        for order, place in enumerate(self.places[:2]):
            CollectionItineraryItem.objects.create(
                collection=self.trip, content_type=ct, object_id=place.id, order=order, is_global=True
            )
        response = self.post(self.owner, preview=True)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual((body['removed_placements'], body['travelers_losing_access']), (2, []))
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(self.trip.locations.count(), 3)

    def test_viewers_get_403_and_nothing_changes(self):
        self.assertEqual(self.post(self.viewer).status_code, 403)
        self.assertEqual(self.post(self.viewer, preview=True).status_code, 403)
        self.assertEqual(self.trip.locations.count(), 3)

    def test_an_editor_may_only_unlink_what_they_may_unlink_one_by_one(self):
        self.assertEqual(self.post(self.editor).status_code, 403)
        self.assertEqual(self.trip.locations.count(), 3)
        mine = Location.objects.create(user=self.editor, name='Mine')
        mine.collections.add(self.trip)
        r = self.post(self.editor, [mine]); self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.trip.locations.count(), 3)

    def test_strangers_do_not_see_the_collection(self):
        self.assertEqual(self.post(self.outsider).status_code, 404)

    def test_ids_not_in_the_collection_are_a_400_with_no_partial_work(self):
        elsewhere = Location.objects.create(user=self.owner, name='Elsewhere')
        elsewhere.collections.add(self.other)
        self.assertEqual(self.post(self.owner, self.places[:1] + [elsewhere]).status_code, 400)
        self.assertEqual(self.post(self.owner, self.places[:1] + [elsewhere], preview=True).status_code, 400)
        self.assertEqual(self.trip.locations.count(), 3)

    def test_empty_list_malformed_ids_and_oversized_lists_are_400(self):
        self.client.force_authenticate(user=self.owner)
        for ids in ([], ['nope'], [str(self.places[0].id)] * 501, None):
            with self.subTest(ids=str(ids)[:20]):
                body = {} if ids is None else {'location_ids': ids}
                self.assertEqual(self.client.post(self.url, body, format='json').status_code, 400)
        self.assertEqual(self.trip.locations.count(), 3)

    def test_repeated_ids_count_once(self):
        response = self.post(self.owner, [self.places[0], self.places[0]])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['unlinked'], 1)

    def test_anonymous_is_refused(self):
        self.client.force_authenticate(user=None)
        self.assertIn(self.client.post(self.url, {'location_ids': [str(self.places[0].id)]}, format='json').status_code, (401, 403))

    def test_it_is_all_or_nothing(self):
        from unittest import mock

        from adventures.services import travelers

        with mock.patch.object(travelers, 'release_lost_access', side_effect=[0, RuntimeError('boom')]):
            with self.assertRaises(RuntimeError):
                self.post(self.owner)
        self.assertEqual(self.trip.locations.count(), 3)

    def test_it_is_throttled_like_the_other_sharing_previews(self):
        from django.core.cache import cache
        from django.test import override_settings

        cache.clear()
        self.addCleanup(cache.clear)
        with override_settings(ENABLE_RATE_LIMITS=True, RATE_LIMIT_RATES={'sharing_preview': '2/minute', 'user': '1000/minute'}):
            codes = [self.post(self.owner, preview=True).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
