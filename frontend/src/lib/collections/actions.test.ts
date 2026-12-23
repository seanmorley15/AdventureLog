import { describe, expect, it } from 'vitest';
import type { Collection, SlimCollection, User } from '#lib/types.js';
import { collectionActions } from './actions.js';

const OWNER = 'owner-uuid';
const MEMBER = 'member-uuid';
const STRANGER = 'stranger-uuid';

const user = (uuid: string) => ({ uuid }) as User;

/** A list item: no `audience`, as /collections and profiles send them. */
function slim(overrides: Partial<SlimCollection> = {}): SlimCollection {
	return {
		id: 'c-1',
		name: 'Lapland',
		user: OWNER,
		type: 'trip',
		start_date: '2027-03-01',
		end_date: '2027-03-08',
		is_public: false,
		visibility: 'private',
		shared_with: [MEMBER],
		...overrides
	} as unknown as SlimCollection;
}

/** The trip page's record: it says who is reading it. */
function opened(audience: Collection['audience'], overrides: Partial<Collection> = {}): Collection {
	return { ...slim(), audience, ...overrides } as unknown as Collection;
}

const publicReader = {
	role: 'public',
	is_owner: false,
	can_edit: false,
	is_member: false,
	is_guest: false
} as const;
const guestLink = {
	role: 'viewer',
	is_owner: false,
	can_edit: false,
	is_member: true,
	is_guest: true
} as const;

describe('collectionActions', () => {
	it('gives the owner every action', () => {
		expect(collectionActions(slim({ visibility: 'public' }), user(OWNER))).toEqual([
			'edit',
			'share',
			'share_externally',
			'copy_link',
			'download_pdf',
			'export_zip',
			'download_ics',
			'duplicate',
			'archive',
			'delete'
		]);
	});

	it('offers copy link only for a public collection', () => {
		expect(collectionActions(slim(), user(OWNER))).not.toContain('copy_link');
		expect(
			collectionActions(slim({ is_public: true, visibility: undefined }), user(OWNER))
		).toContain('copy_link');
	});

	it('offers the calendar file only for a trip with dates', () => {
		expect(collectionActions(slim({ type: 'folder' }), user(OWNER))).not.toContain('download_ics');
		expect(collectionActions(slim({ start_date: null }), user(OWNER))).not.toContain(
			'download_ics'
		);
	});

	it('gives a member (editor or viewer) no edit, share or delete, and lets them leave', () => {
		expect(collectionActions(slim({ visibility: 'public' }), user(MEMBER))).toEqual([
			'share_externally',
			'download_pdf',
			'download_ics',
			'leave'
		]);
	});

	it('gives a guest link or a public reader of the trip page share and PDF only', () => {
		expect(collectionActions(opened(guestLink), null)).toEqual([
			'share_externally',
			'download_pdf'
		]);
		expect(collectionActions(opened(guestLink), user(STRANGER))).toEqual([
			'share_externally',
			'download_pdf'
		]);
		expect(collectionActions(opened(publicReader), null)).toEqual([
			'share_externally',
			'download_pdf'
		]);
	});

	it('gives nothing for a list item the reader is not on (a public collection on a profile)', () => {
		expect(collectionActions(slim({ visibility: 'public' }), user(STRANGER))).toEqual([]);
		expect(collectionActions(slim({ visibility: 'public' }), null)).toEqual([]);
	});
});
