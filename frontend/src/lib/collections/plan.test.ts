import { beforeEach, describe, expect, it } from 'vitest';
import type { CollectionItineraryDay, Lodging, Transportation } from '#lib/types.js';
import {
	canUnlinkPlace,
	dayLink,
	initialPlanDay,
	planPins,
	canBulkSelect,
	recordedVisit,
	initialTravelers,
	rememberedOnTrip,
	rememberedTravelers,
	rememberTravelers,
	spanEndFromRecord,
	travelersToSend,
	tripDayOf,
	tripToday,
	visitStatus
} from './plan';

function day(index: number, date: string | null): CollectionItineraryDay {
	return { id: `d${index}`, index, date } as unknown as CollectionItineraryDay;
}

const days = [day(1, '2026-10-28'), day(2, '2026-10-29'), day(3, '2026-10-30')];
const params = (query: string) => new URLSearchParams(query);

describe('initialPlanDay (#1346)', () => {
	it('opens the day named by ?day=', () => {
		expect(initialPlanDay(days, params('day=3'), '2026-01-01')).toBe(3);
	});

	it('opens the day with the date named by ?date=', () => {
		expect(initialPlanDay(days, params('date=2026-10-29'), '2026-01-01')).toBe(2);
	});

	it('prefers ?day= over ?date=', () => {
		expect(initialPlanDay(days, params('day=1&date=2026-10-30'), '2026-01-01')).toBe(1);
	});

	it('opens today during the trip when the link names no day', () => {
		expect(initialPlanDay(days, params(''), '2026-10-30')).toBe(3);
	});

	it('falls back to today when the named day does not exist', () => {
		expect(initialPlanDay(days, params('day=9'), '2026-10-29')).toBe(2);
		expect(initialPlanDay(days, params('date=2027-01-01'), '2026-10-29')).toBe(2);
		expect(initialPlanDay(days, params('day=abc'), '2026-10-29')).toBe(2);
	});

	it('stays at the top before or after the trip', () => {
		expect(initialPlanDay(days, params(''), '2026-11-15')).toBeNull();
	});

	it('works for trips planned by day number without dates', () => {
		const undated = [day(1, null), day(2, null)];
		expect(initialPlanDay(undated, params('day=2'), '2026-10-29')).toBe(2);
		expect(initialPlanDay(undated, params(''), '2026-10-29')).toBeNull();
	});
});

describe('dayLink', () => {
	const base = 'https://al.example/collections/abc';

	it('links to the day in the itinerary', () => {
		expect(dayLink(new URL(`${base}?view=plan`), 3)).toBe(`${base}?view=itinerary&day=3`);
	});

	it('keeps the read view and an unlisted story secret, and drops ?date=', () => {
		expect(dayLink(new URL(`${base}?view=read&s=xyz&date=2026-10-29`), 2)).toBe(
			`${base}?view=read&s=xyz&day=2`
		);
	});

	it('drops parameters a reader does not need', () => {
		expect(dayLink(new URL(`${base}?view=map&guest=tok#x`), 1)).toBe(
			`${base}?view=itinerary&day=1`
		);
	});
});

describe('tripToday', () => {
	// 03:30 UTC on 30 Oct is still 29 Oct in New York and already 30 Oct in Tokyo.
	const now = new Date('2026-10-30T03:30:00Z');

	it("uses the trip's time zone", () => {
		expect(tripToday('America/New_York', now)).toBe('2026-10-29');
		expect(tripToday('Asia/Tokyo', now)).toBe('2026-10-30');
	});

	it("uses the device's own date when the trip has no time zone", () => {
		const local = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
		expect(tripToday('UTC', now)).toBe(local);
		expect(tripToday(null, now)).toBe(local);
	});
});

describe('remembered travelers', () => {
	const store = new Map<string, string>();
	beforeEach(() => {
		store.clear();
		(globalThis as any).localStorage = {
			getItem: (key: string) => store.get(key) ?? null,
			setItem: (key: string, value: string) => void store.set(key, value),
			removeItem: (key: string) => void store.delete(key)
		};
	});

	it('round-trips the picks for a trip, per person', () => {
		rememberTravelers('c1', 'me', ['a']);
		expect(rememberedTravelers('c1', 'me')).toEqual(['a']);
		expect(store.has('trip-travelers:v3:me:c1')).toBe(true);
		// Another account on the same browser starts fresh.
		expect(rememberedTravelers('c1', 'you')).toEqual([]);
	});

	it('remembers nothing without a signed-in user', () => {
		rememberTravelers('c1', null, ['a']);
		expect(store.size).toBe(0);
		expect(rememberedTravelers('c1', null)).toEqual([]);
	});

	it('is empty for a trip with no picks', () => {
		expect(rememberedTravelers('missing', 'me')).toEqual([]);
	});

	it('is empty when the stored value is not a list of uuids', () => {
		store.set('trip-travelers:v3:me:c1', '{not json');
		expect(rememberedTravelers('c1', 'me')).toEqual([]);
		store.set('trip-travelers:v3:me:c1', '{"a":1}');
		expect(rememberedTravelers('c1', 'me')).toEqual([]);
	});

	it('starts from everyone on a trip of up to four people when nothing is remembered', () => {
		expect(initialTravelers('c1', ['me', 'sam'], 'me')).toEqual(['me', 'sam']);
		expect(initialTravelers('c1', ['me', 'a', 'b', 'c'], 'me')).toEqual(['me', 'a', 'b', 'c']);
		// You count even when the list leaves you out.
		expect(initialTravelers('c1', ['a', 'b', 'c'], 'me')).toEqual(['me', 'a', 'b', 'c']);
		expect(initialTravelers('c1', ['sam'], null)).toEqual(['sam']);
	});

	it('starts from only you on a trip of five or more', () => {
		expect(initialTravelers('c1', ['me', 'a', 'b', 'c', 'd'], 'me')).toEqual(['me']);
		expect(initialTravelers('c1', ['a', 'b', 'c', 'd'], 'me')).toEqual(['me']);
		expect(initialTravelers('c1', ['a', 'b', 'c', 'd', 'e'], null)).toEqual([]);
	});

	it('starts from picks that leave the current user off, dropping people who left', () => {
		rememberTravelers('c1', 'me', ['sam', 'gone']);
		expect(initialTravelers('c1', ['me', 'sam'], 'me')).toEqual(['sam']);
		rememberTravelers('c1', 'me', ['gone']);
		expect(initialTravelers('c1', ['me', 'sam'], 'me')).toEqual(['me', 'sam']);
	});

	it('lists the remembered picks still on the trip, for one-tap logging', () => {
		expect(rememberedOnTrip('c1', ['me', 'sam'], 'me')).toEqual([]);
		rememberTravelers('c1', 'me', ['sam', 'gone']);
		expect(rememberedOnTrip('c1', ['me', 'sam'], 'me')).toEqual(['sam']);
		rememberTravelers('c1', 'me', ['gone']);
		expect(rememberedOnTrip('c1', ['me', 'sam'], 'me')).toEqual([]);
	});

	it('keeps what was just checked when the prompt reopens for a date', () => {
		rememberTravelers('c1', 'me', ['me']);
		expect(initialTravelers('c1', ['me', 'sam'], 'me', ['sam'])).toEqual(['sam']);
	});

	it('is empty without storage', () => {
		delete (globalThis as any).localStorage;
		expect(rememberedTravelers('c1', 'me')).toEqual([]);
		expect(() => rememberTravelers('c1', 'me', ['a'])).not.toThrow();
	});
});

describe('recordedVisit', () => {
	const collection = {
		locations: [{ id: 'L1', visits: [{ id: 'v1', start_date: '2026-10-28', travelers: [] }] }]
	} as any;

	it('finds the visit object behind a logged stop', () => {
		const item = { object_id: 'L1', logged_visit: 'v1' } as any;
		expect(recordedVisit(collection, item)?.id).toBe('v1');
	});

	it('is null when the stop is not logged', () => {
		expect(recordedVisit(collection, { object_id: 'L1' } as any)).toBeNull();
	});
});

describe('canUnlinkPlace', () => {
	const collection = { user: 'owner-uuid' };
	const row = (uuid: string) => ({ object: { user: { uuid } } }) as never;

	it("lets the collection owner unlink anyone's place", () => {
		expect(canUnlinkPlace(collection, row('someone-else'), 'owner-uuid')).toBe(true);
	});

	it("lets the place owner unlink their own place from another person's collection", () => {
		expect(canUnlinkPlace(collection, row('editor-uuid'), 'editor-uuid')).toBe(true);
	});

	it('refuses an editor who owns neither', () => {
		expect(canUnlinkPlace(collection, row('someone-else'), 'editor-uuid')).toBe(false);
		expect(canUnlinkPlace(collection, row('someone-else'), null)).toBe(false);
	});

	it('works on a location card (the object is the location itself)', () => {
		const card = { object: { user: { uuid: 'someone-else' } } } as never;
		expect(canUnlinkPlace(collection, card, 'editor-uuid')).toBe(false);
		expect(canUnlinkPlace(collection, card, 'owner-uuid')).toBe(true);
		expect(canUnlinkPlace(collection, card, 'someone-else')).toBe(true);
	});
});

describe('canUnlinkPlace for the person who added the place', () => {
	const collection = {
		user: 'owner-uuid',
		collaborators: [
			{ uuid: 'owner-uuid', is_owner: true, role: 'owner' },
			{ uuid: 'editor-uuid', is_owner: false, role: 'editor' },
			{ uuid: 'viewer-uuid', is_owner: false, role: 'viewer' }
		]
	} as never;
	const row = (you: boolean) =>
		({ object: { user: { uuid: 'owner-uuid' }, created_by_you: you } }) as never;

	it('lets an editor who added the place take it out', () => {
		expect(canUnlinkPlace(collection, row(true), 'editor-uuid')).toBe(true);
	});

	it("refuses an editor for someone else's addition", () => {
		expect(canUnlinkPlace(collection, row(false), 'editor-uuid')).toBe(false);
	});

	it('refuses a creator who is now a viewer or no longer on the trip', () => {
		expect(canUnlinkPlace(collection, row(true), 'viewer-uuid')).toBe(false);
		expect(canUnlinkPlace(collection, row(true), 'gone-uuid')).toBe(false);
	});

	it('reads the role from the audience when the collaborators are not loaded', () => {
		const bare = { user: 'owner-uuid', audience: { role: 'editor' } } as never;
		expect(canUnlinkPlace(bare, row(true), 'editor-uuid')).toBe(true);
		const viewer = { user: 'owner-uuid', audience: { role: 'viewer' } } as never;
		expect(canUnlinkPlace(viewer, row(true), 'editor-uuid')).toBe(false);
	});
});

describe('travelersToSend', () => {
	it('sends the people picked, even when you are not one of them', () => {
		expect(travelersToSend(['sam'], 'me')).toEqual(['sam']);
	});

	it('names you when nobody was asked', () => {
		expect(travelersToSend(undefined, 'me')).toEqual(['me']);
	});

	it('names nobody for a guest link', () => {
		expect(travelersToSend(undefined, null)).toBeUndefined();
	});
});

describe('visitStatus', () => {
	const today = '2026-06-10';
	const visit = (start: string, travelers: string[]) => ({
		start_date: start,
		travelers: travelers.map((uuid) => ({ uuid }))
	});

	it('is visited when you were on a visit that has started', () => {
		expect(visitStatus(visit('2026-06-10', ['me']) as any, 'me', today)).toBe('visited');
		expect(visitStatus(visit('2026-06-01T09:00:00Z', ['me']) as any, 'me', today)).toBe('visited');
	});

	it('is only logged when you were not on it', () => {
		expect(visitStatus(visit('2026-06-01', ['sam']) as any, 'me', today)).toBe('logged');
		expect(visitStatus(visit('2026-06-01', ['sam']) as any, null, today)).toBe('logged');
		expect(visitStatus({ start_date: '2026-06-01' } as any, 'me', today)).toBe('logged');
	});

	it('is only logged while it is still to come', () => {
		expect(visitStatus(visit('2026-06-11', ['me']) as any, 'me', today)).toBe('logged');
	});

	it('is null with no visit', () => {
		expect(visitStatus(null, 'me', today)).toBeNull();
	});
});

describe('planPins visited', () => {
	function trip(travelers: string[], start = '2026-06-01') {
		return {
			itinerary: [
				{
					id: 'i1',
					object_id: 'L1',
					content_type: 'location',
					item_type: 'location',
					day_index: 1,
					logged_visit: 'v1'
				}
			],
			locations: [
				{
					id: 'L1',
					visits: [{ id: 'v1', start_date: start, travelers: travelers.map((uuid) => ({ uuid })) }]
				}
			]
		} as any;
	}

	it('marks a stop visited only for someone who was there', () => {
		const [mine] = planPins(trip(['me', 'sam']), 'me', '2026-06-10');
		expect(mine).toMatchObject({ visited: true, logged: false, visitId: 'v1' });
		const [theirs] = planPins(trip(['sam']), 'me', '2026-06-10');
		expect(theirs).toMatchObject({ visited: false, logged: true, visitId: 'v1' });
	});

	it('shows a visit still to come as logged', () => {
		const [pin] = planPins(trip(['me'], '2026-07-01'), 'me', '2026-06-10');
		expect(pin).toMatchObject({ visited: false, logged: true });
	});
});

describe('planPins in the trip zone', () => {
	const trip = {
		timezone: 'Pacific/Auckland',
		itinerary: [
			{
				id: 'i1',
				object_id: 'L1',
				content_type: 'location',
				item_type: 'location',
				day_index: 1,
				logged_visit: 'v1'
			}
		],
		locations: [
			{ id: 'L1', visits: [{ id: 'v1', start_date: '2026-03-02', travelers: [{ uuid: 'me' }] }] }
		]
	} as any;

	it("reads a visit as visited by the trip's date, not the device's", () => {
		// 20:00 UTC on 1 Mar is already 2 Mar in Auckland, but still 1 Mar in Los Angeles.
		const now = new Date('2026-03-01T20:00:00Z');
		const [auckland] = planPins(trip, 'me', tripToday(trip.timezone, now));
		expect(auckland).toMatchObject({ visited: true, logged: false });
		const [la] = planPins(trip, 'me', tripToday('America/Los_Angeles', now));
		expect(la).toMatchObject({ visited: false, logged: true });
	});
});

describe('canBulkSelect', () => {
	it('is for members who can edit, never a guest link', () => {
		expect(canBulkSelect(true, { is_guest: false })).toBe(true);
		expect(canBulkSelect(true, undefined)).toBe(true);
		expect(canBulkSelect(true, { is_guest: true })).toBe(false);
		expect(canBulkSelect(false, { is_guest: false })).toBe(false);
	});
});

describe('tripDayOf', () => {
	const trip = { start_date: '2026-03-02', end_date: '2026-03-05', timezone: 'Pacific/Auckland' };

	it("counts days in the trip's zone", () => {
		// 20:00 UTC on 1 Mar is already 2 Mar (09:00) in Auckland.
		expect(tripDayOf(trip, new Date('2026-03-01T20:00:00Z'))).toEqual({ day: 1, total: 4 });
		expect(tripDayOf(trip, new Date('2026-03-05T05:00:00Z'))).toEqual({ day: 4, total: 4 });
	});

	it('is null before the start and after the end', () => {
		expect(tripDayOf(trip, new Date('2026-03-01T05:00:00Z'))).toBeNull();
		expect(tripDayOf(trip, new Date('2026-03-05T12:00:00Z'))).toBeNull();
	});

	it('is null without dates', () => {
		expect(tripDayOf({ ...trip, end_date: null }, new Date('2026-03-03T00:00:00Z'))).toBeNull();
	});
});

describe('spanEndFromRecord', () => {
	it('counts days in the zone the times were entered in', () => {
		// 5 PM to 8 PM in New York crosses midnight in UTC.
		const evening = {
			date: '2026-11-10T22:00:00Z',
			end_date: '2026-11-11T01:00:00Z',
			start_timezone: 'America/New_York',
			end_timezone: 'America/New_York'
		} as Transportation;
		expect(spanEndFromRecord('transportation', evening, 2, 5)).toBeNull();
		// Monday 3 PM to Wednesday 10 AM in Sydney is two nights.
		const stay = {
			check_in: '2026-11-09T04:00:00Z',
			check_out: '2026-11-10T23:00:00Z',
			timezone: 'Australia/Sydney'
		} as Lodging;
		expect(spanEndFromRecord('lodging', stay, 2, 5)).toBe(3);
	});
});
