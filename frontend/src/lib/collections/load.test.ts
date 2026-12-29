import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Collection, Location } from '#lib/types.js';
import { locationsLeftOut, mergeLocations, readCollection } from './load.js';

const place = (id: number, name = `Place ${id}`) => ({ id: String(id), name }) as Location;

describe('mergeLocations', () => {
	it('replaces the ones it has in place and adds the rest', () => {
		const merged = mergeLocations([place(1), place(2)], [place(3), place(1, 'New name')]);
		expect(merged.map((location) => location.name)).toEqual(['New name', 'Place 2', 'Place 3']);
	});
});

describe('locationsLeftOut', () => {
	it('tells an empty collection from one sent without its locations', () => {
		expect(locationsLeftOut({ locations: [], location_count: 0 })).toBe(false);
		expect(locationsLeftOut({ locations: [], location_count: 3 })).toBe(true);
		expect(locationsLeftOut({ locations: [place(1)], location_count: 1 })).toBe(false);
	});
});

describe('readCollection', () => {
	afterEach(() => vi.unstubAllGlobals());

	function serve(total: number, { failAt = 0, removeAfter = 0 } = {}) {
		let all = Array.from({ length: total }, (_, i) => place(i));
		vi.stubGlobal('fetch', async (input: string) => {
			const params = new URL(input, 'http://localhost').searchParams;
			const page = Number(params.get('page'));
			if (!page) return Response.json({ id: 'c', location_count: total, locations: [] });
			if (page === failAt) return new Response(null, { status: 502 });
			const end = page * Number(params.get('page_size'));
			if (page > 1 && end - Number(params.get('page_size')) >= all.length)
				return new Response(null, { status: 404 });
			const results = all.slice(end - Number(params.get('page_size')), end);
			const body = { count: all.length, next: end < all.length ? 'more' : null, results };
			if (page === removeAfter) {
				all = all.slice(1);
				removeAfter = 0;
			}
			return Response.json(body);
		});
	}
	const ids = (collection: Collection | null) =>
		new Set(collection?.locations.map((location) => location.id));

	it.each([0, 5, 400, 950])('reads all %i locations', async (total) => {
		serve(total);
		expect(ids(await readCollection('c')).size).toBe(total);
	});

	it.each([1, 2, 3])('misses none when one is taken out after page %i', async (removeAfter) => {
		serve(601, { removeAfter });
		expect(ids(await readCollection('c')).size).toBe(601);
	});

	it('is null, not a part of the collection, when a page fails', async () => {
		serve(950, { failAt: 3 });
		expect(await readCollection('c')).toBeNull();
	});
});
