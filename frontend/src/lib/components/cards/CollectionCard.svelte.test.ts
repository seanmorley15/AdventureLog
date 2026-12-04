import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CollectionCard from './CollectionCard.svelte';
import { addToast } from '#lib/toasts.js';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));
vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => vi.unstubAllGlobals());

describe('CollectionCard Archive', () => {
	it('PATCHes is_archived: true from the actions menu', async () => {
		const fetchMock = vi.fn(async () => new Response('{}', { status: 200 }));
		vi.stubGlobal('fetch', fetchMock);
		const collection: any = {
			id: 'c1',
			name: 'Alps',
			user: 'me',
			type: 'folder',
			is_archived: false,
			locations: [],
			shared_with: []
		};
		render(CollectionCard as any, {
			type: 'owned',
			user: { uuid: 'me', username: 'me' },
			collection
		});
		await page.getByRole('button', { name: 'Collection actions' }).click();
		await page.getByRole('button', { name: 'Archive' }).click();
		await vi.waitFor(() => {
			const call = fetchMock.mock.calls.find(
				(c) => (c as unknown as [string, RequestInit])[1]?.method === 'PATCH'
			) as unknown as [string, RequestInit] | undefined;
			expect(call?.[0]).toBe('/api/collections/c1/');
			expect(JSON.parse(call?.[1].body as string)).toEqual({ is_archived: true });
		});
	});

	it('offers Undo on the archive toast, and Undo unarchives', async () => {
		const fetchMock = vi.fn(async () => new Response('{}', { status: 200 }));
		vi.stubGlobal('fetch', fetchMock);
		vi.mocked(addToast).mockClear();
		const collection: any = {
			id: 'c1',
			name: 'Alps',
			user: 'me',
			type: 'folder',
			is_archived: false,
			locations: [],
			shared_with: []
		};
		render(CollectionCard as any, {
			type: 'owned',
			user: { uuid: 'me', username: 'me' },
			collection
		});
		await page.getByRole('button', { name: 'Collection actions' }).click();
		await page.getByRole('button', { name: 'Archive' }).click();
		await vi.waitFor(() => expect(vi.mocked(addToast).mock.calls.some((c) => c[3])).toBe(true));
		const action = vi.mocked(addToast).mock.calls.find((c) => c[3])![3] as {
			label: string;
			run: () => Promise<void>;
		};
		expect(action.label).toBe(en.collection.undo);
		await action.run();
		const bodies = fetchMock.mock.calls
			.filter((c) => (c as unknown as [string, RequestInit])[1]?.method === 'PATCH')
			.map((c) => JSON.parse((c as unknown as [string, RequestInit])[1].body as string));
		expect(bodies).toEqual([{ is_archived: true }, { is_archived: false }]);
	});
});
