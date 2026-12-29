import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Location } from '#lib/types.js';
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

	function serve(total: number, failAt = Infinity) {
		const all = Array.from({ length: total }, (_, i) => place(i));
		vi.stubGlobal('fetch', async (input: string) => {
			const url = new URL(input, 'http://localhost');
			const limit = url.searchParams.get('limit');
			if (!limit) {
				const most = Number(url.searchParams.get('max_locations'));
				return Response.json({
					id: 'c',
					location_count: total,
					locations: total > most ? [] : all
				});
			}
			const offset = Number(url.searchParams.get('offset'));
			if (offset >= failAt) return new Response(null, { status: 502 });
			return Response.json(all.slice(offset, offset + Number(limit)));
		});
	}

	it.each([0, 5, 400, 950])('reads all %i locations', async (total) => {
		serve(total);
		const collection = await readCollection('c');
		expect(new Set(collection?.locations.map((location) => location.id)).size).toBe(total);
	});

	it('is null, not a part of the collection, when a page fails', async () => {
		serve(950, 400);
		expect(await readCollection('c')).toBeNull();
	});
});
