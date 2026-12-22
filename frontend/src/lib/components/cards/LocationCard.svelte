<script lang="ts">
	import { createEventDispatcher } from 'svelte';
	import { duplicateErrorMessage } from '#lib/location-duplicate.js';
	import { openLocationDrawer } from '#lib/location-drawer.svelte.js';
	import type { Location, Collection, User, CollectionItineraryItem, Visit } from '#lib/types.js';
	const dispatch = createEventDispatcher();

	import Launch from '~icons/mdi/launch';
	import FileDocumentEdit from '~icons/mdi/file-document-edit';
	import ContentCopy from '~icons/mdi/content-copy';
	import TrashCan from '~icons/mdi/trash-can-outline';
	import Calendar from '~icons/mdi/calendar';
	import MapMarkerOutline from '~icons/mdi/map-marker-outline';
	import LinkIcon from '~icons/mdi/link-variant';
	import Check from '~icons/mdi/check';
	import CheckCircle from '~icons/mdi/check-circle';
	import CircleOutline from '~icons/mdi/circle-outline';
	import Cash from '~icons/mdi/cash';
	import LinkVariantRemove from '~icons/mdi/link-variant-remove';
	import Plus from '~icons/mdi/plus';
	import CalendarRemove from '~icons/mdi/calendar-remove';
	import Globe from '~icons/mdi/globe';
	import ImageOutline from '~icons/mdi/image-outline';
	import { addToast, type ToastAction } from '#lib/toasts.js';
	import { copyToClipboard } from '#lib/index.js';
	import UserAvatar from '#lib/components/UserAvatar.svelte';
	import CollectionPicker from '../collections/CollectionPicker.svelte';
	import {
		canUnlinkPlace,
		initialTravelers,
		markableToday,
		tripVisitState
	} from '#lib/collections/plan.js';
	import { rememberPicks } from '#lib/collections/traveler-picks.svelte.js';
	import { localTimeZone } from '#lib/dateUtils.js';
	import TravelerPicker from '../locations/TravelerPicker.svelte';
	import { addedByCollaborator } from '#lib/collection-membership.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		deleteLocation,
		deleteWarningText,
		locationDeleteWarning,
		type DeleteWarning as LocationDeleteWarning
	} from '#lib/location-delete.js';
	import UnlinkPlaceDialog from '../collections/UnlinkPlaceDialog.svelte';
	import RemoveStopConfirm from '../collections/RemoveStopConfirm.svelte';
	import DeleteWarning from '../DeleteWarning.svelte';
	import CardCarousel from '../CardCarousel.svelte';
	import CardActionsMenu from './parts/CardActionsMenu.svelte';
	import CardRating from './parts/CardRating.svelte';
	import { ratedVisitCount, shownRating } from '#lib/rating.js';
	import CardVisibility from './parts/CardVisibility.svelte';
	import CountryFlag from '../shared/CountryFlag.svelte';
	import SocialShareModal from '../SocialShareModal.svelte';
	import { t } from 'svelte-i18n';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { DEFAULT_CURRENCY, formatMoney, toMoneyValue } from '#lib/money.js';

	let isCollectionModalOpen: boolean = $state(false);
	let isWarningModalOpen: boolean = $state(false);
	let isSocialShareModalOpen: boolean = $state(false);
	let copied: boolean = $state(false);

	async function copyLink() {
		try {
			const url = `${location.origin}/locations/${adventure.id}`;
			await copyToClipboard(url);
			copied = true;
			setTimeout(() => (copied = false), 2000);
		} catch (e) {
			addToast('error', $t('adventures.copy_failed') || 'Copy failed');
		}
	}

	interface Props {
		type?: string | null;
		user: User | null;
		collection?: Collection | null;
		readOnly?: boolean;
		compact?: boolean; // For compact grid display in itinerary
		itineraryItem?: CollectionItineraryItem | null;
		isEditLoading?: boolean;
		adventure: Location;
	}

	let {
		type = null,
		user,
		collection = null,
		readOnly = false,
		compact = false,
		itineraryItem = null,
		isEditLoading = false,
		adventure = $bindable()
	}: Props = $props();
	let displayActivityTypes = $derived((adventure.tags ?? []).slice(0, 3));
	let remainingCount = $derived(
		(adventure.tags?.length ?? 0) > 3 ? (adventure.tags?.length ?? 0) - 3 : 0
	);

	const dateFormat = $derived(dateFormatFromUser(user));

	// Visits only come with the full location record, not the slim list used on /locations.
	let visitCount = $derived(adventure.visits?.length ?? 0);
	let lastVisitDate = $derived.by(() => {
		const dates = (adventure.visits ?? [])
			.map((v) => v.end_date || v.start_date)
			.filter(Boolean)
			.sort();
		const latest = dates[dates.length - 1];
		return latest ? formatDisplayDate(latest, dateFormat) : '';
	});

	// "Abisko, Norrbotten" reads better than the raw address when the place is structured.
	let placeLine = $derived(
		[adventure.city?.name, adventure.region?.name].filter(Boolean).join(', ') ||
			adventure.location ||
			''
	);

	function changeDay() {
		dispatch('changeDay', { type: 'location', item: adventure, forcePicker: true });
	}

	// Other people who were on a visit keep their own copy of the location when it is deleted.
	let deleteWarning = $state<LocationDeleteWarning | null>(null);
	// While the delete preview loads: the menu stays open with a spinner, and another click does nothing.
	let isLoadingDeletePreview = $state(false);

	async function openDeleteWarning() {
		if (isLoadingDeletePreview) return;
		isLoadingDeletePreview = true;
		try {
			deleteWarning = await locationDeleteWarning(adventure, user?.uuid ?? null);
			isWarningModalOpen = true;
		} finally {
			isLoadingDeletePreview = false;
		}
	}

	let deleteDescription = $derived(deleteWarningText($t, deleteWarning, adventure.name));

	async function deleteAdventure() {
		const result = await deleteLocation(adventure.id);
		if (result.ok) {
			addToast('info', $t('adventures.location_delete_success'));
			dispatch('delete', adventure.id);
		} else {
			addToast('error', apiErrorMessage(result.error, $t('adventures.location_delete_failed')));
		}
	}

	// A stop that was marked visited asks first whether its visit goes too.
	let confirmingRemoveStop = $state(false);

	function removeFromItinerary() {
		if (itineraryItem?.logged_visit) confirmingRemoveStop = true;
		else void deleteStop(false);
	}

	async function deleteStop(deleteVisit: boolean) {
		const visitId = itineraryItem?.logged_visit ?? null;
		const query = deleteVisit ? '?confirm_delete_visits=true' : '';
		let res = await fetch(
			`/api/collections/${itineraryItem?.collection}/itinerary-items/${itineraryItem?.id}/${query}`,
			{
				method: 'DELETE'
			}
		);
		if (res.ok) {
			if (deleteVisit && visitId) {
				adventure.visits = (adventure.visits ?? []).filter((visit) => visit.id !== visitId);
			}
			addToast('info', $t('itinerary.item_remove_success'));
			dispatch('removeFromItinerary', itineraryItem);
		} else {
			const data = await res.json().catch(() => null);
			addToast('error', apiErrorMessage(data, $t('itinerary.item_remove_error')));
		}
	}

	// The open trip, while the dialog asks who losing this place would affect.
	let isUnlinking = $state(false);

	function removeFromThisCollection() {
		if (collection?.id) isUnlinking = true;
	}

	function unlinked(_removed: number, undo?: ToastAction) {
		if (!collection?.id) return;
		adventure.collections = (adventure.collections ?? []).filter(
			(c) => String(c) !== String(collection.id)
		);
		addToast('info', `${$t('adventures.collection_remove_location_success')}`, undefined, undo);
		dispatch('unlink', adventure);
	}

	/** Undo put it back in the trip: show it again, and tell the list that dropped it. */
	function relinked() {
		if (!collection?.id) return;
		const ids = (adventure.collections ?? []).map(String);
		if (!ids.includes(String(collection.id)))
			adventure.collections = [...(adventure.collections ?? []), collection.id as any];
		dispatch('relink', adventure);
	}

	let isDuplicating = $state(false);

	async function duplicateAdventure() {
		if (isDuplicating) return;
		isDuplicating = true;
		try {
			const duplicatePayload = collection?.id ? { collection: collection.id } : null;
			const res = await fetch(`/api/locations/${adventure.id}/duplicate/`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(duplicatePayload ?? {})
			});
			if (res.ok) {
				const newLocation = await res.json();

				// Keep local UI in sync immediately in collection context.
				if (collection?.id) {
					const nextCollections = Array.isArray(newLocation.collections)
						? newLocation.collections
						: [];
					if (!nextCollections.includes(collection.id)) {
						newLocation.collections = [...nextCollections, collection.id];
					}
				}

				addToast('success', $t('adventures.location_duplicate_success'));
				dispatch('duplicate', newLocation);
			} else {
				const data = await res.json().catch(() => null);
				addToast(
					'error',
					duplicateErrorMessage(data, {
						quota: $t('adventures.location_duplicate_quota'),
						fallback: $t('adventures.location_duplicate_error')
					})
				);
			}
		} catch (e) {
			addToast('error', $t('adventures.location_duplicate_error'));
		} finally {
			isDuplicating = false;
		}
	}

	function editAdventure() {
		dispatch('edit', adventure);
	}

	function editVisits() {
		dispatch('editVisits', adventure);
	}

	// A folder has no plan: its editors mark a location visited today from its card. The visit
	// belongs to the folder, and is named on who went as Mark visited on a trip's plan is.
	const uid = $props.id();
	const folderPeople = $derived(collection?.collaborators ?? []);
	const folderHasCompany = $derived(folderPeople.some((person) => person.uuid !== user?.uuid));
	let wentToday = $derived.by(() => {
		const today = markableToday(null);
		return (adventure.visits ?? []).some((visit) => {
			const start = visit.start_date?.split('T')[0];
			const end = (visit.end_date || visit.start_date)?.split('T')[0];
			return visit.you_went && start && end && start <= today && today <= end;
		});
	});
	let canMarkVisited = $derived(
		!readOnly &&
			collection?.type === 'folder' &&
			Boolean(collection.audience?.can_edit) &&
			Boolean(user?.uuid) &&
			!wentToday
	);
	let pickingTravelers = $state(false);
	let pickedTravelers: string[] = $state([]);
	let markingVisited = $state(false);

	function startMarkVisited() {
		if (!collection) return;
		if (!folderHasCompany) {
			void markVisited(undefined);
			return;
		}
		pickedTravelers = initialTravelers(
			collection.id,
			folderPeople.map((person) => person.uuid),
			user?.uuid ?? null
		);
		pickingTravelers = true;
	}

	/** Record today's visit with exactly ``people`` (just you when nobody was asked). */
	async function markVisited(people: string[] | undefined) {
		if (!collection || !user?.uuid || markingVisited) return;
		markingVisited = true;
		try {
			const day = markableToday(null);
			const res = await fetch('/api/visits/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					location: adventure.id,
					collection: collection.id,
					start_date: `${day}T00:00:00Z`,
					end_date: `${day}T00:00:00Z`,
					device_timezone: localTimeZone(),
					traveler_uuids: people ?? [user.uuid]
				})
			});
			if (res.ok) {
				const visit: Visit = await res.json();
				if (people) rememberPicks(collection.id, user.uuid, people);
				pickingTravelers = false;
				addToast('success', $t('itinerary.visit_logged'));
				dispatch('visitAdded', { locationId: adventure.id, visit });
			} else {
				const data = await res.json().catch(() => null);
				addToast('error', apiErrorMessage(data, $t('adventures.visit_add_failed')));
			}
		} catch {
			addToast('error', $t('adventures.visit_add_failed'));
		} finally {
			markingVisited = false;
		}
	}

	function link() {
		dispatch('link', adventure);
	}
	let adventurePriceLabel = $derived(
		formatMoney(toMoneyValue(adventure?.price, adventure?.price_currency, DEFAULT_CURRENCY))
	);
	// Locations you traveled to but someone else owns say whose they are.
	let ownerShortName = $derived(adventure.user?.first_name || adventure.user?.username || '');
	// Creator avatar helpers
	// Who added the place: the creator when the server says, else the owner (places from before creators were recorded).
	let creator = $derived(adventure.added_by ?? adventure.user);
	// Owner, or an editor of a collection holding it. Viewers see the menu but cannot change the place.
	let canEdit = $derived(
		adventure.can_edit ?? Boolean(user?.uuid && adventure.user?.uuid === user.uuid)
	);
	// The ⋯ menu shows only when it holds something: a viewer on someone else's location can get none.
	let isOwnLocation = $derived(Boolean(user?.uuid) && user?.uuid === adventure.user?.uuid);
	let hasMenuItems = $derived(
		canMarkVisited ||
			canEdit ||
			isOwnLocation ||
			Boolean(collection && canUnlinkPlace(collection, { object: adventure }, user?.uuid)) ||
			Boolean(adventure.is_public) ||
			Boolean(itineraryItem?.id) ||
			Boolean(adventure.can_delete)
	);
	// "Added by you" only tells anyone something when others are on the collection too.
	let collectionShared = $derived(
		(collection?.shared_with?.length ?? 0) > 0 || (collection?.collaborators?.length ?? 0) > 1
	);
	let creatorDisplayName = $derived(
		creator?.first_name
			? `${creator.first_name} ${creator.last_name || ''}`.trim()
			: creator?.username || 'Unknown User'
	);
</script>

{#if isCollectionModalOpen}
	<CollectionPicker
		locationId={adventure.id}
		locationName={adventure.name}
		meUuid={user?.uuid ?? null}
		addedByCollaborator={addedByCollaborator(adventure)}
		onchange={(ids) => {
			adventure.collections = ids;
			if (collection?.id && !ids.includes(String(collection.id))) dispatch('unlink', adventure);
		}}
		onclose={() => (isCollectionModalOpen = false)}
	/>
{/if}

{#if confirmingRemoveStop}
	<RemoveStopConfirm
		name={adventure.name}
		visit={(adventure.visits ?? []).find((visit) => visit.id === itineraryItem?.logged_visit) ??
			null}
		canDelete={Boolean(user?.uuid && adventure.user?.uuid === user.uuid)}
		onconfirm={(deleteVisit) => {
			confirmingRemoveStop = false;
			void deleteStop(deleteVisit);
		}}
		oncancel={() => (confirmingRemoveStop = false)}
	/>
{/if}

{#if isUnlinking && collection?.id}
	<UnlinkPlaceDialog
		locationId={adventure.id}
		collectionId={collection.id}
		collectionName={collection.name}
		meUuid={user?.uuid ?? null}
		addedByCollaborator={addedByCollaborator(adventure)}
		ownerUuid={adventure.user?.uuid ?? null}
		canDelete={Boolean(adventure.can_delete)}
		ondelete={() => {
			isUnlinking = false;
			void openDeleteWarning();
		}}
		onunlinked={unlinked}
		onrelinked={relinked}
		onclose={() => (isUnlinking = false)}
	/>
{/if}

{#if isWarningModalOpen}
	<DeleteWarning
		title={$t('adventures.delete_location')}
		button_text={$t('adventures.delete')}
		description={deleteDescription}
		is_warning={true}
		on:close={() => (isWarningModalOpen = false)}
		on:confirm={deleteAdventure}
	/>
{/if}

{#if pickingTravelers}
	<!-- Closing (Close, Escape, the backdrop) or a saved visit takes it away. -->
	<dialog
		class="modal"
		aria-labelledby="mark-visited-{uid}"
		{@attach (node: HTMLDialogElement) => node.showModal()}
		onclose={() => (pickingTravelers = false)}
	>
		<form
			class="modal-box flex max-w-sm flex-col gap-3"
			onsubmit={(event) => {
				event.preventDefault();
				void markVisited([...pickedTravelers]);
			}}
		>
			<h3 id="mark-visited-{uid}" class="text-lg font-bold">{$t('visits.who_was_there')}</h3>
			<TravelerPicker
				candidates={folderPeople}
				bind:selected={pickedTravelers}
				currentUserUuid={user?.uuid ?? null}
				hideLegend
			/>
			<div class="modal-action mt-0">
				<button
					type="button"
					class="btn btn-sm btn-ghost"
					onclick={(event) => event.currentTarget.closest('dialog')?.close()}
				>
					{$t('about.close')}
				</button>
				<button
					type="submit"
					class="btn btn-sm btn-primary"
					disabled={markingVisited || pickedTravelers.length === 0}
				>
					{#if markingVisited}
						<span class="loading loading-spinner loading-xs"></span>
					{/if}
					{$t('itinerary.log')}
				</button>
			</div>
		</form>
		<form method="dialog" class="modal-backdrop">
			<button>{$t('about.close')}</button>
		</form>
	</dialog>
{/if}

{#if isSocialShareModalOpen}
	<SocialShareModal
		type="location"
		id={adventure.id}
		name={adventure.name}
		isPublic={!!adventure.is_public}
		on:close={() => (isSocialShareModalOpen = false)}
	/>
{/if}

<div
	class="card h-full flex flex-col rounded-2xl border border-base-300/60 bg-base-100 shadow-xs transition-colors hover:border-base-300"
	aria-label="location-card"
>
	<div class="relative overflow-hidden rounded-t-2xl">
		<CardCarousel images={adventure.images} icon={adventure.category?.icon} name={adventure.name} />

		<div class="absolute right-2 top-2">
			<CardVisibility visibility={adventure.is_public ? 'public' : 'private'} />
		</div>

		{#if adventure.category}
			<a
				href="/locations?types={adventure.category.name}"
				class="absolute bottom-2 left-2 inline-flex max-w-[60%] items-center gap-1.5 rounded-full bg-base-100/85 px-2.5 py-1 text-xs font-medium text-base-content shadow-xs backdrop-blur-sm transition-colors hover:bg-base-100"
			>
				<span aria-hidden="true">{adventure.category.icon}</span>
				<span class="truncate">{adventure.category.display_name}</span>
			</a>
		{/if}
	</div>

	<div class="flex flex-1 flex-col gap-3 {compact ? 'p-3' : 'p-4'}">
		<div class="flex items-start justify-between gap-2">
			<a
				href="/locations/{adventure.id}"
				class="line-clamp-2 min-w-0 font-semibold leading-snug transition-colors hover:text-primary {compact
					? 'text-base'
					: 'text-lg'}"
			>
				{adventure.name}
			</a>

			<div class="-mr-1 -mt-1 flex shrink-0 items-center">
				<button
					class="btn btn-ghost btn-square btn-sm"
					aria-label={$t('adventures.open_details')}
					onclick={() => openLocationDrawer(adventure.id)}
				>
					<Launch class="h-5 w-5" />
				</button>
				{#if !readOnly}
					{#if hasMenuItems}
						<CardActionsMenu
							label={$t('adventures.location_actions') || 'Location actions'}
							busy={isEditLoading || isLoadingDeletePreview}
						>
							{#snippet children({ close })}
								{#if canMarkVisited}
									<li>
										<button
											onclick={() => {
												close();
												startMarkVisited();
											}}
											disabled={markingVisited}
										>
											{#if markingVisited}
												<span class="loading loading-spinner loading-xs"></span>
											{:else}
												<CheckCircle class="h-4 w-4" />
											{/if}
											{$t('itinerary.log_visit')}
										</button>
									</li>
								{/if}
								{#if canEdit}
									<li>
										<button onclick={editAdventure} disabled={isEditLoading}>
											{#if isEditLoading}
												<span class="loading loading-spinner loading-xs"></span>
											{:else}
												<FileDocumentEdit class="h-4 w-4" />
											{/if}
											{$t('adventures.edit_location')}
										</button>
									</li>
									<li>
										<button type="button" onclick={editVisits} disabled={isEditLoading}>
											{#if isEditLoading}
												<span class="loading loading-spinner loading-xs"></span>
											{:else}
												<Calendar class="h-4 w-4" />
											{/if}
											{$t('adventures.manage_visits')}
										</button>
									</li>
								{/if}
								{#if user?.uuid == adventure.user?.uuid}
									<li>
										<button
											onclick={() => {
												close();
												duplicateAdventure();
											}}
											disabled={isDuplicating}
										>
											<ContentCopy class="h-4 w-4" />
											{isDuplicating ? '...' : $t('adventures.duplicate')}
										</button>
									</li>
								{/if}
								{#if collection && canUnlinkPlace(collection, { object: adventure }, user?.uuid)}
									<li>
										<button
											onclick={() => {
												close();
												removeFromThisCollection();
											}}
										>
											<LinkVariantRemove class="h-4 w-4" />
											<span class="truncate">
												{$t('collection.remove_from_named', { values: { name: collection.name } })}
											</span>
										</button>
									</li>
								{/if}
								{#if user?.uuid == adventure.user?.uuid}
									<li>
										<button
											onclick={() => {
												close();
												isCollectionModalOpen = true;
											}}
										>
											<Plus class="h-4 w-4" />
											{$t('collection.manage_collections')}
										</button>
									</li>
								{/if}
								{#if adventure.is_public}
									<li>
										<button
											onclick={() => {
												close();
												copyLink();
											}}
										>
											{#if copied}
												<Check class="h-4 w-4 text-success" />
												<span>{$t('adventures.link_copied')}</span>
											{:else}
												<LinkIcon class="h-4 w-4" />
												{$t('adventures.copy_link')}
											{/if}
										</button>
									</li>
								{/if}
								{#if adventure.user && adventure.user.uuid == user?.uuid}
									<li>
										<button
											onclick={() => {
												close();
												isSocialShareModalOpen = true;
											}}
										>
											<ImageOutline class="h-4 w-4" />
											{$t('social_share.share_externally')}
										</button>
									</li>
								{/if}

								{#if itineraryItem && itineraryItem.id}
									<div class="divider my-1"></div>
									{#if !itineraryItem.is_global}
										<li>
											<button
												onclick={() => {
													close();
													dispatch('moveToGlobal', { type: 'location', id: adventure.id });
												}}
											>
												<Globe class="h-4 w-4" />
												{$t('itinerary.move_to_trip_context') || 'Move to Trip Context'}
											</button>
										</li>
										<li>
											<button
												onclick={() => {
													close();
													changeDay();
												}}
											>
												<Calendar class="h-4 w-4" />
												{$t('itinerary.change_day')}
											</button>
										</li>
										<li>
											<button
												class="text-error"
												onclick={() => {
													close();
													removeFromItinerary();
												}}
											>
												<CalendarRemove class="h-4 w-4" />
												{$t('itinerary.remove_from_itinerary')}
											</button>
										</li>
									{:else}
										<li>
											<button
												class="text-error"
												onclick={() => {
													close();
													removeFromItinerary();
												}}
											>
												<CalendarRemove class="h-4 w-4" />
												{$t('itinerary.remove_from_trip_context')}
											</button>
										</li>
									{/if}
								{/if}

								{#if user?.uuid == adventure.user?.uuid || adventure.can_delete}
									<div class="divider my-1"></div>
									<li>
										<button
											id="delete_adventure"
											data-umami-event="Delete Adventure"
											class="text-error"
											disabled={isLoadingDeletePreview}
											aria-busy={isLoadingDeletePreview}
											onclick={async () => {
												await openDeleteWarning();
												close();
											}}
										>
											{#if isLoadingDeletePreview}
												<span class="loading loading-spinner loading-xs"></span>
											{:else}
												<TrashCan class="h-4 w-4" />
											{/if}
											{$t('adventures.delete')}
										</button>
									</li>
								{/if}
							{/snippet}
						</CardActionsMenu>
					{/if}
				{/if}
			</div>
		</div>

		{#if placeLine}
			<p class="-mt-1.5 flex min-w-0 items-center gap-1.5 text-sm text-base-content/70">
				{#if adventure.country}
					<CountryFlag
						src={adventure.country.flag_url}
						code={adventure.country.country_code}
						name={adventure.country.name}
					/>
				{:else}
					<MapMarkerOutline class="h-4 w-4 shrink-0 text-primary" />
				{/if}
				<span class="truncate">{placeLine}</span>
			</p>
		{/if}

		<!-- Status first, then the facts that vary place to place. -->
		<div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm">
			<!-- On a trip, visited on it by anyone on it (``tripVisitState``); elsewhere, by you. -->
			{#if tripVisitState(adventure)?.anyone ?? adventure.is_visited}
				<span class="inline-flex items-center gap-1.5 font-medium text-success">
					<CheckCircle class="h-4 w-4" />
					{$t('adventures.visited')}
				</span>
			{:else}
				<span class="inline-flex items-center gap-1.5 text-base-content/60">
					<CircleOutline class="h-4 w-4" />
					{$t('adventures.status_planned')}
				</span>
			{/if}
			{#if visitCount > 0}
				<span class="text-base-content/60">
					{$t('cards.visit_count', { values: { count: visitCount } })}{#if lastVisitDate}
						· {lastVisitDate}{/if}
				</span>
			{/if}
			<CardRating rating={shownRating(adventure)} visitCount={ratedVisitCount(adventure)} />
			{#if adventurePriceLabel}
				<span class="inline-flex items-center gap-1 text-base-content/70">
					<Cash class="h-4 w-4" />
					{adventurePriceLabel}
				</span>
			{/if}
		</div>

		{#if displayActivityTypes.length > 0}
			<div class="flex flex-wrap gap-1.5">
				{#each displayActivityTypes as tag}
					<span class="badge badge-ghost badge-sm">{tag}</span>
				{/each}
				{#if remainingCount > 0}
					<span class="badge badge-ghost badge-sm">+{remainingCount}</span>
				{/if}
			</div>
		{/if}

		{#if adventure.user && user && adventure.user.uuid !== user.uuid && !collection}
			<div class="mt-auto flex items-center gap-2 pt-1 text-xs text-base-content/60">
				<UserAvatar
					user={adventure.user}
					alt={creatorDisplayName}
					className="h-5 w-5 shrink-0 rounded-full"
					imgClass="h-5 w-5 shrink-0 rounded-full object-cover"
					textClass="text-[9px]"
				/>
				<span class="badge badge-ghost badge-sm max-w-full truncate">
					{$t('cards.with_owner', { values: { name: ownerShortName } })}
				</span>
			</div>
		{/if}

		{#if creator && collection && (collectionShared || !adventure.created_by_you)}
			<div class="mt-auto flex items-center gap-2 pt-1 text-xs text-base-content/60">
				<UserAvatar
					user={creator}
					alt={creatorDisplayName}
					className="h-5 w-5 shrink-0 rounded-full"
					imgClass="h-5 w-5 shrink-0 rounded-full object-cover"
					textClass="text-[9px]"
				/>
				<span class="truncate">
					{adventure.created_by_you
						? $t('cards.added_by_you')
						: $t('cards.added_by', { values: { name: creatorDisplayName } })}
				</span>
			</div>
		{/if}
	</div>

	{#if !readOnly && type == 'link'}
		<div class="px-4 pb-4">
			<button class="btn btn-primary btn-block btn-sm" onclick={link}>
				<LinkIcon class="h-4 w-4" />
				{$t('cards.link_location')}
			</button>
		</div>
	{/if}
</div>

<style>
	.line-clamp-2 {
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
</style>
