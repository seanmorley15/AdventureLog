import { afterEach, describe, expect, it, vi } from 'vitest';
import {
	setArchived,
	toggleArchived,
	unlinkLocationsFromCollection
} from './collection-membership';

afterEach(() => vi.unstubAllGlobals());

describe('toggleArchived', () => {
	it('archives an active collection and unarchives an archived one', async () => {
		const fetchMock = vi.fn(async () => new Response('{}', { status: 200 }));
		vi.stubGlobal('fetch', fetchMock);
		expect(await toggleArchived({ id: 'C1', is_archived: false })).toEqual({
			archived: true,
			ok: true
		});
		expect(await toggleArchived({ id: 'C1', is_archived: true })).toEqual({
			archived: false,
			ok: true
		});
		const bodies = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([, i]) =>
			JSON.parse(i.body as string)
		);
		expect(bodies).toEqual([{ is_archived: true }, { is_archived: false }]);
	});

	it('reports a refusal', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response('{}', { status: 404 }))
		);
		expect(await toggleArchived({ id: 'C1', is_archived: false })).toEqual({
			archived: true,
			ok: false
		});
	});
});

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

describe('unlinkLocationsFromCollection', () => {
	it('POSTs the ids, with preview when asked, and returns the result', async () => {
		const fetchMock = vi.fn(
			async () =>
				new Response(JSON.stringify({ unlinked: 2, removed_placements: 1 }), { status: 200 })
		);
		vi.stubGlobal('fetch', fetchMock);
		const change = await unlinkLocationsFromCollection('C1', ['a', 'b']);
		expect(change).toEqual({ ok: true, result: { unlinked: 2, removed_placements: 1 } });
		const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
		expect(url).toBe('/api/collections/C1/locations/unlink/');
		expect(init.method).toBe('POST');
		expect(JSON.parse(init.body as string)).toEqual({ location_ids: ['a', 'b'], preview: false });

		await unlinkLocationsFromCollection('C1', ['a'], { preview: true });
		const [, previewInit] = fetchMock.mock.calls[1] as unknown as [string, RequestInit];
		expect(JSON.parse(previewInit.body as string)).toEqual({ location_ids: ['a'], preview: true });
	});

	it('hands back the error body for a refusal and null for a network error', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response(JSON.stringify({ detail: 'no' }), { status: 403 }))
		);
		expect(await unlinkLocationsFromCollection('C1', ['a'])).toEqual({
			ok: false,
			error: { detail: 'no' }
		});
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => Promise.reject(new Error('offline')))
		);
		expect(await unlinkLocationsFromCollection('C1', ['a'])).toEqual({ ok: false, error: null });
	});
});
