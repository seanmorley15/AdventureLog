import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CollectionPicker from './CollectionPicker.svelte';
import { addToast } from '#lib/toasts.js';

vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const linked = (id: string, name: string) => ({
	id,
	name,
	start_date: null,
	end_date: null,
	is_shared: false,
	owner_name: 'me',
	role: 'owner',
	is_linked: true,
	can_link: true,
	can_unlink: true,
	placements: []
});

afterEach(() => vi.unstubAllGlobals());

describe('CollectionPicker create', () => {
	it('links every selected location when a collection is checked in multi mode', async () => {
		const calls: { url: string; method: string }[] = [];
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string, init?: RequestInit) => {
				calls.push({ url: String(url), method: init?.method ?? 'GET' });
				if (init?.method === 'POST') return Response.json({ linked: true });
				return Response.json([{ ...linked('C1', 'Lofoten'), is_linked: false }]);
			})
		);
		const onchange = vi.fn();
		render(CollectionPicker, { locationIds: ['L1', 'L2'], onchange, onclose: () => {} });
		const box = page.getByRole('checkbox');
		await expect.element(box).not.toBeChecked();
		await box.click();
		await expect.element(box).toBeChecked();
		const posts = calls.filter((c) => c.method === 'POST').map((c) => c.url);
		expect(posts).toEqual([
			'/api/locations/L1/collections/C1/',
			'/api/locations/L2/collections/C1/'
		]);
		expect(vi.mocked(addToast)).toHaveBeenCalledWith('info', '2 locations added to Lofoten.');
		expect(onchange).toHaveBeenCalledWith(['C1']);
	});

	it('enables a collection only when every selected location can join it', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string) => {
				const row = { ...linked('C1', 'Lofoten'), is_linked: false };
				// The second location's owner cannot join Lofoten.
				return Response.json([{ ...row, can_link: !String(url).includes('/L2/') }]);
			})
		);
		render(CollectionPicker, { locationIds: ['L1', 'L2'], onclose: () => {} });
		await expect.element(page.getByRole('checkbox')).toBeDisabled();
	});
});
