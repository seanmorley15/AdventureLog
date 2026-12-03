import { describe, expect, it, vi } from 'vitest';
import { page } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import EmailsSettingsPanel from './EmailsSettingsPanel.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

const base = () => ({
	emails: [{ email: 'me@example.com', verified: true, primary: true }],
	newEmail: '',
	onVerify: vi.fn(),
	onMakePrimary: vi.fn(),
	onRemove: vi.fn(),
	onAdd: vi.fn()
});

describe('EmailsSettingsPanel trip emails', () => {
	it('is on by default and saves the switch when turned off', async () => {
		const onTripEmailsChange = vi.fn(async () => {});
		render(EmailsSettingsPanel, { ...base(), onTripEmailsChange });
		const toggle = page.getByRole('checkbox', { name: /Email me about trip activity/ });
		await expect.element(toggle).toBeChecked();
		await toggle.click();
		expect(onTripEmailsChange).toHaveBeenCalledWith(false);
	});

	it('shows it off when the account has it off, and turns it back on', async () => {
		const onTripEmailsChange = vi.fn(async () => {});
		render(EmailsSettingsPanel, { ...base(), tripEmails: false, onTripEmailsChange });
		const toggle = page.getByRole('checkbox', { name: /Email me about trip activity/ });
		await expect.element(toggle).not.toBeChecked();
		await toggle.click();
		expect(onTripEmailsChange).toHaveBeenCalledWith(true);
	});

	it('stays where it was while the save is pending, then follows what was saved', async () => {
		let finish: () => void = () => {};
		const onTripEmailsChange = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)));
		render(EmailsSettingsPanel, { ...base(), onTripEmailsChange });
		const toggle = page.getByRole('checkbox', { name: /Email me about trip activity/ });
		await toggle.click();
		await expect.element(toggle).toBeDisabled();
		await expect.element(toggle).toBeChecked();
		finish();
		await expect.element(toggle).toBeEnabled();
	});
});
