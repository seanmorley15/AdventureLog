import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../locales/en.json';
import CategoryFilterDropdown from './CategoryFilterDropdown.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => vi.unstubAllGlobals());

describe('CategoryFilterDropdown', () => {
	it('offers the categories of locations you travelled to, with no way to edit them', async () => {
		const spy = vi.fn(async () =>
			Response.json([
				{
					id: '1',
					name: 'hike',
					display_name: 'Hike',
					icon: '🥾',
					num_locations: 3,
					read_only: false
				},
				{
					id: '2',
					name: 'museum',
					display_name: 'Museum',
					icon: '🏛',
					num_locations: 1,
					read_only: true
				}
			])
		);
		vi.stubGlobal('fetch', spy);
		render(CategoryFilterDropdown, { types: '' });
		await expect.element(page.getByRole('checkbox', { name: /Museum/ })).toBeVisible();
		expect(spy).toHaveBeenCalledWith('/api/categories/?include_traveled=1');
		await page.getByRole('checkbox', { name: /Museum/ }).click();
		await expect.element(page.getByRole('checkbox', { name: /Museum/ })).toBeChecked();
		expect(page.getByRole('button', { name: /edit/i }).elements()).toHaveLength(0);
	});
});
