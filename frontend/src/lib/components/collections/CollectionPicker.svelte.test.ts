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
