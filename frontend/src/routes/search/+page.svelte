<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { debounce } from '#lib';
	import { searchApp } from '#lib/search/api.js';
	import { hitEntry } from '#lib/search/entries.js';
	import { filterTypes, searchFilters } from '#lib/search/filters.js';
	import { openCommandPalette } from '#lib/search/palette.svelte.js';
	import SearchRow from '#lib/search/SearchRow.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import Alert from '~icons/mdi/alert-circle-outline';
	import Magnify from '~icons/mdi/magnify';

	let { data } = $props();

	// More are added by the button; a new search starts over.
	let results = $derived(data.results);
	let loadingMore = $state(false);
	let moreFailed = $state(false);

	const query = $derived(data.query);
	const filter = $derived(data.filter);
	const kinds = $derived(filterTypes(filter));
	let typed = $derived(query);

	/** The address says what is searched, so Back, reload and a copied link all work. */
	function show(changes: { q?: string; filter?: string }, replace = false) {
		const next = { q: query, filter, ...changes };
		const params = new URLSearchParams();
		if (next.q) params.set('q', next.q);
		if (next.filter !== 'all') params.set('filter', next.filter);
		void goto(`/search?${params}`, { replace, reset: false });
	}

	const search = debounce(() => {
		// The page may be gone, or the search already shown.
		if (page.url.pathname === '/search' && typed.trim() !== query) show({ q: typed.trim() }, true);
	}, 400);

	async function loadMore() {
		if (loadingMore) return;
		loadingMore = true;
		moreFailed = false;
		const before = data;
		try {
			const more = await searchApp(query, { types: kinds, limit: 20, offset: results.length });
			if (data === before) results = [...results, ...more.results];
		} catch {
			moreFailed = true;
		} finally {
			loadingMore = false;
		}
	}
</script>

<svelte:head>
	<meta name="description" content="Search your locations, collections, and travel data." />
</svelte:head>

<div
	class="min-h-[calc(100dvh-var(--navbar-height)-var(--dock-h))] bg-gradient-to-br from-base-200 via-base-100 to-base-200"
>
	<PageHeader
		title={$t('navbar.search')}
		tabTitle={query ? `${query} · ${$t('navbar.search')}` : $t('navbar.search')}
		icon={Magnify}
		subtitle={query && !data.error
			? $t('search.result_count', { values: { count: data.total } })
			: undefined}
	>
		<div class="flex flex-col gap-2 sm:gap-3">
			<form
				role="search"
				onsubmit={(event) => {
					event.preventDefault();
					if (typed.trim() !== query) show({ q: typed.trim() });
				}}
			>
				<label class="input w-full bg-base-100 sm:max-w-xl">
					<Magnify class="h-5 w-5 shrink-0 text-base-content/60" />
					<input
						type="search"
						placeholder={$t('search.field_placeholder')}
						aria-label={$t('search.field_placeholder')}
						autocomplete="off"
						bind:value={typed}
						oninput={search}
					/>
				</label>
			</form>
			{#if query}
				<Tabs
					label={$t('adventures.filters')}
					tabs={searchFilters.map(({ id }) => ({ id, label: $t(`search.filters.${id}`) }))}
					value={filter}
					onChange={(id) => show({ filter: id })}
				/>
			{/if}
		</div>
	</PageHeader>

	<div class="mx-auto max-w-3xl px-3 py-4 sm:px-6 sm:py-6">
		{#if data.error}
			<EmptyState icon={Alert} failed title={data.error}>
				<button type="button" class="btn btn-primary" onclick={() => window.location.reload()}>
					{$t('search.retry')}
				</button>
			</EmptyState>
		{:else if !query}
			<EmptyState
				icon={Magnify}
				title={$t('search.empty_prompt_title')}
				text={$t('search.empty_prompt_desc')}
			/>
		{:else if results.length === 0}
			<EmptyState
				icon={Magnify}
				title={$t('search.nothing_in_log', { values: { query } })}
				text={filter === 'all'
					? undefined
					: $t('search.only_filter', { values: { filter: $t(`search.filters.${filter}`) } })}
			>
				<div class="flex flex-wrap justify-center gap-2">
					{#if filter !== 'all'}
						<button type="button" class="btn btn-primary" onclick={() => show({ filter: 'all' })}>
							{$t('search.search_everything')}
						</button>
					{/if}
					<button
						type="button"
						class="btn h-auto max-w-full py-2 btn-outline"
						onclick={() => openCommandPalette(query, 'places')}
					>
						{$t('search.search_places_for', { values: { query } })}
					</button>
				</div>
			</EmptyState>
		{:else}
			<div class="space-y-1 rounded-box border border-base-300 bg-base-100 p-2 shadow-sm">
				{#each results.map(hitEntry) as entry (entry.key)}
					<SearchRow {entry} hideKind={kinds?.length === 1} />
				{/each}
			</div>

			{#if moreFailed}
				<p class="mt-4 text-center text-error" role="alert">{$t('search.failed')}</p>
			{/if}
			{#if results.length < data.total}
				<div class="mt-4 flex justify-center">
					<button
						type="button"
						class="btn btn-outline bg-base-100"
						disabled={loadingMore}
						onclick={loadMore}
					>
						{#if loadingMore}<span class="loading loading-sm loading-spinner"></span>{/if}
						{$t('search.load_more')}
					</button>
				</div>
			{/if}
		{/if}
	</div>
</div>
