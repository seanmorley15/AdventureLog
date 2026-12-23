import { describe, expect, it } from 'vitest';
import {
	nameAfterEnrichment,
	placeFromSearchParams,
	placeMapUrl,
	placeToQuickAddPayload
} from './places';

const place = {
	id: 'p1',
	name: 'Cafe & Bar',
	lat: 48.85,
	lng: 2.35,
	location: 'Paris, France',
	place_id: 'abc123'
};

describe('place map links', () => {
	it('round-trips a place', () => {
		const url = new URL(placeMapUrl(place), 'http://x');
		expect(placeFromSearchParams(url.searchParams)).toMatchObject({
			name: 'Cafe & Bar',
			lat: 48.85,
			lng: 2.35,
			place_id: 'abc123',
			location: 'Paris, France'
		});
	});

	it('is not a place when the link only has a viewport', () => {
		expect(placeFromSearchParams(new URLSearchParams('lat=1&lng=2&zoom=5'))).toBeNull();
	});
});

describe('quick add payloads', () => {
	const full = { ...place, rating: 4.7, review_count: 90, types: ['cafe'] };

	it('send the remembered category and none of the provider rating or types', () => {
		const category = { id: 'c1', name: 'food', display_name: 'Food', icon: 'x' } as never;
		const payload = placeToQuickAddPayload(full, category) as Record<string, unknown>;
		expect(payload.category).toBe(category);
		expect(payload).not.toHaveProperty('rating');
		expect(payload).not.toHaveProperty('review_count');
		expect(payload).not.toHaveProperty('types');
	});
});

describe('nameAfterEnrichment', () => {
	it('keeps a chosen result name and only replaces a placeholder', () => {
		expect(nameAfterEnrichment('Aachen', 'Rathaus Aachen')).toBe('Aachen');
		expect(nameAfterEnrichment('Location at 50.7, 6.1', 'Rathaus Aachen')).toBe('Rathaus Aachen');
		expect(nameAfterEnrichment('Location at 50.7, 6.1', '')).toBe('Location at 50.7, 6.1');
	});
});
