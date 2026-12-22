import { describe, expect, it } from 'vitest';
import { normalizeContentImage, visitPhotoDay } from './images.js';

const photo = (visit: { start_date: string | null; timezone: string | null } | null) => ({
	...normalizeContentImage({ id: 'p1', image: '/media/p1.webp' }),
	visit: visit && { id: 'v1', ...visit }
});

describe('visitPhotoDay', () => {
	it("reads a timed visit's start in its own zone", () => {
		// 7 PM in New York is midnight UTC the next day.
		const evening = photo({ start_date: '2026-06-02T00:00:00Z', timezone: 'America/New_York' });
		expect(visitPhotoDay(evening)).toBe('2026-06-01');
		const morning = photo({ start_date: '2026-06-01T21:00:00Z', timezone: 'Pacific/Auckland' });
		expect(visitPhotoDay(morning)).toBe('2026-06-02');
	});

	it('reads an all-day visit as its UTC date', () => {
		expect(visitPhotoDay(photo({ start_date: '2026-06-02T00:00:00Z', timezone: null }))).toBe(
			'2026-06-02'
		);
	});

	it("has no day for the location's own photos", () => {
		expect(visitPhotoDay(photo(null))).toBeNull();
		expect(visitPhotoDay(photo({ start_date: null, timezone: null }))).toBeNull();
	});
});
