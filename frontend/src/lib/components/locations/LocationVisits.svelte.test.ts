import { afterEach, describe, expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import LocationVisits from './LocationVisits.svelte';
import { addToast } from '#lib/toasts.js';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: { user: { uuid: 'me', username: 'me' } } } }));
vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => {
	vi.unstubAllGlobals();
	vi.mocked(addToast).mockClear();
});

const me = { uuid: 'me', username: 'me', first_name: 'Mia', last_name: '', profile_pic: null };
const sam = { uuid: 'sam', username: 'sam', first_name: 'Sam', last_name: '', profile_pic: null };

function stubFetch(candidates: unknown[]) {
	const spy = vi.fn(async (url: string, init?: RequestInit) => {
		if (url.includes('/traveler-candidates/')) return Response.json(candidates);
		if (url === '/api/visits/' && init?.method === 'POST') {
			const body = JSON.parse(init.body as string);
			return Response.json(
				{ id: 'v1', activities: [], travelers: [me], ...body, location: 'L1' },
				{ status: 201 }
			);
		}
		return Response.json({});
	});
	vi.stubGlobal('fetch', spy);
	return spy;
}

async function addTodaysVisit(spy: ReturnType<typeof stubFetch>) {
	await vi.waitFor(() =>
		expect(spy.mock.calls.some(([u]) => String(u).includes('traveler-candidates'))).toBe(true)
	);
	await page.getByRole('button', { name: en.adventures.add_today_visit }).first().click();
	await vi.waitFor(() =>
		expect(spy.mock.calls.some(([u, i]) => u === '/api/visits/' && i?.method === 'POST')).toBe(true)
	);
	const [, init] = spy.mock.calls.find(([u, i]) => u === '/api/visits/' && i?.method === 'POST')!;
	return JSON.parse(init!.body as string);
}

describe('LocationVisits creating a visit', () => {
	it('names you when there is no one else to pick', async () => {
		const spy = stubFetch([me]);
		render(LocationVisits, { objectId: 'L1', visits: [] });
		expect((await addTodaysVisit(spy)).traveler_uuids).toEqual(['me']);
	});

	it('sends the picked list when the picker is shown', async () => {
		const spy = stubFetch([me, sam]);
		render(LocationVisits, { objectId: 'L1', visits: [] });
		await expect.element(page.getByText('Sam')).toBeVisible();
		expect((await addTodaysVisit(spy)).traveler_uuids).toEqual(['me']);
	});
});

describe('LocationVisits editing a visit', () => {
	const unseen = {
		id: 'v9',
		location: 'L1',
		start_date: '2026-06-01T00:00:00Z',
		end_date: '2026-06-02T00:00:00Z',
		timezone: 'UTC',
		notes: 'old',
		activities: [],
		travelers: [],
		you_went: false,
		collection: null,
		collection_name: null,
		created_at: '2026-06-01T00:00:00Z',
		updated_at: '2026-06-01T00:00:00Z'
	};

	function stubPatch() {
		const spy = vi.fn(async (url: string, init?: RequestInit) => {
			if (url.includes('/traveler-candidates/')) return Response.json([me, sam]);
			if (url === '/api/visits/v9/' && init?.method === 'PATCH')
				return Response.json({ ...unseen, ...JSON.parse(init.body as string) });
			return Response.json({});
		});
		vi.stubGlobal('fetch', spy);
		return spy;
	}

	it('saves a visit whose travelers are all hidden, without sending travelers', async () => {
		const spy = stubPatch();
		render(LocationVisits, { objectId: 'L1', visits: [unseen] });
		await expect.element(page.getByText('Sam')).toBeVisible();
		await page.getByTitle(en.adventures.edit_visit).click();
		const save = page.getByRole('button', { name: en.adventures.update_visit });
		await expect.element(save).toBeEnabled();
		// Saving without travelers is allowed here, so the picker raises no error.
		await expect.element(page.getByRole('alert')).not.toBeInTheDocument();
		await save.click();
		await vi.waitFor(() =>
			expect(spy.mock.calls.some(([, i]) => i?.method === 'PATCH')).toBe(true)
		);
		const [, init] = spy.mock.calls.find(([, i]) => i?.method === 'PATCH')!;
		expect(JSON.parse(init!.body as string)).not.toHaveProperty('traveler_uuids');
	});
});

describe('LocationVisits removing a visit', () => {
	const visit = (travelers: (typeof me)[]) => ({
		id: 'v1',
		location: 'L1',
		start_date: '2026-06-01T00:00:00Z',
		end_date: '2026-06-02T00:00:00Z',
		timezone: 'UTC',
		notes: '',
		activities: [],
		travelers,
		you_went: false,
		collection: null,
		collection_name: null,
		created_at: '2026-06-01T00:00:00Z',
		updated_at: '2026-06-01T00:00:00Z'
	});

	function stubDelete(answer: () => Promise<Response>) {
		const spy = vi.fn(async (url: string, init?: RequestInit) => {
			if (url.includes('/traveler-candidates/')) return Response.json([me, sam]);
			if (url.startsWith('/api/visits/v1/') && init?.method === 'DELETE') return answer();
			return Response.json({});
		});
		vi.stubGlobal('fetch', spy);
		return spy;
	}
	const deletes = (spy: ReturnType<typeof stubDelete>) =>
		spy.mock.calls.filter(([, i]) => i?.method === 'DELETE');

	it('closes only its own confirm on Escape, not the editor around it', async () => {
		const spy = stubDelete(async () => new Response(null, { status: 204 }));
		// Stands in for LocationModal's own Escape handler, further up the tree.
		const outer = vi.fn();
		const listen = (event: KeyboardEvent) => outer(event.key);
		document.addEventListener('keydown', listen);
		render(LocationVisits, { objectId: 'L1', visits: [visit([me, sam])] });
		await page.getByTitle(en.adventures.remove_visit).click();
		const confirm = page.getByRole('dialog', { name: en.visits.delete_visit_title });
		await expect.element(confirm).toBeVisible();
		// Focus is inside the confirm, so Escape is its own.
		const dialogEl = (await confirm.element()) as HTMLDialogElement;
		expect(dialogEl.contains(document.activeElement)).toBe(true);
		await userEvent.keyboard('{Escape}');
		await expect.element(confirm).not.toBeInTheDocument();
		expect(outer).not.toHaveBeenCalledWith('Escape');
		expect(deletes(spy)).toHaveLength(0);
		document.removeEventListener('keydown', listen);
	});

	it('keeps a visit you only came off, without you on it', async () => {
		stubDelete(async () => Response.json({ result: 'detached' }));
		render(LocationVisits, { objectId: 'L1', visits: [visit([me, sam])] });
		await page.getByTitle(en.adventures.remove_visit).click();
		await page.getByRole('button', { name: en.visits.remove_me_from_visit }).click();
		await expect
			.element(page.getByRole('button', { name: en.visits.i_was_there_too }))
			.toBeVisible();
		await expect.element(page.getByTitle(en.adventures.edit_visit)).toBeVisible();
		expect(addToast).toHaveBeenCalledWith('success', en.visits.removed_you);
	});

	it('drops a visit the server deleted', async () => {
		stubDelete(async () => new Response(null, { status: 204 }));
		render(LocationVisits, { objectId: 'L1', visits: [visit([me])] });
		await page.getByTitle(en.adventures.remove_visit).click();
		await expect.element(page.getByText(en.adventures.no_visits)).toBeVisible();
		expect(addToast).not.toHaveBeenCalledWith('error', expect.anything());
	});

	it('moves focus to the visits heading once the confirmed row is gone', async () => {
		stubDelete(async () => new Response(null, { status: 204 }));
		render(LocationVisits, { objectId: 'L1', visits: [visit([me, sam])] });
		await page.getByTitle(en.adventures.remove_visit).click();
		await page.getByRole('button', { name: en.visits.remove_me_from_visit }).click();
		await expect.element(page.getByText(en.adventures.no_visits)).toBeVisible();
		await vi.waitFor(() =>
			expect(document.activeElement?.textContent).toContain(en.adventures.visits)
		);
		expect(document.activeElement?.tagName).toBe('H3');
	});

	it('puts the visit back and says so when the request fails', async () => {
		stubDelete(async () => {
			throw new TypeError('Failed to fetch');
		});
		render(LocationVisits, { objectId: 'L1', visits: [visit([me])] });
		await page.getByTitle(en.adventures.remove_visit).click();
		await vi.waitFor(() => expect(addToast).toHaveBeenCalledWith('error', en.visits.remove_failed));
		await expect.element(page.getByTitle(en.adventures.edit_visit)).toBeVisible();
	});
});
