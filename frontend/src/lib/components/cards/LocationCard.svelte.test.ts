import { afterEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import LocationCard from './LocationCard.svelte';
import { addToast } from '#lib/toasts.js';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));
vi.mock('#lib/toasts.js', () => ({ addToast: vi.fn() }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const me = { uuid: 'me', username: 'me' } as any;

function setup(role: string, createdBy: string | null) {
	const adventure: any = {
		id: 'loc1',
		name: 'Hut',
		images: [],
		visits: [],
		tags: [],
		collections: ['c1'],
		user: { uuid: 'owner', username: 'owner' },
		created_by_you: createdBy === 'me'
	};
	const collection: any = {
		id: 'c1',
		name: 'Alps',
		user: 'owner',
		shared_with: ['me'],
		collaborators: [{ uuid: 'me', username: 'me', is_owner: false, role }]
	};
	render(LocationCard as any, { user: me, adventure, collection });
}

describe('LocationCard Remove from the trip', () => {
	it('is offered to an editor who added the place', async () => {
		setup('editor', 'me');
		await page.getByRole('button', { name: 'Location actions' }).click();
		await expect.element(page.getByText('Remove from Alps')).toBeInTheDocument();
	});

	it("is not offered for someone else's place", async () => {
		setup('editor', 'sam');
		// Nothing to offer, so no empty menu either.
		await expect
			.element(page.getByRole('button', { name: 'Location actions' }))
			.not.toBeInTheDocument();
	});

	it('is not offered once the creator is a viewer', async () => {
		setup('viewer', 'me');
		// Nothing to offer, so no empty menu either.
		await expect
			.element(page.getByRole('button', { name: 'Location actions' }))
			.not.toBeInTheDocument();
	});
});

describe('LocationCard Duplicate', () => {
	afterEach(() => vi.unstubAllGlobals());

	it('says the copy would go over the storage limit on 413 media_quota_exceeded', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () =>
				Response.json(
					{ detail: 'Storage full.', code: 'media_quota_exceeded', limit_bytes: 1 },
					{ status: 413 }
				)
			)
		);
		const adventure: any = {
			id: 'loc1',
			name: 'Hut',
			images: [],
			visits: [],
			tags: [],
			collections: [],
			user: { uuid: 'me', username: 'me' }
		};
		render(LocationCard as any, { user: me, adventure });
		await page.getByRole('button', { name: 'Location actions' }).click();
		await page.getByRole('button', { name: en.adventures.duplicate }).click();
		await vi.waitFor(() =>
			expect(addToast).toHaveBeenCalledWith('error', en.adventures.location_duplicate_quota)
		);
	});
});

describe('LocationCard delete warning', () => {
	afterEach(() => vi.unstubAllGlobals());

	const sam = {
		uuid: 'sam',
		username: 'sam',
		first_name: 'Sam',
		last_name: 'Roe',
		profile_pic: null
	};
	const mine = {
		uuid: 'me',
		username: 'me',
		first_name: 'Mia',
		last_name: null,
		profile_pic: null
	};
	const place = (owner: string, travelers: unknown[]): any => ({
		id: 'loc1',
		name: 'Hut',
		images: [],
		tags: [],
		collections: [],
		user: { uuid: owner, username: owner },
		can_delete: true,
		visits: [{ id: 'v1', travelers }]
	});

	async function openWarning() {
		await page.getByRole('button', { name: 'Location actions' }).click();
		await page.getByRole('button', { name: en.adventures.delete }).click();
	}

	it('names who keeps a copy, from the server preview, for the owner', async () => {
		const spy = vi.fn(async (url: string) =>
			String(url).endsWith('/delete-preview/')
				? Response.json({
						people_released: [sam],
						includes_you: false,
						visits_deleted: 0,
						others_uploads: 0,
						removed_placements: 0
					})
				: Response.json({})
		);
		vi.stubGlobal('fetch', spy);
		render(LocationCard as any, { user: me, adventure: place('me', [mine]) });
		await openWarning();
		await expect
			.element(page.getByText(/Sam Roe traveled here too\. They keep their own copy/))
			.toBeVisible();
		expect(spy.mock.calls.some(([u]) => u === '/api/locations/loc1/delete-preview/')).toBe(true);
	});

	it("says what goes with the place in the owner's words, not as other people's uploads", async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () =>
				Response.json({
					people_released: [sam],
					includes_you: false,
					visits_deleted: 1,
					others_uploads: 2,
					removed_placements: 0
				})
			)
		);
		render(LocationCard as any, { user: me, adventure: place('me', [mine]) });
		await openWarning();
		await expect
			.element(page.getByText(/2 photos, files or activities on the visits being copied/))
			.toBeVisible();
		expect(page.getByText(/other people added to those visits/).elements()).toHaveLength(0);
	});

	it('shows it is loading the preview and ignores a second click meanwhile', async () => {
		let answer: (value: Response) => void = () => {};
		const spy = vi.fn(
			(url: string) =>
				new Promise<Response>((resolve) => {
					if (String(url).endsWith('/delete-preview/')) answer = resolve;
					else resolve(Response.json({}));
				})
		);
		vi.stubGlobal('fetch', spy);
		render(LocationCard as any, { user: me, adventure: place('me', [mine]) });
		await page.getByRole('button', { name: 'Location actions' }).click();
		const remove = page.getByRole('button', { name: en.adventures.delete });
		await remove.click();
		await expect.element(remove).toBeDisabled();
		await expect.element(remove).toHaveAttribute('aria-busy', 'true');
		(remove.element() as HTMLButtonElement).click();
		const previews = () => spy.mock.calls.filter(([u]) => String(u).endsWith('/delete-preview/'));
		expect(previews()).toHaveLength(1);
		answer(
			Response.json({
				people_released: [],
				includes_you: false,
				visits_deleted: 0,
				others_uploads: 0,
				removed_placements: 0
			})
		);
		await expect.element(page.getByText(/Are you sure you want to delete Hut\?/)).toBeVisible();
		expect(previews()).toHaveLength(1);
	});

	it('asks the preview for the person who added it too', async () => {
		const spy = vi.fn(async (_url: string) =>
			Response.json({
				people_released: [],
				includes_you: false,
				visits_deleted: 0,
				others_uploads: 0,
				removed_placements: 0
			})
		);
		vi.stubGlobal('fetch', spy);
		const collection: any = {
			id: 'c1',
			name: 'Alps',
			user: 'owner',
			shared_with: ['me'],
			collaborators: [{ uuid: 'me', username: 'me', is_owner: false, role: 'editor' }]
		};
		render(LocationCard as any, { user: me, adventure: place('owner', [mine]), collection });
		await openWarning();
		await expect.element(page.getByText(/Are you sure you want to delete Hut\?/)).toBeVisible();
		expect(spy.mock.calls.some(([u]) => u === '/api/locations/loc1/delete-preview/')).toBe(true);
	});

	it('never names the person deleting', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response(null, { status: 403 }))
		);
		// A creator who logged a visit, deleting someone else's place.
		const collection: any = {
			id: 'c1',
			name: 'Alps',
			user: 'owner',
			shared_with: ['me'],
			collaborators: [{ uuid: 'me', username: 'me', is_owner: false, role: 'editor' }]
		};
		render(LocationCard as any, { user: me, adventure: place('owner', [mine]), collection });
		await openWarning();
		await expect.element(page.getByText(/Are you sure you want to delete Hut\?/)).toBeVisible();
		expect(page.getByText(/traveled here too/).elements()).toHaveLength(0);
	});

	it("falls back to the visits' travelers when the preview fails", async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response(null, { status: 500 }))
		);
		render(LocationCard as any, { user: me, adventure: place('me', [mine, sam]) });
		await openWarning();
		await expect.element(page.getByText(/^.*Sam Roe traveled here too\./)).toBeVisible();
		expect(page.getByText(/Mia/).elements()).toHaveLength(0);
	});
});

describe('LocationCard wording', () => {
	afterEach(() => vi.unstubAllGlobals());

	const ownPlace = (extra: object = {}): any => ({
		id: 'loc1',
		name: 'Hut',
		images: [],
		visits: [],
		tags: [],
		collections: ['c1'],
		user: { uuid: 'me', username: 'me' },
		created_by_you: true,
		...extra
	});

	it("names the owner of someone else's location", async () => {
		render(LocationCard as any, {
			user: me,
			adventure: ownPlace({ user: { uuid: 'sam', username: 'sam', first_name: 'Sam' } })
		});
		await expect.element(page.getByText('Owned by Sam')).toBeVisible();
	});

	it('leaves out "Added by you" when nobody else is on the collection', async () => {
		const collection: any = { id: 'c1', name: 'Alps', user: 'me', shared_with: [] };
		render(LocationCard as any, { user: me, adventure: ownPlace(), collection });
		await expect.element(page.getByText('Hut')).toBeVisible();
		expect(page.getByText(en.cards.added_by_you).elements()).toHaveLength(0);
	});

	it('says "Added by you" on a shared collection', async () => {
		const collection: any = { id: 'c1', name: 'Alps', user: 'me', shared_with: ['sam'] };
		render(LocationCard as any, { user: me, adventure: ownPlace(), collection });
		await expect.element(page.getByText(en.cards.added_by_you)).toBeVisible();
	});

	it('confirms a delete with a red button naming what goes', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () =>
				Response.json({
					people_released: [],
					includes_you: false,
					visits_deleted: 0,
					others_uploads: 0,
					removed_placements: 0
				})
			)
		);
		render(LocationCard as any, { user: me, adventure: ownPlace({ can_delete: true }) });
		await page.getByRole('button', { name: 'Location actions' }).click();
		await page.getByRole('button', { name: en.adventures.delete }).click();
		const confirm = page
			.getByRole('dialog')
			.getByRole('button', { name: en.adventures.delete_location });
		await expect.element(confirm).toBeVisible();
		await expect.element(confirm).toHaveClass(/btn-error/);
	});
});
