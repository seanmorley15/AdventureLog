import type { Component } from 'svelte';
import { placeMapUrl } from '#lib/map/places.js';
import type { PlaceSearchResult } from '#lib/types.js';
import type { QuickNavAction } from './actions.js';
import { getSearchTypeIcon } from './icons.js';
import type { SearchHit } from './types.js';
import MapMarker from '~icons/mdi/map-marker';

/** One row of results: something in your log, a page of the app, or a place to look at on the map. */
export type SearchEntry = {
	key: string;
	url: string;
	title: string;
	subtitle: string;
	icon: Component<any>;
	/** A location's category, shown instead of the icon. */
	emoji?: string;
	/** Translation key of what it is. */
	kind?: string;
	visited?: boolean;
	shared?: boolean;
};

export function hitEntry(hit: SearchHit): SearchEntry {
	return {
		key: `${hit.type}-${hit.id}`,
		url: hit.url,
		title: hit.title,
		subtitle: hit.subtitle,
		icon: getSearchTypeIcon(hit.type),
		emoji:
			hit.type === 'location' && hit.meta?.category_icon
				? String(hit.meta.category_icon)
				: undefined,
		kind: `search.types.${hit.type}`,
		visited: !!hit.meta?.is_visited,
		shared: !!hit.meta?.is_shared
	};
}

export function placeEntry(place: PlaceSearchResult): SearchEntry {
	return {
		key: `place-${place.id}`,
		url: placeMapUrl(place),
		title: place.name,
		subtitle: place.location,
		icon: MapMarker
	};
}

export function actionEntry(
	action: QuickNavAction,
	translate: (key: string) => string
): SearchEntry {
	return {
		key: `action-${action.id}`,
		url: action.url,
		title: translate(action.titleKey),
		subtitle: translate(action.subtitleKey),
		icon: action.icon
	};
}
