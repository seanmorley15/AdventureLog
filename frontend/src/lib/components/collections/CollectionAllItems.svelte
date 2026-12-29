<script lang="ts">
	import type { Collection, CollectionItineraryItem, TripVisit, Visit } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	import LocationCard from '#lib/components/cards/LocationCard.svelte';
	import TransportationCard from '#lib/components/cards/TransportationCard.svelte';
	import LodgingCard from '#lib/components/cards/LodgingCard.svelte';
	import NoteCard from '#lib/components/cards/NoteCard.svelte';
	import ChecklistCard from '#lib/components/cards/ChecklistCard.svelte';
	import CollectionCatalogFilters from './CollectionCatalogFilters.svelte';
	import SelectableCard from './SelectableCard.svelte';
	import SelectionBar from './SelectionBar.svelte';
	import UnlinkPlaceDialog from './UnlinkPlaceDialog.svelte';
	import CollectionPicker from './CollectionPicker.svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { untrack } from 'svelte';
	import { addToast, type ToastAction } from '#lib/toasts.js';
	import CheckboxMultipleMarkedOutline from '~icons/mdi/checkbox-multiple-marked-outline';
	import ClipboardList from '~icons/mdi/clipboard-list';
	import MapMarker from '~icons/mdi/map-marker';
	import LinkVariant from '~icons/mdi/link-variant';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import Plus from '~icons/mdi/plus';
	import Airplane from '~icons/mdi/airplane';
	import Bed from '~icons/mdi/bed';
	import NoteTextOutline from '~icons/mdi/note-text-outline';
	import { t } from 'svelte-i18n';
	import {
		CatalogFilters,
		checklistMatches,
		locationMatches,
		lodgingDateOf,
		lodgingMatches,
		noteMatches,
		sortByNameAndDate,
		sortLocations,
		transportationDateOf,
		transportationMatches
	} from '#lib/collections/catalog.svelte.js';
	import {
		errorMessage,
		initialTravelers,
		keepTripVisit,
		markableToday,
		planRequest,
		reviewMarks,
		reviewTravelers,
		travelersToSend,
		withMarkedVisits
	} from '#lib/collections/plan.js';
	import { rememberedPicks, rememberPicks } from '#lib/collections/traveler-picks.svelte.js';
	import ReviewTravelersDialog from './ReviewTravelersDialog.svelte';
	import { localTimeZone } from '#lib/dateUtils.js';

	const dispatch = createEventDispatcher();

	type AddType = 'location' | 'transportation' | 'lodging' | 'note' | 'checklist';

	interface Props {
		collection: Collection;
		user: any;
		isFolderView?: boolean;
		filters?: CatalogFilters;
		/** The item last picked on the map: its card is drawn even when it is far down a long list. */
		pickedItem?: string | null;
		showMapToggles?: boolean;
		/** Opens the create flow for a type; the "new" buttons only show when this is set. */
		onAdd?: (type: AddType) => void;
		/** Opens the picker for items already in the account; offered beside "new" in an empty collection. */
		onAddExisting?: () => void;
		/** Editors only: shows "Select" for taking several locations out of, or into, collections. */
		canSelect?: boolean;
		/**
		 * Open select mode with these locations ticked (only the visible ones). Bump ``nonce`` to ask
		 * again with the same ids.
		 */
		preselect?: { ids: string[]; nonce: number };
		/** Called once the preselect has been applied, so the owner can drop it and not re-apply it on remount. */
		onpreselectconsumed?: () => void;
		/** A saved location's ``trip_visit`` may be out of date: the page reads the trip again. */
		onstale?: () => void;
		/** Its locations are still being read: one that is not here yet is not missing. */
		locationsPending?: boolean;
	}

	let {
		collection = $bindable(),
		user,
		isFolderView = false,
		filters = new CatalogFilters(),
		pickedItem = null,
		showMapToggles = false,
		onAdd,
		onAddExisting,
		canSelect = false,
		preselect,
		onpreselectconsumed,
		onstale,
		locationsPending = false
	}: Props = $props();

	// Generic handlers for editing and deleting items in the collection.
	// `type` should match the collection property name: 'locations', 'transportations', 'lodging', 'notes', 'checklists'
	function handleItemDelete(type: string, detail: any) {
		const id = detail?.id ?? detail;
		if (!id) return;

		const arr = (collection as any)[type];
		if (!arr || !Array.isArray(arr)) return;

		// The server removes the item's itinerary placements with it, so drop them here too.
		// Otherwise the plan keeps a placement for something that no longer exists.
		const itinerary = (collection.itinerary ?? []).filter(
			(placement) => String(placement.object_id) !== String(id)
		);

		(collection as any) = {
			...(collection as any),
			[type]: arr.filter((item: any) => String(item.id) !== String(id)),
			itinerary
		};
	}

	// Undo of a quiet unlink: the location is back in the trip (without its old day stops).
	function handleLocationRelink(location: any) {
		if (!location?.id) return;
		const arr = (collection as any).locations;
		if (!Array.isArray(arr) || arr.some((item: any) => String(item.id) === String(location.id)))
			return;
		(collection as any) = { ...(collection as any), locations: [...arr, location] };
	}

	// Select mode: tick locations, then add them to another collection or take them out of this one.
	let selecting = $state(false);
	const selected = new SvelteSet<string>();
	// What the open dialog was opened for, fixed then (a filter change must not alter it).
	let removeIds = $state<string[] | null>(null);
	let adding = $state(false);

	function openRemove() {
		removedSnapshot = (collection.locations ?? []).filter((loc) =>
			selectedIds.includes(String(loc.id))
		);
		removeIds = [...selectedIds];
	}

	function stopSelecting() {
		selecting = false;
		reviewing = false;
		selected.clear();
	}

	// The wrap-up review (opened with the unvisited locations ticked) can also mark them visited.
	let reviewing = $state(false);
	let marking = $state(false);
	const canMarkReviewed = $derived(
		reviewing && collection.type === 'trip' && Boolean(collection.start_date)
	);

	const collaborators = $derived(collection.collaborators ?? []);
	const meUuid = $derived<string | null>(
		user?.uuid ?? collaborators.find((person) => person.is_current_user)?.uuid ?? null
	);
	// Who was there, asked once for the whole review when nobody is remembered for this trip.
	let askingTravelers = $state<{ initial: string[]; count: number } | null>(null);

	function reviewMarksNow() {
		return reviewMarks(collection, [...selectedIds], markableToday(collection.timezone));
	}

	/**
	 * Who goes on the visits, as Mark visited on one stop decides: just you on a trip with no one
	 * else, else the people you picked last time on this trip, else asked once.
	 */
	function startReviewMark() {
		if (marking || askingTravelers || !collection.id) return;
		const uuids = collaborators.map((person) => person.uuid);
		const count = reviewMarksNow().marks.length;
		const choice = reviewTravelers(uuids, meUuid, rememberedPicks(collection.id, uuids, meUuid));
		if (!count || !choice.ask)
			return void markReviewedVisited(choice.ask ? undefined : choice.picks);
		askingTravelers = { initial: initialTravelers(collection.id, uuids, meUuid), count };
	}

	/**
	 * Mark each picked location visited on its first day stop, in one request (each person on them
	 * is told once), with ``picks`` as the travelers (you, when nobody was asked). A location with no
	 * day is skipped. What was marked, or someone marked meanwhile, leaves the selection, so the rest
	 * can still be removed.
	 */
	async function markReviewedVisited(picks?: string[]) {
		if (marking || !collection.id) return;
		marking = true;
		const collectionId = collection.id;
		const names = new Map((collection.locations ?? []).map((loc) => [String(loc.id), loc.name]));
		const { marks, skipped } = reviewMarksNow();
		const locationOf = new Map(marks.map((mark) => [mark.itemId, mark.locationId]));
		let marked = 0;
		let noDay = skipped.length;
		const failed = (locationId: string, error: string) =>
			addToast(
				'error',
				$t('collection.review_mark_failed', {
					values: { name: names.get(locationId) ?? '', error }
				})
			);
		try {
			if (marks.length) {
				const who = travelersToSend(picks, meUuid);
				const res = await planRequest<{
					results: { item: string; result: string; code?: string; detail?: string }[];
					items: CollectionItineraryItem[];
					visits: Visit[];
					trip_visits: Record<string, TripVisit>;
				}>(`/api/collections/${collectionId}/itinerary-items/log-visits`, 'POST', {
					items: marks.map((mark) => mark.itemId),
					timezone: localTimeZone(),
					...(who ? { traveler_uuids: who } : {})
				});
				if (!res.ok) {
					addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
					return;
				}
				for (const row of res.data.results) {
					const locationId = locationOf.get(row.item) ?? '';
					if (row.result === 'failed') {
						failed(locationId, errorMessage(row, $t('itinerary.save_failed')));
						continue;
					}
					if (row.result === 'marked') marked += 1;
					else if (row.code === 'no_day') noDay += 1;
					selected.delete(locationId);
				}
				const done = new Map(res.data.items.map((item) => [String(item.id), item]));
				collection = {
					...collection,
					locations: withMarkedVisits(
						collection.locations ?? [],
						res.data.visits,
						res.data.trip_visits
					),
					itinerary: (collection.itinerary ?? []).map((item) => done.get(String(item.id)) ?? item)
				};
			}
		} catch {
			// No answer (offline): nothing was marked.
			addToast('error', $t('itinerary.save_failed'));
			return;
		} finally {
			marking = false;
		}
		if (marked && picks) rememberPicks(collectionId, meUuid, picks);
		const summary = [
			marked ? $t('collection.review_marked', { values: { count: marked } }) : '',
			noDay ? $t('collection.review_skipped_no_day', { values: { count: noDay } }) : ''
		]
			.filter(Boolean)
			.join(' ');
		if (summary) addToast(marked ? 'success' : 'info', summary);
		if (selected.size === 0) stopSelecting();
	}

	function selectAll() {
		for (const loc of sortedLocations) selected.add(String(loc.id));
	}

	function toggleSelected(id: string) {
		if (selected.has(id)) selected.delete(id);
		else selected.add(id);
	}

	function dropLocations(ids: string[]) {
		const gone = new Set(ids);
		(collection as any) = {
			...(collection as any),
			locations: (collection.locations ?? []).filter((loc) => !gone.has(String(loc.id))),
			itinerary: (collection.itinerary ?? []).filter(
				(placement) => !gone.has(String(placement.object_id))
			)
		};
	}

	// The locations the open remove dialog is for, as they were: Undo puts back the ones that return.
	let removedSnapshot: any[] = [];

	function bulkUnlinked(ids: string[], undo?: ToastAction) {
		dropLocations(ids);
		stopSelecting();
		addToast(
			'info',
			$t('collection.n_locations_removed', { values: { count: ids.length } }),
			undefined,
			undo
		);
	}

	/** Undo relinked these (a failed one stays out); they are back without their old day stops. */
	function bulkRelinked(ids: string[]) {
		const back = new Set(ids);
		const current = collection.locations ?? [];
		(collection as any) = {
			...(collection as any),
			locations: [
				...current,
				...removedSnapshot.filter(
					(loc) => back.has(String(loc.id)) && !current.some((l) => String(l.id) === String(loc.id))
				)
			]
		};
	}

	function handleItemEdit(type: string, detail: any, initialStep: 'visits' | null = null) {
		const updated = detail;
		if (!updated || !updated.id) return;

		const arr = (collection as any)[type];
		if (!arr || !Array.isArray(arr)) return;

		// A location from its card may come without ``trip_visit``: keep the trip's, or read the trip again.
		let row = updated;
		if (type === 'locations') {
			const previous = arr.find((item: any) => String(item.id) === String(updated.id));
			const kept = keepTripVisit(previous, updated, collection.type === 'trip');
			row = kept.location;
			if (kept.stale) onstale?.();
		}

		(collection as any) = {
			...(collection as any),
			[type]: arr.map((item: any) => (String(item.id) === String(updated.id) ? row : item))
		};

		// Bubble up so parent can open edit modals
		dispatch('openEdit', { type, item: row, initialStep });
	}

	// A visit marked from a card: the location shows it, and counts as visited when you went. On a
	// trip the server answers with the location's visit state (``tripVisitState``).
	function handleLocationVisitAdded(detail: {
		locationId: string;
		visit: Visit & { trip_visit?: TripVisit | null; placed_item?: unknown };
	}) {
		const { trip_visit, placed_item: _placed, ...visit } = detail.visit;
		collection = {
			...collection,
			locations: withMarkedVisits(collection.locations ?? [], [visit], {
				[String(detail.locationId)]: trip_visit
			})
		};
	}

	function handleLocationEditVisits(detail: any) {
		handleItemEdit('locations', detail, 'visits');
	}

	function handleLocationDuplicate(detail: any) {
		if (!detail || !detail.id) return;

		const collectionId = collection?.id ? String(collection.id) : null;
		const duplicated = { ...detail };

		if (collectionId) {
			const existingCollections = Array.isArray(duplicated.collections)
				? duplicated.collections.map((id: string) => String(id))
				: [];
			if (!existingCollections.includes(collectionId)) {
				duplicated.collections = [...existingCollections, collectionId];
			}
		}

		collection = {
			...collection,
			locations: [
				duplicated,
				...(collection.locations || []).filter((loc) => String(loc.id) !== String(duplicated.id))
			]
		};
	}
	let sortedLocations = $derived(
		sortLocations(
			(collection.locations ?? []).filter((loc) => locationMatches(loc, filters)),
			filters.sort
		)
	);
	let filteredTransportations = $derived(
		sortByNameAndDate(
			(collection.transportations ?? []).filter((item) => transportationMatches(item, filters)),
			filters.sort,
			transportationDateOf
		)
	);
	let filteredLodging = $derived(
		sortByNameAndDate(
			(collection.lodging ?? []).filter((item) => lodgingMatches(item, filters)),
			filters.sort,
			lodgingDateOf
		)
	);
	let filteredNotes = $derived(
		sortByNameAndDate(
			(collection.notes ?? []).filter((item) => noteMatches(item, filters)),
			filters.sort,
			(item) => item.date
		)
	);
	let filteredChecklists = $derived(
		sortByNameAndDate(
			(collection.checklists ?? []).filter((item) => checklistMatches(item, filters)),
			filters.sort,
			(item) => item.date
		)
	);

	// Only what you can see counts: a filter must not leave hidden locations in the selection.
	let selectedIds = $derived(
		sortedLocations.filter((loc) => selected.has(String(loc.id))).map((loc) => String(loc.id))
	);

	let handledNonce: number | undefined;
	$effect(() => {
		const request = preselect;
		if (!request || request.nonce === handledNonce) return;
		handledNonce = request.nonce;
		untrack(() => {
			if (!canSelect) return;
			const visible = new Set(sortedLocations.map((loc) => String(loc.id)));
			selected.clear();
			for (const id of request.ids) if (visible.has(String(id))) selected.add(String(id));
			selecting = true;
			reviewing = true;
			onpreselectconsumed?.();
		});
	});

	// Another collection: nothing carries over.
	let shownCollectionId = untrack(() => collection.id);
	$effect(() => {
		const id = collection.id;
		if (id === shownCollectionId) return;
		shownCollectionId = id;
		untrack(stopSelecting);
	});

	// Thousands of cards at once would freeze the page: the rest are drawn when asked for.
	const CARDS_AT_ONCE = 100;
	let cardsAsked = $state(CARDS_AT_ONCE);
	let cardsShown = $derived(
		Math.max(cardsAsked, sortedLocations.findIndex((loc) => String(loc.id) === pickedItem) + 1)
	);

	const hasItems = $derived(
		locationsPending ||
			(collection.locations?.length ?? 0) +
				(collection.transportations?.length ?? 0) +
				(collection.lodging?.length ?? 0) +
				(collection.notes?.length ?? 0) +
				(collection.checklists?.length ?? 0) >
				0
	);
	const matchedCount = $derived(
		sortedLocations.length +
			filteredTransportations.length +
			filteredLodging.length +
			filteredNotes.length +
			filteredChecklists.length
	);
	const totalCount = $derived(
		(collection.locations?.length ?? 0) +
			(collection.transportations?.length ?? 0) +
			(collection.lodging?.length ?? 0) +
			(collection.notes?.length ?? 0) +
			(collection.checklists?.length ?? 0)
	);
</script>

{#snippet countBadge(shown: number, total: number)}
	<span class="badge badge-sm bg-base-100 font-medium">
		{shown}
		{#if shown !== total}{$t('collection.of_total', { values: { total } })}{/if}
	</span>
{/snippet}

{#snippet addButton(type: AddType, label: string)}
	{#if onAdd}
		<button
			type="button"
			class="btn btn-ghost btn-sm gap-1 max-sm:hidden"
			onclick={() => onAdd(type)}
		>
			<Plus class="h-4 w-4" />
			{label}
		</button>
	{/if}
{/snippet}

<div class="space-y-4 pb-24">
	{#if hasItems}
		<CollectionCatalogFilters
			{filters}
			{collection}
			{showMapToggles}
			showDayNumbers={showMapToggles}
			showCatalog
			{matchedCount}
			{totalCount}
		/>
	{/if}

	{#if !hasItems}
		<section class="card border border-base-300 bg-base-200">
			<EmptyState compact icon={MapMarker} title={$t('collections.no_items')}>
				{#if onAdd}
					<div class="flex flex-wrap justify-center gap-2">
						{#if onAddExisting}
							<button type="button" class="btn btn-outline btn-sm gap-1" onclick={onAddExisting}>
								<LinkVariant class="h-4 w-4" />
								{$t('itinerary.add_existing')}
							</button>
						{/if}
						<button
							type="button"
							class="btn btn-primary btn-sm gap-1"
							onclick={() => onAdd('location')}
						>
							<Plus class="h-4 w-4" />
							{$t('collection.new_location')}
						</button>
					</div>
				{/if}
			</EmptyState>
		</section>
	{/if}

	{#if filters.showLocations && (locationsPending || collection.locations?.length > 0)}
		<section class="card border border-base-300 bg-base-200">
			<div class="card-body gap-3 p-4 sm:p-5">
				<div class="flex flex-wrap items-center justify-between gap-3">
					<div class="flex min-w-0 items-center gap-3">
						<MapMarker class="icon-tile text-primary" />
						<div class="min-w-0 flex-1">
							<h3 class="text-lg font-bold">{$t('locations.locations') || 'Locations'}</h3>
						</div>
						{@render countBadge(sortedLocations.length, collection.locations.length)}
					</div>
					<div class="flex items-center gap-1">
						{#if canSelect && !selecting}
							<button
								type="button"
								class="btn btn-ghost btn-sm gap-1"
								onclick={() => (selecting = true)}
							>
								<CheckboxMultipleMarkedOutline class="h-4 w-4" />
								{$t('collection.select_locations')}
							</button>
						{/if}
						{@render addButton('location', $t('collection.new_location'))}
					</div>
				</div>

				<div class="grid auto-rows-fr grid-cols-1 items-stretch gap-4 sm:grid-cols-2">
					{#each sortedLocations.slice(0, cardsShown) as location (location.id)}
						<div id={`catalog-location-${location.id}`} class="h-full">
							<SelectableCard
								{selecting}
								checked={selected.has(String(location.id))}
								name={location.name}
								ontoggle={() => toggleSelected(String(location.id))}
							>
								<LocationCard
									adventure={location}
									{user}
									{collection}
									on:delete={(e) => handleItemDelete('locations', e.detail)}
									on:edit={(e) => handleItemEdit('locations', e.detail)}
									on:editVisits={(e) => handleLocationEditVisits(e.detail)}
									on:visitAdded={(e) => handleLocationVisitAdded(e.detail)}
									on:duplicate={(e) => handleLocationDuplicate(e.detail)}
									on:unlink={(e) => handleItemDelete('locations', e.detail)}
									on:relink={(e) => handleLocationRelink(e.detail)}
								/>
							</SelectableCard>
						</div>
					{/each}
					{#if locationsPending && sortedLocations.length < cardsShown}
						{#each { length: 4 }, i (i)}
							<div class="skeleton h-80 rounded-2xl" aria-hidden="true"></div>
						{/each}
					{/if}
				</div>

				{#if sortedLocations.length > cardsShown}
					<button
						type="button"
						class="btn self-center"
						onclick={() => (cardsAsked = cardsShown + CARDS_AT_ONCE)}
					>
						{$t('activities.load_more')}
					</button>
				{/if}

				{#if sortedLocations.length === 0 && !locationsPending}
					<p
						class="flex min-h-14 items-center justify-center rounded-xl border border-dashed border-base-300 bg-base-100/40 text-sm text-base-content/70"
					>
						{$t('itinerary.no_matching_items')}
					</p>
				{/if}
			</div>
		</section>
	{/if}

	{#if !isFolderView && filters.showTransportation && collection.transportations && collection.transportations.length > 0}
		<section class="card border border-base-300 bg-base-200">
			<div class="card-body gap-3 p-4 sm:p-5">
				<div class="flex flex-wrap items-center justify-between gap-3">
					<div class="flex min-w-0 items-center gap-3">
						<Airplane class="icon-tile text-secondary" />
						<div class="min-w-0 flex-1">
							<h3 class="text-lg font-bold">
								{$t('adventures.transportation') || 'Transportation'}
							</h3>
						</div>
						{@render countBadge(filteredTransportations.length, collection.transportations.length)}
					</div>
					{@render addButton('transportation', $t('collection.new_transportation'))}
				</div>

				<div class="grid auto-rows-fr grid-cols-1 items-stretch gap-4 sm:grid-cols-2">
					{#each filteredTransportations as transport (transport.id)}
						<div id={`catalog-transportation-${transport.id}`} class="h-full">
							<TransportationCard
								transportation={transport}
								{user}
								{collection}
								on:delete={(e) => handleItemDelete('transportations', e.detail)}
								on:edit={(e) => handleItemEdit('transportations', e.detail)}
							/>
						</div>
					{/each}
				</div>

				{#if filteredTransportations.length === 0}
					<p
						class="flex min-h-14 items-center justify-center rounded-xl border border-dashed border-base-300 bg-base-100/40 text-sm text-base-content/70"
					>
						{$t('itinerary.no_matching_items')}
					</p>
				{/if}
			</div>
		</section>
	{/if}

	{#if !isFolderView && filters.showLodging && collection.lodging && collection.lodging.length > 0}
		<section class="card border border-base-300 bg-base-200">
			<div class="card-body gap-3 p-4 sm:p-5">
				<div class="flex flex-wrap items-center justify-between gap-3">
					<div class="flex min-w-0 items-center gap-3">
						<Bed class="icon-tile text-info" />
						<div class="min-w-0 flex-1">
							<h3 class="text-lg font-bold">{$t('adventures.lodging') || 'Lodging'}</h3>
						</div>
						{@render countBadge(filteredLodging.length, collection.lodging.length)}
					</div>
					{@render addButton('lodging', $t('collection.new_lodging'))}
				</div>

				<div class="grid auto-rows-fr grid-cols-1 items-stretch gap-4 sm:grid-cols-2">
					{#each filteredLodging as lodging (lodging.id)}
						<div id={`catalog-lodging-${lodging.id}`} class="h-full">
							<LodgingCard
								{lodging}
								{user}
								{collection}
								on:delete={(e) => handleItemDelete('lodging', e.detail)}
								on:edit={(e) => handleItemEdit('lodging', e.detail)}
							/>
						</div>
					{/each}
				</div>

				{#if filteredLodging.length === 0}
					<p
						class="flex min-h-14 items-center justify-center rounded-xl border border-dashed border-base-300 bg-base-100/40 text-sm text-base-content/70"
					>
						{$t('itinerary.no_matching_items')}
					</p>
				{/if}
			</div>
		</section>
	{/if}

	{#if filters.showNotes && collection.notes && collection.notes.length > 0}
		<section class="card border border-base-300 bg-base-200">
			<div class="card-body gap-3 p-4 sm:p-5">
				<div class="flex flex-wrap items-center justify-between gap-3">
					<div class="flex min-w-0 items-center gap-3">
						<NoteTextOutline class="h-5 w-5 shrink-0 text-base-content" />
						<div class="min-w-0 flex-1">
							<h3 class="text-lg font-bold">{$t('adventures.notes')}</h3>
						</div>
						{@render countBadge(filteredNotes.length, collection.notes.length)}
					</div>
					{@render addButton('note', $t('collection.new_note'))}
				</div>

				<div class="grid auto-rows-fr grid-cols-1 items-stretch gap-4 sm:grid-cols-2">
					{#each filteredNotes as note (note.id)}
						<div id={`catalog-note-${note.id}`} class="h-full">
							<NoteCard
								{note}
								{user}
								{collection}
								on:delete={(e) => handleItemDelete('notes', e.detail)}
								on:edit={(e) => handleItemEdit('notes', e.detail)}
							/>
						</div>
					{/each}
				</div>

				{#if filteredNotes.length === 0}
					<p
						class="flex min-h-14 items-center justify-center rounded-xl border border-dashed border-base-300 bg-base-100/40 text-sm text-base-content/70"
					>
						{$t('itinerary.no_matching_items')}
					</p>
				{/if}
			</div>
		</section>
	{/if}

	{#if filters.showChecklists && collection.checklists && collection.checklists.length > 0}
		<section class="card border border-base-300 bg-base-200">
			<div class="card-body gap-3 p-4 sm:p-5">
				<div class="flex flex-wrap items-center justify-between gap-3">
					<div class="flex min-w-0 items-center gap-3">
						<ClipboardList class="h-5 w-5 shrink-0 text-base-content" />
						<div class="min-w-0 flex-1">
							<h3 class="text-lg font-bold">{$t('adventures.checklists')}</h3>
						</div>
						{@render countBadge(filteredChecklists.length, collection.checklists.length)}
					</div>
					{@render addButton('checklist', $t('collection.new_checklist'))}
				</div>

				<div class="grid auto-rows-fr grid-cols-1 items-stretch gap-4 sm:grid-cols-2">
					{#each filteredChecklists as checklist (checklist.id)}
						<div id={`catalog-checklist-${checklist.id}`} class="h-full">
							<ChecklistCard
								{checklist}
								{user}
								{collection}
								on:delete={(e) => handleItemDelete('checklists', e.detail)}
								on:edit={(e) => handleItemEdit('checklists', e.detail)}
							/>
						</div>
					{/each}
				</div>

				{#if filteredChecklists.length === 0}
					<p
						class="flex min-h-14 items-center justify-center rounded-xl border border-dashed border-base-300 bg-base-100/40 text-sm text-base-content/70"
					>
						{$t('itinerary.no_matching_items')}
					</p>
				{/if}
			</div>
		</section>
	{/if}

	{#if selecting}
		<SelectionBar
			count={selectedIds.length}
			onselectall={selectAll}
			onadd={() => (adding = true)}
			onremove={openRemove}
			oncancel={stopSelecting}
			onmarkvisited={canMarkReviewed ? startReviewMark : undefined}
			{marking}
		/>
	{/if}
</div>

{#if askingTravelers}
	{@const ask = askingTravelers}
	<ReviewTravelersDialog
		candidates={collaborators}
		currentUserUuid={meUuid}
		initial={ask.initial}
		count={ask.count}
		onconfirm={(picks) => {
			askingTravelers = null;
			void markReviewedVisited(picks);
		}}
		onclose={() => (askingTravelers = null)}
	/>
{/if}

{#if removeIds && collection.id}
	{@const ids = removeIds}
	<UnlinkPlaceDialog
		locationIds={ids}
		collectionId={collection.id}
		collectionName={collection.name}
		meUuid={user?.uuid ?? null}
		onunlinked={(_removed, undo) => bulkUnlinked(ids, undo)}
		onrelinked={bulkRelinked}
		onclose={() => (removeIds = null)}
	/>
{/if}

{#if adding}
	<CollectionPicker
		locationIds={selectedIds}
		excludeCollectionId={collection.id}
		locationName={$t('collection.n_selected', { values: { count: selectedIds.length } })}
		onclose={() => (adding = false)}
	/>
{/if}
