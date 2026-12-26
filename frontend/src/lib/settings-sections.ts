import type { Component } from 'svelte';
import Account from '~icons/mdi/account';
import Database from '~icons/mdi/database-outline';
import LinkVariant from '~icons/mdi/link-variant';
import Lock from '~icons/mdi/lock-outline';
import ShieldAccount from '~icons/mdi/shield-account';
import Tune from '~icons/mdi/tune';

export type SettingsSection = {
	id: string;
	icon: Component<any>;
	/** Translation keys. */
	label: string;
	hint: string;
};

const SECTIONS: SettingsSection[] = [
	{
		id: 'profile',
		icon: Account,
		label: 'navbar.profile',
		hint: 'settings.section_profile_hint'
	},
	{
		id: 'preferences',
		icon: Tune,
		label: 'settings.preferences',
		hint: 'settings.section_preferences_hint'
	},
	{
		id: 'security',
		icon: Lock,
		label: 'settings.account_and_security',
		hint: 'settings.section_security_hint'
	},
	{
		id: 'integrations',
		icon: LinkVariant,
		label: 'settings.integrations',
		hint: 'settings.section_integrations_hint'
	},
	{
		id: 'data',
		icon: Database,
		label: 'settings.your_data',
		hint: 'settings.section_data_hint'
	}
];

const ADMIN: SettingsSection = {
	id: 'admin',
	icon: ShieldAccount,
	label: 'settings.administration',
	hint: 'settings.section_admin_hint'
};

/** `?tab=` values of older links, and the section that holds those settings now. */
const MOVED: Record<string, string> = {
	emails: 'security',
	danger: 'security',
	import_export: 'data'
};

export function settingsSections(isStaff: boolean): SettingsSection[] {
	return isStaff ? [...SECTIONS, ADMIN] : SECTIONS;
}

/** The section a `?tab=` value opens; null shows the list of sections on small screens. */
export function sectionForTab(tab: string | null, isStaff: boolean): string | null {
	if (!tab) return null;
	const id = MOVED[tab] ?? tab;
	return settingsSections(isStaff).some((section) => section.id === id) ? id : null;
}
