import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import LocationCollectionChips from './LocationCollectionChips.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const row = {
	id: 'C1',
	name: 'Lofoten',
	start_date: null,
	end_date: null,
	is_shared: false,
	owner_name: 'me',
	role: 'owner',
	is_linked: true,
	can_link: true,
	can_unlink: true,
	placements: []
};
const sam = { uuid: 's', username: 'sam', first_name: 'Sam', last_name: null, profile_pic: null };

function mockFetch() {
	const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
		const json = (body: unknown) =>
			new Response(JSON.stringify(body), {
				status: 200,
				headers: { 'Content-Type': 'application/json' }
			});
		if (String(url).includes('-preview/'))
			return json({
				people_released: [sam],
				includes_you: false,
				visits_deleted: 0,
				others_uploads: 0,
				removed_placements: 1
			});
		if (init?.method === 'DELETE') return json({ linked: false, removed_placements: 1 });
		return json([row]);
	});
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe('LocationCollectionChips Delete location', () => {
	it('deletes from the remove dialog after the delete confirm, then tells the page', async () => {
		const fetchMock = mockFetch();
		const ondeleted = vi.fn();
		render(LocationCollectionChips, {
			locationId: 'L1',
			canManage: true,
			meUuid: 'me',
			ownerUuid: 'owner',
			addedByCollaborator: true,
			canDelete: true,
			ondeleted
		});
		await page.getByRole('button', { name: 'Remove from Lofoten' }).first().click();
		await page.getByRole('button', { name: en.adventures.delete_location_short }).click();
		await expect.element(page.getByText(/Sam traveled here too/)).toBeVisible();
		expect(
			fetchMock.mock.calls.some(([u]) => String(u) === '/api/locations/L1/delete-preview/')
		).toBe(true);
		expect(fetchMock.mock.calls.some(([u]) => String(u) === '/api/locations/L1')).toBe(false);
		await page
			.getByRole('dialog')
			.getByRole('button', { name: en.adventures.delete_location })
			.click();
		await vi.waitFor(() => expect(ondeleted).toHaveBeenCalled());
		const deletes = fetchMock.mock.calls.filter(
			([u, i]) => String(u) === '/api/locations/L1' && (i as RequestInit)?.method === 'DELETE'
		);
		expect(deletes).toHaveLength(1);
	});
});
