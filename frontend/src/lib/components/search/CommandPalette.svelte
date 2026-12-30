<!-- Search from anywhere: your log, the pages of the app, and places in the world. -->
<script lang="ts">
	import { onMount, tick, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { goto } from '$app/navigation';
	import { debounce } from '#lib';
	import { openLocationHref } from '#lib/location-drawer.svelte.js';
	import { askAboutTyping, MIN_PLACE_QUERY, typing } from '#lib/map/place-search.svelte.js';
	import { searchPlaces } from '#lib/map/places.js';
	import { matchingActions, quickNavActions } from '#lib/search/actions.js';
	import { searchApp } from '#lib/search/api.js';
	import { actionEntry, hitEntry, placeEntry, type SearchEntry } from '#lib/search/entries.js';
	import {
		addRecentSearch,
		closeCommandPalette,
		getRecentSearches,
		openCommandPalette,
		palette
	} from '#lib/search/palette.svelte.js';
	import SearchRow from '#lib/search/SearchRow.svelte';
	import type { SearchTab } from '#lib/search/types.js';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import History from '~icons/mdi/history';
	import Magnify from '~icons/mdi/magnify';

	const uid = $props.id();
	/** The shortest search each tab answers. */
	const MIN: Record<SearchTab, number> = { log: 2, places: MIN_PLACE_QUERY };

	let query = $state('');
	let tab = $state<SearchTab>('log');
	let selected = $state(0);
	let loading = $state(false);
	/** Places are only searched for when asked to: with Enter, or the button. */
	let waiting = $state(false);
	/** They were searched for while typing, and asking for it may find more. */
	let more = $state(false);
	let failed = $state('');
	/** What was found, and for which search: shown until the next answer comes. */
	let found = $state<{ tab: SearchTab; term: string; entries: SearchEntry[] } | null>(null);
	let recent = $state<string[]>([]);
	let list: HTMLDivElement | null = $state(null);

	const term = $derived(query.trim());
	const actions = $derived(
		tab === 'log' ? (term ? matchingActions(term, $t) : quickNavActions) : []
	);
	const results = $derived(found?.tab === tab && term.length >= MIN[tab] ? found.entries : []);
	const entries = $derived([...actions.map((action) => actionEntry(action, $t)), ...results]);
	const nothing = $derived(
		!loading &&
			!waiting &&
			!failed &&
			found?.tab === tab &&
			found.term === term &&
			entries.length === 0
	);

	function show(node: HTMLDialogElement) {
		query = palette.query;
		tab = palette.tab;
		selected = 0;
		found = null;
		waiting = false;
		more = false;
		failed = '';
		recent = getRecentSearches();
		void askAboutTyping();
		const opener = document.activeElement as HTMLElement | null;
		node.showModal();
		void tick().then(() => node.querySelector('input')?.select());
		if (query) search(true);
		return () => {
			// The answer to a search nobody waits for any more.
			request++;
			loading = false;
			node.close();
			if (opener?.isConnected) opener.focus({ preventScroll: true });
		};
	}

	let request = 0;
	const lookUp = debounce(async (wanted: string, where: SearchTab, id: number, typed: boolean) => {
		if (id !== request) return;
		try {
			const answer =
				where === 'log'
					? { entries: (await searchApp(wanted, { limit: 8 })).results.map(hitEntry), more: false }
					: await searchPlaces(wanted, typed).then(({ results, more }) => ({
							entries: results.map(placeEntry),
							more
						}));
			if (id !== request) return;
			found = { tab: where, term: wanted, entries: answer.entries };
			more = answer.more;
			if (more && !typed) failed = $t('search.better_matches_failed');
		} catch (error) {
			if (id !== request) return;
			if (found?.tab !== where || found.term !== wanted) found = null;
			failed = (error as Error).message || $t('search.failed');
		} finally {
			if (id === request) loading = false;
		}
	}, 300);

	/** `now`: it was asked for, and is not one more letter typed. */
	function search(now = false) {
		const id = ++request;
		selected = 0;
		failed = '';
		more = false;
		const enough = term.length >= MIN[tab];
		waiting = enough && tab === 'places' && !now && !typing.searches;
		loading = enough && !waiting;
		if (loading) lookUp(term, tab, id, !now);
		else found = null;
	}

	function chooseTab(next: SearchTab) {
		tab = next;
		search(true);
	}

	/** Something was chosen: the search has done its work. */
	function opened() {
		if (term.length >= 2) addRecentSearch(term);
		closeCommandPalette();
	}

	function seeAll() {
		opened();
		void goto(`/search?q=${encodeURIComponent(term)}`);
	}

	async function move(by: number) {
		if (entries.length === 0) return;
		selected = (selected + by + entries.length) % entries.length;
		await tick();
		list?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
	}

	function handleKeydown(event: KeyboardEvent) {
		if (event.key === 'ArrowDown') void move(1);
		else if (event.key === 'ArrowUp') void move(-1);
		else if (event.key === 'Enter' && !event.isComposing) {
			if (waiting || (tab === 'places' && (failed || more) && !entries.length)) search(true);
			else list?.querySelector<HTMLElement>('[aria-selected="true"]')?.click();
		} else return;
		event.preventDefault();
	}

	onMount(() => {
		const shortcut = (event: KeyboardEvent) => {
			if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
				event.preventDefault();
				if (palette.open) closeCommandPalette();
				else openCommandPalette();
			}
		};
		document.addEventListener('keydown', shortcut);
		return () => document.removeEventListener('keydown', shortcut);
	});
</script>

{#snippet heading(text: string)}
	<p class="px-3 pt-3 pb-1 text-sm font-semibold text-base-content/70 first:pt-0">{text}</p>
{/snippet}

{#snippet rows(from: number, to: number)}
	{#each entries.slice(from, to) as entry, index (entry.key)}
		<SearchRow
			{entry}
			selected={selected === from + index}
			id="{uid}-{from + index}"
			role="option"
			aria-selected={selected === from + index}
			tabindex={-1}
			data-location-drawer="ignore"
			onclick={(event) => {
				// A new tab leaves the search open.
				if (event.ctrlKey || event.metaKey || event.shiftKey) return;
				opened();
				// The side panel would take the click before the search could close.
				if (openLocationHref(entry.url)) event.preventDefault();
			}}
		/>
	{/each}
{/snippet}

{#if palette.open}
	<dialog
		class="modal modal-top justify-items-center sm:pt-[12vh]"
		aria-label={$t('navbar.search')}
		onclose={closeCommandPalette}
		{@attach (node) => untrack(() => show(node))}
	>
		<div
			class="modal-box flex w-full max-w-2xl flex-col overflow-hidden border border-base-300 p-0 shadow-2xl max-sm:h-dvh max-sm:max-h-dvh max-sm:rounded-none sm:max-h-[70vh] sm:rounded-box"
		>
			<div class="shrink-0 space-y-3 border-b border-base-300 p-3 sm:p-4">
				<div class="flex items-center gap-2">
					<label class="input w-full input-lg">
						{#if loading}<span
								class="loading loading-sm shrink-0 loading-spinner text-base-content/60"
							></span>
						{:else}<Magnify class="h-5 w-5 shrink-0 text-base-content/60" />{/if}
						<input
							type="text"
							role="combobox"
							placeholder={$t('navbar.search')}
							aria-label={$t('navbar.search')}
							aria-expanded={entries.length > 0}
							aria-controls="{uid}-list"
							aria-activedescendant={entries.length > 0 ? `${uid}-${selected}` : undefined}
							autocomplete="off"
							spellcheck="false"
							enterkeyhint="go"
							bind:value={query}
							oninput={() => search()}
							onkeydown={handleKeydown}
						/>
						<kbd class="kbd kbd-sm max-sm:hidden">Esc</kbd>
					</label>
					<button type="button" class="btn btn-ghost sm:hidden" onclick={closeCommandPalette}>
						{$t('adventures.cancel')}
					</button>
				</div>
				<Tabs
					label={$t('navbar.search')}
					tabs={[
						{ id: 'log', label: $t('search.tab_adventures') },
						{ id: 'places', label: $t('search.tab_places') }
					]}
					value={tab}
					onChange={(id) => chooseTab(id as SearchTab)}
				/>
			</div>

			<div class="min-h-0 flex-1 overflow-y-auto overscroll-contain p-2 sm:min-h-72">
				{#if failed}
					<p class="px-4 pt-3 text-center text-error" role="alert">{failed}</p>
				{/if}
				{#if waiting || (more && !nothing)}
					<div class="px-4 text-center {more ? 'py-3' : 'py-8'}">
						<button
							type="button"
							class="btn h-auto max-w-full py-2 btn-outline"
							onmousedown={(event) => event.preventDefault()}
							onclick={() => search(true)}
						>
							{$t(more ? 'search.better_matches_for' : 'search.search_places_for', {
								values: { query: term }
							})}
						</button>
					</div>
				{/if}
				<div
					bind:this={list}
					id="{uid}-list"
					role="listbox"
					aria-label={$t('search.results_heading')}
				>
					{#if actions.length > 0}
						{@render heading($t('search.go_to'))}
						{@render rows(0, actions.length)}
					{/if}
					{#if results.length > 0}
						{@render heading(
							$t(tab === 'log' ? 'search.results_heading' : 'search.places_heading')
						)}
						{@render rows(actions.length, entries.length)}
					{/if}
				</div>
				{#if !term && recent.length > 0}
					{@render heading($t('search.recent_searches'))}
					{#each recent as earlier (earlier)}
						<button
							type="button"
							class="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-start hover:bg-base-200"
							onclick={(event) => {
								query = earlier;
								search(true);
								event.currentTarget.closest('dialog')?.querySelector('input')?.focus();
							}}
						>
							<History class="h-5 w-5 shrink-0 text-base-content/60" />
							<span class="truncate">{earlier}</span>
						</button>
					{/each}
				{/if}
				{#if nothing}
					<div class="px-4 py-8 text-center" role="status">
						<p class="wrap-anywhere text-base-content/70">
							{$t(tab === 'log' ? 'search.nothing_in_log' : 'search.no_places', {
								values: { query: term }
							})}
						</p>
						{#if more || (tab === 'log' && term.length >= MIN.places)}
							<button
								type="button"
								class="btn mt-3 h-auto max-w-full py-2 btn-outline"
								onclick={() => chooseTab('places')}
							>
								{$t('search.search_places_for', { values: { query: term } })}
							</button>
						{/if}
					</div>
				{:else if tab === 'places' && term.length < MIN.places}
					<p class="px-4 py-8 text-center text-base-content/70">{$t('search.places_min_chars')}</p>
				{/if}
			</div>

			{#if tab === 'log' && results.length > 0}
				<div class="flex shrink-0 justify-end border-t border-base-300 bg-base-200/40 p-3">
					<button type="button" class="btn btn-sm btn-primary max-sm:w-full" onclick={seeAll}>
						{$t('search.see_all_results')}
					</button>
				</div>
			{/if}
		</div>
		<button
			type="button"
			class="modal-backdrop"
			tabindex="-1"
			aria-label={$t('search.close')}
			onclick={closeCommandPalette}
		></button>
	</dialog>
{/if}
