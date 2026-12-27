import { get } from 'svelte/store';
import { locale, t } from 'svelte-i18n';
import { addToast } from '#lib/toasts.js';

/** Light or dark as the device says. */
export const SYSTEM = 'system';

let theme = $state(
	(typeof document !== 'undefined' && document.documentElement.getAttribute('data-theme')) || SYSTEM
);

/** The theme in use, the same in the account menu and in Settings. */
export const appearance = {
	get theme() {
		return theme;
	}
};

function show(name: string) {
	theme = name;
	if (name === SYSTEM) document.documentElement.removeAttribute('data-theme');
	else document.documentElement.setAttribute('data-theme', name);
}

/** Applied at once and remembered by the server, without leaving the page. */
export async function setTheme(chosen: string) {
	const before = theme;
	show(chosen);
	const res = await fetch(`/?/setTheme&theme=${chosen}`, {
		method: 'POST',
		body: new FormData()
	}).catch(() => null);
	if (res?.ok) return;
	show(before);
	addToast('error', get(t)('navbar.theme_not_saved'));
}

export function setLanguage(chosen: string) {
	document.cookie = `locale=${chosen}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
	locale.set(chosen);
	window.location.reload();
}
