import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import LocationCard from './LocationCard.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));
vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const me = { uuid: 'me', username: 'me' } as any;

describe('LocationCard delete warning', () => {
	afterEach(() => vi.unstubAllGlobals());

	const sam = {
		uuid: 'sam',
		username: 'sam',
		first_name: 'Sam',
		last_name: 'Roe',
		profile_pic: null
	};
	const mine = {
		uuid: 'me',
		username: 'me',
		first_name: 'Mia',
		last_name: null,
		profile_pic: null
	};
	const place = (owner: string, travelers: unknown[]): any => ({
		id: 'loc1',
		name: 'Hut',
		images: [],
		tags: [],
		collections: [],
		user: { uuid: owner, username: owner },
		can_delete: true,
		visits: [{ id: 'v1', travelers }]
	});

	async function openWarning() {
		await page.getByRole('button', { name: 'Location actions' }).click();
		await page.getByRole('button', { name: en.adventures.delete }).click();
	}

	it('names who keeps a copy, from the server preview, for the owner', async () => {
		const spy = vi.fn(async (url: string) =>
			String(url).endsWith('/delete-preview/')
				? Response.json({
						people_released: [sam],
						includes_you: false,
						visits_deleted: 0,
						others_uploads: 0,
						removed_placements: 0
					})
				: Response.json({})
		);
		vi.stubGlobal('fetch', spy);
		render(LocationCard as any, { user: me, adventure: place('me', [mine]) });
		await openWarning();
		await expect
			.element(page.getByText(/Sam Roe traveled here too\. They keep their own copy/))
			.toBeVisible();
		expect(spy.mock.calls.some(([u]) => u === '/api/locations/loc1/delete-preview/')).toBe(true);
	});

	it("falls back to the visits' travelers when the preview fails", async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response(null, { status: 500 }))
		);
		render(LocationCard as any, { user: me, adventure: place('me', [mine, sam]) });
		await openWarning();
		await expect.element(page.getByText(/^.*Sam Roe traveled here too\./)).toBeVisible();
		expect(page.getByText(/Mia/).elements()).toHaveLength(0);
	});
});
