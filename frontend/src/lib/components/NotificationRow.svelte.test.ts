import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init, locale } from 'svelte-i18n';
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
	it('says who added you, where, and links to the place', async () => {
		render(NotificationRow, { item: single });
		await expect.element(page.getByText('Mia Lee added you to a visit at Hut')).toBeVisible();
		await expect.element(page.getByRole('link')).toHaveAttribute('href', '/locations/l1');
		await expect
			.element(page.getByRole('img', { name: en.notifications.unread }))
			.toBeInTheDocument();
	});

	const planned = (extra: object = {}) =>
		({
			...(single as object),
			pending: 1,
			start_date: '2099-06-02',
			end_date: '2099-06-02',
			...extra
		}) as never;

	it('words a future visit as planned and lets you say you are going', async () => {
		const fetchSpy = vi.fn(async (_url: string, _init?: RequestInit) => json({ id: 'v1' }));
		vi.stubGlobal('fetch', fetchSpy);
		const onremoved = vi.fn();
		render(NotificationRow, { item: planned(), onremoved });
		await expect
			.element(page.getByText('Mia Lee added you to a planned visit at Hut'))
			.toBeVisible();
		await expect.element(page.getByText(en.notifications.pending_planned)).toBeVisible();
		await expect
			.element(page.getByRole('button', { name: en.notifications.not_going }))
			.toBeVisible();

		await page.getByRole('button', { name: en.notifications.im_going }).click();
		await expect.element(page.getByText(en.notifications.you_are_going)).toBeVisible();
		expect(fetchSpy.mock.calls[0][0]).toBe('/api/visits/v1/confirm/');
		expect(JSON.parse(String(fetchSpy.mock.calls[0][1]?.body))).toEqual({ went: true });
		expect(page.getByRole('button', { name: en.notifications.im_going }).elements()).toHaveLength(
			0
		);
		expect(onremoved).not.toHaveBeenCalled();
	});

	it('keeps "remove me" for a started visit still waiting on you', async () => {
		render(NotificationRow, { item: planned({ start_date: '2020-06-02' }) });
		await expect.element(page.getByText(en.notifications.pending_confirmation)).toBeVisible();
		await expect
			.element(page.getByRole('button', { name: en.notifications.remove_me }))
			.toBeVisible();
		expect(page.getByRole('button', { name: en.notifications.im_going }).elements()).toHaveLength(
			0
		);
	});

	it('words several planned visits as planned', async () => {
		render(NotificationRow, { item: planned({ count: 2, pending: 2, visit_id: null }) });
		await expect
			.element(page.getByText('Mia Lee added you to 2 planned visits on Lofoten'))
			.toBeVisible();
		await expect
			.element(page.getByText('2 visits are not counted as visited until you confirm you went.'))
			.toBeVisible();
	});

	it('is the summary form for several visits, linking to the trip, with no remove button', async () => {
		render(NotificationRow, { item: { ...(single as object), count: 5, visit_id: null } as never });
		await expect.element(page.getByText('Mia Lee added you to 5 visits on Lofoten')).toBeVisible();
		await expect.element(page.getByRole('link')).toHaveAttribute('href', '/collections/c1');
		expect(page.getByRole('button').elements()).toHaveLength(0);
	});

	it('leaves the visit and hides the button afterwards', async () => {
		const fetchSpy = mockVisit([{ uuid: 'me' }, { uuid: 'mia' }]);
		const onremoved = vi.fn();
		render(NotificationRow, { item: single, onremoved });
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await vi.waitFor(() => expect(onremoved).toHaveBeenCalledWith(single));
		expect(fetchSpy).toHaveBeenCalledWith('/api/visits/v1/leave/', { method: 'POST' });
		await vi.waitFor(() => expect(page.getByRole('button').elements()).toHaveLength(0));
	});

	it('keeps the button when leaving fails', async () => {
		const fetchSpy = mockVisit([{ uuid: 'me' }, { uuid: 'mia' }], 500);
		const onremoved = vi.fn();
		render(NotificationRow, { item: single, onremoved });
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await vi.waitFor(() => expect(leaves(fetchSpy)).toHaveLength(1));
		expect(onremoved).not.toHaveBeenCalled();
		await expect
			.element(page.getByRole('button', { name: en.notifications.remove_me }))
			.toBeVisible();
	});

	it('asks first when you are the only one on the visit, since leaving deletes it', async () => {
		const fetchSpy = mockVisit([{ uuid: 'me' }]);
		const onremoved = vi.fn();
		render(NotificationRow, { item: single, onremoved });
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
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
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await page.getByRole('button', { name: en.adventures.cancel, exact: true }).first().click();
		await expect
			.element(page.getByRole('dialog', { name: en.visits.delete_visit_title }))
			.not.toBeInTheDocument();
		expect(leaves(fetchSpy)).toHaveLength(0);
	});

	it('does not name a place the person can no longer read', async () => {
		render(NotificationRow, {
			item: { ...(single as object), location_id: null, location_name: '' } as never
		});
		await expect
			.element(page.getByText('Mia Lee added you to a visit', { exact: true }))
			.toBeVisible();
	});
});

describe('NotificationRow removed from a trip', () => {
	const removedItem = {
		...(single as object),
		kind: 'collection_member_removed',
		visit_id: null,
		location_id: null,
		location_name: '',
		collection_id: null,
		collection_name: 'Lofoten',
		copied: 3,
		count: 1,
		start_date: null,
		end_date: null
	} as never;

	it('says who removed you, from which trip, and how many locations were copied', async () => {
		render(NotificationRow, { item: removedItem });
		await expect
			.element(
				page.getByText('Mia Lee removed you from Lofoten. 3 locations were copied to your account.')
			)
			.toBeVisible();
		expect(page.getByRole('link').elements()).toHaveLength(0);
		expect(page.getByRole('button').elements()).toHaveLength(0);
	});

	it('counts with an ICU plural and says nothing about copies when none were made', async () => {
		expect(en.notifications.removed_you_from).toMatch(/\{copied, plural,/);
		render(NotificationRow, { item: { ...(removedItem as object), copied: 1 } as never });
		await expect
			.element(
				page.getByText('Mia Lee removed you from Lofoten. 1 location was copied to your account.')
			)
			.toBeVisible();
	});

	it('says only that you were removed when nothing was copied', async () => {
		render(NotificationRow, { item: { ...(removedItem as object), copied: 0 } as never });
		await expect
			.element(page.getByText('Mia Lee removed you from Lofoten.', { exact: true }))
			.toBeVisible();
	});
});

describe('NotificationRow collection invite', () => {
	const invite = {
		...(single as object),
		kind: 'collection_invite',
		visit_id: null,
		location_id: null,
		location_name: '',
		collection_id: null,
		collection_name: 'Lofoten',
		start_date: null,
		end_date: null
	} as never;

	it('says who invited you to which collection and links to your invitations', async () => {
		render(NotificationRow, { item: invite });
		await expect.element(page.getByText('Mia Lee invited you to Lofoten')).toBeVisible();
		await expect
			.element(page.getByRole('link'))
			.toHaveAttribute('href', '/collections?view=invites');
		expect(page.getByRole('button').elements()).toHaveLength(0);
	});
});

describe('NotificationRow language', () => {
	afterEach(() => locale.set('en'));

	it('counts the visits with an ICU plural', async () => {
		expect(en.notifications.added_you_to_visits).toMatch(/\{count, plural,/);
		expect(en.notifications.added_you_to_visits_on).toMatch(/\{count, plural,/);
		render(NotificationRow, { item: { ...(single as object), count: 2 } as never });
		await expect.element(page.getByText('Mia Lee added you to 2 visits on Lofoten')).toBeVisible();
	});

	it("writes dates in the app's language, not the browser's", async () => {
		addMessages('de', {});
		locale.set('de');
		render(NotificationRow, { item: single });
		await expect.element(page.getByText('2. Juni 2026')).toBeVisible();
		await expect.element(page.getByText('jetzt')).toBeVisible();
	});

	it('still renders when the app language is a malformed tag', async () => {
		addMessages('en_US!!', {});
		locale.set('en_US!!');
		render(NotificationRow, { item: single });
		await expect.element(page.getByText('Mia Lee added you to a visit at Hut')).toBeVisible();
		await expect.element(page.getByText(/2026/)).toBeVisible();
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

	it('lists the visits you are still on, warning where leaving deletes the visit', async () => {
		render(NotificationRow, { item: summaryItem });
		const review = page.getByRole('button', { name: en.notifications.review });
		await expect.element(review).toHaveAttribute('aria-expanded', 'false');
		await review.click();
		await expect.element(review).toHaveAttribute('aria-expanded', 'true');
		await expect.element(page.getByRole('checkbox', { name: /Hut/ })).not.toBeChecked();
		await expect.element(page.getByRole('checkbox', { name: /Lake/ })).toBeVisible();
		expect(page.getByRole('checkbox', { name: /Gone/ }).elements()).toHaveLength(0);
		await expect.element(page.getByText(en.notifications.only_traveler_warning)).toBeVisible();
		await expect
			.element(page.getByRole('button', { name: en.notifications.remove_me_from_selected }))
			.toBeDisabled();
	});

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

	it('reports deleted and skipped visits, and drops the row once you are on none', async () => {
		mockLeave({ left: [], deleted: ['b'], skipped: ['a'] });
		const onremoved = vi.fn();
		render(NotificationRow, { item: summaryItem, onremoved });
		await page.getByRole('button', { name: en.notifications.review }).click();
		await page.getByRole('button', { name: en.visits.select_all }).click();
		await page.getByRole('button', { name: en.notifications.remove_me_from_selected }).click();
		await vi.waitFor(() =>
			expect(get(toasts).map((toast: { message: string }) => toast.message)).toContain(
				'1 visit only you were on was deleted. 1 visit had already changed, so it was skipped.'
			)
		);
		expect(onremoved).not.toHaveBeenCalled();
	});

	it('keeps only the link on an old summary with no visit list', async () => {
		render(NotificationRow, { item: { ...(summaryItem as object), visits: [] } as never });
		await expect.element(page.getByRole('link')).toHaveAttribute('href', '/collections/c1');
		expect(page.getByRole('button').elements()).toHaveLength(0);
	});
});

describe('NotificationRow "Did you go?"', () => {
	const confirmItem = {
		...(single as object),
		kind: 'visit_confirm',
		visits: []
	} as never;

	function mockConfirm(travelers: unknown[], status = 200) {
		const spy = vi.fn(async (url: string, _init?: RequestInit) => {
			if (url.endsWith('/confirm/'))
				return status === 204 ? new Response(null, { status }) : json({ id: 'v1' }, status);
			return json({ id: 'v1', travelers });
		});
		vi.stubGlobal('fetch', spy);
		return spy;
	}
	const confirms = (spy: ReturnType<typeof vi.fn>) =>
		spy.mock.calls.filter(([url]) => String(url).endsWith('/confirm/'));

	it('asks whether you went to the place, with Yes and No', async () => {
		render(NotificationRow, { item: confirmItem });
		await expect.element(page.getByText('Did you go to Hut?')).toBeVisible();
		await expect
			.element(page.getByRole('button', { name: en.notifications.yes_i_went }))
			.toBeVisible();
		expect(page.getByRole('button', { name: en.notifications.remove_me }).elements()).toHaveLength(
			0
		);
	});

	it('says yes with went: true and drops the row', async () => {
		const spy = mockConfirm([{ uuid: 'me' }]);
		const onremoved = vi.fn();
		render(NotificationRow, { item: confirmItem, onremoved });
		await page.getByRole('button', { name: en.notifications.yes_i_went }).click();
		await vi.waitFor(() => expect(onremoved).toHaveBeenCalled());
		const [url, init] = confirms(spy)[0];
		expect(url).toBe('/api/visits/v1/confirm/');
		expect(JSON.parse(String(init?.body))).toEqual({ went: true });
	});

	it('asks first when No would delete the visit', async () => {
		const spy = mockConfirm([{ uuid: 'me' }], 204);
		const onremoved = vi.fn();
		render(NotificationRow, { item: confirmItem, onremoved });
		await page.getByRole('button', { name: en.notifications.answer_no, exact: true }).click();
		await expect
			.element(page.getByRole('dialog', { name: en.visits.delete_visit_title }))
			.toBeVisible();
		expect(confirms(spy)).toHaveLength(0);
		await page.getByRole('button', { name: en.visits.remove_me_from_visit }).click();
		await vi.waitFor(() => expect(onremoved).toHaveBeenCalled());
		expect(JSON.parse(String(confirms(spy)[0][1]?.body))).toEqual({ went: false });
	});

	it('says the error in the app language when there is nothing to confirm', async () => {
		const spy = mockConfirm([{ uuid: 'me' }, { uuid: 'sam' }], 409);
		spy.mockImplementation(async (url: string) =>
			url.endsWith('/confirm/')
				? json({ detail: 'Nothing to confirm.', code: 'not_pending' }, 409)
				: json({ id: 'v1', travelers: [{ uuid: 'me' }, { uuid: 'sam' }] })
		);
		render(NotificationRow, { item: confirmItem });
		await page.getByRole('button', { name: en.notifications.yes_i_went }).click();
		await vi.waitFor(() =>
			expect(get(toasts).map((toast: { message: string }) => toast.message)).toContain(
				en.api_errors.not_pending
			)
		);
	});
});

describe('NotificationRow taken off a visit', () => {
	const removedVisit = {
		...(single as object),
		kind: 'visit_traveler_removed',
		visits: []
	} as never;

	it('says who took you off which visit, with no buttons', async () => {
		render(NotificationRow, { item: removedVisit });
		await expect.element(page.getByText('Mia Lee took you off the visit at Hut')).toBeVisible();
		await expect.element(page.getByText('Jun 2, 2026')).toBeVisible();
		expect(page.getByRole('button').elements()).toHaveLength(0);
	});

	it('counts several visits on a trip', async () => {
		render(NotificationRow, {
			item: { ...(removedVisit as object), count: 2, visit_id: null } as never
		});
		await expect.element(page.getByText('Mia Lee took you off 2 visits on Lofoten')).toBeVisible();
	});
});
