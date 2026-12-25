import type { Component } from 'svelte';
import AccountGroup from '~icons/mdi/account-group';
import Calendar from '~icons/mdi/calendar';
import Earth from '~icons/mdi/earth';
import FolderMultiple from '~icons/mdi/folder-multiple';
import Home from '~icons/mdi/home';
import Map from '~icons/mdi/map';
import MapMarker from '~icons/mdi/map-marker';

/** One icon per section, the same in the navbar, the search palette and on the pages. */
export const sectionIcons = {
	home: Home,
	collections: FolderMultiple,
	locations: MapMarker,
	map: Map,
	worldtravel: Earth,
	calendar: Calendar,
	people: AccountGroup
} satisfies Record<string, Component<any>>;
