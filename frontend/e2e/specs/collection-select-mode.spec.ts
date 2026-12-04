import type { Page } from '@playwright/test';
import { test, expect } from '../fixtures';

/** POST to the API from the signed-in page, the way the app's own components do. */
async function api(page: Page, path: string, body: unknown) {
	const result = await page.evaluate(
		async ({ path, body }) => {
			const res = await fetch(path, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(body)
			});
			return { ok: res.ok, body: await res.json() };
		},
		{ path, body }
	);
	expect(result.ok, JSON.stringify(result.body)).toBe(true);
	return result.body;
}

// Tidying a big collection: tick several locations, copy them to another collection, take them out of this one.
test('select several locations, add them to another collection and remove them from this one', async ({
	page
}) => {
	await page.goto('/collections');
	const suffix = Date.now().toString(36);
	const source = await api(page, '/api/collections/', { name: `Source ${suffix}`, type: 'folder' });
	const target = await api(page, '/api/collections/', { name: `Target ${suffix}`, type: 'folder' });
	for (const name of ['Alpha Cove', 'Beta Ridge', 'Gamma Falls']) {
		await api(page, '/api/locations/', { name: `${name} ${suffix}`, collections: [source.id] });
	}

	await page.goto(`/collections/${source.id}?view=all`);
	await expect(page.getByText(`Alpha Cove ${suffix}`).first()).toBeVisible();

	await page.getByRole('button', { name: 'Select', exact: true }).click();
	await page.getByRole('checkbox', { name: `Select Alpha Cove ${suffix}` }).check();
	await page.getByRole('checkbox', { name: `Select Beta Ridge ${suffix}` }).check();
	await expect(page.getByText('2 selected')).toBeVisible();

	// Add both to the other collection; they stay here.
	await page.getByRole('button', { name: 'Add to collection…' }).click();
	const picker = page
		.getByRole('dialog')
		.filter({ has: page.getByRole('heading', { name: 'Manage Collections' }) });
	await picker.getByRole('checkbox', { name: `Target ${suffix}` }).check();
	await expect(picker.getByRole('checkbox', { checked: true })).toHaveCount(1);
	await picker.getByRole('button', { name: 'Done' }).click();
	await expect(page.getByText(`Alpha Cove ${suffix}`).first()).toBeVisible();

	// Take them out of this collection, with Undo on the toast since nobody is affected.
	await page.getByRole('button', { name: 'Remove from this collection' }).click();
	await expect(page.getByText(`Alpha Cove ${suffix}`)).toHaveCount(0);
	await expect(page.getByText(`Beta Ridge ${suffix}`)).toHaveCount(0);
	await expect(page.getByText(`Gamma Falls ${suffix}`).first()).toBeVisible();
	await expect(page.getByText('2 locations removed from this collection.')).toBeVisible();
	await expect(page.getByRole('button', { name: 'Undo' })).toBeVisible();

	// They are still in the other collection.
	await page.goto(`/collections/${target.id}?view=all`);
	await expect(page.getByText(`Alpha Cove ${suffix}`).first()).toBeVisible();
	await expect(page.getByText(`Beta Ridge ${suffix}`).first()).toBeVisible();
});
