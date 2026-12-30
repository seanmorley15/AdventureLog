import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { askAboutTyping, PlaceSearch, typing } from './place-search.svelte';

const searches: string[] = [];
let allowed = true;
let answer: (url: string) => Response | Promise<Response>;

function found(name: string, more = false) {
	return Response.json({ provider_used: 'osm', results: [{ name, lat: 1, lon: 2 }], more });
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

	it('looks first where the person is at the time of the search', async () => {
		let at: { lat: number; lng: number } | null = { lat: 39.73921, lng: -104.99029 };
		const urls: string[] = [];
		answer = (url) => {
			urls.push(url);
			return found('City Hall');
		};
		const search = new PlaceSearch(() => at);
		await search.run('city hall');
		at = null;
		await search.run('city hall');
		expect(urls[0]).toContain('lat=39.74&lon=-104.99');
		expect(urls[1]).not.toContain('lat=');
	});

	it('is quick while typing, and offers the thorough search of Enter', async () => {
		typing.searches = true;
		const urls: string[] = [];
		answer = (url) => {
			urls.push(url);
			return url.includes('typing=true') ? found('UConn Forest', true) : found('University');
		};
		const search = new PlaceSearch();
		search.type('uconn');
		await vi.advanceTimersByTimeAsync(300);
		await vi.waitFor(() => expect(search.results[0].name).toBe('UConn Forest'));
		expect(search.waiting).toBe('uconn');
		await search.run();
		expect([search.results[0].name, search.waiting]).toEqual(['University', '']);
		expect(urls.map((url) => url.includes('typing=true'))).toEqual([true, false]);
	});

	it('keeps the quick results when better ones cannot be loaded', async () => {
		typing.searches = true;
		answer = () => found('UConn Forest', true);
		const search = new PlaceSearch();
		search.type('uconn');
		await vi.advanceTimersByTimeAsync(300);
		await vi.waitFor(() => expect(search.results).toHaveLength(1));
		expect(search.error).toBeNull();
		// Only the second provider is down, and then the whole search.
		for (const failing of [
			found('UConn Forest', true),
			Response.json({ results: [], failed: true })
		]) {
			answer = () => failing;
			await search.run();
			expect([search.results[0]?.name, search.waiting]).toEqual(['UConn Forest', 'uconn']);
			expect(search.error).toBeTruthy();
		}
		// Not for another text.
		answer = () => Response.json({ results: [], failed: true });
		await search.run('paris');
		expect(search.results).toEqual([]);
	});

	it('tells an outage from nothing found', async () => {
		answer = () => Response.json({ results: [], failed: true });
		const search = new PlaceSearch();
		await search.run('paris');
		expect(search.error).toBeTruthy();
		answer = () => Response.json({ results: [], failed: false });
		await search.run('paris');
		expect([search.error, search.searched]).toEqual([null, true]);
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
