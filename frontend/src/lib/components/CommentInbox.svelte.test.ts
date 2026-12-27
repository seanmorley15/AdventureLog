import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../locales/en.json';
import CommentInbox from './CommentInbox.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => vi.unstubAllGlobals());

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
		await page.getByRole('button', { name: /^Inbox/ }).click();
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
		await page.getByRole('button', { name: /^Inbox/ }).click();
		await page.getByRole('button', { name: en.comments.mark_read }).click();
		await vi.waitFor(() =>
			expect(spy.mock.calls.filter(([u]) => u === '/api/notifications/mark-read/')).toHaveLength(1)
		);
		const [, init] = spy.mock.calls.find(([u]) => u === '/api/notifications/mark-read/')!;
		expect(JSON.parse(init?.body as string)).toEqual({});
		await vi.waitFor(() => expect(page.getByText('5', { exact: true }).elements()).toHaveLength(0));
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
		await page.getByRole('button', { name: /^Inbox/ }).click();
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
		await page.getByRole('button', { name: en.visits.i_wasnt_there }).first().click();
		await vi.waitFor(() =>
			expect(page.getByText('Mia Lee added you to a visit at Hut').elements()).toHaveLength(1)
		);
		await expect.element(page.getByText('3', { exact: true })).toBeVisible();
	});
});
