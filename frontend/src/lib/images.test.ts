import { describe, expect, it } from 'vitest';
import { normalizeContentImage, placeContentImage, visitPhotoDay } from './images.js';

type Ref = { start_date: string | null; end_date?: string | null; timezone: string | null };
const photo = (visit: Ref | null) => ({
	...normalizeContentImage({ id: 'p1', image: '/media/p1.webp' }),
	visit: visit && { id: 'v1', end_date: null, ...visit }
});

describe('visitPhotoDay', () => {
	it("reads a timed visit's start in its own zone", () => {
		// 7 PM in New York is midnight UTC the next day.
		const evening = photo({
			start_date: '2026-06-02T00:00:00Z',
			end_date: '2026-06-02T02:00:00Z',
			timezone: 'America/New_York'
		});
		expect(visitPhotoDay(evening)).toBe('2026-06-01');
		const morning = photo({ start_date: '2026-06-01T21:00:00Z', timezone: 'Pacific/Auckland' });
		expect(visitPhotoDay(morning)).toBe('2026-06-02');
	});

	it('reads an all-day visit as its UTC date', () => {
		expect(visitPhotoDay(photo({ start_date: '2026-06-02T00:00:00Z', timezone: null }))).toBe(
			'2026-06-02'
		);
	});

	it('reads an all-day visit as its UTC date even with a zone west of UTC', () => {
		// Marked visited from the planner: all-day, with the trip's zone recorded.
		const marked = photo({
			start_date: '2027-06-01T00:00:00Z',
			end_date: '2027-06-01T00:00:00Z',
			timezone: 'America/New_York'
		});
		expect(visitPhotoDay(marked)).toBe('2027-06-01');
	});

	it("has no day for the location's own photos", () => {
		expect(visitPhotoDay(photo(null))).toBeNull();
		expect(visitPhotoDay(photo({ start_date: null, timezone: null }))).toBeNull();
	});
});

describe('placeContentImage', () => {
	it('takes the source from the address, and keeps what a saved copy must be credited with', () => {
		const google = placeContentImage('1', '/api/places/photo/?name=places/a/photos/b');
		expect([google.source, google.source_url, google.credit]).toEqual(['google', null, null]);

		const url = 'https://upload.wikimedia.org/wikipedia/commons/a/a8/Tower.jpg';
		const credit = { author: 'A', license: 'CC BY 4.0', license_url: '', page_url: '' };
		const commons = placeContentImage('2', url, true, { [url]: credit });
		expect([commons.source, commons.source_url, commons.credit]).toEqual([
			'wikipedia',
			url,
			credit
		]);

		expect(placeContentImage('3', 'https://wikimedia.org.example/a.jpg').source).toBe('url');
	});
});
