import { describe, expect, it } from 'vitest';
import { normalizeContentImage, visitPhotoDay, withVisitPhotos } from './images.js';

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

describe('withVisitPhotos', () => {
	const image = (id: string, visitId?: string) => ({
		...normalizeContentImage({ id, image: `/media/${id}.webp` }),
		visit: visitId ? { id: visitId, start_date: null, timezone: null } : null
	});
	const visit = { id: 'v1', start_date: '2026-06-01T10:00:00Z', timezone: 'Europe/Oslo' };

	it("replaces only that visit's photos, tagging the new ones with it", () => {
		const gallery = [image('own'), image('gone', 'v1'), image('theirs', 'v2')];
		const next = withVisitPhotos(gallery, visit, [image('kept'), image('added')]);
		expect(next.map((photo) => [photo.id, photo.visit?.id ?? null])).toEqual([
			['own', null],
			['theirs', 'v2'],
			['kept', 'v1'],
			['added', 'v1']
		]);
		expect(next[2].visit).toEqual(visit);
	});
});
