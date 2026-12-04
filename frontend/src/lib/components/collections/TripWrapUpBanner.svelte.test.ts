import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import TripWrapUpBanner from './TripWrapUpBanner.svelte';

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
			{ id: 'c', is_visited: false }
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
	it('counts the locations this person has not visited and reviews exactly those', async () => {
		const p = props();
		render(TripWrapUpBanner, p);
		await expect.element(page.getByText("2 planned locations weren't visited")).toBeVisible();
		await page.getByRole('button', { name: 'Review' }).click();
		expect(p.onreview).toHaveBeenCalledWith(['b', 'c']);
	});

	it('shows only View story and Archive when everything was visited', async () => {
		const p = props({ collection: trip({ locations: [{ id: 'a', is_visited: true }] }) });
		render(TripWrapUpBanner, p);
		await expect.element(page.getByRole('button', { name: 'View story' })).toBeVisible();
		await expect.element(page.getByRole('button', { name: 'Review' })).not.toBeInTheDocument();
		await page.getByRole('button', { name: 'Archive' }).click();
		expect(p.onarchive).toHaveBeenCalled();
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

	it('stays dismissed per collection', async () => {
		render(TripWrapUpBanner, props());
		await page.getByRole('button', { name: 'Dismiss' }).click();
		await expect.element(page.getByRole('button', { name: 'View story' })).not.toBeInTheDocument();
		expect(localStorage.getItem('adventurelog:wrapup-dismissed:C1')).toBe('1');
		render(TripWrapUpBanner, props());
		await expect.element(page.getByRole('button', { name: 'View story' })).not.toBeInTheDocument();
		render(TripWrapUpBanner, props({ collection: trip({ id: 'C2' }) }));
		await expect.element(page.getByRole('button', { name: 'View story' })).toBeVisible();
	});
});
