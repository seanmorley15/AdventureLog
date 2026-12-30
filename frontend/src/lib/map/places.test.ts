import { afterEach, describe, expect, it, vi } from 'vitest';
import {
	enrichPlace,
	coordinatePlaceholderName,
	exactAddress,
	fillBlank,
	nameAtPoint,
	placeFromSearchParams,
	placeMapUrl,
	placeToQuickAddPayload,
	providerLabel,
	quickAddLocation,
	quickAddLodging,
	recommendationToQuickAddPayload,
	resultBounds,
	searchArea,
	viewAround
} from './places';

it('credits OpenStreetMap for both Photon and Nominatim', () => {
	expect(providerLabel('photon')).toBe('Photon (OpenStreetMap)');
	expect(providerLabel('osm')).toBe('OpenStreetMap');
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

describe('nameAtPoint', () => {
	it('is the place there, else the nearest name, its area, or the coordinates', () => {
		const here = { display_name: 'Aachen, DE', location_name: 'Markt' };
		expect(nameAtPoint({ ...here, place: { ...place, name: 'Rathaus' } }, 50.7, 6.1)).toBe(
			'Rathaus'
		);
		expect(nameAtPoint(here, 50.7, 6.1)).toBe('Markt');
		expect(nameAtPoint({ display_name: 'Aachen, DE' }, 50.7, 6.1)).toBe('Aachen, DE');
		expect(nameAtPoint(null, 50.7, 6.1)).toBe(coordinatePlaceholderName(50.7, 6.1));
	});
});

describe('fillBlank', () => {
	it('fills an empty field, replaces only its own earlier text, and keeps what was typed', () => {
		expect(fillBlank('', '', 'From Google')).toBe('From Google');
		expect(fillBlank('First', 'First', 'Second')).toBe('Second');
		expect(fillBlank('First', 'First', null)).toBe('');
		expect(fillBlank('My notes', '', 'From Google')).toBe('My notes');
	});
});

describe('exact address', () => {
	const area = 'Île-de-France, FR';

	it('keeps the street address, not the area around it', () => {
		expect(exactAddress('45 Bd Raspail, 75006 Paris, France', area)).toBe(
			'45 Bd Raspail, 75006 Paris, France'
		);
	});

	it('uses the area when only coordinates were found, and those when there is nothing else', () => {
		expect(exactAddress('48.8512, 2.3272', area)).toBe(area);
		expect(exactAddress('', area)).toBe(area);
		expect(exactAddress('48.8512, 2.3272', '')).toBe('48.8512, 2.3272');
	});

	it('is never longer than the server keeps', () => {
		expect(exactAddress('a'.repeat(300))).toHaveLength(200);
	});
});

describe('view around a trip', () => {
	it('has none without points, and is close up on a single one', () => {
		expect(viewAround([])).toBeNull();
		expect(viewAround([[2.35, 48.85]])).toEqual({ center: [2.35, 48.85], zoom: 12 });
	});

	it('zooms out for points far apart', () => {
		const view = viewAround([
			[-74, 40],
			[2, 48]
		]);
		expect(view?.center).toEqual([-36, 44]);
		expect(view?.zoom).toBeLessThan(3);
	});
});

describe('search area', () => {
	it('is the middle of a map or trip that shows one area', () => {
		expect(searchArea({ center: [2.35, 48.85], zoom: 11 })).toEqual({ lat: 48.85, lng: 2.35 });
		expect(searchArea({ center: [2.35, 48.85], zoom: 4 })).toBeNull();
		expect(searchArea(viewAround([]))).toBeNull();
		expect(searchArea({ center: [181, -17], zoom: 9 })?.lng).toBe(-179);
	});
});

describe('view of search results', () => {
	it('shows the area with the most, or else that of the best', () => {
		const at = (lat: number, lng: number) => ({ lat, lng });
		expect(resultBounds([at(48.8, 2.3), at(33.6, -95.5), at(48.9, 2.2)])).toEqual([
			[2.2, 48.8],
			[2.3, 48.9]
		]);
		expect(resultBounds([at(50, 14), at(39.7, -105), at(39.8, -104.9)])?.[0]).toEqual([-105, 39.7]);
		expect(resultBounds([at(50, 14), at(39.7, -105)])?.[0]).toEqual([14, 50]);
		expect(resultBounds([])).toBeNull();
	});
});

describe('enrichPlace', () => {
	afterEach(() => vi.unstubAllGlobals());

	const place = { id: 'x', name: 'Louvre', lat: 48.86, lng: 2.33, location: 'Paris, France' };
	const details = {
		name: 'Musée du Louvre',
		formatted_address: 'Rue de Rivoli',
		photos: ['https://upload.wikimedia.org/a.jpg'],
		description: 'A museum.'
	};
	const answer = (body: unknown, ok = true) => {
		const fetchMock = vi.fn(async (_url: string) => ({ ok, json: async () => body }));
		vi.stubGlobal('fetch', fetchMock);
		return fetchMock;
	};

	it('looks a map place up by its id, and keeps the name and address that were picked', async () => {
		const fetchMock = answer(details);
		const found = await enrichPlace({ ...place, osm_id: 'way/1' });
		expect(fetchMock.mock.calls[0][0]).toBe('/api/places/details/?osm_id=way%2F1');
		expect(found).toMatchObject({
			name: 'Louvre',
			location: 'Paris, France',
			photos: details.photos,
			description: 'A museum.'
		});
	});

	it('asks once for a place, and again after a failure', async () => {
		const google = { ...place, place_id: 'g1' };
		const down = answer({ detail: 'down' }, false);
		vi.spyOn(console, 'error').mockImplementation(() => {});
		await enrichPlace(google);
		expect(down).toHaveBeenCalledTimes(1);
		const up = answer(details);
		await Promise.all([enrichPlace(google), enrichPlace(google)]);
		await enrichPlace(google);
		expect(up).toHaveBeenCalledTimes(1);
	});

	it('gives the place back as it was when the lookup fails, and asks nothing without an id', async () => {
		const fetchMock = answer({ detail: 'down' }, false);
		vi.spyOn(console, 'error').mockImplementation(() => {});
		const picked = { ...place, osm_id: 'way/2' };
		expect(await enrichPlace(picked)).toBe(picked);
		expect(await enrichPlace(place)).toBe(place);
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});
});
