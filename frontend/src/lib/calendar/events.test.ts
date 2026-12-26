import { describe, expect, it } from 'vitest';
import type { Collection, CollectionItineraryItem } from '#lib/types.js';
import type { CalendarApiEvent, CalendarDisplayEvent } from './types';
import {
	apiEventToDisplayEvent,
	buildCollectionCalendarEvents,
	collectionCalendarInitialDate,
	collectionTimezoneModes,
	eventsBetween,
	groupEventsByDay,
	nearestEvent,
	resolveCollectionTimezoneMode,
	toWallClockEvents
} from './events';

const labels = { eventTimezone: 'Event', localTimezone: 'Local' };
const t = (key: string) => key;

function placement(
	id: string,
	type: string,
	objectId: string,
	date: string | null,
	extra: Partial<CollectionItineraryItem> = {}
): CollectionItineraryItem {
	return {
		id,
		collection: 'c1',
		content_type: type,
		object_id: objectId,
		date,
		day_index: date ? Number(date.slice(-2)) - 9 : null,
		order: 0,
		created_at: '2026-01-01T00:00:00Z',
		start_datetime: null,
		end_datetime: null,
		...extra
	} as CollectionItineraryItem;
}

function trip(
	itinerary: CollectionItineraryItem[],
	overrides: Partial<Collection> = {}
): Collection {
	return {
		id: 'c1',
		name: 'Japan',
		timezone: 'Asia/Tokyo',
		start_date: '2026-11-10',
		end_date: '2026-11-14',
		locations: [
			{
				id: 'loc-temple',
				name: 'Kinkaku-ji',
				location: 'Kyoto',
				category: { icon: '⛩️', display_name: 'Temple' },
				visits: []
			},
			{
				id: 'loc-tower',
				name: 'Tokyo Tower',
				category: null,
				visits: [{ id: 'v1', start_date: '2026-11-12', end_date: '2026-11-12' }]
			}
		],
		notes: [{ id: 'note-1', name: 'Pack the JR pass', content: 'In the blue folder' }],
		checklists: [{ id: 'list-1', name: 'Onsen kit' }],
		lodging: [{ id: 'stay-1', name: 'Ryokan', check_in: null, check_out: null }],
		transportations: [],
		itinerary,
		itinerary_days: [],
		...overrides
	} as unknown as Collection;
}

const build = (collection: Collection) =>
	buildCollectionCalendarEvents(collection, 'event', 'UTC', labels, t);

describe('buildCollectionCalendarEvents: itinerary (#1260)', () => {
	it('shows a place planned only in the itinerary as an all-day stop', () => {
		const events = build(trip([placement('p1', 'location', 'loc-temple', '2026-11-11')]));
		const stop = events.find((event) => event.id === 'stop-p1');
		expect(stop).toBeDefined();
		expect(stop!.title).toBe('⛩️ Kinkaku-ji');
		expect(stop!.start).toBe('2026-11-11');
		expect(stop!.end).toBe('2026-11-12');
		expect(stop!.extendedProps.type).toBe('stop');
		expect(stop!.extendedProps.isAllDay).toBe(true);
		expect(stop!.extendedProps.url).toBe('/locations/loc-temple');
	});

	it('follows the placement when it moves to another day', () => {
		const moved = build(trip([placement('p1', 'location', 'loc-temple', '2026-11-13')]));
		expect(moved.find((event) => event.id === 'stop-p1')!.start).toBe('2026-11-13');
	});

	it('covers every day of a spanning placement', () => {
		const events = build(
			trip([placement('p1', 'location', 'loc-temple', '2026-11-11', { span_end_index: 4 })])
		);
		const stop = events.find((event) => event.id === 'stop-p1')!;
		expect(stop.start).toBe('2026-11-11');
		expect(stop.end).toBe('2026-11-14');
	});

	it('uses the planned time when the stop has one', () => {
		const events = build(
			trip([
				placement('p1', 'location', 'loc-temple', '2026-11-11', {
					start_time: '09:00:00',
					end_time: '11:30:00',
					timezone: 'Asia/Tokyo',
					start_datetime: '2026-11-11T09:00:00+09:00',
					end_datetime: '2026-11-11T11:30:00+09:00'
				})
			])
		);
		const stop = events.find((event) => event.id === 'stop-p1')!;
		expect(stop.extendedProps.isAllDay).toBe(false);
		expect(stop.start).toBe('2026-11-11T09:00:00.000+09:00');
		expect(stop.end).toBe('2026-11-11T11:30:00.000+09:00');
	});

	it('does not repeat a stop that already has a visit on that day', () => {
		const events = build(trip([placement('p2', 'location', 'loc-tower', '2026-11-12')]));
		expect(events.some((event) => event.id === 'stop-p2')).toBe(false);
		expect(events.filter((event) => event.id.startsWith('location-loc-tower'))).toHaveLength(1);
	});

	it('shows dated notes and checklists', () => {
		const events = build(
			trip([
				placement('p3', 'note', 'note-1', '2026-11-10'),
				placement('p4', 'checklist', 'list-1', '2026-11-14')
			])
		);
		const note = events.find((event) => event.id === 'note-p3')!;
		expect(note.title).toBe('📝 Pack the JR pass');
		expect(note.extendedProps.description).toBe('In the blue folder');
		expect(events.find((event) => event.id === 'checklist-p4')!.start).toBe('2026-11-14');
	});

	it('places a stay without its own dates on its itinerary days', () => {
		const events = build(
			trip([placement('p5', 'lodging', 'stay-1', '2026-11-11', { span_end_index: 3 })])
		);
		const stay = events.find((event) => event.id === 'lodging-stay-1')!;
		expect(stay.start).toBe('2026-11-11');
		expect(stay.end).toBe('2026-11-13');
	});

	it('leaves a stay with its own dates where those dates put it', () => {
		const collection = trip([placement('p5', 'lodging', 'stay-1', '2026-11-13')]);
		(collection.lodging![0] as any).check_in = '2026-11-10';
		(collection.lodging![0] as any).check_out = '2026-11-12';
		const stays = build(collection).filter((event) => event.id === 'lodging-stay-1');
		expect(stays).toHaveLength(1);
		expect(stays[0].start).toBe('2026-11-10');
	});

	it('skips trip-wide, optional and undated placements', () => {
		const events = build(
			trip([
				placement('g', 'note', 'note-1', null, { is_global: true }),
				placement('o', 'location', 'loc-temple', '2026-11-11', { is_optional: true }),
				placement('u', 'location', 'loc-temple', null)
			])
		);
		expect(events.some((event) => /^(stop|note)-/.test(event.id))).toBe(false);
	});
});

describe('buildCollectionCalendarEvents: planned times and stays in their zone', () => {
	const newYork = (itinerary: CollectionItineraryItem[], overrides: Partial<Collection> = {}) =>
		trip(itinerary, {
			timezone: 'America/New_York',
			start_date: '2027-01-10',
			end_date: '2027-01-13',
			...overrides
		});

	it('placement with start_time on a dated day is timed', () => {
		// #1431: the location has no dates of its own, so the time comes from the day and start_time.
		const events = buildCollectionCalendarEvents(
			newYork([
				placement('p1', 'location', 'loc-temple', '2027-01-10', { start_time: '14:00:00' })
			]),
			'local',
			'UTC',
			labels,
			t
		);
		const stop = events.find((event) => event.id === 'stop-p1')!;
		expect(stop.extendedProps.isAllDay).toBe(false);
		expect(stop.start).toBe('2027-01-10T19:00:00.000Z');
	});

	it('times notes and checklists from their day too, ending at end_time', () => {
		const events = buildCollectionCalendarEvents(
			newYork([
				placement('p3', 'note', 'note-1', '2027-01-11', {
					start_time: '09:30:00',
					end_time: '10:15:00'
				}),
				placement('p4', 'checklist', 'list-1', '2027-01-12', { start_time: '18:00:00' })
			]),
			'local',
			'UTC',
			labels,
			t
		);
		const note = events.find((event) => event.id === 'note-p3')!;
		expect(note.extendedProps.isAllDay).toBe(false);
		expect(note.start).toBe('2027-01-11T14:30:00.000Z');
		expect(note.end).toBe('2027-01-11T15:15:00.000Z');
		const checklist = events.find((event) => event.id === 'checklist-p4')!;
		expect(checklist.extendedProps.isAllDay).toBe(false);
		expect(checklist.start).toBe('2027-01-12T23:00:00.000Z');
	});

	it('draws a 7 PM New York check-in as a timed stay', () => {
		// 7 PM in New York is 00:00 UTC the next day; with a zone it is a time, not a date.
		const events = build(
			newYork([], {
				lodging: [
					{
						id: 'stay-ny',
						name: 'Hotel Chelsea',
						check_in: '2027-01-11T00:00:00Z',
						check_out: '2027-01-13T16:00:00Z',
						timezone: 'America/New_York'
					}
				]
			} as unknown as Partial<Collection>)
		);
		const stay = events.find((event) => event.id === 'lodging-stay-ny')!;
		expect(stay.extendedProps.isAllDay).toBe(false);
		expect(stay.start).toBe('2027-01-10T19:00:00.000-05:00');
		expect(stay.end).toBe('2027-01-13T11:00:00.000-05:00');
	});

	it('keeps a stay without a zone at UTC midnight all-day over its nights', () => {
		const events = build(
			newYork([], {
				lodging: [
					{
						id: 'stay-inn',
						name: 'Inn',
						check_in: '2027-03-01T00:00:00Z',
						check_out: '2027-03-03T00:00:00Z',
						timezone: null
					}
				]
			} as unknown as Partial<Collection>)
		);
		const stay = events.find((event) => event.id === 'lodging-stay-inn')!;
		expect(stay.extendedProps.isAllDay).toBe(true);
		expect(stay.start).toBe('2027-03-01');
		expect(stay.end).toBe('2027-03-03');
	});
});

describe('collection calendar: trip timezone (#1458)', () => {
	const flight = {
		id: 'fl-1',
		type: 'plane',
		name: 'LAX to NRT',
		// 11:00 in Los Angeles; lands 16:00 the next day in Tokyo.
		date: '2027-01-10T19:00:00Z',
		end_date: '2027-01-11T07:00:00Z',
		start_timezone: 'America/Los_Angeles',
		end_timezone: 'Asia/Tokyo'
	};
	const flying = (timezone: string | null) =>
		trip([], { timezone, transportations: [flight] } as unknown as Partial<Collection>);
	const draw = (collection: Collection, mode: 'event' | 'local' | 'trip', userTimezone = 'UTC') =>
		buildCollectionCalendarEvents(
			collection,
			mode,
			userTimezone,
			{ ...labels, tripTimezone: 'Trip' },
			t
		).find((event) => event.id === 'transport-fl-1')!;

	it('draws a flight in the trip zone: LAX 11:00 to NRT 16:00 the next day', () => {
		const event = draw(flying('Asia/Tokyo'), 'trip');
		expect(event.start).toBe('2027-01-11T04:00:00.000+09:00');
		expect(event.end).toBe('2027-01-11T16:00:00.000+09:00');
		expect(event.extendedProps.timezoneLabel).toBe('Trip (Asia/Tokyo)');
		expect(event.extendedProps.timezoneMode).toBe('trip');
	});

	it('treats an event-timezone choice as the trip zone', () => {
		expect(draw(flying('Asia/Tokyo'), 'event').end).toBe('2027-01-11T16:00:00.000+09:00');
	});

	it('draws in my zone when asked, and when the trip has no zone', () => {
		expect(draw(flying('Asia/Tokyo'), 'local', 'America/New_York').end).toBe(
			'2027-01-11T02:00:00.000-05:00'
		);
		expect(draw(flying(null), 'trip', 'America/New_York').end).toBe(
			'2027-01-11T02:00:00.000-05:00'
		);
	});

	it('offers the trip option only when the trip has a zone', () => {
		expect(collectionTimezoneModes({ timezone: 'Asia/Tokyo' })).toEqual(['trip', 'local']);
		expect(collectionTimezoneModes({ timezone: undefined })).toEqual(['local']);
		expect(resolveCollectionTimezoneMode('trip', { timezone: undefined })).toBe('local');
		expect(resolveCollectionTimezoneMode('event', { timezone: 'Asia/Tokyo' })).toBe('trip');
	});
});

describe('global calendar: a journey lands in its own zone', () => {
	// 08:00 in Los Angeles; lands 16:30 in New York (13:30 Los Angeles time).
	const flight: CalendarApiEvent = {
		id: 'transportation-1',
		type: 'transportation',
		title: 'LAX to JFK',
		start: '2027-01-10T16:00:00Z',
		end: '2027-01-10T21:30:00Z',
		all_day: false,
		timezone: 'America/Los_Angeles',
		end_timezone: 'America/New_York',
		color: '',
		icon: '✈️',
		category: 'plane',
		location_label: '',
		description: '',
		url: '',
		resource_id: '1',
		collection_id: null,
		collection_name: null
	};

	it('shows the arrival on New York time in event timezone mode', () => {
		const event = apiEventToDisplayEvent(flight, 'event', 'Europe/Berlin', labels)!;
		expect(event.start).toBe('2027-01-10T08:00:00.000-08:00');
		// The grid block stays on the departure clock, so it keeps the flight's 5.5 hours.
		expect(event.end).toBe('2027-01-10T13:30:00.000-08:00');
		expect(event.extendedProps.formattedStart).toBe('Sun, Jan 10 • 8:00 AM PST');
		expect(event.extendedProps.formattedEnd).toBe('Sun, Jan 10 • 4:30 PM EST');
		// The block's own label gives the real arrival, never 1:30 on the departure clock.
		expect(event.extendedProps.gridTimeText).toBe('8:00 AM – 4:30 PM EST');
	});

	it('leaves the block label to the grid when both ends share a clock', () => {
		expect(
			apiEventToDisplayEvent({ ...flight, end_timezone: null }, 'event', 'UTC', labels)!
				.extendedProps.gridTimeText
		).toBeUndefined();
		expect(
			apiEventToDisplayEvent(flight, 'local', 'Europe/Berlin', labels)!.extendedProps.gridTimeText
		).toBeUndefined();
	});

	it('falls back to the departure zone, and draws both ends in my zone when asked', () => {
		const noArrivalZone = apiEventToDisplayEvent(
			{ ...flight, end_timezone: null },
			'event',
			'UTC',
			labels
		)!;
		expect(noArrivalZone.extendedProps.formattedEnd).toBe('Sun, Jan 10 • 1:30 PM PST');
		const mine = apiEventToDisplayEvent(flight, 'local', 'Europe/Berlin', labels)!;
		expect(mine.end).toBe('2027-01-10T22:30:00.000+01:00');
	});
});

describe('the calendar grid draws each event on the clock it was built in', () => {
	// The grid library converts a time with an offset to the device zone (a New York device drew a
	// 9:00 AM Tokyo check-in at 7:00 PM); a time without one is drawn as written.
	const event = (start: string, end: string) =>
		({ id: 'e', title: 'Hotel', start, end, extendedProps: {} }) as never;

	it('drops the offset from timed events and keeps their wall clock', () => {
		const [hotel] = toWallClockEvents([
			event('2026-12-14T09:00:00.000+09:00', '2026-12-16T11:00:00.000+09:00')
		]);
		expect(hotel.start).toBe('2026-12-14T09:00:00.000');
		expect(hotel.end).toBe('2026-12-16T11:00:00.000');
		expect(
			toWallClockEvents([event('2027-01-10T19:00:00Z', '2027-01-10T20:00:00-05:00')])[0]
		).toMatchObject({
			start: '2027-01-10T19:00:00',
			end: '2027-01-10T20:00:00'
		});
	});

	it('leaves dates and floating times alone', () => {
		const [stay] = toWallClockEvents([event('2027-03-01', '2027-03-03')]);
		expect([stay.start, stay.end]).toEqual(['2027-03-01', '2027-03-03']);
		expect(toWallClockEvents([event('2027-05-03T14:00:00', '2027-05-03T15:00:00')])[0].start).toBe(
			'2027-05-03T14:00:00'
		);
	});

	it('a Tokyo trip drawn in the trip zone reaches the grid at 9:00 AM', () => {
		const tokyo = trip([], {
			timezone: 'Asia/Tokyo',
			lodging: [
				{
					id: 'stay-1',
					name: 'Hotel',
					check_in: '2026-12-14T00:00:00Z',
					check_out: '2026-12-16T02:00:00Z',
					timezone: 'Asia/Tokyo'
				}
			]
		} as unknown as Partial<Collection>);
		const drawn = buildCollectionCalendarEvents(tokyo, 'trip', 'America/New_York', labels, t);
		const hotel = toWallClockEvents(drawn).find((e) => e.id === 'lodging-stay-1')!;
		expect(hotel.start).toBe('2026-12-14T09:00:00.000');
	});
});

describe('the trip calendar opens on the first day drawn', () => {
	const drawn = (start: string) =>
		({ id: 'e', title: 'x', start, end: start, extendedProps: {} }) as never;
	const trip = { start_date: '2027-01-01', end_date: '2027-01-05' };

	it('reads each event on the clock it is drawn in', () => {
		// 8:00 AM Jan 1 in Tokyo is Dec 31 in UTC; the grid draws it on Jan 1.
		expect(collectionCalendarInitialDate([drawn('2027-01-01T08:00:00.000+09:00')], trip)).toBe(
			'2027-01-01'
		);
	});

	it('prefers an event inside the trip, else the first event, else the trip start', () => {
		const events = [drawn('2026-12-20'), drawn('2027-01-03T10:00:00.000+09:00')];
		expect(collectionCalendarInitialDate(events, trip)).toBe('2027-01-03');
		expect(collectionCalendarInitialDate([drawn('2026-12-20')], trip)).toBe('2026-12-20');
		expect(collectionCalendarInitialDate([], trip)).toBe('2027-01-01');
		expect(collectionCalendarInitialDate([], { start_date: null, end_date: null })).toBeNull();
	});
});

describe('the main calendar: what a period holds and what comes next', () => {
	const event = (id: string, start: string, end: string, isAllDay = true) =>
		({ id, start, end, title: id, extendedProps: { isAllDay } }) as CalendarDisplayEvent;
	// An all-day event ends on the day after its last one.
	const past = event('past', '2026-10-03', '2026-10-05');
	const stay = event('stay', '2026-12-24', '2026-12-27');
	const dinner = event(
		'dinner',
		'2026-12-26T19:00:00.000-05:00',
		'2026-12-26T21:00:00.000-05:00',
		false
	);
	const trip = event('trip', '2027-01-10', '2027-01-20');
	const all = [trip, dinner, stay, past];
	const ids = (events: CalendarDisplayEvent[]) => events.map(({ id }) => id);

	it('counts an event on its last day and not on the day after', () => {
		expect(ids(eventsBetween(all, '2026-12-26'))).toEqual(['trip', 'dinner', 'stay']);
		expect(ids(eventsBetween(all, '2026-12-27'))).toEqual(['trip']);
		expect(ids(eventsBetween(all, '2027-01-01', '2027-01-09'))).toEqual([]);
	});

	it('points from an empty period to the next event, else to the last one', () => {
		expect(nearestEvent(all, '2026-11-01', '2026-11-30')).toEqual({ event: stay, isNext: true });
		expect(nearestEvent(all, '2027-03-01', '2027-03-31')).toEqual({ event: trip, isNext: false });
		expect(nearestEvent([], '2027-03-01', '2027-03-31')).toBeNull();
	});

	it('lists an event already under way on the first day', () => {
		const groups = groupEventsByDay([stay, dinner, trip], '2026-12-26');
		expect(groups.map(({ date, events }) => [date, ids(events)])).toEqual([
			['2026-12-26', ['stay', 'dinner']],
			['2027-01-10', ['trip']]
		]);
	});
});
