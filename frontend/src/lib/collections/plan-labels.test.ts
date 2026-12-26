import { describe, expect, it } from 'vitest';
import type { PlanRow } from './plan.js';
import { bookingMark, checkoutDay, outOfTimeOrder, sortedByTime } from './plan-labels.js';

const lisbon = 'Europe/Lisbon';
const stay = (nights: number) =>
	({
		check_in: '2027-01-10T15:00:00Z',
		check_out: `2027-01-${10 + nights}T11:00:00Z`,
		timezone: lisbon
	}) as any;
const placed = (day_index: number, span_end_index: number | null = null, times = {}) =>
	({ day_index, span_end_index, start_time: null, end_time: null, ...times }) as any;

describe('bookingMark', () => {
	it('reads a three-night stay as check-in, two nights and checkout', () => {
		const item = placed(2, 4);
		const marks = [2, 3, 4, 5].map((day) => bookingMark('lodging', stay(3), item, day));
		expect(marks).toEqual([
			{ kind: 'check_in', clock: '15:00', abbrev: expect.any(String) },
			{ kind: 'night', n: 2, of: 3 },
			{ kind: 'night', n: 3, of: 3 },
			{ kind: 'check_out', clock: '11:00', abbrev: expect.any(String) }
		]);
	});

	it('checks a one-night stay out the next day', () => {
		expect(checkoutDay('lodging', stay(1), placed(2))).toBe(3);
	});

	it('has no checkout for a stay without dates or length, or for a day room', () => {
		expect(checkoutDay('lodging', {} as any, placed(2))).toBeNull();
		expect(checkoutDay('lodging', stay(0), placed(2))).toBeNull();
	});

	it('uses the times and days chosen in the plan when the stay has no dates', () => {
		const item = placed(1, 2, { start_time: '14:00:00', end_time: '10:00:00' });
		expect(bookingMark('lodging', {} as any, item, 1)).toMatchObject({ clock: '14:00' });
		expect(bookingMark('lodging', {} as any, item, 2)).toEqual({ kind: 'night', n: 2, of: 2 });
		expect(bookingMark('lodging', {} as any, item, 3)).toMatchObject({
			kind: 'check_out',
			clock: '10:00'
		});
	});

	it('splits an overnight journey into departure and arrival, and leaves a day trip alone', () => {
		const flight = {
			date: '2027-01-10T22:00:00Z',
			end_date: '2027-01-11T17:25:00Z',
			start_timezone: lisbon
		} as any;
		expect(bookingMark('transportation', flight, placed(1, 2), 1)).toMatchObject({
			kind: 'departs',
			clock: '22:00'
		});
		expect(bookingMark('transportation', flight, placed(1, 2), 2)).toMatchObject({
			kind: 'arrives',
			clock: '17:25'
		});
		expect(bookingMark('transportation', flight, placed(1), 1)).toBeNull();
	});
});

describe('time order', () => {
	const row = (id: string, start_time: string | null, type = 'location'): PlanRow =>
		({ id, type, objectId: id, object: {}, item: placed(1, null, { start_time }) }) as any;
	const ids = (rows: PlanRow[]) => rows.map((entry) => entry.id);

	it('notices a 2 PM stop above a noon one', () => {
		expect(outOfTimeOrder([row('a', '14:00:00'), row('b', '12:00:00')])).toBe(true);
		expect(outOfTimeOrder([row('a', '12:00:00'), row('b', null), row('c', '14:00:00')])).toBe(
			false
		);
	});

	it('sorts timed stops and leaves the others, and hotels, where they are', () => {
		const rows = [
			row('hotel', '15:00:00', 'lodging'),
			row('late', '14:00:00'),
			row('any', null),
			row('early', '09:00:00')
		];
		expect(ids(sortedByTime(rows))).toEqual(['hotel', 'early', 'any', 'late']);
	});
});
