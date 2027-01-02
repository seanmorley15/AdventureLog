import { beforeEach, describe, expect, it } from 'vitest';
import type { CollectionItineraryDay, Visit } from '#lib/types.js';
import {
	canUnlinkPlace,
	removeChoices,
	dayLink,
	dayStopNumbers,
	initialPlanDay,
	planPins,
	recordedVisit,
	initialTravelers,
	rememberedOnTrip,
	rememberedTravelers,
	rememberTravelers,
	travelersToSend,
	tripDayOf,
	tripToday,
	markableToday,
	visitFormZone,
	visitStatus,
	recordedVisitId,
	isTripVisit,
	tripVisitOf,
	rowVisit,
	visitIsPlanned,
	markVisitedAction,
	reviewMarks,
	reviewTravelers,
	tripVisitState,
	locationVisitLabel,
	tripVisitStatus,
	visitBadgeDate,
	withMarkedVisits,
	keepTripVisit,
	spanEndFromRecord,
	spanEndFromVisit,
	bookingExtraDays,
	bookedStart,
	bookedEnd,
	nightOf,
	endsAfterTrip,
	placementMove,
	spanEndOptions,
	followsOwnDates,
	missedStopTarget,
	hasFixedLength,
	daysBetween,
	defaultPlanDay,
	directionsUrl,
	placementDayFor,
	startsOutsideTrip,
	type PlanObject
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
		expect(tripToday(null, now)).toBe(local);
	});
});

describe('markableToday', () => {
	// 23:30 UTC on 10 Jan 2027 is already 11 Jan in Tokyo and still 10 Jan in New York.
	const NOW = new Date('2027-01-10T23:30:00Z');

	it('markableToday picks the later of trip and device today', () => {
		expect(markableToday('America/New_York', NOW, 'Asia/Tokyo')).toBe('2027-01-11');
		expect(markableToday('Asia/Tokyo', NOW, 'America/New_York')).toBe('2027-01-11');
		expect(markableToday('America/New_York', NOW, 'America/Los_Angeles')).toBe('2027-01-10');
	});

	it("uses the trip's today when the server does not know the device zone", () => {
		// Atlantic/Faroe is UTC+0, so the device says 11 Jan; the server ignores the zone and
		// checks New York's 10 Jan, so the device date would offer a button that fails.
		const lateNight = new Date('2027-01-11T01:00:00Z');
		expect(markableToday('America/New_York', lateNight, 'Atlantic/Faroe')).toBe('2027-01-10');
	});

	it("counts a trip's UTC as its zone (Q24)", () => {
		// 23:30 UTC on 10 Jan; the device in Los Angeles is on 10 Jan too. At 00:30 UTC on 11 Jan
		// a UTC trip is on the 11th while Los Angeles is still on the 10th.
		const pastMidnight = new Date('2027-01-11T00:30:00Z');
		expect(markableToday('UTC', pastMidnight, 'America/Los_Angeles')).toBe('2027-01-11');
	});

	it('uses the device alone when there is no trip zone', () => {
		expect(markableToday(null, NOW, 'Asia/Tokyo')).toBe('2027-01-11');
		expect(markableToday(null, NOW, 'America/New_York')).toBe('2027-01-10');
	});
});

describe('visitFormZone', () => {
	// 23:30 UTC on 1 Jun 2026: already 2 Jun in Tokyo, still 1 Jun in New York and Los Angeles.
	const NOW = new Date('2026-06-01T23:30:00Z');
	const trip = { defaultZone: 'America/New_York', tripZone: 'America/New_York', now: NOW };

	it('leaves an all-day zone on its default to the server, which accepts the device today', () => {
		expect(
			visitFormZone({
				...trip,
				pickedZone: 'America/New_York',
				allDay: true,
				deviceZone: 'Asia/Tokyo'
			})
		).toEqual({ timezone: null, lastDay: '2026-06-02' });
	});

	it('sends a picked zone and stops at today there', () => {
		expect(
			visitFormZone({
				...trip,
				pickedZone: 'America/Los_Angeles',
				allDay: true,
				deviceZone: 'Asia/Tokyo'
			})
		).toEqual({ timezone: 'America/Los_Angeles', lastDay: '2026-06-01' });
	});

	it("sends a timed visit's zone, even the default", () => {
		expect(
			visitFormZone({
				...trip,
				pickedZone: 'America/New_York',
				allDay: false,
				deviceZone: 'Asia/Tokyo'
			})
		).toEqual({ timezone: 'America/New_York', lastDay: '2026-06-01' });
	});

	it('never sends a device zone the server does not know', () => {
		const folder = { defaultZone: 'Atlantic/Faroe', tripZone: null, now: NOW };
		for (const allDay of [true, false]) {
			// The server falls back to UTC (the folder's zone), whose today is 1 Jun.
			expect(
				visitFormZone({
					...folder,
					pickedZone: 'Atlantic/Faroe',
					allDay,
					deviceZone: 'Atlantic/Faroe'
				})
			).toEqual({ timezone: null, lastDay: '2026-06-01' });
		}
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

describe('removeChoices', () => {
	const trip = { user: 'me' } as any;
	const row = (type: string, day_index: number | null, object: any = {}) =>
		({ type, item: { day_index }, object }) as any;

	it('offers the day, the collection and deleting for your own planned location', () => {
		const mine = row('location', 2, { can_delete: true });
		expect(removeChoices(trip, mine, 'me')).toEqual(['day', 'collection', 'delete']);
	});

	it('leaves an idea you may not delete with only the collection', () => {
		expect(removeChoices(trip, row('location', null), 'me')).toEqual(['collection']);
	});

	it('keeps a collection choice from an editor who did not add the location', () => {
		expect(removeChoices({ user: 'owner' } as any, row('location', 2), 'me')).toEqual(['day']);
	});

	it('deletes a stay for good only for someone signed in', () => {
		expect(removeChoices(trip, row('lodging', 1), 'me')).toEqual(['day', 'delete']);
		expect(removeChoices(trip, row('lodging', 1), null)).toEqual(['day']);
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
	it('is visited when the server says you went', () => {
		expect(visitStatus({ you_went: true } as any)).toBe('visited');
	});

	it('is visited by others when you did not go', () => {
		expect(visitStatus({ you_went: false } as any)).toBe('visited_by_others');
	});

	it('is null with no visit', () => {
		expect(visitStatus(null)).toBeNull();
	});
});

describe('recordedVisitId', () => {
	it('is only the visit the stop was marked visited with', () => {
		const collection = {
			locations: [
				{ id: 'L1', visits: [{ id: 'v1', start_date: '2026-06-01', end_date: '2026-06-01' }] }
			]
		} as any;
		const onSameDay = { object_id: 'L1', date: '2026-06-01', day_index: 1 } as any;
		expect(recordedVisitId(collection, onSameDay)).toBeNull();
		expect(recordedVisitId(collection, { ...onSameDay, logged_visit: 'v1' })).toBe('v1');
	});
});

describe('planPins visited', () => {
	function trip(youWent: boolean) {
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
			locations: [{ id: 'L1', visits: [{ id: 'v1', start_date: '2026-06-01', you_went: youWent }] }]
		} as any;
	}

	it('marks a stop visited for someone who went, and visited by others for the rest', () => {
		const [mine] = planPins(trip(true));
		expect(mine).toMatchObject({ visited: true, visitedByOthers: false, visitId: 'v1' });
		const [theirs] = planPins(trip(false));
		expect(theirs).toMatchObject({ visited: false, visitedByOthers: true, visitId: 'v1' });
	});

	it('does not colour a stop whose visit has not started, as its row reads "Planned"', () => {
		const later = trip(true);
		later.locations[0].visits[0].start_date = '2026-06-05T00:00:00Z';
		const now = new Date('2026-06-02T12:00:00Z');
		const [planned] = planPins(later, now);
		expect(planned).toMatchObject({ visited: false, visitedByOthers: false, visitId: 'v1' });
		expect(planPins(trip(true), now)[0]).toMatchObject({ visited: true });
	});

	it("colours a second stop of a location by the trip's visit, as its row shows", () => {
		const twice = trip(true);
		twice.itinerary.push({ ...twice.itinerary[0], id: 'i2', day_index: 2, logged_visit: null });
		twice.locations[0].visits[0].collection = 't1';
		twice.locations[0].trip_visit = { you: true, others: [], dates: [], visit_ids: ['v1'] };
		const [, second] = planPins(twice);
		expect(second).toMatchObject({ visited: true, visitId: 'v1' });
	});
});

describe('dayStopNumbers', () => {
	const stop = (type: string, id: string, order: number, day = 1, end?: number) => ({
		id: `${type}-${id}-${day}-${order}`,
		object_id: id,
		content_type: type,
		item_type: type,
		day_index: day,
		span_end_index: end ?? null,
		order
	});
	const at = (id: string) => ({ id, latitude: 1, longitude: 2, visits: [] });

	it("counts a day's locations in plan order, whatever order they were added in", () => {
		const trip = {
			itinerary: [
				stop('location', 'c', 5),
				stop('lodging', 'h', 0),
				stop('location', 'a', 1),
				stop('transportation', 't', 2),
				stop('location', 'nowhere', 3),
				stop('location', 'b', 4),
				stop('location', 'a', 6),
				stop('location', 'other', 0, 2)
			],
			locations: [at('a'), at('b'), at('c'), at('other'), { ...at('nowhere'), latitude: null }],
			lodging: [at('h')],
			transportations: [{ id: 't' }]
		} as any;
		expect([...dayStopNumbers(trip, 1)]).toEqual([
			['a', 1],
			['b', 2],
			['c', 3]
		]);
		expect([...dayStopNumbers(trip, 2)]).toEqual([['other', 1]]);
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

describe('isTripVisit', () => {
	const trip = { id: 't1', start_date: '2026-06-01', end_date: '2026-06-03' } as any;

	it('is a visit marked from this trip, whatever its date', () => {
		expect(isTripVisit(trip, { collection: 't1', start_date: '2026-05-01T00:00:00Z' } as any)).toBe(
			true
		);
		expect(isTripVisit(trip, { collection: 't2', start_date: '2026-06-02T00:00:00Z' } as any)).toBe(
			false
		);
	});

	it('takes an older visit with no trip when it started within the trip dates', () => {
		expect(isTripVisit(trip, { collection: null, start_date: '2026-06-03T00:00:00Z' } as any)).toBe(
			true
		);
		expect(isTripVisit(trip, { collection: null, start_date: '2026-06-04T00:00:00Z' } as any)).toBe(
			false
		);
		expect(
			isTripVisit({ id: 't1' } as any, { collection: null, start_date: '2026-06-02' } as any)
		).toBe(false);
	});

	it("reads an older timed visit on its own zone's date", () => {
		// 7 PM to 9:30 PM in New York on the trip's last day is June 4 in UTC.
		const evening = {
			collection: null,
			start_date: '2026-06-04T00:00:00Z',
			end_date: '2026-06-04T01:30:00Z',
			timezone: 'America/New_York'
		} as any;
		expect(isTripVisit(trip, evening)).toBe(true);
	});
});

describe('locationVisitLabel', () => {
	const t = (key: string, options?: { values: Record<string, string> }) =>
		options ? `${key}:${options.values.names}` : key;
	const label = (you: boolean, others: string[], dates: string[], is_visited = false) =>
		locationVisitLabel(
			{ is_visited, trip_visit: { you, others: others.map((name) => ({ name })), dates } } as any,
			t
		);

	it('says who went on the trip, whatever you did outside it', () => {
		expect(label(true, ['Jo'], ['2026-06-01'])).toBe('adventures.visited');
		expect(label(false, ['Jo', 'Sam'], ['2026-06-01'], true)).toBe('itinerary.visited_by:Jo, Sam');
		expect(label(false, [], ['2026-06-01'])).toBe('itinerary.visited_by_others');
		expect(label(false, [], [], true)).toBe('adventures.not_visited');
	});

	it('is about you off a trip', () => {
		expect(locationVisitLabel({ is_visited: true } as any, t)).toBe('adventures.visited');
		expect(locationVisitLabel({ is_visited: false } as any, t)).toBe('adventures.not_visited');
	});
});

describe('tripVisitState', () => {
	it("maps the server's trip_visit: anyone went, and whether that includes you", () => {
		const others = [{ uuid: 'u2', name: 'Jo' }];
		expect(
			tripVisitState({ trip_visit: { you: false, others, dates: ['2026-06-02'] } } as any)
		).toEqual({ you: false, anyone: true, others, dates: ['2026-06-02'], visitIds: [] });
		expect(
			tripVisitState({ trip_visit: { you: true, others: [], dates: ['2026-06-01'] } } as any)
		).toMatchObject({ you: true, anyone: true });
		expect(
			tripVisitState({ trip_visit: { you: false, others: [], dates: [], visit_ids: [] } } as any)
		).toEqual({ you: false, anyone: false, others: [], dates: [], visitIds: [] });
	});

	it('is null off a trip, where the payload carries no trip_visit', () => {
		expect(tripVisitState({} as any)).toBeNull();
		expect(tripVisitState(null)).toBeNull();
	});

	it("words the badge by you, whoever's visit the stop logged", () => {
		const mine = { trip_visit: { you: true, others: [], dates: ['2026-06-01'] } } as any;
		const theirs = { trip_visit: { you: false, others: [{ uuid: 'u2', name: 'Jo' }], dates: [] } };
		expect(tripVisitStatus(mine, { you_went: false })).toBe('visited');
		expect(tripVisitStatus(theirs as any, { you_went: true })).toBe('visited_by_others');
		expect(tripVisitStatus({} as any, { you_went: true })).toBe('visited');
	});
});

describe('withMarkedVisits', () => {
	const state = { you: true, others: [], dates: ['2026-06-02'], visit_ids: ['v2'] };
	const hut = { id: 'hut', name: 'Hut', is_visited: false, visits: [{ id: 'v1' }] } as any;
	const pier = { id: 'pier', name: 'Pier', is_visited: false, visits: [] } as any;

	it("adds each visit to its location, with the server's trip state", () => {
		const visit = { id: 'v2', location: 'hut', you_went: true } as any;
		const [nextHut, nextPier] = withMarkedVisits([hut, pier], [visit], { hut: state });
		expect(nextHut.visits.map((v: any) => v.id)).toEqual(['v1', 'v2']);
		expect(nextHut.is_visited).toBe(true);
		expect(nextHut.trip_visit).toEqual(state);
		expect(nextPier).toBe(pier);
	});

	it('replaces a visit it already has, and keeps the trip state when the server sent none', () => {
		const kept = { ...hut, trip_visit: state };
		const visit = { id: 'v1', location: 'hut', you_went: false, notes: 'joined' } as any;
		const [next] = withMarkedVisits([kept], [visit]);
		expect(next.visits).toEqual([visit]);
		expect(next.is_visited).toBe(false);
		expect(next.trip_visit).toBe(state);
	});

	it('takes a trip state for a location with no new visit in the list', () => {
		const [, next] = withMarkedVisits([hut, pier], [], { pier: state });
		expect(next.trip_visit).toEqual(state);
		expect(next.visits).toEqual([]);
	});
});

describe('keepTripVisit', () => {
	const tripVisit = { you: true, others: [], dates: ['2026-06-02'], visit_ids: ['v1'] };
	const visit = { id: 'v1', start_date: '2026-06-02T00:00:00Z', end_date: null, timezone: null };
	const previous = { id: 'hut', name: 'Hut', visits: [visit], trip_visit: tripVisit } as any;

	it('keeps the trip state when a save left the visits as they were', () => {
		const saved = { id: 'hut', name: 'Hut lodge', visits: [{ ...visit }] } as any;
		expect(keepTripVisit(previous, saved, true)).toEqual({
			location: { ...saved, trip_visit: tripVisit },
			stale: false
		});
	});

	it('asks for the trip again when the visits changed, or a linked location has visits', () => {
		const moved = { id: 'hut', visits: [{ ...visit, start_date: '2026-06-03T00:00:00Z' }] } as any;
		expect(keepTripVisit(previous, moved, true).stale).toBe(true);
		expect(keepTripVisit(previous, { id: 'hut', visits: [] } as any, true).stale).toBe(true);
		expect(keepTripVisit(null, { id: 'old', visits: [visit] } as any, true).stale).toBe(true);
	});

	it('gives a new location with no visits an empty state, and leaves a folder alone', () => {
		const fresh = { id: 'new', visits: [] } as any;
		expect(keepTripVisit(null, fresh, true)).toEqual({
			location: { ...fresh, trip_visit: { you: false, others: [], dates: [], visit_ids: [] } },
			stale: false
		});
		expect(keepTripVisit(previous, fresh, false)).toEqual({ location: fresh, stale: false });
	});
});

describe('visitBadgeDate', () => {
	const visit = { start_date: '2026-06-02T00:00:00Z', end_date: null, timezone: null } as any;

	it('shows the date for Ideas and undated rows', () => {
		expect(visitBadgeDate(null, visit, null)).toBe('2026-06-02');
		expect(visitBadgeDate(undefined, null, { dates: ['2026-06-01', '2026-06-02'] })).toBe(
			'2026-06-02'
		);
	});

	it("shows it on a stop only when the visit is on another day than the stop's", () => {
		expect(visitBadgeDate('2026-06-02', visit, null)).toBeNull();
		expect(visitBadgeDate('2026-06-01', visit, null)).toBe('2026-06-02');
		expect(visitBadgeDate('2026-06-01', null, { dates: [] })).toBeNull();
	});

	it("reads a timed visit on its own zone's date, not UTC's", () => {
		const evening = {
			start_date: '2026-06-04T00:00:00Z',
			end_date: '2026-06-04T01:30:00Z',
			timezone: 'America/New_York'
		} as any;
		expect(visitBadgeDate(null, evening, null)).toBe('2026-06-03');
		expect(visitBadgeDate('2026-06-03', evening, null)).toBeNull();
	});
});

describe('tripVisitOf', () => {
	const visits = [
		{ id: 'older', collection: 't1', start_date: '2026-06-01T00:00:00Z' },
		{ id: 'later', collection: 't1', start_date: '2026-06-02T00:00:00Z' },
		{ id: 'elsewhere', collection: 't2', start_date: '2026-06-03T00:00:00Z' }
	];
	const trip = {
		id: 't1',
		start_date: '2026-06-01',
		end_date: '2026-06-05',
		locations: [
			{ id: 'hut', visits },
			{ id: 'cabin', visits: [visits[2]] }
		]
	} as any;

	it("is the location's latest visit of this trip, so a location off the plan shows it was visited", () => {
		expect(tripVisitOf(trip, 'hut')?.id).toBe('later');
	});

	it("is nothing when the location's visits belong to other trips", () => {
		expect(tripVisitOf(trip, 'cabin')).toBeNull();
		expect(tripVisitOf(trip, 'missing')).toBeNull();
	});
});

describe("tripVisitOf with the server's trip visit state (P3-g)", () => {
	// Another trip's visit reads with no trip (``collection`` is masked for people not on it), so
	// on its dates it looks like an older visit with no trip; the server's state leaves it out.
	const masked = { id: 'theirs', collection: null, start_date: '2026-06-03T00:00:00Z' };
	const ours = { id: 'ours', collection: 't1', start_date: '2026-06-02T00:00:00Z' };
	const legacy = { id: 'legacy', collection: null, start_date: '2026-06-01T00:00:00Z' };
	const trip = (visitIds: string[] | null) =>
		({
			id: 't1',
			start_date: '2026-06-01',
			end_date: '2026-06-05',
			locations: [
				{
					id: 'hut',
					visits: [masked, ours, legacy],
					...(visitIds
						? { trip_visit: { you: false, others: [], dates: [], visit_ids: visitIds } }
						: {})
				}
			]
		}) as any;

	it("picks only the trip's visits the server counted", () => {
		expect(tripVisitOf(trip(['ours', 'legacy']), 'hut')?.id).toBe('ours');
		expect(tripVisitOf(trip(['legacy']), 'hut')?.id).toBe('legacy');
	});

	it('shows nothing when the server counted none, even for a visit on the trip dates', () => {
		expect(tripVisitOf(trip([]), 'hut')).toBeNull();
	});

	it('falls back to the trip and its dates without a server state', () => {
		expect(tripVisitOf(trip(null), 'hut')?.id).toBe('theirs');
	});
});

describe('rowVisit', () => {
	const visits = [
		{ id: 'v1', collection: 't1', start_date: '2026-06-01T00:00:00Z' },
		{ id: 'v2', collection: 't1', start_date: '2026-06-02T00:00:00Z' }
	];
	const trip = {
		id: 't1',
		start_date: '2026-06-01',
		end_date: '2026-06-05',
		locations: [
			{
				id: 'hut',
				visits,
				trip_visit: { you: true, others: [], dates: [], visit_ids: ['v1', 'v2'] }
			},
			{ id: 'cabin', visits: [], trip_visit: { you: false, others: [], dates: [], visit_ids: [] } }
		]
	} as any;

	it("is the stop's own visit when it logged one", () => {
		const item = { object_id: 'hut', logged_visit: 'v1' } as any;
		expect(rowVisit(trip, item, 'hut')).toEqual({ id: 'v1', visit: visits[0] });
	});

	it("is the trip's visit for a second stop of a visited location, and for a location off the plan", () => {
		const second = { object_id: 'hut', logged_visit: null } as any;
		expect(rowVisit(trip, second, 'hut')?.id).toBe('v2');
		expect(rowVisit(trip, null, 'hut')?.id).toBe('v2');
	});

	describe('a stop on a dated day', () => {
		const dated = (visitList: any[]) =>
			({
				id: 't1',
				start_date: '2026-06-01',
				end_date: '2026-06-05',
				locations: [
					{
						id: 'hut',
						visits: visitList,
						trip_visit: {
							you: true,
							others: [],
							dates: [],
							visit_ids: visitList.map((v) => v.id)
						}
					}
				]
			}) as any;
		const stop = (day_index: number, extra: any = {}) =>
			({
				object_id: 'hut',
				logged_visit: null,
				day_index,
				date: `2026-06-0${day_index}`,
				...extra
			}) as any;

		it('gets no visit on a later day when only the first day was visited', () => {
			const trip = dated([{ id: 'a', collection: 't1', start_date: '2026-06-01T00:00:00Z' }]);
			expect(rowVisit(trip, stop(1), 'hut')?.id).toBe('a');
			expect(rowVisit(trip, stop(3), 'hut')).toBeNull();
		});

		it('shows a multi-day visit on every day it covers', () => {
			const trip = dated([
				{
					id: 'a',
					collection: 't1',
					start_date: '2026-06-01T00:00:00Z',
					end_date: '2026-06-03T00:00:00Z'
				}
			]);
			expect(rowVisit(trip, stop(1), 'hut')?.id).toBe('a');
			expect(rowVisit(trip, stop(3), 'hut')?.id).toBe('a');
			expect(rowVisit(trip, stop(4), 'hut')).toBeNull();
		});

		it('prefers its own recorded visit', () => {
			const trip = dated([
				{ id: 'a', collection: 't1', start_date: '2026-06-01T00:00:00Z' },
				{ id: 'b', collection: 't1', start_date: '2026-06-03T00:00:00Z' }
			]);
			expect(rowVisit(trip, stop(3, { logged_visit: 'b' }), 'hut')?.id).toBe('b');
			expect(rowVisit(trip, stop(3), 'hut')?.id).toBe('b');
		});

		it('keeps the trip fallback for an Ideas stop', () => {
			const trip = dated([{ id: 'a', collection: 't1', start_date: '2026-06-01T00:00:00Z' }]);
			const idea = { object_id: 'hut', logged_visit: null, day_index: null, date: null } as any;
			expect(rowVisit(trip, idea, 'hut')?.id).toBe('a');
		});
	});

	it('is nothing for a location nobody visited on the trip', () => {
		expect(rowVisit(trip, { object_id: 'cabin' } as any, 'cabin')).toBeNull();
		expect(rowVisit(trip, null, 'cabin')).toBeNull();
	});
});

describe('visitIsPlanned', () => {
	const now = new Date('2026-06-02T12:00:00Z');

	it('is true for a visit that starts after today, which reads as planned, not visited', () => {
		expect(visitIsPlanned({ start_date: '2026-06-03T00:00:00Z' }, now)).toBe(true);
	});

	it('is false once the visit has started, today or earlier', () => {
		expect(visitIsPlanned({ start_date: '2026-06-02T00:00:00Z' }, now)).toBe(false);
		expect(visitIsPlanned({ start_date: '2026-05-30T00:00:00Z' }, now)).toBe(false);
	});

	it("reads today in the visit's own zone", () => {
		// 12:00 UTC is already midnight on 3 June in Auckland: 17:00 there on 3 June has started.
		const auckland = { start_date: '2026-06-03T05:00:00Z', timezone: 'Pacific/Auckland' };
		expect(visitIsPlanned(auckland, now)).toBe(false);
		expect(visitIsPlanned({ ...auckland, start_date: '2026-06-03T13:00:00Z' }, now)).toBe(true);
	});

	it('is false with no visit or no start', () => {
		expect(visitIsPlanned(null, now)).toBe(false);
		expect(visitIsPlanned({ start_date: null }, now)).toBe(false);
	});
});

describe('markVisitedAction', () => {
	const base = {
		canModify: true,
		member: true,
		continuation: false,
		isLocation: true,
		logged: false,
		placed: true,
		signedIn: true,
		stopDate: '2026-06-02',
		today: '2026-06-02'
	};

	it('offers Mark visited to an editor', () => {
		expect(markVisitedAction(base)).toBe('mark');
	});

	it('tells a viewer on the trip to ask an editor, where an editor would see Mark visited', () => {
		expect(markVisitedAction({ ...base, canModify: false })).toBe('ask_editor');
	});

	it('says nothing to someone not on the trip', () => {
		expect(markVisitedAction({ ...base, canModify: false, member: false })).toBeNull();
	});

	it('offers nothing where an editor would not see Mark visited', () => {
		for (const viewer of [true, false]) {
			const who = { ...base, canModify: !viewer };
			expect(markVisitedAction({ ...who, logged: true })).toBeNull();
			expect(markVisitedAction({ ...who, stopDate: '2026-06-03' })).toBeNull();
			expect(markVisitedAction({ ...who, continuation: true })).toBeNull();
			expect(markVisitedAction({ ...who, isLocation: false })).toBeNull();
			expect(markVisitedAction({ ...who, placed: false, signedIn: false })).toBeNull();
		}
	});

	it('offers it for an Ideas or undated row and a location off the plan', () => {
		expect(markVisitedAction({ ...base, stopDate: null })).toBe('mark');
		expect(markVisitedAction({ ...base, placed: false, stopDate: null })).toBe('mark');
		expect(markVisitedAction({ ...base, canModify: false, placed: false, stopDate: null })).toBe(
			'ask_editor'
		);
	});
});

describe("spanEndFromRecord counts nights in the booking's own zone", () => {
	// The trip's day 1 is Jan 10. A lodging span ends on its last night; check-out is the morning after.
	it('spanEndFromRecord keeps two nights for a 7 PM NY check-in', () => {
		// 7 PM Jan 10 to 11 AM Jan 12 in New York: the nights of Jan 10 and Jan 11 (days 1-2).
		const inn = {
			check_in: '2027-01-11T00:00:00Z',
			check_out: '2027-01-12T16:00:00Z',
			timezone: 'America/New_York'
		} as unknown as PlanObject;
		expect(spanEndFromRecord('lodging', inn, 1)).toBe(2);
	});

	it('keeps an all-day stay with no zone on its UTC dates', () => {
		const inn = {
			check_in: '2027-01-10T00:00:00Z',
			check_out: '2027-01-12T00:00:00Z',
			timezone: null
		} as unknown as PlanObject;
		expect(spanEndFromRecord('lodging', inn, 1)).toBe(2);
	});

	it('reads an evening departure and its arrival in their own zones', () => {
		// Leaves New York 7 PM Jan 10, lands in London 8 AM Jan 11: the leg covers days 1-2.
		const flight = {
			date: '2027-01-11T00:00:00Z',
			end_date: '2027-01-11T08:00:00Z',
			start_timezone: 'America/New_York',
			end_timezone: 'Europe/London'
		} as unknown as PlanObject;
		expect(spanEndFromRecord('transportation', flight, 1)).toBe(2);
	});
});

describe('spanEndFromVisit suggests the length of the visit that starts on the day', () => {
	const days = [10, 11, 12, 13].map((day, i) => ({
		index: i + 1,
		date: `2026-08-${day}`
	})) as unknown as CollectionItineraryDay[];
	const visit = (start: string, end: string) =>
		({ start_date: `${start}T00:00:00Z`, end_date: `${end}T00:00:00Z` }) as Visit;

	it('takes the visit starting that day, clipped to the trip', () => {
		const location = { visits: [visit('2026-08-11', '2026-08-12')] };
		expect(spanEndFromVisit(location, 2, days)).toBe(3);
		expect(spanEndFromVisit({ visits: [visit('2026-08-11', '2026-08-20')] }, 2, days)).toBe(4);
	});

	it('is one day when no visit starts then, or the trip has no dates', () => {
		const location = { visits: [visit('2026-08-11', '2026-08-13')] };
		expect(spanEndFromVisit(location, 1, days)).toBeNull();
		expect(spanEndFromVisit({ visits: [visit('2026-08-11', '2026-08-11')] }, 2, days)).toBeNull();
		const undated = days.map((day) => ({ ...day, date: null })) as CollectionItineraryDay[];
		expect(spanEndFromVisit(location, 2, undated)).toBeNull();
	});
});

describe('spanEndFromRecord sends the unclipped end (the server clips the plan span)', () => {
	const inn = {
		check_in: '2027-01-11T00:00:00Z',
		check_out: '2027-01-13T16:00:00Z',
		timezone: 'America/New_York'
	} as unknown as PlanObject;

	it('ends a three-night stay placed on the last day of a five-day trip past the trip', () => {
		expect(spanEndFromRecord('lodging', inn, 5)).toBe(7);
		expect(spanEndFromRecord('lodging', inn, 4)).toBe(6);
	});

	it('reads the length from the dates, and nothing for a booking missing one', () => {
		expect(bookingExtraDays('lodging', inn)).toBe(2);
		expect(
			bookingExtraDays('lodging', { check_in: '2027-01-11T00:00:00Z' } as unknown as PlanObject)
		).toBeNull();
		expect(bookingExtraDays('location', inn)).toBeNull();
		const oneNight = { ...inn, check_out: '2027-01-11T16:00:00Z' } as unknown as PlanObject;
		expect(bookingExtraDays('lodging', oneNight)).toBe(0);
		expect(spanEndFromRecord('lodging', oneNight, 3)).toBeNull();
	});
});

describe("bookedStart reads a booking's start in its own zone", () => {
	it('keeps a 7 PM New York check-in (00:00 UTC) on its New York date and clock', () => {
		const inn = {
			check_in: '2027-01-11T00:00:00Z',
			check_out: '2027-01-12T16:00:00Z',
			timezone: 'America/New_York'
		} as unknown as PlanObject;
		expect(bookedStart('lodging', inn)).toEqual({
			date: '2027-01-10',
			clock: '19:00',
			zone: 'America/New_York',
			abbrev: 'EST'
		});
	});

	it('gives only the date for an all-day booking', () => {
		const inn = {
			check_in: '2027-01-10T00:00:00Z',
			check_out: '2027-01-12T00:00:00Z',
			timezone: null
		} as unknown as PlanObject;
		expect(bookedStart('lodging', inn)).toEqual({
			date: '2027-01-10',
			clock: null,
			zone: null,
			abbrev: null
		});
	});

	it('reads a departure in its start zone, and nothing without dates', () => {
		const flight = {
			date: '2027-01-11T14:30:00Z',
			end_date: '2027-01-12T08:00:00Z',
			start_timezone: 'America/New_York',
			end_timezone: 'Europe/London'
		} as unknown as PlanObject;
		expect(bookedStart('transportation', flight)).toEqual({
			date: '2027-01-11',
			clock: '09:30',
			zone: 'America/New_York',
			abbrev: 'EST'
		});
		expect(bookedStart('transportation', { date: null } as unknown as PlanObject)).toBeNull();
		expect(bookedStart('note', flight)).toBeNull();
	});
});

describe('bookedEnd and nightOf', () => {
	it('reads a transport crossing zones: Paris departure, New York arrival, each in its own zone', () => {
		const flight = {
			date: '2027-03-05T08:15:00Z',
			end_date: '2027-03-05T17:40:00Z',
			start_timezone: 'Europe/Paris',
			end_timezone: 'America/New_York'
		} as unknown as PlanObject;
		expect(bookedStart('transportation', flight)).toEqual({
			date: '2027-03-05',
			clock: '09:15',
			zone: 'Europe/Paris',
			abbrev: 'GMT+1'
		});
		expect(bookedEnd('transportation', flight)).toEqual({
			date: '2027-03-05',
			clock: '12:40',
			zone: 'America/New_York',
			abbrev: 'EST'
		});
	});

	it('puts an overnight arrival on the next local day (the "+1" on the row)', () => {
		const train = {
			date: '2027-03-05T21:00:00Z',
			end_date: '2027-03-06T05:00:00Z',
			start_timezone: 'Europe/Paris',
			end_timezone: 'Europe/Paris'
		} as unknown as PlanObject;
		const start = bookedStart('transportation', train)!;
		const end = bookedEnd('transportation', train)!;
		expect([start.clock, end.clock]).toEqual(['22:00', '06:00']);
		expect(daysBetween(start.date, end.date)).toBe(1);
	});

	it('gives an all-day booking no time, and nothing for other types', () => {
		const inn = {
			check_in: '2027-01-10T00:00:00Z',
			check_out: '2027-01-12T00:00:00Z',
			timezone: null
		} as unknown as PlanObject;
		expect(bookedEnd('lodging', inn)).toEqual({
			date: '2027-01-12',
			clock: null,
			zone: null,
			abbrev: null
		});
		expect(bookedEnd('note', inn)).toBeNull();
	});

	it('counts the nights of a three-night stay', () => {
		const inn = {
			check_in: '2027-01-10T15:00:00Z',
			check_out: '2027-01-13T10:00:00Z',
			timezone: 'UTC'
		} as unknown as PlanObject;
		expect(nightOf('lodging', inn, 2, 2)).toEqual({ n: 1, of: 3 });
		expect(nightOf('lodging', inn, 2, 4)).toEqual({ n: 3, of: 3 });
		expect(nightOf('lodging', inn, 2, 5)).toBeNull();
		const oneNight = { ...inn, check_out: '2027-01-11T10:00:00Z' } as unknown as PlanObject;
		expect(nightOf('lodging', oneNight, 2, 2)).toBeNull();
	});
});

describe('placementMove compares a chosen end with the booking, not the clipped plan', () => {
	// A 5-day trip; a three-night stay from 7 PM on day 4 runs to day 6, past the trip.
	const stay = {
		type: 'lodging' as const,
		object: {
			check_in: '2027-01-14T00:00:00Z',
			check_out: '2027-01-16T16:00:00Z',
			timezone: 'America/New_York'
		} as unknown as PlanObject
	};
	const clipped = { day_index: 4, is_global: false, span_end_index: 5 };

	it('sends "Ends on Day 5" for a stay whose plan span already ends on day 5', () => {
		expect(
			placementMove(stay, clipped, { day_index: 4, is_global: false, span_end_index: 5 })
		).toEqual({ day_index: 4, is_global: false, span_end_index: 5 });
	});

	it('sends "Same day" for a stay starting on the last day', () => {
		const onLast = { day_index: 5, is_global: false, span_end_index: null };
		expect(
			placementMove(stay, onLast, { day_index: 5, is_global: false, span_end_index: null })
		).toEqual({ day_index: 5, is_global: false, span_end_index: null });
	});

	it("is no move when the chosen end is the booking's own end, or no end was chosen", () => {
		expect(
			placementMove(stay, clipped, { day_index: 4, is_global: false, span_end_index: 6 })
		).toBeNull();
		expect(placementMove(stay, clipped, { day_index: 4, is_global: false })).toBeNull();
		// A new day with no end chosen moves it, and the server keeps the booking's length.
		expect(placementMove(stay, clipped, { day_index: 2, is_global: false })).toEqual({
			day_index: 2,
			is_global: false
		});
	});

	it('compares an undated row with its plan span', () => {
		const museum = { type: 'location' as const, object: {} as unknown as PlanObject };
		const row = { day_index: 2, is_global: false, span_end_index: 3 };
		expect(
			placementMove(museum, row, { day_index: 2, is_global: false, span_end_index: 3 })
		).toBeNull();
		expect(
			placementMove(museum, row, { day_index: 2, is_global: false, span_end_index: null })
		).toEqual({ day_index: 2, is_global: false, span_end_index: null });
	});
});

describe('endsAfterTrip keeps the past-trip ends on offer', () => {
	it("lists every day past the trip up to the booking's own end, whatever end is picked", () => {
		expect(endsAfterTrip(5, 7, 5)).toEqual([6, 7]);
		expect(endsAfterTrip(5, 6, null)).toEqual([6]);
		expect(endsAfterTrip(5, 4, 3)).toEqual([]);
		expect(endsAfterTrip(5, null, null)).toEqual([]);
	});
});

describe('spanEndOptions fixes the end of a fully dated journey (P2-h)', () => {
	// Leaves New York 7 PM Jan 11, lands in London 7 AM Jan 12: arrives the next local day.
	const redEye = {
		date: '2027-01-12T00:00:00Z',
		end_date: '2027-01-12T07:00:00Z',
		start_timezone: 'America/New_York',
		end_timezone: 'Europe/London'
	} as unknown as PlanObject;

	it('offers only the arrival day for a red-eye, shown as fixed', () => {
		expect(hasFixedLength('transportation', redEye)).toBe(true);
		expect(spanEndOptions('transportation', redEye, 2, 5, 4)).toEqual({
			fixed: true,
			sameDay: false,
			inTrip: [3],
			afterTrip: []
		});
		// Placed on the last day it lands after the trip.
		expect(spanEndOptions('transportation', redEye, 5, 5)).toEqual({
			fixed: true,
			sameDay: false,
			inTrip: [],
			afterTrip: [6]
		});
	});

	it('fixes a same-day journey with both dates to its one day', () => {
		// Leaves 7 PM and arrives 10 PM the same evening in New York.
		const train = {
			...redEye,
			end_date: '2027-01-12T03:00:00Z',
			end_timezone: 'America/New_York'
		} as unknown as PlanObject;
		expect(spanEndOptions('transportation', train, 2, 5)).toEqual({
			fixed: true,
			sameDay: true,
			inTrip: [],
			afterTrip: []
		});
	});

	it('offers every end for a stay or a journey missing a date', () => {
		const inn = {
			check_in: '2027-01-12T00:00:00Z',
			check_out: '2027-01-14T16:00:00Z',
			timezone: 'America/New_York'
		} as unknown as PlanObject;
		expect(spanEndOptions('lodging', inn, 2, 5, 3, 6)).toEqual({
			fixed: false,
			sameDay: true,
			inTrip: [3, 4, 5],
			afterTrip: [6]
		});
		const departureOnly = { ...redEye, end_date: null } as unknown as PlanObject;
		expect(hasFixedLength('transportation', departureOnly)).toBe(false);
		expect(spanEndOptions('transportation', departureOnly, 2, 5)).toEqual({
			fixed: false,
			sameDay: true,
			inTrip: [3, 4, 5],
			afterTrip: []
		});
	});
});

describe('a trip with no start date keeps the span the user chose (P2-g)', () => {
	// Three nights by its own dates, set to two days on the plan.
	const stay = {
		type: 'lodging' as const,
		object: {
			check_in: '2027-01-11T20:00:00Z',
			check_out: '2027-01-14T16:00:00Z',
			timezone: 'America/New_York'
		} as unknown as PlanObject
	};
	const onDay1 = { day_index: 1, is_global: false, span_end_index: 2 };

	it('follows the booking dates only in a dated trip, or for a first placement', () => {
		expect(followsOwnDates('lodging', stay.object, { tripDated: true, onADay: true })).toBe(true);
		expect(followsOwnDates('lodging', stay.object, { tripDated: false, onADay: false })).toBe(true);
		expect(followsOwnDates('lodging', stay.object, { tripDated: false, onADay: true })).toBe(false);
		expect(followsOwnDates('location', stay.object, { tripDated: true, onADay: false })).toBe(
			false
		);
		const flight = {
			date: '2027-01-12T00:00:00Z',
			end_date: '2027-01-12T07:00:00Z',
			start_timezone: 'America/New_York',
			end_timezone: 'Europe/London'
		} as unknown as PlanObject;
		// A fully dated journey follows its dates even there.
		expect(followsOwnDates('transportation', flight, { tripDated: false, onADay: true })).toBe(
			true
		);
	});

	it('compares a chosen end with the stored span, not the booking, in an undated trip', () => {
		// Picking the booking's own end (day 3) restores it: that is a change from the stored day 2.
		expect(
			placementMove(stay, onDay1, { day_index: 1, is_global: false, span_end_index: 3 }, false)
		).toEqual({ day_index: 1, is_global: false, span_end_index: 3 });
		expect(
			placementMove(stay, onDay1, { day_index: 1, is_global: false, span_end_index: 2 }, false)
		).toBeNull();
		// In a dated trip the same pick is the booking's own end, so nothing moves.
		expect(
			placementMove(stay, onDay1, { day_index: 1, is_global: false, span_end_index: 3 })
		).toBeNull();
	});
});

describe('reviewMarks (wrap-up review Mark visited)', () => {
	const stop = (id: string, objectId: string, fields: Record<string, unknown>) => ({
		id,
		object_id: objectId,
		content_type: 'location',
		item_type: 'location',
		order: 0,
		logged_visit: null,
		...fields
	});
	const trip = {
		id: 't1',
		start_date: '2026-06-01',
		end_date: '2026-06-03',
		itinerary: [
			stop('hut-3', 'hut', { day: 'd3', day_index: 3, date: '2026-06-03' }),
			stop('hut-1b', 'hut', { day: 'd1', day_index: 1, date: '2026-06-01', order: 2 }),
			stop('hut-1a', 'hut', { day: 'd1', day_index: 1, date: '2026-06-01', order: 1 }),
			stop('idea', 'cabin', { day: null, day_index: null, date: null }),
			stop('done', 'tower', { day: 'd2', day_index: 2, date: '2026-06-02', logged_visit: 'v1' }),
			stop('tower-3', 'tower', { day: 'd3', day_index: 3, date: '2026-06-03' }),
			stop('later', 'lake', { day: 'd3', day_index: 3, date: '2026-06-03' }),
			{
				id: 'note',
				object_id: 'hut',
				content_type: 'note',
				item_type: 'note',
				day: 'd1',
				day_index: 1
			}
		]
	} as any;

	it("marks each location's first stop on a day that has no visit yet, for that day", () => {
		const { marks } = reviewMarks(trip, ['hut', 'tower'], '2026-06-10');
		expect(marks).toEqual([
			{ locationId: 'hut', itemId: 'hut-1a' },
			{ locationId: 'tower', itemId: 'tower-3' }
		]);
	});

	it('skips a location the review shows no day for: in Ideas or off the plan', () => {
		const { marks, skipped } = reviewMarks(trip, ['cabin', 'meadow'], '2026-06-10');
		expect(marks).toEqual([]);
		expect(skipped).toEqual(['cabin', 'meadow']);
	});

	it('skips a stop on a day still to come', () => {
		const { marks, skipped } = reviewMarks(trip, ['lake', 'hut'], '2026-06-02');
		expect(marks).toEqual([{ locationId: 'hut', itemId: 'hut-1a' }]);
		expect(skipped).toEqual(['lake']);
	});
});

describe('reviewTravelers (who the wrap-up review marks)', () => {
	it('asks nobody on a trip with no one else: just you', () => {
		expect(reviewTravelers(['me'], 'me', [])).toEqual({ ask: false, picks: undefined });
		expect(reviewTravelers([], 'me', [])).toEqual({ ask: false, picks: undefined });
	});

	it('uses the people picked last time on the trip, as one tap on a stop does', () => {
		expect(reviewTravelers(['me', 'ana'], 'me', ['me', 'ana'])).toEqual({
			ask: false,
			picks: ['me', 'ana']
		});
	});

	it('asks once with company and nobody remembered, never just you', () => {
		expect(reviewTravelers(['me', 'ana'], 'me', [])).toEqual({ ask: true });
	});
});

describe('missedStopTarget (Move to today)', () => {
	const trip = { start_date: '2027-01-10', end_date: '2027-01-14', timezone: 'UTC' };
	const now = new Date('2027-01-12T12:00:00Z'); // day 3
	const stop = { day_index: 1, is_global: false, date: '2027-01-10' };

	it('offers today for an unvisited stop on an earlier day of a trip in progress', () => {
		expect(missedStopTarget(trip, stop, false, now)).toBe(3);
	});

	it('does not offer it for a visited stop, today, a later day, Ideas or trip-wide', () => {
		expect(missedStopTarget(trip, stop, true, now)).toBeNull();
		expect(missedStopTarget(trip, { ...stop, day_index: 3, date: '2027-01-12' }, false, now)).toBe(
			null
		);
		expect(missedStopTarget(trip, { ...stop, day_index: 4, date: '2027-01-13' }, false, now)).toBe(
			null
		);
		expect(missedStopTarget(trip, { ...stop, day_index: null }, false, now)).toBeNull();
		expect(missedStopTarget(trip, { ...stop, is_global: true }, false, now)).toBeNull();
	});

	it('does not offer it for a stop whose span still covers today', () => {
		const spanning = { day_index: 2, span_end_index: 4, is_global: false, date: '2027-01-11' };
		expect(missedStopTarget(trip, spanning, false, now)).toBeNull();
		expect(missedStopTarget(trip, { ...spanning, span_end_index: 2 }, false, now)).toBe(3);
	});

	it('does not offer it before or after the trip, or without dates', () => {
		expect(missedStopTarget(trip, stop, false, new Date('2027-01-05T12:00:00Z'))).toBeNull();
		expect(missedStopTarget(trip, stop, false, new Date('2027-02-01T12:00:00Z'))).toBeNull();
		expect(
			missedStopTarget({ ...trip, start_date: null, end_date: null }, stop, false, now)
		).toBeNull();
	});
});

describe('placementMove position', () => {
	const row = { type: 'note' as const, object: null };
	const item = { day_index: 2, is_global: false, span_end_index: null };

	it('sends order 0 for first, and moves within the same day', () => {
		const payload = { day_index: 2, is_global: false, position: 'first' as const };
		expect(placementMove(row, item, payload)).toMatchObject({ day_index: 2, order: 0 });
	});

	it('sends no order without a chosen position, and nothing for an unchanged placement', () => {
		expect(placementMove(row, item, { day_index: 3, is_global: false })).toEqual({
			day_index: 3,
			is_global: false
		});
		expect(placementMove(row, item, { day_index: 2, is_global: false })).toBeNull();
	});
});

describe('defaultPlanDay', () => {
	const trip = { start_date: '2026-12-20', end_date: '2026-12-24', timezone: 'UTC' };

	it("is today's day while the trip is in progress", () => {
		expect(defaultPlanDay(trip, new Date('2026-12-22T12:00:00Z'))).toBe(3);
	});
	it('is null (Ideas) before and after the trip', () => {
		expect(defaultPlanDay(trip, new Date('2026-12-19T12:00:00Z'))).toBeNull();
		expect(defaultPlanDay(trip, new Date('2026-12-25T12:00:00Z'))).toBeNull();
	});
	it('is null without dates', () => {
		expect(defaultPlanDay({ ...trip, start_date: null, end_date: null })).toBeNull();
	});
});

describe('directionsUrl', () => {
	it('builds Apple and Google URLs', () => {
		const point = { latitude: 1.5, longitude: -2.25 } as never;
		expect(directionsUrl('location', point, true)).toBe('https://maps.apple.com/?daddr=1.5,-2.25');
		expect(directionsUrl('location', point, false)).toBe(
			'https://www.google.com/maps/dir/?api=1&destination=1.5,-2.25'
		);
	});
	it('targets a point, a transport destination, or nothing', () => {
		expect(directionsUrl('lodging', { latitude: '10.5', longitude: 20 } as never, true)).toBe(
			'https://maps.apple.com/?daddr=10.5,20'
		);
		expect(
			directionsUrl(
				'transportation',
				{ latitude: 1, longitude: 1, destination_latitude: 3, destination_longitude: 4 } as never,
				true
			)
		).toBe('https://maps.apple.com/?daddr=3,4');
		expect(directionsUrl('location', { latitude: null, longitude: 2 } as never, true)).toBeNull();
		expect(directionsUrl('note', { latitude: 1, longitude: 2 } as never, true)).toBeNull();
	});
});

describe('placementDayFor', () => {
	const col = {
		itinerary_days: [
			{ index: 1, date: '2026-12-20' },
			{ index: 2, date: '2026-12-21' },
			{ index: 3, date: '2026-12-22' }
		]
	} as never;
	const inn = (check_in: string) => ({ check_in, timezone: null }) as never;
	it('puts a booking on the day of its own start date', () => {
		expect(placementDayFor(col, 'lodging', inn('2026-12-21T00:00:00Z'), 3)).toBe(2);
	});
	it('leaves a booking in Ideas when no trip day matches', () => {
		expect(placementDayFor(col, 'lodging', inn('2027-01-05T00:00:00Z'), 3)).toBeNull();
	});
	it('places a booking on its own day with no fallback, and other types stay in Ideas', () => {
		expect(placementDayFor(col, 'lodging', inn('2026-12-21T00:00:00Z'), null)).toBe(2);
		expect(placementDayFor(col, 'location', {} as never, null)).toBeNull();
	});
	it('says when a booking starts outside the trip, and only then', () => {
		expect(startsOutsideTrip(col, 'lodging', inn('2027-01-05T00:00:00Z'))).toBe(true);
		expect(startsOutsideTrip(col, 'lodging', inn('2026-12-21T00:00:00Z'))).toBe(false);
		expect(startsOutsideTrip(col, 'lodging', {} as never)).toBe(false);
		expect(startsOutsideTrip(col, 'location', {} as never)).toBe(false);
		const undated = { itinerary_days: [{ index: 1, date: null }] } as never;
		expect(startsOutsideTrip(undated, 'lodging', inn('2027-01-05T00:00:00Z'))).toBe(false);
	});
	it("keeps today's day for locations and notes", () => {
		expect(placementDayFor(col, 'location', {} as never, 3)).toBe(3);
		expect(placementDayFor(col, 'note', {} as never, 3)).toBe(3);
	});
});
