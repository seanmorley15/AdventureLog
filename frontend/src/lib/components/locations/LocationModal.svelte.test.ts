import { afterEach, describe, expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import LocationModal from './LocationModal.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: { user: { uuid: 'me', username: 'me' } } } }));
vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => vi.unstubAllGlobals());

const me = { uuid: 'me', username: 'me', first_name: 'Mia', last_name: '', profile_pic: null };
const visit = {
	id: 'v1',
	location: 'L1',
	start_date: '2026-06-01T00:00:00Z',
	end_date: '2026-06-02T00:00:00Z',
	timezone: 'UTC',
	notes: '',
	activities: [],
	travelers: [me],
	created_at: '2026-06-01T00:00:00Z',
	updated_at: '2026-06-01T00:00:00Z'
};

function place() {
	return {
		id: 'L1',
		name: 'Hut',
		user: me,
		visits: [visit],
		images: [],
		attachments: [],
		trails: [],
		collections: []
	};
}

describe('LocationModal on Escape', () => {
	it('closes like the Close button, once, telling the parent about a removed visit', async () => {
		let removed = false;
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string, init?: RequestInit) => {
				if (url.includes('/traveler-candidates/')) return Response.json([me]);
				if (url === '/api/visits/v1/' && init?.method === 'DELETE') {
					removed = true;
					return new Response(null, { status: 204 });
				}
				// The modal reads the location again after a visit changes.
				if (url === '/api/locations/L1/')
					return Response.json({ ...place(), visits: removed ? [] : [visit] });
				return Response.json({});
			})
		);
		const close = vi.fn();
		const save = vi.fn();
		render(LocationModal, {
			locationToEdit: place() as never,
			location: place() as never,
			user: me as never,
			initialStep: 'visits',
			$$events: { close, save }
		} as never);
		await page.getByTitle(en.adventures.remove_visit).click();
		await expect.element(page.getByText(en.adventures.no_visits)).toBeVisible();
		// The row (and the button that had focus) is gone: focus is on the visits heading.
		await vi.waitFor(() => expect(document.activeElement?.tagName).toBe('H2'));
		await userEvent.keyboard('{Escape}');
		await vi.waitFor(() => expect(close).toHaveBeenCalledTimes(1));
		expect(save).toHaveBeenCalledTimes(1);
		// Even with focus outside the box, Escape is the dialog's cancel and goes the same way.
		(document.activeElement as HTMLElement | null)?.blur();
		await userEvent.keyboard('{Escape}');
		expect(close).toHaveBeenCalledTimes(1);
	});

	it('closes on Escape when focus is on the page, not left open while the parent thinks so', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string) => {
				if (url.includes('/traveler-candidates/')) return Response.json([me]);
				if (url === '/api/locations/L1/') return Response.json(place());
				return Response.json({});
			})
		);
		const close = vi.fn();
		render(LocationModal, {
			locationToEdit: place() as never,
			location: place() as never,
			user: me as never,
			initialStep: 'visits',
			$$events: { close }
		} as never);
		await expect.element(page.getByTitle(en.adventures.remove_visit)).toBeVisible();
		(document.activeElement as HTMLElement | null)?.blur();
		await userEvent.keyboard('{Escape}');
		await vi.waitFor(() => expect(close).toHaveBeenCalledTimes(1));
		const dialog = document.getElementById('my_modal_1') as HTMLDialogElement;
		// Cancelled, not closed natively: the parent unmounts it.
		expect(dialog.open).toBe(true);
	});
});
