import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { askAboutTyping, PlaceSearch, typing } from './place-search.svelte';

const searches: string[] = [];
let allowed = true;
let answer: (url: string) => Response | Promise<Response>;

function found(name: string) {
	return Response.json({ provider_used: 'osm', results: [{ name, lat: 1, lon: 2 }] });
}

beforeEach(() => {
	vi.useFakeTimers();
	searches.length = 0;
	answer = () => found('Paris');
	vi.stubGlobal('fetch', (url: string) => {
		if (url === '/api/integrations/')
			return Promise.resolve(Response.json({ search_as_you_type: allowed }));
		searches.push(new URL(url, 'http://app').searchParams.get('q')!);
		return Promise.resolve(answer(url));
	});
});

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
});

describe('PlaceSearch', () => {
	it('waits to be asked until the server allows searching while typing', async () => {
		allowed = false;
		const search = new PlaceSearch();
		await askAboutTyping();
		search.type('paris');
		await vi.advanceTimersByTimeAsync(1000);
		expect(searches).toEqual([]);
		expect(search.waiting).toBe('paris');
		await search.run();
		expect(searches).toEqual(['paris']);
		expect(search.waiting).toBe('');
		expect(search.results[0].name).toBe('Paris');
	});

	it('searches once at a pause in typing, and not for one or two letters', async () => {
		typing.searches = true;
		const search = new PlaceSearch();
		for (const text of ['pa', 'par', 'pari', 'paris ']) search.type(text);
		await vi.advanceTimersByTimeAsync(300);
		expect(searches).toEqual(['paris']);
		await vi.waitFor(() => expect(search.searched).toBe(true));
		search.type('pa');
		expect([search.results.length, search.searched]).toEqual([0, false]);
	});

	it('shows only the answer to the latest search', async () => {
		typing.searches = true;
		const search = new PlaceSearch();
		let late: (response: Response) => void = () => {};
		answer = () => new Promise((resolve) => (late = resolve));
		const first = search.run('london');
		answer = () => found('Paris');
		await search.run('paris');
		late(found('London'));
		await first;
		expect(search.results[0].name).toBe('Paris');
		expect(search.searching).toBe(false);
	});
});
