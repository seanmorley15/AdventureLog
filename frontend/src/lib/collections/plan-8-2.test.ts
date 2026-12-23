import { describe, expect, it } from 'vitest';
import { placementDayFor, defaultPlanDay, directionsTarget, directionsUrl } from './plan';

const trip = { start_date: '2026-12-20', end_date: '2026-12-24', timezone: 'UTC' };

describe('defaultPlanDay', () => {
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

describe('directions', () => {
	it('builds Apple and Google URLs', () => {
		expect(directionsUrl(1.5, -2.25, true)).toBe('https://maps.apple.com/?daddr=1.5,-2.25');
		expect(directionsUrl(1.5, -2.25, false)).toBe(
			'https://www.google.com/maps/dir/?api=1&destination=1.5,-2.25'
		);
	});
	it('targets a point, a transport destination, or nothing', () => {
		expect(directionsTarget('location', { latitude: '10.5', longitude: 20 } as never)).toEqual({
			latitude: 10.5,
			longitude: 20
		});
		expect(
			directionsTarget('transportation', {
				latitude: 1,
				longitude: 1,
				destination_latitude: 3,
				destination_longitude: 4
			} as never)
		).toEqual({ latitude: 3, longitude: 4 });
		expect(directionsTarget('location', { latitude: null, longitude: 2 } as never)).toBeNull();
		expect(directionsTarget('note', { latitude: 1, longitude: 2 } as never)).toBeNull();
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
	it("keeps today's day for locations and notes", () => {
		expect(placementDayFor(col, 'location', {} as never, 3)).toBe(3);
		expect(placementDayFor(col, 'note', {} as never, 3)).toBe(3);
	});
});
