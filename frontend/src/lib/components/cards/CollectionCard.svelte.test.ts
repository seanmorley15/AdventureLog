import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CollectionCard from './CollectionCard.svelte';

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
});
