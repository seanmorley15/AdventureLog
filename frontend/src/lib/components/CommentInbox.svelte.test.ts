import { afterEach, describe, expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../locales/en.json';
import CommentInbox from './CommentInbox.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => vi.unstubAllGlobals());

describe('CommentInbox', () => {
	it('keeps the known notification count when only the notifications request fails', async () => {
		let notificationCalls = 0;
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string) => {
				const json = (body: unknown, status = 200) =>
					new Response(JSON.stringify(body), { status });
				if (String(url).includes('/api/comments/inbox/?'))
					return json({ unread_count: 1, comments: [] });
				if (String(url).includes('/api/notifications/mark-read/')) return json({}, 500);
				notificationCalls += 1;
				return notificationCalls === 1
					? json({ unread_count: 2, results: [] })
					: json({ detail: 'down' }, 500);
			})
		);
		render(CommentInbox, {});
		const bell = page.getByRole('button', { name: 'Inbox' });
		await bell.click();
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
		await bell.click();
		await bell.click();
		await vi.waitFor(() => expect(notificationCalls).toBe(2));
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
	});
});

const note = {
	id: 'n1',
	kind: 'visit_traveler_added',
	actor: {
		name: 'Mia Lee',
		username: null,
		uuid: null,
		profile_pic: null,
		can_view_profile: false
	},
	visit_id: 'v1',
	location_id: 'l1',
	location_name: 'Hut',
	collection_id: null,
	collection_name: '',
	count: 1,
	locations: 1,
	start_date: '2026-06-02',
	end_date: '2026-06-02',
	created_at: new Date().toISOString(),
	read: false
};

function stubFetch(leaveStatus: number, row = note, notificationUnread = 2) {
	const spy = vi.fn(async (url: string) => {
		if (url.startsWith('/api/notifications/?')) {
			return Response.json({ results: [row], unread_count: notificationUnread });
		}
		if (url.startsWith('/api/comments/inbox/?')) {
			return Response.json({ unread_count: 1, comments: [] });
		}
		// Fails, so the badge still counts the unread notifications when Remove me is clicked.
		if (url === '/api/notifications/mark-read/') return new Response(null, { status: 500 });
		return new Response(null, { status: leaveStatus });
	});
	vi.stubGlobal('fetch', spy);
	return spy;
}

describe('CommentInbox as a dialog', () => {
	it('takes focus in on open, closes on Escape and gives focus back to the button', async () => {
		stubFetch(204);
		render(CommentInbox, {});
		const bell = page.getByRole('button', { name: en.comments.inbox_title });
		await bell.click();
		const panel = page.getByRole('dialog', { name: en.comments.inbox_title });
		await expect.element(panel).toBeVisible();
		await vi.waitFor(() =>
			expect((panel.element() as HTMLElement).contains(document.activeElement)).toBe(true)
		);
		await userEvent.keyboard('{Escape}');
		await expect.element(panel).not.toBeInTheDocument();
		expect(document.activeElement).toBe(bell.element());
		await expect.element(bell).toHaveAttribute('aria-expanded', 'false');
	});
});

describe('CommentInbox notifications', () => {
	it('drops the row after Remove me succeeds', async () => {
		stubFetch(204);
		render(CommentInbox, { initialCommentUnread: 1 });
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByText('Mia Lee added you to a visit at Hut')).toBeVisible();
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await vi.waitFor(() =>
			expect(page.getByText('Mia Lee added you to a visit at Hut').elements()).toHaveLength(0)
		);
	});

	it('lists a collection invite under a general heading, not Visits', async () => {
		stubFetch(204, {
			...note,
			kind: 'collection_invite',
			collection_id: 'c1',
			collection_name: 'Lofoten',
			visit_id: null,
			location_id: null
		} as any);
		render(CommentInbox, { initialCommentUnread: 1 });
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByRole('heading', { name: 'Notifications' })).toBeVisible();
		expect(page.getByRole('heading', { name: 'Visits' }).elements()).toHaveLength(0);
	});

	it('keeps the row when Remove me fails', async () => {
		stubFetch(500);
		render(CommentInbox, { initialCommentUnread: 1 });
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await expect.element(page.getByText('Mia Lee added you to a visit at Hut')).toBeVisible();
	});

	it('lowers the badge by one when an unread row is removed', async () => {
		stubFetch(204);
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await expect.element(page.getByText('2', { exact: true })).toBeVisible();
	});

	it('leaves the badge alone when the removed row was already read', async () => {
		stubFetch(204, { ...note, read: true }, 0);
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByText('1', { exact: true })).toBeVisible();
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await vi.waitFor(() =>
			expect(page.getByText('Mia Lee added you to a visit at Hut').elements()).toHaveLength(0)
		);
		await expect.element(page.getByText('1', { exact: true })).toBeVisible();
	});

	it('leaves the badge alone when Remove me fails', async () => {
		stubFetch(500);
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await page.getByRole('button', { name: en.notifications.remove_me }).click();
		await expect.element(page.getByText('Mia Lee added you to a visit at Hut')).toBeVisible();
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
	});
});

describe('CommentInbox marking notifications read', () => {
	it('marks only the unread rows it showed, by id, and keeps the rest counted', async () => {
		const rows = [note, { ...note, id: 'n2', read: true }, { ...note, id: 'n3' }];
		const spy = vi.fn(async (url: string, _init?: RequestInit) => {
			if (url.startsWith('/api/notifications/?')) {
				return Response.json({ results: rows, unread_count: 5 });
			}
			if (url.startsWith('/api/comments/inbox/?')) {
				return Response.json({ unread_count: 0, comments: [] });
			}
			if (url === '/api/notifications/mark-read/') return Response.json({ unread_count: 3 });
			return new Response(null, { status: 404 });
		});
		vi.stubGlobal('fetch', spy);
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await vi.waitFor(() =>
			expect(spy.mock.calls.some(([u]) => u === '/api/notifications/mark-read/')).toBe(true)
		);
		const [, init] = spy.mock.calls.find(([u]) => u === '/api/notifications/mark-read/')!;
		expect(init?.method).toBe('POST');
		expect(JSON.parse(init?.body as string)).toEqual({ ids: ['n1', 'n3'] });
		// Two unread notifications beyond the first page are still counted.
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
	});

	it('Mark all read marks every notification on the server, not only the shown ones', async () => {
		const spy = vi.fn(async (url: string, _init?: RequestInit) => {
			if (url.startsWith('/api/notifications/?')) {
				return Response.json({ results: [{ ...note, read: true }], unread_count: 4 });
			}
			if (url.startsWith('/api/comments/inbox/?')) {
				return Response.json({ unread_count: 1, comments: [] });
			}
			if (url === '/api/notifications/mark-read/') return Response.json({ unread_count: 0 });
			return Response.json({ unread_count: 0 });
		});
		vi.stubGlobal('fetch', spy);
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await page.getByRole('button', { name: en.comments.mark_read }).click();
		await vi.waitFor(() =>
			expect(spy.mock.calls.filter(([u]) => u === '/api/notifications/mark-read/')).toHaveLength(1)
		);
		const [, init] = spy.mock.calls.find(([u]) => u === '/api/notifications/mark-read/')!;
		expect(JSON.parse(init?.body as string)).toEqual({});
		await vi.waitFor(() => expect(page.getByText('5', { exact: true }).elements()).toHaveLength(0));
	});

	it('Mark all read survives a network failure and keeps what did succeed', async () => {
		const spy = vi.fn(async (url: string, _init?: RequestInit) => {
			if (url.startsWith('/api/notifications/?')) {
				return Response.json({ results: [{ ...note, read: true }], unread_count: 2 });
			}
			if (url.startsWith('/api/comments/inbox/?')) {
				return Response.json({ unread_count: 3, comments: [] });
			}
			if (url === '/api/comments/inbox/mark-seen/') throw new TypeError('Failed to fetch');
			return Response.json({ unread_count: 0 });
		});
		vi.stubGlobal('fetch', spy);
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByText('5', { exact: true })).toBeVisible();
		await page.getByRole('button', { name: en.comments.mark_read }).click();
		// The notifications were marked; the 3 comments still count.
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
	});
});

describe('CommentInbox when the comments request fails', () => {
	function stub(markRead = Response.json({ unread_count: 0 })) {
		const spy = vi.fn(async (url: string, _init?: RequestInit) => {
			if (url.startsWith('/api/notifications/?'))
				return Response.json({ results: [note], unread_count: 2 });
			if (url.startsWith('/api/comments/inbox/?')) return new Response(null, { status: 500 });
			if (url === '/api/notifications/mark-read/') return markRead;
			return new Response(null, { status: 404 });
		});
		vi.stubGlobal('fetch', spy);
		return spy;
	}

	it('keeps the session comment count and adds the notifications once', async () => {
		stub(new Response(null, { status: 500 }));
		render(CommentInbox, { initialCommentUnread: 1, initialNotificationUnread: 2 });
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByText('Mia Lee added you to a visit at Hut')).toBeVisible();
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
	});

	it('shows the notifications it marks read, not a spinner', async () => {
		const spy = stub();
		render(CommentInbox, { initialCommentUnread: 1, initialNotificationUnread: 2 });
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByText('Mia Lee added you to a visit at Hut')).toBeVisible();
		await vi.waitFor(() =>
			expect(spy.mock.calls.some(([u]) => u === '/api/notifications/mark-read/')).toBe(true)
		);
		await expect.element(page.getByText(en.comments.inbox_load_failed)).toBeVisible();
	});
});

describe('CommentInbox removing a row it already marked read', () => {
	it('does not lower the badge a second time', async () => {
		const rows = [note, { ...note, id: 'n3' }];
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string) => {
				if (url.startsWith('/api/notifications/?'))
					return Response.json({ results: rows, unread_count: 5 });
				if (url.startsWith('/api/comments/inbox/?'))
					return Response.json({ unread_count: 0, comments: [] });
				// Both shown rows are read now; three beyond the first page still count.
				if (url === '/api/notifications/mark-read/') return Response.json({ unread_count: 3 });
				return new Response(null, { status: 204 });
			})
		);
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
		await page.getByRole('button', { name: en.notifications.remove_me }).first().click();
		await vi.waitFor(() =>
			expect(page.getByText('Mia Lee added you to a visit at Hut').elements()).toHaveLength(1)
		);
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
	});
});

describe('CommentInbox panel', () => {
	it('is a labelled dialog, not a menu', async () => {
		stubFetch(204);
		render(CommentInbox, {});
		const bell = page.getByRole('button', { name: en.comments.inbox_title });
		await bell.click();
		await expect.element(page.getByRole('dialog', { name: en.comments.inbox_title })).toBeVisible();
		await expect.element(bell).toHaveAttribute('aria-haspopup', 'dialog');
		expect(page.getByRole('menu').elements()).toHaveLength(0);
	});
});

describe('CommentInbox summary review', () => {
	const summary = {
		...note,
		count: 2,
		visit_id: null,
		collection_id: 'c1',
		collection_name: 'Lofoten',
		visits: [
			{
				id: 'a',
				location_name: 'Hut',
				start_date: '2026-06-01',
				end_date: '2026-06-01',
				still_on: true,
				only_traveler: false
			},
			{
				id: 'b',
				location_name: 'Lake',
				start_date: '2026-06-02',
				end_date: '2026-06-02',
				still_on: true,
				only_traveler: false
			}
		]
	};

	it('stays open while you review and leave some visits, and keeps the row', async () => {
		const spy = stubFetch(200, summary as never);
		spy.mockImplementation(async (url: string) => {
			if (url.startsWith('/api/notifications/?'))
				return Response.json({ results: [summary], unread_count: 0 });
			if (url.startsWith('/api/comments/inbox/?'))
				return Response.json({ unread_count: 0, comments: [] });
			if (url.endsWith('/leave-visits/'))
				return Response.json({ left: ['a'], deleted: [], skipped: [] });
			return new Response(null, { status: 500 });
		});
		render(CommentInbox, {});
		await page.getByRole('button', { name: en.comments.inbox_title }).click();
		await page.getByRole('button', { name: en.notifications.review }).click();
		await page.getByRole('checkbox', { name: /Hut/ }).click();
		await page.getByRole('button', { name: en.notifications.remove_me_from_selected }).click();
		await expect.element(page.getByRole('checkbox', { name: /Hut/ })).not.toBeInTheDocument();
		await expect.element(page.getByRole('dialog', { name: en.comments.inbox_title })).toBeVisible();
		await expect.element(page.getByText('Mia Lee added you to 2 visits on Lofoten')).toBeVisible();
		await expect.element(page.getByRole('checkbox', { name: /Lake/ })).toBeVisible();
	});
});
