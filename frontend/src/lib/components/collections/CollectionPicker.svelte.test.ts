import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CollectionPicker from './CollectionPicker.svelte';
import { addToast } from '#lib/toasts.js';

vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const linked = (id: string, name: string) => ({
	id,
	name,
	start_date: null,
	end_date: null,
	is_shared: false,
	owner_name: 'me',
	role: 'owner',
	is_linked: true,
	can_link: true,
	can_unlink: true,
	placements: []
});

afterEach(() => vi.unstubAllGlobals());

describe('CollectionPicker removing', () => {
	it('shows the row busy while its removal is checked, and the other linked rows wait', async () => {
		let answer: (value: Response) => void = () => {};
		vi.stubGlobal(
			'fetch',
			vi.fn(
				(url: string) =>
					new Promise<Response>((resolve) => {
						if (String(url).includes('-preview/')) answer = resolve;
						else resolve(Response.json([linked('C1', 'Lofoten'), linked('C2', 'Alps')]));
					})
			)
		);
		render(CollectionPicker, { locationId: 'L1', onclose: () => {} });
		const boxes = page.getByRole('checkbox');
		await expect.element(boxes.first()).toBeChecked();
		await boxes.first().click();
		await expect.element(page.getByLabelText('Removing from Lofoten…')).toBeInTheDocument();
		// Lofoten's checkbox is replaced by the spinner; Alps waits its turn.
		await expect.element(page.getByRole('checkbox')).toBeDisabled();
		answer(
			Response.json({
				people_released: [],
				includes_you: false,
				visits_deleted: 0,
				others_uploads: 0,
				removed_placements: 0
			})
		);
		await expect.element(page.getByLabelText('Removing from Lofoten…')).not.toBeInTheDocument();
	});

	it('shows exactly one removed toast with Undo for a quiet removal, and Undo checks the row again', async () => {
		vi.mocked(addToast).mockClear();
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string, init?: RequestInit) => {
				if (String(url).includes('-preview/'))
					return Response.json({
						people_released: [],
						includes_you: false,
						visits_deleted: 0,
						others_uploads: 0,
						removed_placements: 0
					});
				if (init?.method === 'DELETE')
					return Response.json({ linked: false, removed_placements: 0 });
				if (init?.method === 'POST') return Response.json({ linked: true });
				return Response.json([linked('C1', 'Lofoten')]);
			})
		);
		render(CollectionPicker, { locationId: 'L1', onclose: () => {} });
		await page.getByRole('checkbox').click();
		await expect.element(page.getByRole('checkbox')).not.toBeChecked();
		const toasts = vi.mocked(addToast).mock.calls;
		expect(toasts).toHaveLength(1);
		const action = toasts[0][3] as { label: string; run: () => Promise<void> };
		expect(action.label).toBe('Undo');
		await action.run();
		await expect.element(page.getByRole('checkbox')).toBeChecked();
	});
});

describe('CollectionPicker create', () => {
	it('offers a new collection for an unmatched name, creates it, links the location and shows it checked', async () => {
		vi.mocked(addToast).mockClear();
		const calls: { url: string; method: string; body?: string }[] = [];
		let created = false;
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string, init?: RequestInit) => {
				const method = init?.method ?? 'GET';
				calls.push({ url: String(url), method, body: init?.body as string | undefined });
				if (method === 'POST' && String(url).endsWith('/api/collections/')) {
					created = true;
					return Response.json({ id: 'N1', name: 'Iceland' }, { status: 201 });
				}
				if (method === 'POST') return Response.json({ linked: true });
				return Response.json(created ? [linked('N1', 'Iceland')] : []);
			})
		);
		render(CollectionPicker, { locationId: 'L1', onclose: () => {} });
		await page.getByPlaceholder('Search').fill('Iceland');
		await page.getByRole('button', { name: '+ New collection "Iceland"' }).click();
		await expect.element(page.getByRole('checkbox')).toBeChecked();
		const post = calls.find((c) => c.method === 'POST' && c.url.endsWith('/api/collections/'));
		expect(JSON.parse(post!.body!)).toEqual({ name: 'Iceland', type: 'folder' });
		const iPost = calls.indexOf(post!);
		const link = calls.findIndex((c, i) => i > iPost && c.method === 'POST');
		expect(link).toBeGreaterThan(iPost);
		expect(vi.mocked(addToast)).toHaveBeenCalledWith('success', 'Collection created successfully!');
	});

	it('does not offer creating when a collection already has that name', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => Response.json([linked('C1', 'Lofoten')]))
		);
		render(CollectionPicker, { locationId: 'L1', onclose: () => {} });
		await expect.element(page.getByRole('checkbox')).toBeChecked();
		await page.getByPlaceholder('Search').fill('lofoten');
		await expect
			.element(page.getByRole('button', { name: /New collection/ }))
			.not.toBeInTheDocument();
	});
});
