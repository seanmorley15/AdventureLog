import { describe, expect, it } from 'vitest';
import { placeFromSearchParams, placeMapUrl } from './places';

const place = {
	id: 'p1',
	name: 'Cafe & Bar',
	lat: 48.85,
	lng: 2.35,
	location: 'Paris, France',
	place_id: 'abc123'
};

describe('place map links', () => {
	it('carries the name, place id and address along with the viewport', () => {
		const url = new URL(placeMapUrl(place), 'http://x');
		expect(url.pathname).toBe('/map');
		expect(url.searchParams.get('name')).toBe('Cafe & Bar');
		expect(url.searchParams.get('place_id')).toBe('abc123');
		expect(url.searchParams.get('address')).toBe('Paris, France');
	});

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
