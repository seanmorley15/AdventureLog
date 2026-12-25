import { describe, expect, it, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../locales/en.json';
import AccountMenu from './AccountMenu.svelte';

// It reads the app version from SvelteKit's environment, which a component test has not.
vi.mock('./AboutModal.svelte', () => ({ default: () => {} }));
vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const staff = { username: 'admin', first_name: 'Ada', last_name: '', is_staff: true };

const openMenu = (name = en.navbar.account_menu) => page.getByRole('button', { name }).click();

describe('Account menu', () => {
	// /admin is served by Django, not SvelteKit: a client-side navigation lands on a 404 (#1376).
	it('opens the admin panel with a full page load', async () => {
		render(AccountMenu, { user: staff });
		await openMenu();
		const link = page.getByRole('link', { name: en.navbar.admin_panel });
		await expect.element(link).toHaveAttribute('href', '/admin');
		await expect.element(link).toHaveAttribute('data-sveltekit-reload');
	});

	it('hides the admin panel from non-staff users', async () => {
		render(AccountMenu, { user: { ...staff, is_staff: false } });
		await openMenu();
		await expect.element(page.getByRole('link', { name: en.navbar.settings })).toBeVisible();
		await expect.element(page.getByText(en.navbar.admin_panel)).not.toBeInTheDocument();
	});

	it('moves with the arrow keys, and Escape closes it back to its button', async () => {
		render(AccountMenu, { user: null });
		const button = page.getByRole('button', { name: en.navbar.language_and_theme });
		(button.element() as HTMLElement).focus();
		await userEvent.keyboard('{ArrowDown}');
		await expect
			.element(page.getByRole('combobox', { name: en.navbar.theme_selection }))
			.toHaveFocus();
		await userEvent.keyboard('{Escape}');
		await expect.element(button).toHaveFocus();
		await expect.element(page.getByText(en.navbar.about)).not.toBeInTheDocument();
	});
});
