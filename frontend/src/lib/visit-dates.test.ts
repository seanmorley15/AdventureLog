import { describe, expect, it } from 'vitest';
import { visitDateRange, visitHasStarted, visitLocalDates } from './visit-dates';

describe('visitDateRange', () => {
	it('shows one day, or a range', () => {
		expect(visitDateRange('2026-06-01', '2026-06-01', 'en')).toBe('Jun 1, 2026');
		expect(visitDateRange('2026-06-01', null, 'en')).toBe('Jun 1, 2026');
		expect(visitDateRange('2026-06-01', '2026-06-03', 'en')).toBe('Jun 1, 2026 – Jun 3, 2026');
	});

	it('is empty without a start', () => {
		expect(visitDateRange(null, '2026-06-03', 'en')).toBe('');
	});
});

describe('visitLocalDates', () => {
	it('reads an all-day visit as its UTC dates, whatever its zone', () => {
		expect(
			visitLocalDates({
				start_date: '2026-06-04T00:00:00Z',
				end_date: '2026-06-05T23:59:59Z',
				timezone: 'America/New_York'
			})
		).toEqual({ start: '2026-06-04', end: '2026-06-05' });
	});

	it('reads a timed visit in its own zone, or UTC without a usable one', () => {
		const evening = { start_date: '2026-06-04T00:00:00Z', end_date: '2026-06-04T01:30:00Z' };
		expect(visitLocalDates({ ...evening, timezone: 'America/New_York' })).toEqual({
			start: '2026-06-03',
			end: '2026-06-03'
		});
		expect(visitLocalDates({ ...evening, timezone: 'Not/AZone' })).toEqual({
			start: '2026-06-04',
			end: '2026-06-04'
		});
		expect(visitLocalDates({ ...evening, timezone: null }).start).toBe('2026-06-04');
	});
});

describe('visitHasStarted', () => {
	const evening = {
		start_date: '2026-06-04T00:00:00Z',
		end_date: '2026-06-04T01:30:00Z',
		timezone: 'America/New_York'
	};

	it("has started once its local date is today in its zone, as the server's has_started", () => {
		expect(visitHasStarted(evening, new Date('2026-06-03T03:00:00Z'))).toBe(false);
		expect(visitHasStarted(evening, new Date('2026-06-03T05:00:00Z'))).toBe(true);
	});

	it('reads an all-day visit or one with no zone in UTC', () => {
		const allDay = { start_date: '2026-06-04T00:00:00Z', end_date: null, timezone: null };
		expect(visitHasStarted(allDay, new Date('2026-06-03T23:00:00Z'))).toBe(false);
		expect(visitHasStarted(allDay, new Date('2026-06-04T00:00:00Z'))).toBe(true);
	});
});
