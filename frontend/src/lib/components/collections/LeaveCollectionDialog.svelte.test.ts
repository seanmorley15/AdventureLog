import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import LeaveCollectionDialog from './LeaveCollectionDialog.svelte';
import { toasts } from '#lib/toasts.js';
import { get } from 'svelte/store';

const toastMessages = () => get(toasts).map((toast) => toast.message);

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

function mockFetch(preview: { locations: number; others_uploads: number; my_uploads?: number }) {
	const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
		_url.includes('-preview/')
			? new Response(JSON.stringify(preview), { status: 200 })
			: new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
	);
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe('LeaveCollectionDialog', () => {
	it('offers copies by default, warns about others uploads and sends keep_copies', async () => {
		const fetchMock = mockFetch({ locations: 3, others_uploads: 2 });
		const onleft = vi.fn();
		render(LeaveCollectionDialog, { collectionId: 'c1', onclose: vi.fn(), onleft });

		await expect
			.element(page.getByRole('dialog', { name: en.adventures.leave_collection }))
			.toBeVisible();
		const keep = page.getByRole('checkbox');
		await expect.element(keep).toBeChecked();
		await expect.element(page.getByText(/Keep your own copies of the 3 locations/)).toBeVisible();
		await expect
			.element(page.getByText(/2 photos, files or activities added by other/))
			.toBeVisible();

		await keep.click();
		await expect
			.element(
				page.getByText(
					/These locations will leave your map, along with the photos, files and activities you added to them/
				)
			)
			.toBeVisible();
		await page.getByRole('button', { name: 'Leave', exact: true }).click();

		await vi.waitFor(() => expect(onleft).toHaveBeenCalledWith('c1'));
		expect(String(fetchMock.mock.calls[0][0])).toBe('/api/collections/c1/leave-preview/');
		expect(fetchMock.mock.calls[0][1]?.method ?? 'GET').toBe('GET');
		const post = fetchMock.mock.calls.find(([url]) => !String(url).includes('-preview/'))!;
		expect(JSON.parse(post[1]!.body as string)).toEqual({
			keep_copies: false,
			take_uploads: false
		});
	});

	it('hides the checkbox when there are no locations to keep', async () => {
		mockFetch({ locations: 0, others_uploads: 0 });
		render(LeaveCollectionDialog, { collectionId: 'c1', onclose: vi.fn(), onleft: vi.fn() });
		await expect.element(page.getByRole('button', { name: 'Leave', exact: true })).toBeVisible();
		await expect.element(page.getByRole('checkbox')).not.toBeInTheDocument();
	});

	it('keeps Leave disabled until the preview loads', async () => {
		let release: (r: Response) => void = () => {};
		vi.stubGlobal(
			'fetch',
			vi.fn(() => new Promise<Response>((resolve) => (release = resolve)))
		);
		render(LeaveCollectionDialog, { collectionId: 'c1', onclose: vi.fn(), onleft: vi.fn() });
		await expect.element(page.getByRole('button', { name: 'Leave', exact: true })).toBeDisabled();
		release(new Response(JSON.stringify({ locations: 1, others_uploads: 0 }), { status: 200 }));
		await expect.element(page.getByRole('button', { name: 'Leave', exact: true })).toBeEnabled();
	});

	it('shows an error when the preview fails and retry reloads it', async () => {
		let calls = 0;
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => {
				calls += 1;
				return calls === 1
					? new Response(JSON.stringify({ detail: 'Nope' }), { status: 500 })
					: new Response(JSON.stringify({ locations: 2, others_uploads: 0 }), { status: 200 });
			})
		);
		render(LeaveCollectionDialog, { collectionId: 'c1', onclose: vi.fn(), onleft: vi.fn() });
		await expect.element(page.getByRole('alert')).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Leave', exact: true })).toBeDisabled();
		await page.getByRole('button', { name: 'Try again' }).click();
		await expect.element(page.getByRole('checkbox')).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Leave', exact: true })).toBeEnabled();
	});

	it('sends only one POST on a double click', async () => {
		const fetchMock = mockFetch({ locations: 1, others_uploads: 0 });
		render(LeaveCollectionDialog, { collectionId: 'c1', onclose: vi.fn(), onleft: vi.fn() });
		const leave = page.getByRole('button', { name: 'Leave', exact: true });
		await expect.element(leave).toBeEnabled();
		const el = (await leave.element()) as HTMLButtonElement;
		el.click();
		el.click();
		await vi.waitFor(() =>
			expect(fetchMock.mock.calls.filter(([u]) => !String(u).includes('-preview/'))).toHaveLength(1)
		);
	});
});

describe('LeaveCollectionDialog wording', () => {
	beforeEach(() => toasts.set([]));

	it('names a trip a trip, in the title and the text', async () => {
		mockFetch({ locations: 0, others_uploads: 0 });
		render(LeaveCollectionDialog, {
			collectionId: 'c1',
			kind: 'trip',
			onclose: vi.fn(),
			onleft: vi.fn()
		});
		await expect
			.element(page.getByRole('dialog', { name: en.adventures.leave_trip }))
			.toBeVisible();
		await expect.element(page.getByText(en.adventures.leave_trip_warning)).toBeVisible();
	});

	it('names a folder a collection, in the title and the text', async () => {
		mockFetch({ locations: 0, others_uploads: 0 });
		render(LeaveCollectionDialog, {
			collectionId: 'c1',
			kind: 'folder',
			onclose: vi.fn(),
			onleft: vi.fn()
		});
		await expect
			.element(page.getByRole('dialog', { name: en.adventures.leave_collection }))
			.toBeVisible();
		await expect.element(page.getByText(en.adventures.leave_collection_warning)).toBeVisible();
		expect(en.adventures.leave_collection_warning).not.toMatch(/trip/);
	});

	it('says how many locations were copied to your account once you left', async () => {
		mockFetch({ locations: 3, others_uploads: 0 });
		const onleft = vi.fn();
		render(LeaveCollectionDialog, { collectionId: 'c1', kind: 'trip', onclose: vi.fn(), onleft });
		await page.getByRole('button', { name: 'Leave', exact: true }).click();
		await vi.waitFor(() => expect(onleft).toHaveBeenCalled());
		expect(toastMessages()).toContain('3 locations were copied to your account.');
	});

	it('says nothing about copies when you chose not to keep them', async () => {
		mockFetch({ locations: 3, others_uploads: 0 });
		const onleft = vi.fn();
		render(LeaveCollectionDialog, { collectionId: 'c1', kind: 'trip', onclose: vi.fn(), onleft });
		await page.getByRole('checkbox').click();
		await page.getByRole('button', { name: 'Leave', exact: true }).click();
		await vi.waitFor(() => expect(onleft).toHaveBeenCalled());
		expect(toastMessages()).toContain(en.adventures.left_collection_message);
		expect(toastMessages().filter((m) => /copied/.test(m))).toHaveLength(0);
	});
});

describe('LeaveCollectionDialog your own uploads', () => {
	const posted = (fetchMock: ReturnType<typeof vi.fn>) =>
		JSON.parse(
			fetchMock.mock.calls.find(([url]) => !String(url).includes('-preview/'))![1]!.body as string
		);

	it('offers to take your uploads, on by default, saying others stay, and sends take_uploads', async () => {
		const fetchMock = mockFetch({ locations: 2, others_uploads: 0, my_uploads: 4 });
		const onleft = vi.fn();
		render(LeaveCollectionDialog, { collectionId: 'c1', kind: 'trip', onclose: vi.fn(), onleft });
		const take = page.getByRole('checkbox', { name: /Take my own uploads out of this trip/ });
		await expect.element(take).toBeChecked();
		await expect.element(page.getByText(/4 photos, files or activities/)).toBeVisible();
		await expect
			.element(page.getByText(/Photos and files other people added stay where they are/))
			.toBeVisible();
		await page.getByRole('button', { name: 'Leave', exact: true }).click();
		await vi.waitFor(() => expect(onleft).toHaveBeenCalled());
		expect(posted(fetchMock)).toEqual({ keep_copies: true, take_uploads: true });
	});

	it('leaves them on the trip when unticked', async () => {
		const fetchMock = mockFetch({ locations: 2, others_uploads: 0, my_uploads: 1 });
		const onleft = vi.fn();
		render(LeaveCollectionDialog, { collectionId: 'c1', kind: 'trip', onclose: vi.fn(), onleft });
		await page.getByRole('checkbox', { name: /Take my own upload out of this trip/ }).click();
		await page.getByRole('button', { name: 'Leave', exact: true }).click();
		await vi.waitFor(() => expect(onleft).toHaveBeenCalled());
		expect(posted(fetchMock)).toEqual({ keep_copies: true, take_uploads: false });
	});

	it('is hidden when you have none, and when you keep no copies', async () => {
		mockFetch({ locations: 2, others_uploads: 0, my_uploads: 0 });
		render(LeaveCollectionDialog, { collectionId: 'c1', onclose: vi.fn(), onleft: vi.fn() });
		await expect.element(page.getByText(/Keep your own copies/)).toBeVisible();
		expect(page.getByRole('checkbox').elements()).toHaveLength(1);
		document.body.innerHTML = '';

		mockFetch({ locations: 2, others_uploads: 0, my_uploads: 3 });
		render(LeaveCollectionDialog, { collectionId: 'c1', onclose: vi.fn(), onleft: vi.fn() });
		await expect
			.element(page.getByRole('checkbox', { name: /Take my own uploads out of this collection/ }))
			.toBeChecked();
		await page.getByRole('checkbox', { name: /Keep your own copies/ }).click();
		await expect
			.element(page.getByRole('checkbox', { name: /Take my own uploads/ }))
			.not.toBeInTheDocument();
	});
});
