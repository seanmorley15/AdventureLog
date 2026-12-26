import { describe, expect, it } from 'vitest';
import type { SlimCollection } from '../types';
import { nowAndNext, withLeads } from './nowAndNext';

const trip = (id: string, status: SlimCollection['status'], start_date: string | null = null) => ({
	id,
	status,
	start_date
});
const ids = (list: { id: string }[]) => list.map(({ id }) => id);

describe('nowAndNext', () => {
	it('leads with every current trip, then the two soonest', () => {
		const list = [
			trip('later', 'upcoming', '2027-06-01'),
			trip('folder', null),
			trip('soon', 'upcoming', '2027-01-10'),
			trip('now b', 'in_progress', '2026-12-24'),
			trip('done', 'completed', '2025-01-01'),
			trip('next', 'upcoming', '2027-03-01'),
			trip('now a', 'in_progress', '2026-12-20')
		];
		expect(ids(nowAndNext(list))).toEqual(['now a', 'now b', 'soon', 'next']);
	});

	it('is empty without a current or coming trip', () => {
		expect(nowAndNext([trip('folder', null), trip('done', 'completed', '2025-01-01')])).toEqual([]);
	});
});

describe('withLeads', () => {
	it('adds the ones from other pages and repeats none', () => {
		const lead = trip('soon', 'upcoming', '2027-01-10');
		const other = trip('elsewhere', 'upcoming', '2027-02-10');
		const page = [trip('folder', null), lead];
		expect(ids(withLeads([lead, other], page))).toEqual(['soon', 'elsewhere', 'folder']);
	});
});
