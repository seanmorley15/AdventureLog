import { browser } from '$app/env';
import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import type { IntegrationsResponse } from '#lib/integrations.js';
import { searchPlaces } from '#lib/map/places.js';
import type { PlaceSearchResult } from '#lib/types.js';

/** The shortest text that is searched for. */
export const MIN_PLACE_QUERY = 3;
const PAUSE = 300;

/** Whether the server lets places be searched as someone types. Until it said so, it does not. */
export const typing = $state({ searches: false });
let asked: Promise<void> | undefined;

/** Asks the server once whether places may be searched as someone types. */
export function askAboutTyping(): Promise<void> {
	asked ??= fetch('/api/integrations/')
		.then(async (response) => {
			if (!response.ok) throw new Error(String(response.status));
			const settings: IntegrationsResponse = await response.json();
			typing.searches = settings.search_as_you_type ?? false;
		})
		.catch(() => {
			// The next search box asks again.
			asked = undefined;
		});
	return asked;
}

/** The search behind a box for places: when it runs, and what it found. */
export class PlaceSearch {
	results = $state.raw<PlaceSearchResult[]>([]);
	provider = $state<string | null>(null);
	error = $state<string | null>(null);
	searching = $state(false);
	/** The text was searched for, so no results means there are none. */
	searched = $state(false);
	/** The text to search for with Enter: it was not yet, or only quickly, while typing. Or empty. */
	waiting = $state('');
	#timer: ReturnType<typeof setTimeout> | undefined;
	// Only the latest search may answer.
	#latest = 0;
	// The search the results are for.
	#found = '';

	/** `near` tells where to look first, at the time of each search. */
	constructor(private near: () => { lat: number; lng: number } | null = () => null) {
		if (!browser) return;
		void askAboutTyping().then(() => {
			// Typed before the server said that it may be searched for.
			if (this.waiting && typing.searches) this.type(this.waiting);
		});
	}

	/** The text changed. */
	type(text: string) {
		const query = text.trim();
		if (query.length < MIN_PLACE_QUERY || !typing.searches) {
			this.reset();
			if (query.length >= MIN_PLACE_QUERY) this.waiting = query;
			return;
		}
		this.#supersede();
		this.searching = true;
		this.#timer = setTimeout(() => this.#search(query, true), PAUSE);
	}

	/** Enter was pressed, or the button. */
	async run(text = this.waiting) {
		const query = text.trim();
		if (query.length < MIN_PLACE_QUERY) return this.reset();
		await this.#search(query);
	}

	async #search(query: string, typed = false) {
		const mine = this.#supersede();
		this.searching = true;
		try {
			const found = await searchPlaces(query, typed, this.near());
			if (mine !== this.#latest) return;
			this.results = found.results;
			this.provider = found.provider_used ?? null;
			this.#found = query;
			if (found.more) {
				this.waiting = query;
				if (!typed) this.error = get(t)('search.better_matches_failed');
			}
		} catch (error) {
			if (mine !== this.#latest) return;
			// The quick results for the same text are still good.
			if (query !== this.#found) this.results = [];
			this.waiting = query;
			this.error = (error instanceof Error && error.message) || get(t)('map.search_error');
		}
		this.searching = false;
		this.searched = true;
	}

	/** For the box's `onkeydown`. */
	enter(event: KeyboardEvent, text: string) {
		// Enter also confirms a word in Chinese or Japanese input.
		if (event.key !== 'Enter' || event.isComposing) return;
		// Not the form around it.
		event.preventDefault();
		void this.run(text);
	}

	reset() {
		this.#supersede();
		this.results = [];
		this.#found = '';
	}

	#supersede(): number {
		clearTimeout(this.#timer);
		this.error = null;
		this.searching = false;
		this.searched = false;
		this.waiting = '';
		return ++this.#latest;
	}
}
