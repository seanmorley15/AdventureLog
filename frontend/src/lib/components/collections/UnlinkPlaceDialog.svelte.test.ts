import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { flushSync } from 'svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import UnlinkPlaceDialog from './UnlinkPlaceDialog.svelte';
import { addToast } from '#lib/toasts.js';

vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const sam = { uuid: 's', username: 'sam', first_name: 'Sam', last_name: null, profile_pic: null };
const quietPreview = {
	people_released: [],
	includes_you: false,
	visits_deleted: 0,
	others_uploads: 0,
	removed_placements: 0
};

function mockFetch(preview: object = quietPreview, removed = 2) {
	const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
		if (String(url).includes('-preview/'))
			return new Response(JSON.stringify(preview), { status: 200 });
		return new Response(JSON.stringify({ linked: false, removed_placements: removed }), {
			status: 200,
			headers: { 'Content-Type': 'application/json' }
		});
	});
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

const real = (fetchMock: ReturnType<typeof vi.fn>) =>
	fetchMock.mock.calls.filter(
		([u, i]) =>
			!String(u).includes('-preview/') && (i as RequestInit | undefined)?.method === 'DELETE'
	);

const props = () => ({
	locationId: 'L1',
	collectionId: 'C1',
	collectionName: 'Lofoten',
	onunlinked: vi.fn(),
	onclose: vi.fn()
});

afterEach(() => {
	vi.unstubAllGlobals();
	vi.mocked(addToast).mockClear();
});

const undoOf = (p: { onunlinked: ReturnType<typeof vi.fn> }) =>
	p.onunlinked.mock.calls[0]?.[1] as { label: string; run: () => Promise<void> } | undefined;

describe('UnlinkPlaceDialog', () => {
	it('fetches the preview first and sends the real DELETE only after Remove', async () => {
		const fetchMock = mockFetch({
			...quietPreview,
			people_released: [sam],
			visits_deleted: 1,
			others_uploads: 2,
			removed_placements: 2
		});
		const p = props();
		render(UnlinkPlaceDialog, p);

		await expect
			.element(
				page.getByText('1 person who traveled there will get their own copy, with their visits.')
			)
			.toBeVisible();
		await expect.element(page.getByText('Sam')).toBeVisible();
		await expect
			.element(page.getByText('It also leaves 2 stops on the plan of Lofoten.'))
			.toBeVisible();
		expect(String(fetchMock.mock.calls[0][0])).toBe(
			'/api/locations/L1/collections/C1/unlink-preview/'
		);
		expect((fetchMock.mock.calls[0][1] as RequestInit | undefined)?.method ?? 'GET').toBe('GET');
		expect(real(fetchMock)).toHaveLength(0);

		await page.getByRole('button', { name: 'Remove', exact: true }).click();
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalledWith(2, undefined));
		expect(real(fetchMock)).toHaveLength(1);
		expect(String(real(fetchMock)[0][0])).toBe('/api/locations/L1/collections/C1/');
	});

	it('sends nothing when cancelled', async () => {
		const fetchMock = mockFetch({ ...quietPreview, people_released: [sam] });
		const p = props();
		render(UnlinkPlaceDialog, p);
		await expect.element(page.getByText(/will get their own copy/)).toBeVisible();
		await page.getByRole('button', { name: 'Cancel' }).click();
		await vi.waitFor(() => expect(p.onclose).toHaveBeenCalled());
		expect(real(fetchMock)).toHaveLength(0);
		expect(p.onunlinked).not.toHaveBeenCalled();
	});

	it('sends one DELETE on a double click', async () => {
		const fetchMock = mockFetch({ ...quietPreview, people_released: [sam] });
		render(UnlinkPlaceDialog, props());
		const remove = page.getByRole('button', { name: 'Remove', exact: true });
		await expect.element(remove).toBeEnabled();
		const el = (await remove.element()) as HTMLButtonElement;
		el.click();
		el.click();
		await vi.waitFor(() => expect(real(fetchMock)).toHaveLength(1));
	});

	it('blocks Remove when the preview fails, and retry loads it', async () => {
		let calls = 0;
		const fetchMock = vi.fn(async (url: string) => {
			if (!String(url).includes('-preview/')) return new Response('{}', { status: 200 });
			calls += 1;
			return calls === 1
				? new Response('{}', { status: 500 })
				: new Response(JSON.stringify({ ...quietPreview, people_released: [sam] }), {
						status: 200
					});
		});
		vi.stubGlobal('fetch', fetchMock);
		render(UnlinkPlaceDialog, props());
		await expect.element(page.getByRole('alert')).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Remove', exact: true })).toBeDisabled();
		await page.getByRole('button', { name: 'Try again' }).click();
		await expect.element(page.getByText(/will get their own copy/)).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Remove', exact: true })).toBeEnabled();
		expect(real(fetchMock)).toHaveLength(0);
	});

	it('removes without a dialog when nobody is affected and the plan is light', async () => {
		const fetchMock = mockFetch();
		const p = props();
		render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalled());
		expect(real(fetchMock)).toHaveLength(1);
		expect(p.onclose).toHaveBeenCalled();
	});

	it('still asks when only the plan is affected beyond the quiet limit', async () => {
		mockFetch({ ...quietPreview, removed_placements: 3 });
		const p = { ...props(), quietPlacements: 1 };
		render(UnlinkPlaceDialog, p);
		await expect
			.element(page.getByText('It also leaves 3 stops on the plan of Lofoten.'))
			.toBeVisible();
		expect(p.onunlinked).not.toHaveBeenCalled();
	});

	it('unlinks the row it previewed even when the host switches rows while it loads', async () => {
		let release: () => void = () => {};
		const gate = new Promise<void>((resolve) => (release = resolve));
		const fetchMock = vi.fn(async (url: string) => {
			if (String(url).includes('-preview/')) {
				await gate;
				return new Response(JSON.stringify(quietPreview), { status: 200 });
			}
			return new Response(JSON.stringify({ linked: false, removed_placements: 0 }), {
				status: 200,
				headers: { 'Content-Type': 'application/json' }
			});
		});
		vi.stubGlobal('fetch', fetchMock);
		const p = $state(props());
		render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
		// A second remove click on another row while the quiet dialog is still shut.
		p.collectionId = 'C2';
		p.collectionName = 'Senja';
		flushSync();
		release();
		await vi.waitFor(() => expect(real(fetchMock)).toHaveLength(1));
		expect(String(real(fetchMock)[0][0])).toBe('/api/locations/L1/collections/C1/');
	});

	it('stays open with the button usable again when the real DELETE fails', async () => {
		const fetchMock = vi.fn(async (url: string) =>
			String(url).includes('-preview/')
				? new Response(JSON.stringify({ ...quietPreview, people_released: [sam] }), { status: 200 })
				: new Response('{}', { status: 403 })
		);
		vi.stubGlobal('fetch', fetchMock);
		const p = props();
		render(UnlinkPlaceDialog, p);
		await page.getByRole('button', { name: 'Remove', exact: true }).click();
		await vi.waitFor(() => expect(real(fetchMock)).toHaveLength(1));
		await expect.element(page.getByRole('button', { name: 'Remove', exact: true })).toBeEnabled();
		expect(p.onunlinked).not.toHaveBeenCalled();
	});
});

describe('UnlinkPlaceDialog intro', () => {
	const busy = { ...quietPreview, people_released: [sam] };

	it('says it stays with the trip owner only when a collaborator added it', async () => {
		mockFetch(busy);
		render(UnlinkPlaceDialog, { ...props(), addedByCollaborator: true });
		await expect
			.element(page.getByText(/This location will no longer be part of Lofoten\. A collaborator/))
			.toBeVisible();
	});

	it('leaves that out when the owner added it', async () => {
		mockFetch(busy);
		render(UnlinkPlaceDialog, props());
		await expect
			.element(page.getByText('This location will no longer be part of Lofoten.', { exact: true }))
			.toBeVisible();
		expect(page.getByText(/A collaborator added it/).elements()).toHaveLength(0);
	});
});

describe('UnlinkPlaceDialog for a collaborator who added the location', () => {
	it("always asks when it would land on the trip owner's account, even with nobody affected", async () => {
		const fetchMock = mockFetch();
		const p = { ...props(), addedByCollaborator: true, ownerUuid: 'owner', meUuid: 'me' };
		render(UnlinkPlaceDialog, p);
		await expect.element(page.getByText(/A collaborator added it/)).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Remove', exact: true })).toBeEnabled();
		expect(p.onunlinked).not.toHaveBeenCalled();
		expect(real(fetchMock)).toHaveLength(0);
	});

	it('still removes quietly for the owner of the location', async () => {
		mockFetch();
		const p = { ...props(), addedByCollaborator: true, ownerUuid: 'me', meUuid: 'me' };
		render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalled());
	});

	it('offers Delete location next to Remove when they may delete it', async () => {
		mockFetch();
		const ondelete = vi.fn();
		const p = {
			...props(),
			addedByCollaborator: true,
			ownerUuid: 'owner',
			meUuid: 'me',
			canDelete: true,
			ondelete
		};
		render(UnlinkPlaceDialog, p);
		await page.getByRole('button', { name: en.adventures.delete_location_short }).click();
		expect(ondelete).toHaveBeenCalledOnce();
		expect(p.onunlinked).not.toHaveBeenCalled();
	});

	it('does not offer Delete location without the right to delete', async () => {
		mockFetch();
		const p = { ...props(), addedByCollaborator: true, ownerUuid: 'owner', meUuid: 'me' };
		render(UnlinkPlaceDialog, { ...p, ondelete: vi.fn() });
		await expect.element(page.getByRole('button', { name: 'Remove', exact: true })).toBeEnabled();
		expect(
			page.getByRole('button', { name: en.adventures.delete_location_short }).elements()
		).toHaveLength(0);
	});
});

describe('UnlinkPlaceDialog undo', () => {
	it('hands the host an Undo after a quiet unlink; it re-links once, even pressed twice', async () => {
		const fetchMock = mockFetch(quietPreview, 0);
		const p = props();
		render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalled());
		const action = undoOf(p);
		expect(action?.label).toBe(en.collection.undo);
		// The dialog leaves the toast to the host: one toast, not two.
		expect(addToast).not.toHaveBeenCalled();
		const posts = () =>
			fetchMock.mock.calls.filter(([, i]) => (i as RequestInit | undefined)?.method === 'POST');
		expect(posts()).toHaveLength(0);
		await action!.run();
		await action!.run();
		expect(posts()).toHaveLength(1);
		expect(String(posts()[0][0])).toBe('/api/locations/L1/collections/C1/');
	});

	it('calls onrelinked once Undo has re-linked', async () => {
		mockFetch(quietPreview, 0);
		const onrelinked = vi.fn();
		const p = { ...props(), onrelinked };
		render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalled());
		await undoOf(p)!.run();
		expect(onrelinked).toHaveBeenCalledTimes(1);
	});

	it('does not throw when Undo runs after the dialog is gone', async () => {
		mockFetch(quietPreview, 0);
		const p = props();
		const view = await render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalled());
		view.unmount();
		await expect(undoOf(p)!.run()).resolves.toBeUndefined();
	});

	it('offers no Undo when a single plan stop goes with it', async () => {
		mockFetch({ ...quietPreview, removed_placements: 1 }, 1);
		const p = { ...props(), quietPlacements: 1 };
		render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalledWith(1, undefined));
	});

	it('offers no Undo when the server removed stops the preview did not show', async () => {
		mockFetch(quietPreview, 2);
		const p = props();
		render(UnlinkPlaceDialog, p);
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalledWith(2, undefined));
	});

	it('offers no Undo when the dialog asked first', async () => {
		mockFetch({ ...quietPreview, people_released: [sam] });
		const p = props();
		render(UnlinkPlaceDialog, p);
		await page.getByRole('button', { name: 'Remove', exact: true }).click();
		await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalled());
		expect(undoOf(p)).toBeUndefined();
	});

	describe('several locations at once', () => {
		const bulkProps = () => ({
			locationIds: ['L1', 'L2', 'L3'],
			collectionId: 'C1',
			collectionName: 'Lofoten',
			onunlinked: vi.fn(),
			onclose: vi.fn()
		});
		const bulkFetch = (preview: object, removed = 0) => {
			const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
				const body = init?.body ? JSON.parse(String(init.body)) : null;
				if (String(url).endsWith('/locations/unlink/'))
					return Response.json(
						body.preview
							? preview
							: { unlinked: body.location_ids.length, removed_placements: removed }
					);
				return Response.json({ linked: true });
			});
			vi.stubGlobal('fetch', fetchMock);
			return fetchMock;
		};
		const unlinkCalls = (m: ReturnType<typeof vi.fn>) =>
			m.mock.calls
				.filter(([u]) => String(u).endsWith('/locations/unlink/'))
				.map(([, i]) => JSON.parse(String((i as RequestInit).body)));

		it('previews the whole selection, then removes it with one request', async () => {
			const fetchMock = bulkFetch(
				{
					...quietPreview,
					travelers_losing_access: [sam],
					people_released: [sam],
					places: 2,
					removed_placements: 3
				},
				3
			);
			const p = bulkProps();
			render(UnlinkPlaceDialog, p);
			await expect
				.element(page.getByText('It also leaves 3 stops on the plan of Lofoten.'))
				.toBeVisible();
			expect(unlinkCalls(fetchMock)).toEqual([{ location_ids: ['L1', 'L2', 'L3'], preview: true }]);
			await page.getByRole('button', { name: 'Remove', exact: true }).click();
			await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalledWith(3, undefined));
			expect(unlinkCalls(fetchMock)).toHaveLength(2);
			expect(unlinkCalls(fetchMock)[1]).toEqual({
				location_ids: ['L1', 'L2', 'L3'],
				preview: false
			});
		});

		it('is quiet with nobody affected and no stops: runs at once and Undo relinks all', async () => {
			const fetchMock = bulkFetch(quietPreview, 0);
			const p = bulkProps();
			render(UnlinkPlaceDialog, p);
			await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalled());
			const undo = undoOf(p)!;
			expect(undo.label).toBe('Undo');
			await undo.run();
			const links = fetchMock.mock.calls.filter(
				([u, i]) => String(u).startsWith('/api/locations/') && (i as RequestInit)?.method === 'POST'
			);
			expect(links.map(([u]) => String(u))).toEqual([
				'/api/locations/L1/collections/C1/',
				'/api/locations/L2/collections/C1/',
				'/api/locations/L3/collections/C1/'
			]);
		});

		it('shows the refusal and removes nothing when the preview is a 403', async () => {
			const fetchMock = vi.fn(async () =>
				Response.json({ error: 'Only the location owner can remove it.' }, { status: 403 })
			);
			vi.stubGlobal('fetch', fetchMock);
			const p = bulkProps();
			render(UnlinkPlaceDialog, p);
			await expect.element(page.getByRole('alert')).toBeVisible();
			await expect
				.element(page.getByRole('button', { name: 'Remove', exact: true }))
				.toBeDisabled();
			expect(unlinkCalls(fetchMock).every((b) => b.preview === true)).toBe(true);
			expect(p.onunlinked).not.toHaveBeenCalled();
		});

		it('offers no Undo when the server removed plan stops after a quiet preview', async () => {
			bulkFetch(quietPreview, 2);
			const p = bulkProps();
			render(UnlinkPlaceDialog, p);
			await vi.waitFor(() => expect(p.onunlinked).toHaveBeenCalledWith(2, undefined));
		});
	});
});
