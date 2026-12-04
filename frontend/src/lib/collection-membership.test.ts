import { afterEach, describe, expect, it, vi } from 'vitest';
import { setArchived } from './collection-membership';

afterEach(() => vi.unstubAllGlobals());

describe('setArchived', () => {
	it('PATCHes is_archived on the collection and reports success', async () => {
		const fetchMock = vi.fn(async () => new Response('{}', { status: 200 }));
		vi.stubGlobal('fetch', fetchMock);
		expect(await setArchived('C1', true)).toBe(true);
		const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
		expect(url).toBe('/api/collections/C1/');
		expect(init.method).toBe('PATCH');
		expect(JSON.parse(init.body as string)).toEqual({ is_archived: true });
	});

	it('reports failure for an error response or a network error', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response('{}', { status: 403 }))
		);
		expect(await setArchived('C1', false)).toBe(false);
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => Promise.reject(new Error('offline')))
		);
		expect(await setArchived('C1', false)).toBe(false);
	});
});
