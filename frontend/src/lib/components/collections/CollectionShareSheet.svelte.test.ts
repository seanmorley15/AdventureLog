import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CollectionShareSheet from './CollectionShareSheet.svelte';
import { toasts } from '#lib/toasts.js';
import { get } from 'svelte/store';
import { copyToClipboard } from '#lib/index.js';

// The app barrel pulls in SvelteKit env modules that do not exist under the test runner.
vi.mock('#lib/index.js', () => ({ copyToClipboard: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const sharing = {
	owner: { uuid: 'o', username: 'owner', first_name: 'Olive', last_name: null, is_owner: true },
	members: [{ uuid: 'm1', username: 'sam', first_name: 'Sam', last_name: null, role: 'editor' }],
	invites: [],
	guest_links: [],
	visibility: 'private',
	story_groups: {},
	comment_access: 'none',
	share_secret: 's',
	allow_public_links: false
};

function mockFetch(previewVisits = 2) {
	const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
		const method = init?.method ?? 'GET';
		const json = (body: unknown, status = 200) =>
			new Response(JSON.stringify(body), {
				status,
				headers: { 'Content-Type': 'application/json' }
			});
		if (url.endsWith('/sharing/')) return json(sharing);
		if (url.includes('add-travelers') && url.includes('-preview/'))
			return json({
				visits: previewVisits,
				locations: previewVisits ? 1 : 0,
				candidates: [
					...Array.from({ length: previewVisits }, (_, index) => ({
						id: `v${index + 1}`,
						location_id: 'l1',
						location_name: `Hut ${index + 1}`,
						start_date: '2026-06-01',
						end_date: '2026-06-02',
						already_on: false
					})),
					{
						id: 'v9',
						location_id: 'l2',
						location_name: 'Lake',
						start_date: '2026-06-03',
						end_date: '2026-06-03',
						already_on: true
					}
				]
			});
		if (url.includes('add-travelers')) return json({ visits: 2, locations: 1 });
		if (url.includes('/removal-preview/')) return json({ locations: 1, others_uploads: 0 });
		if (method === 'DELETE') return new Response(null, { status: 204 });
		return json({});
	});
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

const real = (calls: unknown[][], method: string, part: string) =>
	calls.filter(
		([u, i]) =>
			String(u).includes(part) &&
			!String(u).includes('-preview/') &&
			(i as RequestInit | undefined)?.method === method
	);

afterEach(() => vi.unstubAllGlobals());

describe('CollectionShareSheet confirms', () => {
	// DeleteWarning dispatches close and then confirm after a 150ms delay; the real
	// request must still go out once.
	it('adds the person to the visits after the confirm', async () => {
		const fetchMock = mockFetch();
		render(CollectionShareSheet, {
			collection: {
				id: 'c1',
				name: 'Trip',
				shared_with: ['m1'],
				collaborators: [],
				is_public: false,
				type: 'trip'
			},
			onClose: vi.fn()
		});
		await page.getByRole('button', { name: "Add Sam to this trip's visits" }).click();
		await page.getByRole('button', { name: 'Add to 2 visits', exact: true }).click();
		await vi.waitFor(() =>
			expect(real(fetchMock.mock.calls, 'POST', '/add-travelers/')).toHaveLength(1)
		);
		const [, init] = real(fetchMock.mock.calls, 'POST', '/add-travelers/')[0];
		expect(JSON.parse(String((init as RequestInit).body))).toEqual({
			user_uuids: ['m1'],
			visit_ids: ['v1', 'v2']
		});
		const preview = fetchMock.mock.calls.find(([u]) =>
			String(u).includes('add-travelers-preview')
		)!;
		expect(preview[0]).toBe('/api/collections/c1/add-travelers-preview/?user_uuids=m1');
		expect(preview[1]?.method).toBe('GET');
	});

	it('removes the member after the confirm', async () => {
		const fetchMock = mockFetch();
		render(CollectionShareSheet, {
			collection: {
				id: 'c1',
				name: 'Trip',
				shared_with: ['m1'],
				collaborators: [],
				is_public: false,
				type: 'trip'
			},
			onClose: vi.fn()
		});
		await page.getByRole('button', { name: 'Remove Sam' }).click();
		await page.getByRole('button', { name: 'Remove', exact: true }).click();
		await vi.waitFor(() =>
			expect(real(fetchMock.mock.calls, 'DELETE', '/members/m1/')).toHaveLength(1)
		);
		const preview = fetchMock.mock.calls.find(([u]) => String(u).includes('removal-preview'))!;
		expect(preview[0]).toBe('/api/collections/c1/members/m1/removal-preview/');
		expect(preview[1]?.method).toBe('GET');
	});
});

describe('CollectionShareSheet add to visits', () => {
	const sheet = (type: 'trip' | 'folder') =>
		render(CollectionShareSheet, {
			collection: {
				id: 'c1',
				name: 'Trip',
				shared_with: ['m1'],
				collaborators: [],
				is_public: false,
				type
			},
			onClose: vi.fn()
		});

	it('is a text action before Remove, named for the member', async () => {
		mockFetch();
		sheet('trip');
		const add = page.getByRole('button', { name: "Add Sam to this trip's visits" });
		await expect.element(add).toHaveTextContent(en.share.add_to_visits);
		const remove = await page.getByRole('button', { name: 'Remove Sam' }).element();
		const order = (await add.element()).compareDocumentPosition(remove);
		expect(order & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
	});

	it('is not offered on a folder', async () => {
		mockFetch();
		sheet('folder');
		await expect.element(page.getByRole('button', { name: 'Remove Sam' })).toBeVisible();
		expect(
			page.getByRole('button', { name: "Add Sam to this trip's visits" }).elements()
		).toHaveLength(0);
	});

	it('says there is nothing to add them to when no logged visit is missing them', async () => {
		mockFetch(0);
		sheet('trip');
		await page.getByRole('button', { name: "Add Sam to this trip's visits" }).click();
		await vi.waitFor(() =>
			expect(get(toasts).map((toast: { message: string }) => toast.message)).toContain(
				"There are no logged visits Sam isn't already on."
			)
		);
	});
});

describe('CollectionShareSheet add to visits checklist', () => {
	const sheet = () =>
		render(CollectionShareSheet, {
			collection: {
				id: 'c1',
				name: 'Trip',
				shared_with: ['m1'],
				collaborators: [],
				is_public: false,
				type: 'trip'
			},
			onClose: vi.fn()
		});

	it('ticks every visit but those they are on, and sends only the ones left ticked', async () => {
		const fetchMock = mockFetch(3);
		sheet();
		await page.getByRole('button', { name: "Add Sam to this trip's visits" }).click();
		const dialog = page.getByRole('dialog', { name: en.share.add_to_visits_title });
		await expect.element(dialog.getByText('Hut 1')).toBeVisible();
		await expect.element(dialog.getByText('3 of 3 selected')).toBeVisible();
		const lake = dialog.getByRole('checkbox', { name: /Lake/ });
		await expect.element(lake).toBeChecked();
		await expect.element(lake).toBeDisabled();
		await expect.element(dialog.getByText(/Sam is already on it/)).toBeVisible();

		await dialog.getByRole('checkbox', { name: /Hut 2/ }).click();
		await expect.element(dialog.getByText('2 of 3 selected')).toBeVisible();
		await dialog.getByRole('button', { name: 'Add to 2 visits' }).click();
		await vi.waitFor(() =>
			expect(real(fetchMock.mock.calls, 'POST', '/add-travelers/')).toHaveLength(1)
		);
		const [, init] = real(fetchMock.mock.calls, 'POST', '/add-travelers/')[0];
		expect(JSON.parse(String((init as RequestInit).body)).visit_ids).toEqual(['v1', 'v3']);
	});

	it('selects none and all, and cannot add to nothing', async () => {
		const fetchMock = mockFetch(3);
		sheet();
		await page.getByRole('button', { name: "Add Sam to this trip's visits" }).click();
		const dialog = page.getByRole('dialog', { name: en.share.add_to_visits_title });
		await dialog.getByRole('button', { name: en.visits.select_none }).click();
		await expect.element(dialog.getByText('0 of 3 selected')).toBeVisible();
		await expect.element(dialog.getByRole('button', { name: 'Add to visits' })).toBeDisabled();
		await dialog.getByRole('button', { name: en.visits.select_all }).click();
		await expect.element(dialog.getByText('3 of 3 selected')).toBeVisible();
		expect(real(fetchMock.mock.calls, 'POST', '/add-travelers/')).toHaveLength(0);
	});
});

describe('CollectionShareSheet sharing clarity', () => {
	function open(body: Record<string, unknown>) {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => Response.json({ ...sharing, allow_public_links: true, ...body }))
		);
		vi.mocked(copyToClipboard).mockClear();
		toasts.set([]);
		render(CollectionShareSheet, {
			collection: {
				id: 'c1',
				name: 'Trip',
				shared_with: [],
				collaborators: [],
				is_public: false,
				type: 'trip'
			},
			onClose: vi.fn()
		});
	}

	it('warns when a new guest link would be an editor link', async () => {
		open({});
		await page.getByRole('tab', { name: /guest links/i }).click();
		await expect
			.element(page.getByText('Anyone with this link can change the plan.'))
			.not.toBeInTheDocument();
		await page.getByLabelText('Role').selectOptions('editor');
		await expect
			.element(page.getByText('Anyone with this link can change the plan.'))
			.toBeVisible();
		await page.getByLabelText('Role').selectOptions('viewer');
		await expect
			.element(page.getByText('Anyone with this link can change the plan.'))
			.not.toBeInTheDocument();
	});

	it('names the guest link and says which link was copied', async () => {
		open({
			guest_links: [
				{ id: 'g1', token: 't', role: 'viewer', label: '', is_active: true, expires_at: null }
			]
		});
		await page.getByRole('tab', { name: /guest links/i }).click();
		await expect.element(page.getByText('Full plan (guest link)')).toBeVisible();
		await page.getByRole('button', { name: 'Copy link' }).click();
		await vi.waitFor(() =>
			expect(get(toasts).map((toast: { message: string }) => toast.message)).toContain(
				'Full plan guest link copied'
			)
		);
	});

	it('names the story link and says which link was copied', async () => {
		open({ visibility: 'public' });
		await page.getByRole('tab', { name: /story/i }).click();
		await expect.element(page.getByLabelText('Read-only story')).toBeVisible();
		await page.getByRole('button', { name: 'Copy', exact: true }).click();
		await vi.waitFor(() =>
			expect(get(toasts).map((toast: { message: string }) => toast.message)).toContain(
				'Read-only story link copied'
			)
		);
	});
});
