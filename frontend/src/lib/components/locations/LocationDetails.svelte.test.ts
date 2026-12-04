import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import { createEmptyLocation } from '#lib/location-draft.js';
import LocationDetails from './LocationDetails.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: { user: { uuid: 'me', username: 'me' } } } }));
vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => vi.unstubAllGlobals());

const person = (uuid: string, first: string, role: string, isOwner = false) => ({
	uuid,
	username: uuid,
	first_name: first,
	last_name: null,
	profile_pic: null,
	is_owner: isOwner,
	role
});

function collection(isOwner: boolean) {
	return {
		id: 'c1',
		name: 'Trip',
		collaborators: [person('o', 'Olive', 'owner', true), person('me', 'Mia', 'editor')],
		audience: { role: isOwner ? 'owner' : 'editor', is_owner: isOwner }
	};
}

const render_ = (props: Record<string, unknown>) => {
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => Response.json([]))
	);
	return render(LocationDetails, {
		currentUser: { uuid: 'me', username: 'me' },
		...props
	} as never);
};

describe('LocationDetails ownership hint', () => {
	it('tells a non-owner who will own a new location', async () => {
		render_({ collection: collection(false) });
		await expect.element(page.getByText('Olive will own this location')).toBeVisible();
	});

	it('shows for the empty draft the modal passes for a new location', async () => {
		render_({ collection: collection(false), editingLocation: createEmptyLocation() });
		await expect.element(page.getByText('Olive will own this location')).toBeVisible();
	});

	it('is hidden for the owner', async () => {
		render_({ collection: collection(true) });
		await expect.element(page.getByPlaceholder('Enter location name')).toBeVisible();
		expect(document.body.textContent).not.toContain('will own this location');
	});

	it('is hidden when editing an existing location', async () => {
		render_({
			collection: collection(false),
			editingLocation: {
				id: 'L1',
				name: 'Hut',
				collections: ['c1'],
				user: person('o', 'Olive', 'owner')
			}
		});
		await expect.element(page.getByPlaceholder('Enter location name')).toBeVisible();
		expect(document.body.textContent).not.toContain('will own this location');
	});
});

describe('LocationDetails required fields', () => {
	it('lets you continue with just a name, no category', async () => {
		render_({});
		const next = page.getByRole('button', { name: 'Continue' });
		await expect.element(next).toBeDisabled();
		await page.getByPlaceholder('Enter location name').fill('Quiet Cove');
		await expect.element(next).toBeEnabled();
	});

	it('does not mark the category as required', async () => {
		render_({});
		await expect.element(page.getByPlaceholder('Enter location name')).toBeVisible();
		expect(document.querySelector('label[for="category"]')?.textContent).not.toContain('*');
	});
});
