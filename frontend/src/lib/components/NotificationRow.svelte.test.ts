import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../locales/en.json';
import NotificationRow from './NotificationRow.svelte';
import { toasts } from '#lib/toasts.js';
import { get } from 'svelte/store';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const single = {
	id: 'n1',
	kind: 'visit_traveler_added',
	actor: { name: 'Mia Lee', username: null, profile_pic: null, can_view_profile: false },
	visit_id: 'v1',
	location_id: 'l1',
	location_name: 'Hut',
	collection_id: 'c1',
	collection_name: 'Lofoten',
	count: 1,
	locations: 1,
	start_date: '2026-06-02',
	end_date: '2026-06-02',
	created_at: new Date().toISOString(),
	read: false
} as never;

afterEach(() => vi.unstubAllGlobals());

const json = (body: unknown, status = 200) =>
	new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

/** The visit read answers with ``travelers``; the leave with 204 (or ``leaveStatus``). */
function mockVisit(travelers: unknown[] | undefined, leaveStatus = 204) {
	const fetchSpy = vi.fn(async (url: string) =>
		url.endsWith('/leave/')
			? leaveStatus === 204
				? new Response(null, { status: 204 })
				: json({}, leaveStatus)
			: json({ id: 'v1', travelers })
	);
	vi.stubGlobal('fetch', fetchSpy);
	return fetchSpy;
}

const leaves = (spy: ReturnType<typeof vi.fn>) =>
	spy.mock.calls.filter(([url]) => String(url).endsWith('/leave/'));

describe('NotificationRow', () => {
	it('asks first when you are the only one on the visit, since leaving deletes it', async () => {
		const fetchSpy = mockVisit([{ uuid: 'me' }]);
		const onremoved = vi.fn();
		render(NotificationRow, { item: single, onremoved });
		await page.getByRole('button', { name: en.visits.i_wasnt_there }).click();
		const dialog = page.getByRole('dialog', { name: en.visits.delete_visit_title });
		await expect.element(dialog).toBeVisible();
		await expect.element(dialog.getByText(en.visits.last_traveler_warning)).toBeVisible();
		expect(leaves(fetchSpy)).toHaveLength(0);
		await page.getByRole('button', { name: en.visits.remove_me_from_visit }).click();
		await vi.waitFor(() => expect(onremoved).toHaveBeenCalledWith(single));
		expect(leaves(fetchSpy)).toHaveLength(1);
	});

	it('leaves you on the visit when that confirm is cancelled', async () => {
		const fetchSpy = mockVisit([{ uuid: 'me' }]);
		render(NotificationRow, { item: single });
		await page.getByRole('button', { name: en.visits.i_wasnt_there }).click();
		await page.getByRole('button', { name: en.adventures.cancel, exact: true }).first().click();
		await expect
			.element(page.getByRole('dialog', { name: en.visits.delete_visit_title }))
			.not.toBeInTheDocument();
		expect(leaves(fetchSpy)).toHaveLength(0);
	});
});

describe('NotificationRow review of a summary', () => {
	const visits = [
		{
			id: 'a',
			location_name: 'Hut',
			start_date: '2026-06-01',
			end_date: '2026-06-02',
			still_on: true,
			only_traveler: false
		},
		{
			id: 'b',
			location_name: 'Lake',
			start_date: '2026-06-03',
			end_date: '2026-06-03',
			still_on: true,
			only_traveler: true
		},
		{
			id: 'c',
			location_name: 'Gone',
			start_date: '2026-06-04',
			end_date: '2026-06-04',
			still_on: false,
			only_traveler: false
		}
	];
	const summaryItem = { ...(single as object), count: 3, visit_id: null, visits } as never;

	function mockLeave(body: unknown, status = 200) {
		const spy = vi.fn(async (_url: string, _init?: RequestInit) => json(body, status));
		vi.stubGlobal('fetch', spy);
		return spy;
	}

	it('leaves the picked visits in one request, says what happened, and updates the row', async () => {
		const spy = mockLeave({ left: ['a'], deleted: [], skipped: [] });
		const onremoved = vi.fn();
		render(NotificationRow, { item: summaryItem, onremoved });
		await page.getByRole('button', { name: en.notifications.review }).click();
		await page.getByRole('checkbox', { name: /Hut/ }).click();
		await page.getByRole('button', { name: en.notifications.remove_me_from_selected }).click();
		await vi.waitFor(() => expect(spy).toHaveBeenCalledOnce());
		const [url, init] = spy.mock.calls[0];
		expect(url).toBe('/api/notifications/n1/leave-visits/');
		expect(init?.method).toBe('POST');
		expect(JSON.parse(String(init?.body))).toEqual({ visit_ids: ['a'] });
		await vi.waitFor(() =>
			expect(get(toasts).map((toast: { message: string }) => toast.message)).toContain(
				'You are off 1 visit.'
			)
		);
		await expect.element(page.getByRole('checkbox', { name: /Hut/ })).not.toBeInTheDocument();
		await expect.element(page.getByRole('checkbox', { name: /Lake/ })).toBeVisible();
		expect(onremoved).not.toHaveBeenCalled();
	});
});
