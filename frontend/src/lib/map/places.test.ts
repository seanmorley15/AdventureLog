import { afterEach, describe, expect, it, vi } from 'vitest';
import {
	coordinatePlaceholderName,
	formatProviderLabel,
	nameAfterEnrichment,
	placeFromSearchParams,
	placeMapUrl,
	placeToQuickAddPayload,
	quickAddLocation,
	quickAddLodging,
	recommendationToQuickAddPayload
} from './places';

it('credits OpenStreetMap for both Photon and Nominatim', () => {
	expect(formatProviderLabel('photon')).toBe('Photon (OpenStreetMap)');
	expect(formatProviderLabel('osm')).toBe('OpenStreetMap');
});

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

	describe('posted body', () => {
		afterEach(() => vi.unstubAllGlobals());

		const rec = {
			name: 'Hostel X',
			latitude: 1,
			longitude: 2,
			address: 'Somewhere',
			rating: 4.2,
			types: ['hostel']
		} as never;

		async function postedBody(add: typeof quickAddLocation | typeof quickAddLodging) {
			const fetchMock = vi.fn(async () => new Response('{}', { status: 201 }));
			vi.stubGlobal('fetch', fetchMock);
			await add(recommendationToQuickAddPayload(rec), {});
			const init = (fetchMock.mock.calls[0] as unknown[])[1] as RequestInit;
			return JSON.parse(String(init.body));
		}

		it('lodging sends the place types, so the server can tell a hostel from a hotel', async () => {
			expect((await postedBody(quickAddLodging)).types).toEqual(['hostel']);
		});

		it('a location never sends the place types or rating', async () => {
			const body = await postedBody(quickAddLocation);
			expect(body).not.toHaveProperty('types');
			expect(body).not.toHaveProperty('rating');
		});
	});
});

describe('nameAfterEnrichment', () => {
	it('keeps a chosen result name and only replaces a placeholder', () => {
		expect(nameAfterEnrichment('Aachen', 'Rathaus Aachen')).toBe('Aachen');
		expect(nameAfterEnrichment('Location at 50.7, 6.1', 'Rathaus Aachen')).toBe('Rathaus Aachen');
		expect(nameAfterEnrichment('Location at 50.7, 6.1', '')).toBe('Location at 50.7, 6.1');
		expect(nameAfterEnrichment(coordinatePlaceholderName(50.7, 6.1), 'Aachen')).toBe('Aachen');
	});
});
