<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { goto, invalidate } from '$app/navigation';
	import { page } from '$app/state';
	import LocationCard from '#lib/components/cards/LocationCard.svelte';
	import CategoryFilterDropdown from '#lib/components/CategoryFilterDropdown.svelte';
	import CategoryModal from '#lib/components/CategoryModal.svelte';
	import { createEmptyLocation } from '#lib/location-draft.js';
	import type { Location } from '#lib/types.js';
	import { t } from 'svelte-i18n';

	import Plus from '~icons/mdi/plus';
	import Sort from '~icons/mdi/sort';
	import Filter from '~icons/mdi/filter-variant';
	import Eye from '~icons/mdi/eye';
	import Calendar from '~icons/mdi/calendar';
	import Tag from '~icons/mdi/tag';
	import Clear from '~icons/mdi/close';
	import Compass from '~icons/mdi/compass';
	import { defaultSortDirection } from '#lib/locations/sort.js';
	import NewLocationModal from '#lib/components/locations/LocationModal.svelte';

	interface Props {
		data: any;
	}

	let { data }: Props = $props();

	const resultsPerPage = 25;
	let resultsList: HTMLElement | undefined = $state();

	let adventures: Location[] = $state([]);
	let count = $derived(data?.props?.count ?? 0);
	let totalPages = $derived(Math.max(1, Math.ceil(count / resultsPerPage)));

	$effect.pre(() => {
		adventures = [...(data?.props?.adventures ?? [])];
	});
	let categoryTypes = $derived(page.url.searchParams.get('types') ?? '');
	// The loader's sort, so an unknown ?order_by= shows the same fallback it sorted by.
	let orderBy = $derived(data?.props?.order_by ?? 'updated_at');
	let orderDirection = $derived(data?.props?.order_direction ?? defaultSortDirection(orderBy));
	let searchText = $derived(page.url.searchParams.get('q') ?? '');
	let countryFilter = $derived((page.url.searchParams.get('country') ?? '').toUpperCase());
	let regionFilter = $derived(page.url.searchParams.get('region') ?? '');
	let countries: { country_code: string; name: string }[] = $derived(data?.props?.countries ?? []);
	let isVisitedFilter = $derived(page.url.searchParams.get('is_visited') || 'all');
	let ownershipFilter = $derived(page.url.searchParams.get('ownership') || 'all');
	let includeCollections = $derived(page.url.searchParams.get('include_collections') !== 'false');
	let currentPage = $derived(parseInt(page.url.searchParams.get('page') || '1', 10));

	let locationBeingUpdated = $state(createEmptyLocation());

	function toListLocation(loc: Location): Location {
		// Keep the in-memory list aligned with the slim list API payload
		return {
			...loc,
			visits: [],
			attachments: [],
			trails: []
		};
	}

	$effect(() => {
		const updated = locationBeingUpdated;
		if (!updated?.id) return;
		const listItem = toListLocation(updated);

		untrack(() => {
			const index = adventures.findIndex((adventure) => adventure.id === listItem.id);
			if (index !== -1) {
				adventures[index] = listItem;
			} else {
				adventures = [listItem, ...adventures];
			}
		});
	});

	// Bumped whenever the data behind the header count and category sidebar may have changed.
	let categoriesVersion = $state(0);
	async function refreshAfterEdit() {
		categoriesVersion += 1;
		await invalidate('locations:list');
	}

	let is_category_modal_open: boolean = $state(false);
	let adventureToEdit: Location | null = $state(null);
	let isLocationModalOpen: boolean = $state(false);
	let locationModalInitialStep: 'visits' | null = $state(null);
	let editingLocationId: string | null = $state(null);
	let sidebarOpen = $state(false);

	type LocationFilterOverrides = {
		types?: string;
		is_visited?: string;
		ownership?: string;
		order_by?: string;
		order_direction?: string;
		include_collections?: boolean;
		q?: string;
		country?: string;
		region?: string;
	};

	function buildFilterUrl(overrides: LocationFilterOverrides = {}) {
		const url = new URL(page.url.href);
		const types =
			overrides.types !== undefined ? overrides.types : (url.searchParams.get('types') ?? '');
		const nextIsVisited = overrides.is_visited ?? url.searchParams.get('is_visited') ?? 'all';
		const nextOwnership = overrides.ownership ?? url.searchParams.get('ownership') ?? 'all';
		const nextOrderBy = overrides.order_by ?? url.searchParams.get('order_by') ?? 'updated_at';
		const nextOrderDirection =
			overrides.order_direction ??
			url.searchParams.get('order_direction') ??
			defaultSortDirection(nextOrderBy);
		const includeCollectionsParam = url.searchParams.get('include_collections');
		const nextIncludeCollections =
			overrides.include_collections ??
			(includeCollectionsParam === null ? true : includeCollectionsParam !== 'false');

		if (types) {
			url.searchParams.set('types', types);
		} else {
			url.searchParams.delete('types');
		}

		for (const key of ['q', 'country', 'region'] as const) {
			const value = (overrides[key] ?? url.searchParams.get(key) ?? '').trim();
			if (value) url.searchParams.set(key, value);
			else url.searchParams.delete(key);
		}

		url.searchParams.set('is_visited', nextIsVisited);
		if (nextOwnership === 'all') url.searchParams.delete('ownership');
		else url.searchParams.set('ownership', nextOwnership);
		url.searchParams.set('order_by', nextOrderBy);
		url.searchParams.set('order_direction', nextOrderDirection);
		url.searchParams.set('include_collections', nextIncludeCollections ? 'true' : 'false');
		url.searchParams.delete('page');

		return `${url.pathname}${url.search}`;
	}

	async function applyLocationFilters(overrides: LocationFilterOverrides = {}) {
		const target = buildFilterUrl(overrides);
		await goto(target, { reset: false });
		await invalidate('locations:list');
	}

	async function onCategoryChange(event: CustomEvent<{ types: string }>) {
		await applyLocationFilters({ types: event.detail.types });
	}

	async function updateVisitedFilter(value: string) {
		await applyLocationFilters({ is_visited: value });
	}

	async function updateOwnershipFilter(value: string) {
		await applyLocationFilters({ ownership: value });
	}

	async function submitSearch(event: SubmitEvent) {
		event.preventDefault();
		const input = new FormData(event.currentTarget as HTMLFormElement).get('q');
		await applyLocationFilters({ q: String(input ?? '') });
	}

	async function updateCountryFilter(value: string) {
		await applyLocationFilters({ country: value });
	}

	async function updateSort(by: string, direction: string) {
		await applyLocationFilters({ order_by: by, order_direction: direction });
	}

	async function updateIncludeCollections(checked: boolean) {
		await applyLocationFilters({ include_collections: checked });
	}

	async function handleChangePage(pageNumber: number) {
		const url = new URL(page.url.href);
		url.searchParams.set('page', pageNumber.toString());
		const target = `${url.pathname}${url.search}`;
		await goto(target, { reset: false });
		await invalidate('locations:list');
		// The new page opens at its first card, not where the last one was left.
		await tick();
		resultsList?.focus({ preventScroll: true });
		resultsList?.scrollIntoView({ block: 'start' });
	}

	function deleteAdventure(event: CustomEvent<string>) {
		adventures = adventures.filter((adventure) => adventure.id !== event.detail);
	}

	async function editAdventure(event: CustomEvent<Location>, initialStep: 'visits' | null = null) {
		const locationId = event.detail?.id;
		locationModalInitialStep = initialStep;
		locationBeingUpdated = createEmptyLocation();

		if (!locationId) {
			adventureToEdit = event.detail;
			isLocationModalOpen = true;
			return;
		}

		// Open immediately with list payload so the modal isn't stuck behind the card spinner,
		// then upgrade to the full location (includes visits).
		adventureToEdit = event.detail;
		isLocationModalOpen = true;
		editingLocationId = locationId;
		try {
			const res = await fetch(`/api/locations/${locationId}/`);
			if (res.ok) {
				adventureToEdit = await res.json();
			}
		} catch {
			// Keep the slim payload already shown in the modal
		} finally {
			editingLocationId = null;
		}
	}

	function editVisits(event: CustomEvent<Location>) {
		void editAdventure(event, 'visits');
	}

	function openCreateForm() {
		locationModalInitialStep = null;
		adventureToEdit = null;
		isLocationModalOpen = true;
	}

	// Links elsewhere (the dashboard's "Add location") open the form here with ?new=1.
	$effect(() => {
		if (page.url.searchParams.get('new') !== '1') return;
		untrack(openCreateForm);
		const url = new URL(page.url.href);
		url.searchParams.delete('new');
		void goto(`${url.pathname}${url.search}`, { replace: true, reset: false });
	});

	function toggleSidebar() {
		sidebarOpen = !sidebarOpen;
	}

	function getVisitedCount() {
		return data?.props?.visitedCount ?? 0;
	}

	// Filters that narrow the list; sorting is not one of them.
	let activeFilterCount = $derived(
		(searchText ? 1 : 0) +
			(countryFilter ? 1 : 0) +
			(regionFilter ? 1 : 0) +
			(categoryTypes ? 1 : 0) +
			(ownershipFilter !== 'all' ? 1 : 0) +
			(isVisitedFilter !== 'all' ? 1 : 0) +
			(includeCollections ? 0 : 1)
	);

	async function clearFilters() {
		const url = new URL(page.url.href);
		for (const key of [
			'q',
			'country',
			'region',
			'types',
			'is_visited',
			'ownership',
			'include_collections',
			'page'
		]) {
			url.searchParams.delete(key);
		}
		await goto(`${url.pathname}${url.search}`, { reset: false });
		await invalidate('locations:list');
	}

	function getPlannedCount() {
		return data?.props?.plannedCount ?? 0;
	}
</script>

<svelte:head>
	<title>{$t('locations.locations')} · AdventureLog</title>
	<meta name="description" content="View your completed and planned adventures." />
</svelte:head>

{#if isLocationModalOpen}
	<NewLocationModal
		on:close={() => {
			isLocationModalOpen = false;
			locationModalInitialStep = null;
			refreshAfterEdit();
		}}
		user={data.user}
		locationToEdit={adventureToEdit}
		bind:location={locationBeingUpdated}
		initialStep={locationModalInitialStep}
	/>
{/if}

{#if is_category_modal_open}
	<CategoryModal
		on:close={() => {
			is_category_modal_open = false;
			refreshAfterEdit();
		}}
	/>
{/if}

<div class="min-h-screen bg-gradient-to-br from-base-200 via-base-100 to-base-200">
	<div class="drawer lg:drawer-open">
		<input id="my-drawer" type="checkbox" class="drawer-toggle" bind:checked={sidebarOpen} />

		<div class="drawer-content">
			<!-- Header Section -->
			<div class="sticky top-0 z-30 bg-base-100/80 backdrop-blur-lg border-b border-base-300">
				<div class="container mx-auto px-6 py-4">
					<div class="flex items-center justify-between">
						<div class="flex items-center gap-4">
							<button class="btn btn-ghost btn-square lg:hidden" onclick={toggleSidebar}>
								<Filter class="w-5 h-5" />
							</button>
							<div class="flex items-center gap-3">
								<div class="p-2 bg-primary/10 rounded-xl">
									<Compass class="w-8 h-8 text-primary" />
								</div>
								<div>
									<h1 class="text-3xl font-bold bg-clip-text text-primary">
										{$t('locations.my_locations')}
									</h1>
									<p class="text-sm text-base-content/60">
										{$t('locations.count', { values: { count } })} • {getVisitedCount()}
										{$t('adventures.visited')} • {getPlannedCount()}
										{$t('adventures.planned')}
									</p>
								</div>
							</div>
						</div>

						<!-- Quick Stats -->
						<div class="hidden md:flex items-center gap-3">
							<div class="stats stats-horizontal bg-base-200/50 border border-base-300/50">
								<div class="stat py-2 px-4">
									<div class="stat-figure text-primary">
										<Eye class="w-5 h-5" />
									</div>
									<div class="stat-title text-xs">{$t('adventures.visited')}</div>
									<div class="stat-value text-lg">{getVisitedCount()}</div>
								</div>
								<div class="stat py-2 px-4">
									<div class="stat-figure text-secondary">
										<Calendar class="w-5 h-5" />
									</div>
									<div class="stat-title text-xs">{$t('adventures.planned')}</div>
									<div class="stat-value text-lg">{getPlannedCount()}</div>
								</div>
							</div>
						</div>
					</div>
				</div>
			</div>

			<!-- Main Content -->
			<!-- Room under the list, so the + button never covers the last controls. -->
			<div class="container mx-auto px-6 pt-8 pb-28">
				{#if adventures.length === 0}
					<div class="flex flex-col items-center justify-center py-16">
						<div class="p-6 bg-base-200/50 rounded-2xl mb-6">
							<Compass class="w-16 h-16 text-base-content/30" />
						</div>
						{#if activeFilterCount > 0}
							<h3 class="text-xl font-semibold text-base-content/70 mb-2">
								{$t('adventures.no_matches')}
							</h3>
							<button class="btn btn-primary btn-wide mt-6 gap-2" onclick={clearFilters}>
								{$t('worldtravel.clear_filters')}
							</button>
						{:else}
							<h3 class="text-xl font-semibold text-base-content/70 mb-2">
								{$t('adventures.no_locations_found')}
							</h3>
							<p class="text-base-content/50 text-center max-w-md">
								{$t('adventures.no_adventures_message')}
							</p>
							<button class="btn btn-primary btn-wide mt-6 gap-2" onclick={openCreateForm}>
								<Plus class="w-5 h-5" />
								{$t('adventures.create_location')}
							</button>
						{/if}
					</div>
				{:else}
					<!-- Adventures Grid -->
					<div
						bind:this={resultsList}
						tabindex="-1"
						class="scroll-mt-4 outline-none grid grid-cols-1 sm:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-6"
					>
						{#each adventures as adventure (adventure.id)}
							<LocationCard
								user={data.user}
								{adventure}
								isEditLoading={editingLocationId === adventure.id}
								on:delete={deleteAdventure}
								on:edit={editAdventure}
								on:editVisits={editVisits}
								on:duplicate={(e) => {
									// Add the new location to the beginning of the list
									adventures = [e.detail, ...adventures];
								}}
							/>
						{/each}
					</div>

					<!-- Pagination -->
					{#if totalPages > 1}
						<nav
							class="mt-12 flex items-center justify-center gap-2"
							aria-label={$t('adventures.pages')}
						>
							<button
								type="button"
								class="btn"
								disabled={currentPage <= 1}
								onclick={() => handleChangePage(currentPage - 1)}
							>
								{$t('adventures.previous')}
							</button>
							<span class="px-2 text-sm whitespace-nowrap">
								{$t('adventures.page_n_of_total', {
									values: { n: currentPage, total: totalPages }
								})}
							</span>
							<button
								type="button"
								class="btn"
								disabled={currentPage >= totalPages}
								onclick={() => handleChangePage(currentPage + 1)}
							>
								{$t('adventures.next')}
							</button>
						</nav>
					{/if}
				{/if}
			</div>
		</div>

		<!-- Sidebar -->
		<div class="drawer-side z-50">
			<label
				for="my-drawer"
				class="drawer-overlay lg:hidden"
				class:pointer-events-none={!sidebarOpen}
				aria-hidden={!sidebarOpen}
			></label>
			<div class="w-80 min-h-full bg-base-100 shadow-2xl">
				<div class="p-6">
					<div class="flex items-center gap-3 mb-8">
						<div class="p-2 bg-primary/10 rounded-lg">
							<Sort class="w-6 h-6 text-primary" />
						</div>
						<h2 class="text-xl font-bold">{$t('adventures.filters_and_sort')}</h2>
					</div>

					<div class="location-filters">
						<div class="card bg-base-200/50 p-4 mb-4">
							<form onsubmit={submitSearch} class="mb-4">
								<input
									type="search"
									name="q"
									class="input input-sm w-full"
									placeholder={$t('map.search_locations')}
									aria-label={$t('map.search_locations')}
									value={searchText}
								/>
							</form>
							<select
								class="select select-sm w-full"
								aria-label={$t('adventures.country_filter')}
								value={countryFilter}
								onchange={(e) => updateCountryFilter(e.currentTarget.value)}
							>
								<option value="">{$t('adventures.all_countries')}</option>
								{#each countries as c (c.country_code)}
									<option value={c.country_code}>{c.name}</option>
								{/each}
							</select>
						</div>

						<div class="card bg-base-200/50 p-4 mb-4">
							<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
								<Tag class="w-5 h-5" />
								{$t('adventures.categories')}
							</h3>
							<CategoryFilterDropdown
								types={categoryTypes}
								refreshKey={categoriesVersion}
								on:change={onCategoryChange}
							/>
							<button
								type="button"
								onclick={() => (is_category_modal_open = true)}
								class="btn btn-outline btn-sm w-full mt-2 gap-2"
							>
								<Tag class="w-4 h-4" />
								{$t('categories.manage_categories')}
							</button>
						</div>

						<div class="card bg-base-200/50 p-4 mb-4">
							<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
								<Filter class="w-5 h-5" />
								{$t('adventures.show')}
							</h3>
							<div class="mb-4 last:mb-0">
								<p class="text-sm font-medium mb-2">{$t('adventures.ownership_filter')}</p>
								<div
									class="join w-full"
									role="group"
									aria-label={$t('adventures.ownership_filter')}
								>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {ownershipFilter === 'all'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateOwnershipFilter('all')}
									>
										{$t('adventures.all')}
									</button>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {ownershipFilter === 'owned'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateOwnershipFilter('owned')}
									>
										{$t('adventures.ownership_owned')}
									</button>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {ownershipFilter === 'shared'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateOwnershipFilter('shared')}
									>
										{$t('adventures.ownership_shared')}
									</button>
								</div>
							</div>
							<div class="mb-4 last:mb-0">
								<p class="text-sm font-medium mb-2">{$t('adventures.status_filter')}</p>
								<div class="join w-full" role="group" aria-label={$t('adventures.status_filter')}>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {isVisitedFilter === 'all'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateVisitedFilter('all')}
									>
										{$t('adventures.all')}
									</button>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {isVisitedFilter === 'true'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateVisitedFilter('true')}
									>
										{$t('adventures.visited')}
									</button>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {isVisitedFilter === 'false'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateVisitedFilter('false')}
									>
										{$t('adventures.status_planned')}
									</button>
								</div>
							</div>

							<label class="filter-option">
								<input
									type="checkbox"
									id="include_collections"
									class="checkbox checkbox-primary"
									checked={includeCollections}
									onchange={(e) => updateIncludeCollections(e.currentTarget.checked)}
								/>
								<span class="text-sm leading-snug min-w-0"
									>{$t('adventures.collection_locations')}</span
								>
							</label>
						</div>

						<div class="card bg-base-200/50 p-4 mb-4">
							<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
								<Sort class="w-5 h-5" />
								{$t('adventures.sort')}
							</h3>
							<div class="space-y-3">
								<select
									class="select select-sm w-full"
									aria-label={$t('adventures.order_by')}
									value={orderBy}
									onchange={(e) =>
										updateSort(e.currentTarget.value, defaultSortDirection(e.currentTarget.value))}
								>
									<option value="updated_at">{$t('adventures.updated')}</option>
									<option value="name">{$t('adventures.name')}</option>
									<option value="date">{$t('adventures.date')}</option>
									<option value="rating">{$t('adventures.rating')}</option>
									<option value="created_at">{$t('adventures.created')}</option>
								</select>
								<div class="join w-full" role="group" aria-label={$t('adventures.order_direction')}>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {orderDirection === 'asc'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateSort(orderBy, 'asc')}
									>
										{$t('adventures.ascending')}
									</button>
									<button
										type="button"
										class="join-item btn btn-sm flex-1 {orderDirection === 'desc'
											? 'btn-primary shadow-md'
											: 'btn-ghost text-base-content/60'}"
										onclick={() => updateSort(orderBy, 'desc')}
									>
										{$t('adventures.descending')}
									</button>
								</div>
							</div>
						</div>

						<button
							type="button"
							class="btn btn-ghost w-full gap-2"
							disabled={activeFilterCount === 0}
							onclick={clearFilters}
						>
							<Clear class="w-4 h-4" />
							{$t('worldtravel.clear_all_filters')}
							{#if activeFilterCount > 0}
								<span class="badge badge-sm badge-primary">{activeFilterCount}</span>
							{/if}
						</button>
					</div>
				</div>
			</div>
		</div>
	</div>

	<!-- Floating Action Button: one thing to create here, so it opens the form. -->
	<div class="fixed bottom-6 right-6 z-[999]">
		<button
			type="button"
			aria-label={$t('adventures.create_new_location')}
			class="btn btn-primary btn-circle w-16 h-16 shadow-2xl hover:shadow-primary/25 transition-all duration-200"
			onclick={openCreateForm}
		>
			<Plus class="w-8 h-8" />
		</button>
	</div>
</div>
