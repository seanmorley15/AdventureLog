import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import { get } from 'svelte/store';
import en from '../../../locales/en.json';
import { toasts } from '#lib/toasts.js';
import MergeCopiesBanner from './MergeCopiesBanner.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const copies = [
	{
		copy_id: 'k1',
		original_id: 'o1',
		name: 'Hut',
		my_visits: 2,
		original_visits_matching: 2,
		unmatched_visits: 0,
		hidden_visits: 0
	},
	{
		copy_id: 'k2',
		original_id: 'o2',
		name: 'Lake',
		my_visits: 1,
		original_visits_matching: 1,
		unmatched_visits: 0,
		hidden_visits: 0
	},
	{
		copy_id: 'k3',
		original_id: 'o3',
		name: 'Pass',
		my_visits: 1,
		original_visits_matching: 0,
		unmatched_visits: 1,
		hidden_visits: 0
	}
];

const json = (body: unknown, status = 200) =>
	new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

function mockFetch(list: unknown[] = copies) {
	const spy = vi.fn(async (url: string, init?: RequestInit) => {
		if (url.endsWith('/my-duplicates/')) return json(list);
		if (url.includes('/merge-duplicates/')) {
			const ids = JSON.parse(String(init?.body)).copy_ids as string[];
			return json({
				merged: ids
					.filter((id) => id !== 'k2')
					.map((id) => ({ copy_id: id, original_id: 'o', visits_joined: 2 })),
				skipped: ids.includes('k2') ? [{ copy_id: 'k2', reason: 'changed_notes' }] : []
			});
		}
		return json({}, 404);
	});
	vi.stubGlobal('fetch', spy);
	return spy;
}

const merges = (spy: ReturnType<typeof vi.fn>) =>
	spy.mock.calls.filter(([url]) => String(url).includes('/merge-duplicates/'));

afterEach(() => vi.unstubAllGlobals());

describe('MergeCopiesBanner', () => {
	it('says how many copies you have, asking the server once', async () => {
		const spy = mockFetch();
		render(MergeCopiesBanner, { collectionId: 'c1' });
		await expect
			.element(page.getByText('You already have 3 copies of locations in this trip.'))
			.toBeVisible();
		expect(spy).toHaveBeenCalledOnce();
		expect(spy.mock.calls[0][0]).toBe('/api/collections/c1/my-duplicates/');
	});

	it('shows nothing when there is nothing to merge, and can be dismissed', async () => {
		mockFetch([]);
		render(MergeCopiesBanner, { collectionId: 'c1' });
		await new Promise((resolve) => setTimeout(resolve, 50));
		expect(page.getByRole('status').elements()).toHaveLength(0);
		document.body.innerHTML = '';

		mockFetch();
		render(MergeCopiesBanner, { collectionId: 'c1' });
		await page.getByRole('button', { name: en.merge_copies.dismiss }).click();
		await expect.element(page.getByRole('status')).not.toBeInTheDocument();
	});

	it('checks with a dry run, says why some cannot merge, then merges the rest', async () => {
		const spy = mockFetch();
		const onmerged = vi.fn();
		render(MergeCopiesBanner, { collectionId: 'c1', onmerged });
		await page.getByRole('button', { name: en.merge_copies.review }).click();
		const dialog = page.getByRole('dialog', { name: en.merge_copies.title });
		await expect.element(dialog.getByText('Merges and puts you back on 2 visits.')).toBeVisible();

		const [dry] = merges(spy);
		expect(dry[0]).toBe('/api/collections/c1/merge-duplicates/?dry_run=1');
		expect(JSON.parse(String(dry[1]?.body))).toEqual({ copy_ids: ['k1', 'k2'] });

		const pass = dialog.getByRole('checkbox', { name: /Pass/ });
		await expect.element(pass).toBeDisabled();
		await expect
			.element(dialog.getByText(/1 of your visits has no visit on the same dates here/))
			.toBeVisible();
		await expect.element(dialog.getByRole('checkbox', { name: /Lake/ })).toBeDisabled();
		await expect.element(dialog.getByText(en.merge_copies.reason_changed_notes)).toBeVisible();

		await dialog.getByRole('button', { name: 'Merge 1 copy' }).click();
		await vi.waitFor(() => expect(onmerged).toHaveBeenCalledOnce());
		const real = merges(spy)[1];
		expect(real[0]).toBe('/api/collections/c1/merge-duplicates/');
		expect(JSON.parse(String(real[1]?.body))).toEqual({ copy_ids: ['k1'] });
		expect(get(toasts).map((toast: { message: string }) => toast.message)).toContain(
			'Merged 1 copy back into this trip.'
		);
		await expect
			.element(page.getByText('You already have 2 copies of locations in this trip.'))
			.toBeVisible();
	});
});
