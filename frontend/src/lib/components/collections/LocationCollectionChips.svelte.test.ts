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

const realDeletes = (fetchMock: ReturnType<typeof vi.fn>) =>
	fetchMock.mock.calls.filter(
		([u, i]) =>
			!String(u).includes('-preview/') && (i as RequestInit | undefined)?.method === 'DELETE'
	);

afterEach(() => vi.unstubAllGlobals());

describe('LocationCollectionChips remove flow', () => {
	it('asks the server what would happen, then deletes only after confirming', async () => {
		const fetchMock = mockFetch();
		render(LocationCollectionChips, { locationId: 'L1', canManage: true });
		await page.getByRole('button', { name: 'Remove from Lofoten' }).first().click();

		await expect.element(page.getByText(/will get their own copy/)).toBeVisible();
		expect(
			fetchMock.mock.calls.some(
				([u]) => String(u) === '/api/locations/L1/collections/C1/unlink-preview/'
			)
		).toBe(true);
		expect(realDeletes(fetchMock)).toHaveLength(0);

		await page.getByRole('button', { name: 'Remove', exact: true }).click();
		await vi.waitFor(() => expect(realDeletes(fetchMock)).toHaveLength(1));
	});

	it('shows the chip busy while the check runs, so a second click is not silently dropped', async () => {
		let answer: (value: Response) => void = () => {};
		const other = { ...row, id: 'C2', name: 'Alps' };
		vi.stubGlobal(
			'fetch',
			vi.fn(
				(url: string) =>
					new Promise<Response>((resolve) => {
						if (String(url).includes('-preview/')) answer = resolve;
						else resolve(Response.json([row, other]));
					})
			)
		);
		render(LocationCollectionChips, { locationId: 'L1', canManage: true });
		const lofoten = page.getByRole('button', { name: 'Remove from Lofoten' });
		const alps = page.getByRole('button', { name: 'Remove from Alps' });
		await lofoten.click();
		await expect.element(lofoten).toBeDisabled();
		await expect.element(lofoten).toHaveAttribute('aria-busy', 'true');
		await expect.element(alps).toBeDisabled();
		answer(
			Response.json({
				people_released: [sam],
				includes_you: false,
				visits_deleted: 0,
				others_uploads: 0,
				removed_placements: 1
			})
		);
		await expect.element(page.getByText(/will get their own copy/)).toBeVisible();
		await page.getByRole('button', { name: 'Cancel' }).click();
		await expect.element(lofoten).toBeEnabled();
		await expect.element(alps).toBeEnabled();
	});

	it('sends no DELETE when cancelled', async () => {
		const fetchMock = mockFetch();
		render(LocationCollectionChips, { locationId: 'L1', canManage: true });
		await page.getByRole('button', { name: 'Remove from Lofoten' }).first().click();
		await expect.element(page.getByText(/will get their own copy/)).toBeVisible();
		await page.getByRole('button', { name: 'Cancel' }).click();
		expect(realDeletes(fetchMock)).toHaveLength(0);
	});
});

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
		await page.getByRole('dialog').getByRole('button', { name: en.adventures.delete }).click();
		await vi.waitFor(() => expect(ondeleted).toHaveBeenCalled());
		const deletes = fetchMock.mock.calls.filter(
			([u, i]) => String(u) === '/api/locations/L1' && (i as RequestInit)?.method === 'DELETE'
		);
		expect(deletes).toHaveLength(1);
	});

	it('tells the page when the membership request is refused, and shows no chips', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response('{}', { status: 404 }))
		);
		const onunavailable = vi.fn();
		render(LocationCollectionChips, { locationId: 'L1', onunavailable });
		await vi.waitFor(() => expect(onunavailable).toHaveBeenCalledTimes(1));
		expect(page.getByRole('link').elements()).toHaveLength(0);
	});

	it('keeps the row when the membership request fails for another reason', async () => {
		const fetchMock = vi.fn(async () => new Response('{}', { status: 500 }));
		vi.stubGlobal('fetch', fetchMock);
		const onunavailable = vi.fn();
		render(LocationCollectionChips, { locationId: 'L1', onunavailable });
		await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
		await new Promise((r) => setTimeout(r, 50));
		expect(onunavailable).not.toHaveBeenCalled();
	});
});
