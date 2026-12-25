import Cog from '~icons/mdi/cog';
import type { Component } from 'svelte';
import { sectionIcons } from '#lib/icons.js';

export type QuickNavAction = {
	id: string;
	titleKey: string;
	subtitleKey: string;
	url: string;
	icon: Component<any>;
	keywords: string[];
};

export const quickNavActions: QuickNavAction[] = [
	{
		id: 'dashboard',
		titleKey: 'search.actions.dashboard',
		subtitleKey: 'search.actions.dashboard_desc',
		url: '/dashboard',
		icon: sectionIcons.home,
		keywords: ['dashboard', 'home', 'overview']
	},
	{
		id: 'locations',
		titleKey: 'search.actions.locations',
		subtitleKey: 'search.actions.locations_desc',
		url: '/locations',
		icon: sectionIcons.locations,
		keywords: ['adventures', 'locations', 'places']
	},
	{
		id: 'collections',
		titleKey: 'search.actions.collections',
		subtitleKey: 'search.actions.collections_desc',
		url: '/collections',
		icon: sectionIcons.collections,
		keywords: ['collections', 'trips']
	},
	{
		id: 'map',
		titleKey: 'search.actions.map',
		subtitleKey: 'search.actions.map_desc',
		url: '/map',
		icon: sectionIcons.map,
		keywords: ['map', 'pins']
	},
	{
		id: 'worldtravel',
		titleKey: 'search.actions.worldtravel',
		subtitleKey: 'search.actions.worldtravel_desc',
		url: '/worldtravel',
		icon: sectionIcons.worldtravel,
		keywords: ['countries', 'regions', 'cities', 'world']
	},
	{
		id: 'calendar',
		titleKey: 'search.actions.calendar',
		subtitleKey: 'search.actions.calendar_desc',
		url: '/calendar',
		icon: sectionIcons.calendar,
		keywords: ['calendar', 'events', 'schedule']
	},
	{
		id: 'users',
		titleKey: 'search.actions.users',
		subtitleKey: 'search.actions.users_desc',
		url: '/users',
		icon: sectionIcons.people,
		keywords: ['users', 'profiles', 'community']
	},
	{
		id: 'settings',
		titleKey: 'search.actions.settings',
		subtitleKey: 'search.actions.settings_desc',
		url: '/settings',
		icon: Cog,
		keywords: ['settings', 'preferences', 'account']
	}
];

export function filterQuickNavActions(query: string): QuickNavAction[] {
	const trimmed = query.trim();
	if (!trimmed || trimmed === '>') {
		return quickNavActions;
	}

	const normalized = trimmed.startsWith('>')
		? trimmed.slice(1).trim().toLowerCase()
		: trimmed.toLowerCase();
	if (!normalized) {
		return quickNavActions;
	}

	return quickNavActions.filter((action) =>
		action.keywords.some((keyword) => keyword.includes(normalized) || normalized.includes(keyword))
	);
}
