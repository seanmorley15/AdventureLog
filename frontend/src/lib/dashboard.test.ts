import { describe, expect, it } from 'vitest';
import { dashboardPhase } from './dashboard';
import type { SlimCollection } from './types';

const trip = (id: string, fields: Partial<SlimCollection> = {}) =>
	({ id, timezone: null, days_until_start: null, ...fields }) as SlimCollection;
const none = { active: null, recent: null, upcoming: null, locationCount: 5 };
const now = new Date('2027-01-10T12:00:00Z');

describe('dashboardPhase', () => {
	const ended = trip('ended', { end_date: '2027-01-07', timezone: 'UTC' });
	const next = (days: number) => trip('next', { days_until_start: days });

	it('leads with the trip happening now', () => {
		const active = trip('active');
		expect(dashboardPhase({ ...none, active, recent: ended, upcoming: next(1), now })).toEqual({
			kind: 'active',
			trip: active
		});
	});

	it('picks the ended or the next trip, whichever is nearer to today', () => {
		const phase = (days: number) =>
			dashboardPhase({ ...none, recent: ended, upcoming: next(days), now }).kind;
		expect(phase(4)).toBe('recent');
		expect(phase(3)).toBe('upcoming');
		expect(dashboardPhase({ ...none, recent: ended, now }).kind).toBe('recent');
		expect(dashboardPhase({ ...none, upcoming: next(200), now }).kind).toBe('upcoming');
	});

	it("counts the days since the end on the trip's own clock", () => {
		// Already January 11 in Tokyo: ended one day ago there, today in UTC.
		const recent = trip('tokyo', { end_date: '2027-01-10', timezone: 'Asia/Tokyo' });
		const late = new Date('2027-01-10T16:00:00Z');
		expect(dashboardPhase({ ...none, recent, upcoming: next(1), now: late }).kind).toBe('upcoming');
	});

	it('nudges someone with locations, and shows first steps to someone without', () => {
		expect(dashboardPhase({ ...none, now })).toEqual({ kind: 'idle' });
		expect(dashboardPhase({ ...none, locationCount: 0, now })).toEqual({ kind: 'new' });
	});
});
