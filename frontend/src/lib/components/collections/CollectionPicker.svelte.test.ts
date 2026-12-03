import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CollectionPicker from './CollectionPicker.svelte';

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
});
