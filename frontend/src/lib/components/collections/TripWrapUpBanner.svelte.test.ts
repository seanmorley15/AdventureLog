import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import TripWrapUpBanner from './TripWrapUpBanner.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const trip = (over: Record<string, unknown> = {}) =>
	({
		id: 'C1',
		type: 'trip',
		status: 'completed',
		is_archived: false,
		locations: [
			{ id: 'a', is_visited: true },
			{ id: 'b', is_visited: false },
			{ id: 'c', is_visited: false },
			{ id: 'idea', is_visited: false }
		],
		itinerary: [
			{ object_id: 'a', day_index: 1 },
			{ object_id: 'b', day_index: 1 },
			{ object_id: 'c', day_index: 2 },
			{ object_id: 'idea', day_index: null }
		],
		...over
	}) as any;

const props = (over: Record<string, unknown> = {}) => ({
	collection: trip(),
	canModify: true,
	canArchive: true,
	onreview: vi.fn(),
	onviewstory: vi.fn(),
	onarchive: vi.fn(),
	...over
});

beforeEach(() => localStorage.clear());
afterEach(() => localStorage.clear());

describe('TripWrapUpBanner', () => {
	it('counts what was planned on a day, not ideas, and reviews exactly what was missed', async () => {
		const p = props();
		render(TripWrapUpBanner, p);
		await expect.element(page.getByText('Trip finished. 1 of 3 locations visited')).toBeVisible();
		await page.getByRole('button', { name: 'Review' }).click();
		expect(p.onreview).toHaveBeenCalledWith(['b', 'c']);
	});

	it.each([
		['not completed', { collection: trip({ status: 'in_progress' }) }],
		['not an editor', { canModify: false }],
		['archived', { collection: trip({ is_archived: true }) }],
		['a folder, not a trip', { collection: trip({ type: 'folder' }) }]
	])('is hidden when %s', async (_name, over) => {
		render(TripWrapUpBanner, props(over));
		await expect.element(page.getByRole('button', { name: 'View story' })).not.toBeInTheDocument();
	});

	it('offers Archive only to the owner, not to an editor', async () => {
		render(TripWrapUpBanner, props({ canArchive: false }));
		await expect.element(page.getByRole('button', { name: 'View story' })).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Review' })).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Archive' })).not.toBeInTheDocument();
	});

	it('hides Review from a guest-link session but keeps the rest', async () => {
		render(TripWrapUpBanner, props({ canReview: false }));
		await expect.element(page.getByRole('button', { name: 'View story' })).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Review' })).not.toBeInTheDocument();
	});
});
