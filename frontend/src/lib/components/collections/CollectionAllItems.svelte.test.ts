import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CollectionAllItems from './CollectionAllItems.svelte';
import { addToast } from '#lib/toasts.js';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));
vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const place = (id: string, name: string) => ({
	id,
	name,
	images: [],
	visits: [],
	tags: [],
	collections: ['C1'],
	user: { uuid: 'me', username: 'me' }
});
const collection = () =>
	({
		id: 'C1',
		name: 'Lofoten',
		user: 'me',
		type: 'folder',
		locations: [place('L1', 'Reine'), place('L2', 'Hamnoy'), place('L3', 'Svolvaer')],
		transportations: [],
		lodging: [],
		notes: [],
		checklists: [],
		itinerary: []
	}) as any;

afterEach(() => {
	vi.unstubAllGlobals();
	vi.mocked(addToast).mockClear();
});

describe('CollectionAllItems select mode', () => {
	it('has no Select button unless you can edit', async () => {
		render(CollectionAllItems, { collection: collection(), user: { uuid: 'me' } });
		await expect.element(page.getByText('Reine').first()).toBeVisible();
		await expect
			.element(page.getByRole('button', { name: 'Select', exact: true }))
			.not.toBeInTheDocument();
	});

	it('selects locations, removes them in one request and drops them from the list', async () => {
		const calls: any[] = [];
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string, init?: RequestInit) => {
				if (String(url).endsWith('/locations/unlink/')) {
					const body = JSON.parse(String(init!.body));
					calls.push(body);
					return Response.json(
						body.preview
							? {
									people_released: [],
									includes_you: false,
									visits_deleted: 0,
									others_uploads: 0,
									removed_placements: 0,
									travelers_losing_access: [],
									places: 0
								}
							: { unlinked: body.location_ids.length, removed_placements: 0 }
					);
				}
				return Response.json({});
			})
		);
		render(CollectionAllItems, {
			collection: collection(),
			user: { uuid: 'me' },
			canSelect: true
		});
		await page.getByRole('button', { name: 'Select', exact: true }).click();
		await expect.element(page.getByText('0 selected')).toBeVisible();
		await page.getByRole('checkbox', { name: 'Select Reine' }).click();
		await page.getByRole('checkbox', { name: 'Select Hamnoy' }).click();
		await expect.element(page.getByText('2 selected')).toBeVisible();
		await page.getByRole('button', { name: 'Remove from this collection' }).click();
		await vi.waitFor(() => expect(calls).toHaveLength(2));
		expect(calls[1].preview).toBe(false);
		expect([...calls[1].location_ids].sort()).toEqual(['L1', 'L2']);
		await expect.element(page.getByText('Reine')).not.toBeInTheDocument();
		await expect.element(page.getByText('Svolvaer').first()).toBeVisible();
		expect(vi.mocked(addToast)).toHaveBeenCalledWith(
			'info',
			'2 locations removed from this collection.',
			undefined,
			expect.objectContaining({ label: 'Undo' })
		);
		await expect.element(page.getByText('selected')).not.toBeInTheDocument();
	});

	it('Cancel leaves select mode without changing anything', async () => {
		render(CollectionAllItems, {
			collection: collection(),
			user: { uuid: 'me' },
			canSelect: true
		});
		await page.getByRole('button', { name: 'Select', exact: true }).click();
		await page.getByRole('checkbox', { name: 'Select Reine' }).click();
		await page.getByRole('button', { name: 'Cancel' }).click();
		await expect.element(page.getByRole('checkbox')).not.toBeInTheDocument();
		await expect.element(page.getByText('Reine').first()).toBeVisible();
	});

	it('Undo puts back only the locations that were relinked', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string, init?: RequestInit) => {
				if (String(url).endsWith('/locations/unlink/')) {
					const body = JSON.parse(String(init!.body));
					return Response.json(
						body.preview
							? {
									people_released: [],
									includes_you: false,
									visits_deleted: 0,
									others_uploads: 0,
									removed_placements: 0,
									travelers_losing_access: [],
									places: 0
								}
							: { unlinked: body.location_ids.length, removed_placements: 0 }
					);
				}
				// Relinking: Reine (L1) works, Hamnoy (L2) is refused.
				if (String(url).startsWith('/api/locations/L2/'))
					return Response.json({ detail: 'no' }, { status: 403 });
				return Response.json({ linked: true });
			})
		);
		render(CollectionAllItems, {
			collection: collection(),
			user: { uuid: 'me' },
			canSelect: true
		});
		await page.getByRole('button', { name: 'Select', exact: true }).click();
		await page.getByRole('checkbox', { name: 'Select Reine' }).click();
		await page.getByRole('checkbox', { name: 'Select Hamnoy' }).click();
		await page.getByRole('button', { name: 'Remove from this collection' }).click();
		await vi.waitFor(() => expect(addToast).toHaveBeenCalled());
		await expect.element(page.getByText('Reine')).not.toBeInTheDocument();
		const undo = vi.mocked(addToast).mock.calls[0][3] as { run: () => Promise<void> };
		await undo.run();
		await expect.element(page.getByText('Reine').first()).toBeVisible();
		await expect.element(page.getByText('Hamnoy')).not.toBeInTheDocument();
		expect(addToast).toHaveBeenCalledWith('error', '1 of 2 locations could not be put back.');
	});

	it('opens select mode with the preselected locations ticked', async () => {
		render(CollectionAllItems, {
			collection: collection(),
			user: { uuid: 'me' },
			canSelect: true,
			preselect: { ids: ['L1', 'L3', 'nope'], nonce: 1 }
		});
		await expect.element(page.getByText('2 selected')).toBeVisible();
		await expect.element(page.getByRole('checkbox', { name: 'Select Reine' })).toBeChecked();
		await expect.element(page.getByRole('checkbox', { name: 'Select Hamnoy' })).not.toBeChecked();
	});

	it('reports the preselect as consumed, so an owner can drop it before a remount', async () => {
		const onpreselectconsumed = vi.fn();
		render(CollectionAllItems, {
			collection: collection(),
			user: { uuid: 'me' },
			canSelect: true,
			preselect: { ids: ['L1'], nonce: 1 },
			onpreselectconsumed
		});
		await expect.element(page.getByText('1 selected')).toBeVisible();
		expect(onpreselectconsumed).toHaveBeenCalledTimes(1);
		// Remounted with the preselect dropped: select mode stays closed.
		render(CollectionAllItems, {
			collection: collection(),
			user: { uuid: 'me' },
			canSelect: true,
			preselect: undefined
		});
		// Only the first list is still selecting: the remounted one is idle.
		expect(document.body.textContent?.match(/1 selected/g)).toHaveLength(1);
	});

	it('opens select mode again for a newer nonce on the same mounted list', async () => {
		const screen = await render(CollectionAllItems, {
			collection: collection(),
			user: { uuid: 'me' },
			canSelect: true,
			preselect: { ids: ['L1'], nonce: 1 }
		});
		await expect.element(page.getByText('1 selected')).toBeVisible();
		await page.getByRole('button', { name: 'Cancel' }).click();
		await expect.element(page.getByText('1 selected')).not.toBeInTheDocument();
		await screen.rerender({ preselect: undefined });
		await screen.rerender({ preselect: { ids: ['L2'], nonce: 2 } });
		await expect.element(page.getByText('1 selected')).toBeVisible();
		await expect.element(page.getByRole('checkbox', { name: 'Select Hamnoy' })).toBeChecked();
	});
});
