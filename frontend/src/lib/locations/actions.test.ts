import { describe, expect, it } from 'vitest';
import type { Collection, Location, User } from '#lib/types.js';
import { locationActions } from './actions.js';

const OWNER = 'owner-uuid';
const EDITOR = 'editor-uuid';
const VIEWER = 'viewer-uuid';
const TODAY = '2027-03-10';

const user = (uuid: string) => ({ uuid }) as User;

function place(overrides: Partial<Location> = {}): Location {
	return {
		id: 'loc-1',
		name: 'Abisko',
		is_public: false,
		user: { uuid: OWNER },
		can_edit: false,
		can_delete: false,
		created_by_you: false,
		visits: [],
		...overrides
	} as unknown as Location;
}

/** The same location as each person sees it: the server sets `can_edit`/`can_delete` per reader. */
const asOwner = (o: Partial<Location> = {}) =>
	place({ can_edit: true, can_delete: true, created_by_you: true, ...o });
const asEditor = (o: Partial<Location> = {}) => place({ can_edit: true, ...o });
const asViewer = (o: Partial<Location> = {}) => place(o);

function trip(overrides: Partial<Collection> = {}): Collection {
	return {
		id: 'trip-1',
		name: 'Lapland',
		type: 'trip',
		user: OWNER,
		collaborators: [
			{ uuid: OWNER, role: 'owner' },
			{ uuid: EDITOR, role: 'editor' },
			{ uuid: VIEWER, role: 'viewer' }
		],
		audience: { role: 'owner', is_owner: true, can_edit: true, is_member: true, is_guest: false },
		...overrides
	} as unknown as Collection;
}

const editorAudience = {
	role: 'editor',
	is_owner: false,
	can_edit: true,
	is_member: true,
	is_guest: false
} as const;
const viewerAudience = {
	role: 'viewer',
	is_owner: false,
	can_edit: false,
	is_member: true,
	is_guest: false
} as const;

describe('locationActions', () => {
	it('gives the owner every action that applies outside a collection', () => {
		expect(locationActions(asOwner({ is_public: true }), { user: user(OWNER) })).toEqual([
			'add_visit',
			'edit',
			'manage_visits',
			'duplicate',
			'add_to_collection',
			'copy_link',
			'share',
			'delete'
		]);
	});

	it('gives the owner every action in a folder, including mark visited and remove', () => {
		const folder = trip({ type: 'folder' });
		expect(
			locationActions(asOwner({ is_public: true }), {
				user: user(OWNER),
				collection: folder,
				today: TODAY
			})
		).toEqual([
			'mark_visited',
			'edit',
			'manage_visits',
			'duplicate',
			'remove_from_collection',
			'add_to_collection',
			'copy_link',
			'share',
			'delete'
		]);
	});

	it('offers a visit outside collections to whoever can edit, and to nobody else', () => {
		expect(locationActions(asEditor(), { user: user(EDITOR) })).toContain('add_visit');
		expect(locationActions(asViewer(), { user: user(VIEWER) })).not.toContain('add_visit');
		expect(
			locationActions(asEditor(), {
				user: user(EDITOR),
				collection: trip({ audience: editorAudience })
			})
		).not.toContain('add_visit');
	});

	it('offers copy link only for a public location', () => {
		expect(locationActions(asOwner(), { user: user(OWNER) })).not.toContain('copy_link');
	});

	it('gives a trip editor no delete', () => {
		const actions = locationActions(asEditor({ is_public: true }), {
			user: user(EDITOR),
			collection: trip({ audience: editorAudience })
		});
		expect(actions).toEqual(['edit', 'manage_visits', 'copy_link']);
		expect(actions).not.toContain('delete');
	});

	it('lets a trip editor take out a location they added, still without delete', () => {
		const actions = locationActions(asEditor({ created_by_you: true }), {
			user: user(EDITOR),
			collection: trip({ audience: editorAudience })
		});
		expect(actions).toEqual(['edit', 'manage_visits', 'remove_from_collection']);
	});

	it('gives a viewer copy link only, and only when the location is public', () => {
		const ctx = { user: user(VIEWER), collection: trip({ audience: viewerAudience }) };
		expect(locationActions(asViewer({ is_public: true }), ctx)).toEqual(['copy_link']);
		expect(locationActions(asViewer(), ctx)).toEqual([]);
	});

	it('gives a guest-link viewer copy link only, and only when the location is public', () => {
		const guest = trip({
			audience: {
				role: 'viewer',
				is_owner: false,
				can_edit: false,
				is_member: true,
				is_guest: true
			}
		});
		expect(
			locationActions(asViewer({ is_public: true }), { user: null, collection: guest })
		).toEqual(['copy_link']);
		expect(locationActions(asViewer(), { user: null, collection: guest })).toEqual([]);
		expect(locationActions(asViewer({ is_public: true }), { user: null })).toEqual(['copy_link']);
	});

	it('offers delete to whoever the server lets delete it', () => {
		const actions = locationActions(asEditor({ can_delete: true }), { user: user(EDITOR) });
		expect(actions).toContain('delete');
	});

	it('falls back to ownership when the server does not say who may edit', () => {
		const slim = place({ can_edit: undefined, can_delete: undefined });
		expect(locationActions(slim, { user: user(OWNER) })).toEqual([
			'add_visit',
			'edit',
			'manage_visits',
			'duplicate',
			'add_to_collection',
			'share',
			'delete'
		]);
		expect(locationActions(slim, { user: user(VIEWER) })).toEqual([]);
	});

	describe('mark visited', () => {
		const folder = (audience = editorAudience) => trip({ type: 'folder', audience });

		it('is offered to a folder editor', () => {
			expect(
				locationActions(asEditor(), { user: user(EDITOR), collection: folder(), today: TODAY })
			).toContain('mark_visited');
		});

		it('is not offered on a trip (its plan rows mark visits) or outside a collection', () => {
			expect(
				locationActions(asOwner(), { user: user(OWNER), collection: trip(), today: TODAY })
			).not.toContain('mark_visited');
			expect(locationActions(asOwner(), { user: user(OWNER), today: TODAY })).not.toContain(
				'mark_visited'
			);
		});

		it('is not offered to a folder viewer or a signed-out reader', () => {
			const ctx = { collection: folder(viewerAudience as never), today: TODAY };
			expect(locationActions(asViewer(), { ...ctx, user: user(VIEWER) })).not.toContain(
				'mark_visited'
			);
			expect(
				locationActions(asViewer(), { collection: folder(), user: null, today: TODAY })
			).not.toContain('mark_visited');
		});

		it('is not offered once you have a visit covering today', () => {
			const went = asEditor({
				visits: [
					{ start_date: '2027-03-09T00:00:00Z', end_date: '2027-03-11T00:00:00Z', you_went: true }
				] as Location['visits']
			});
			expect(
				locationActions(went, { user: user(EDITOR), collection: folder(), today: TODAY })
			).not.toContain('mark_visited');
		});

		it('reads a visit by its local date: an evening west of UTC is not the next day', () => {
			// 8 PM on 9 March in New York is already 10 March in UTC.
			const visits = [
				{
					start_date: '2027-03-10T01:00:00Z',
					end_date: '2027-03-10T02:00:00Z',
					timezone: 'America/New_York',
					you_went: true
				}
			] as unknown as Location['visits'];
			const actionsOn = (today: string) =>
				locationActions(asEditor({ visits }), {
					user: user(EDITOR),
					collection: folder(),
					today
				});
			expect(actionsOn('2027-03-10')).toContain('mark_visited');
			expect(actionsOn('2027-03-09')).not.toContain('mark_visited');
		});

		it('is still offered when only someone else went today', () => {
			const others = asEditor({
				visits: [
					{ start_date: '2027-03-10T00:00:00Z', end_date: '2027-03-10T00:00:00Z', you_went: false }
				] as Location['visits']
			});
			expect(
				locationActions(others, { user: user(EDITOR), collection: folder(), today: TODAY })
			).toContain('mark_visited');
		});
	});
});
