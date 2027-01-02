<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { goto, invalidate } from '$app/navigation';
	import { page } from '$app/state';
	import LocationCard from '#lib/components/cards/LocationCard.svelte';
	import CategoryFilterDropdown from '#lib/components/CategoryFilterDropdown.svelte';
	import CategoryModal from '#lib/components/CategoryModal.svelte';
	import { createEmptyLocation } from '#lib/location-draft.js';
	import type { Location, Visit } from '#lib/types.js';
	import { t } from 'svelte-i18n';
	import { SvelteSet } from 'svelte/reactivity';
	import CollectionPicker from '#lib/components/collections/CollectionPicker.svelte';
	import SelectableCard from '#lib/components/collections/SelectableCard.svelte';
	import SelectionBar from '#lib/components/collections/SelectionBar.svelte';

	import Plus from '~icons/mdi/plus';
	import Eye from '~icons/mdi/eye';
	import Calendar from '~icons/mdi/calendar';
	import Magnify from '~icons/mdi/magnify';
	import Filter from '~icons/mdi/filter-variant';
	import Sort from '~icons/mdi/sort';
	import Tag from '~icons/mdi/tag';
	import CheckboxMultiple from '~icons/mdi/checkbox-multiple-marked-outline';
	import Compass from '~icons/mdi/compass';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';
	import { defaultSortDirection } from '#lib/locations/sort.js';
	import AddVisitDialog from '#lib/components/locations/AddVisitDialog.svelte';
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

	/** The card says Visited at once; the reload brings the counts and rating. */
	function visitAdded(event: CustomEvent<{ locationId: string; visit: Visit }>) {
		const { locationId, visit } = event.detail;
		if (visit.you_went) {
			adventures = adventures.map((adventure) =>
				adventure.id === locationId ? { ...adventure, is_visited: true } : adventure
			);
		}
		void refreshAfterEdit();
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

	/** The form was opened to note a visit, which is asked for once the location is saved. */
	let visitNext = $state(false);
	let addingVisitTo: Location | null = $state(null);

	// Links elsewhere (the dashboard's "Add location") open the form here with ?new=1, and
	// "I've been here" with ?new=visited when it is a new one.
	$effect(() => {
		const what = page.url.searchParams.get('new');
		if (what !== '1' && what !== 'visited') return;
		untrack(openCreateForm);
		visitNext = what === 'visited';
		const url = new URL(page.url.href);
		url.searchParams.delete('new');
		void goto(`${url.pathname}${url.search}`, { replace: true, reset: false });
	});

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

	// Select mode: tick locations, on as many pages as you like, then add them all to a collection.
	let selecting = $state(false);
	let addingToCollection = $state(false);
	const selected = new SvelteSet<string>();
	/** What an add left behind, once one was tried: it stays picked when the picker closes. */
	let notAdded: string[] | null = null;

	function toggleSelecting() {
		selecting = !selecting;
		selected.clear();
	}

	function toggleSelected(id: string) {
		if (!selected.delete(id)) selected.add(id);
	}

	function pickerClosed() {
		addingToCollection = false;
		if (!notAdded) return;
		selected.clear();
		for (const id of notAdded) selected.add(id);
		if (selected.size === 0) selecting = false;
		notAdded = null;
		void refreshAfterEdit();
	}

	// Another filter shows other locations: none may stay picked out of sight.
	const filterKey = $derived(
		JSON.stringify([
			searchText,
			countryFilter,
			regionFilter,
			categoryTypes,
			ownershipFilter,
			isVisitedFilter,
			includeCollections
		])
	);
	$effect(() => {
		void filterKey;
		untrack(() => selected.clear());
	});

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
</script>

<svelte:head>
	<meta name="description" content="View your completed and planned adventures." />
</svelte:head>

{#if isLocationModalOpen}
	<NewLocationModal
		on:create={(event) => {
			// Not when the visit was already added in the form.
			if (visitNext && !event.detail.visits?.length) addingVisitTo = event.detail;
		}}
		on:close={() => {
			isLocationModalOpen = false;
			visitNext = false;
			locationModalInitialStep = null;
			refreshAfterEdit();
		}}
		user={data.user}
		locationToEdit={adventureToEdit}
		bind:location={locationBeingUpdated}
		initialStep={locationModalInitialStep}
	/>
{/if}

{#if addingVisitTo}
	<AddVisitDialog
		location={addingVisitTo}
		currentUserUuid={data.user.uuid}
		onadded={() => void refreshAfterEdit()}
		onclose={() => (addingVisitTo = null)}
	/>
{/if}

{#if addingToCollection}
	<CollectionPicker
		locationIds={[...selected]}
		locationName={$t('collection.n_selected', { values: { count: selected.size } })}
		onadded={(failed) => (notAdded = failed)}
		onclose={pickerClosed}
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

<ListPage
	title={$t('locations.my_locations')}
	icon={Compass}
	subtitle={$t('locations.count', { values: { count } })}
	stats={[
		{
			label: $t('adventures.visited'),
			value: data?.props?.visitedCount ?? 0,
			icon: Eye,
			tone: 'text-primary'
		},
		{
			label: $t('adventures.not_visited'),
			value: data?.props?.plannedCount ?? 0,
			icon: Calendar,
			tone: 'text-secondary'
		}
	]}
	{filters}
	filterCount={activeFilterCount}
	resultCount={count}
	onClearFilters={clearFilters}
	{actions}
	add={selecting
		? undefined
		: { label: $t('adventures.create_new_location'), onclick: openCreateForm }}
>
	{#if adventures.length === 0}
		{#if activeFilterCount > 0}
			<EmptyState icon={Compass} title={$t('adventures.no_matches')}>
				<button class="btn btn-primary" onclick={clearFilters}>
					{$t('worldtravel.clear_filters')}
				</button>
			</EmptyState>
		{:else}
			<EmptyState
				icon={Compass}
				title={$t('adventures.no_locations_found')}
				text={$t('adventures.no_adventures_message')}
			>
				<button class="btn btn-primary" onclick={openCreateForm}>
					<Plus class="h-5 w-5" />
					{$t('adventures.create_location')}
				</button>
			</EmptyState>
		{/if}
	{:else}
		<div
			bind:this={resultsList}
			tabindex="-1"
			class="grid scroll-mt-24 grid-cols-1 gap-4 outline-none sm:grid-cols-2 sm:gap-6 xl:grid-cols-3 2xl:grid-cols-4"
		>
			{#each adventures as adventure (adventure.id)}
				<SelectableCard
					{selecting}
					checked={selected.has(adventure.id)}
					name={adventure.name}
					ontoggle={() => toggleSelected(adventure.id)}
				>
					<LocationCard
						user={data.user}
						{adventure}
						isEditLoading={editingLocationId === adventure.id}
						on:delete={deleteAdventure}
						on:edit={editAdventure}
						on:editVisits={editVisits}
						on:visitAdded={visitAdded}
						on:duplicate={(e) => {
							// Add the new location to the beginning of the list
							adventures = [e.detail, ...adventures];
						}}
					/>
				</SelectableCard>
			{/each}
		</div>

		<!-- Pagination -->
		{#if totalPages > 1}
			<nav class="mt-8 flex items-center justify-center gap-2" aria-label={$t('adventures.pages')}>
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

	{#if selecting}
		<div class="sticky bottom-[calc(1rem+var(--dock-h))] z-20 mt-6">
			<SelectionBar
				count={selected.size}
				onselectall={() => adventures.forEach((adventure) => selected.add(adventure.id))}
				selectAllLabel={totalPages > 1 ? $t('collection.select_page') : undefined}
				onadd={() => (addingToCollection = true)}
				oncancel={toggleSelecting}
			/>
		</div>
	{/if}
</ListPage>

{#snippet actions()}
	{#if adventures.length > 0}
		<button
			type="button"
			class="btn btn-outline btn-sm bg-base-100 max-lg:px-2.5"
			aria-pressed={selecting}
			aria-label={$t('collection.select_locations')}
			title={$t('collection.select_locations')}
			onclick={toggleSelecting}
		>
			<CheckboxMultiple class="h-5 w-5" />
			<span class="max-lg:hidden">{$t('collection.select_locations')}</span>
		</button>
	{/if}
{/snippet}

{#snippet filters()}
	<FilterSection title={$t('navbar.search')} icon={Magnify}>
		<form onsubmit={submitSearch}>
			<input
				type="search"
				name="q"
				class="input w-full"
				placeholder={$t('map.search_locations')}
				aria-label={$t('map.search_locations')}
				value={searchText}
			/>
		</form>
		<select
			class="select w-full"
			aria-label={$t('adventures.country_filter')}
			value={countryFilter}
			onchange={(e) => updateCountryFilter(e.currentTarget.value)}
		>
			<option value="">{$t('adventures.all_countries')}</option>
			{#each countries as c (c.country_code)}
				<option value={c.country_code}>{c.name}</option>
			{/each}
		</select>
	</FilterSection>

	<FilterSection title={$t('adventures.categories')} icon={Tag}>
		<CategoryFilterDropdown
			types={categoryTypes}
			refreshKey={categoriesVersion}
			on:change={onCategoryChange}
		/>
		<button
			type="button"
			onclick={() => (is_category_modal_open = true)}
			class="btn btn-outline btn-sm w-full"
		>
			<Tag class="h-4 w-4" />
			{$t('categories.manage_categories')}
		</button>
	</FilterSection>

	<FilterSection title={$t('adventures.show')} icon={Filter}>
		<p class="mb-2 text-sm font-medium">{$t('adventures.ownership_filter')}</p>
		<SegmentedControl
			label={$t('adventures.ownership_filter')}
			options={[
				{ value: 'all', label: $t('adventures.all') },
				{ value: 'owned', label: $t('adventures.ownership_owned') },
				{ value: 'shared', label: $t('adventures.ownership_shared') }
			]}
			value={ownershipFilter}
			onChange={updateOwnershipFilter}
		/>
		<p class="mb-2 text-sm font-medium">{$t('adventures.status_filter')}</p>
		<SegmentedControl
			label={$t('adventures.status_filter')}
			options={[
				{ value: 'all', label: $t('adventures.all') },
				{ value: 'true', label: $t('adventures.visited') },
				{ value: 'false', label: $t('adventures.not_visited') }
			]}
			value={isVisitedFilter}
			onChange={updateVisitedFilter}
		/>
		<label class="filter-option mt-2">
			<input
				type="checkbox"
				id="include_collections"
				class="checkbox checkbox-primary"
				checked={includeCollections}
				onchange={(e) => updateIncludeCollections(e.currentTarget.checked)}
			/>
			<span class="min-w-0 text-sm leading-snug">{$t('adventures.collection_locations')}</span>
		</label>
	</FilterSection>

	<FilterSection title={$t('adventures.sort')} icon={Sort}>
		<select
			class="select w-full"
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
		<SegmentedControl
			label={$t('adventures.order_direction')}
			options={[
				{ value: 'asc', label: $t('adventures.ascending') },
				{ value: 'desc', label: $t('adventures.descending') }
			]}
			value={orderDirection}
			onChange={(direction) => updateSort(orderBy, direction)}
		/>
	</FilterSection>
{/snippet}
