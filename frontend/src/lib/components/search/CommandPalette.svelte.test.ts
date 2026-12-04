import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import CommandPalette from './CommandPalette.svelte';
import { commandPaletteOpen } from '#lib/search/palette.js';
import { goto } from '$app/navigation';

vi.mock('$app/env', () => ({ browser: true }));
vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('#lib/location-drawer.svelte.js', () => ({ openLocationHref: () => false }));
vi.mock('#lib/map/places.js', async (importOriginal) => ({
	...(await importOriginal<typeof import('#lib/map/places.js')>()),
	searchPlaces: vi.fn(async () => ({
		results: [
			{
				id: 'g1',
				name: 'Cafe Central',
				lat: 48.2,
				lng: 16.36,
				location: 'Vienna, Austria',
				place_id: 'ChIJabc'
			}
		]
	}))
}));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

beforeEach(() => commandPaletteOpen.set(true));
afterEach(() => {
	commandPaletteOpen.set(false);
	vi.clearAllMocks();
});

describe('CommandPalette places', () => {
	it('opens the map with the place name, id and address, not just a viewport', async () => {
		render(CommandPalette, {});
		// No stylesheet loads here, so the closed-looking <dialog> is hidden to role queries.
		const byText = (selector: string, text: string) =>
			[...document.querySelectorAll<HTMLElement>(selector)].find((el) =>
				el.textContent?.includes(text)
			);
		byText('button.tab', 'Places')!.click();
		const input = document.querySelector<HTMLInputElement>(
			`input[placeholder="${en.navbar.search}"]`
		)!;
		input.value = 'cafe central';
		input.dispatchEvent(new Event('input', { bubbles: true }));
		await vi.waitFor(() =>
			expect(byText('button[data-palette-index]', 'Cafe Central')).toBeTruthy()
		);
		byText('button[data-palette-index]', 'Cafe Central')!.click();

		expect(goto).toHaveBeenCalledOnce();
		const url = new URL(String(vi.mocked(goto).mock.calls[0][0]), 'http://x');
		expect(url.pathname).toBe('/map');
		expect(url.searchParams.get('lat')).toBe('48.2');
		expect(url.searchParams.get('lng')).toBe('16.36');
		expect(url.searchParams.get('name')).toBe('Cafe Central');
		expect(url.searchParams.get('place_id')).toBe('ChIJabc');
		expect(url.searchParams.get('address')).toBe('Vienna, Austria');
	});
});
