import { describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import SelectionBar from './SelectionBar.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

describe('SelectionBar', () => {
	it('says how many are selected and offers add, remove and cancel', async () => {
		const onadd = vi.fn();
		const onremove = vi.fn();
		const oncancel = vi.fn();
		render(SelectionBar, { count: 3, onadd, onremove, oncancel });
		await expect.element(page.getByText('3 selected')).toBeInTheDocument();
		await page.getByRole('button', { name: 'Add to collection…' }).click();
		await page.getByRole('button', { name: 'Remove from this collection' }).click();
		await page.getByRole('button', { name: 'Cancel' }).click();
		expect(onadd).toHaveBeenCalledOnce();
		expect(onremove).toHaveBeenCalledOnce();
		expect(oncancel).toHaveBeenCalledOnce();
	});

	it('disables the actions until something is selected', async () => {
		render(SelectionBar, { count: 0, onadd: () => {}, onremove: () => {}, oncancel: () => {} });
		await expect.element(page.getByRole('button', { name: 'Add to collection…' })).toBeDisabled();
		await expect
			.element(page.getByRole('button', { name: 'Remove from this collection' }))
			.toBeDisabled();
		await expect.element(page.getByRole('button', { name: 'Cancel' })).toBeEnabled();
	});
});
