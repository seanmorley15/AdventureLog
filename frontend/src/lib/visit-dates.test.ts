import { describe, expect, it } from 'vitest';
import { visitDateRange } from './visit-dates';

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
