import { describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CopyLocationChoice from './CopyLocationChoice.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const open = async () => {
	const onchoose = vi.fn();
	const onclose = vi.fn();
	const screen = await render(CopyLocationChoice, { visitCount: 2, onchoose, onclose });
	return { onchoose, onclose, screen };
};

describe('CopyLocationChoice', () => {
	it('reports which copy was picked', async () => {
		for (const [label, takeMyVisits] of [
			[en.copy_location.location_only, false],
			[en.copy_location.move_visits, true]
		] as const) {
			const { onchoose, onclose, screen } = await open();
			await page.getByRole('button', { name: label }).click();
			await vi.waitFor(() => expect(onchoose).toHaveBeenCalledWith(takeMyVisits));
			expect(onclose).not.toHaveBeenCalled();
			await screen.unmount();
		}
	});

	it('copies nothing when cancelled', async () => {
		const { onchoose, onclose } = await open();
		await page.getByRole('button', { name: en.adventures.cancel }).first().click();
		await vi.waitFor(() => expect(onclose).toHaveBeenCalled());
		expect(onchoose).not.toHaveBeenCalled();
	});
});
