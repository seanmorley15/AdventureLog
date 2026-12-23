<script lang="ts">
	import { createEventDispatcher, onMount, tick, untrack } from 'svelte';
	import type { Collection, DuplicateLocationMatch, Location, User } from '#lib/types.js';
	import { t } from 'svelte-i18n';
	import { normalizeBasemapType } from '#lib';
	import { createEmptyLocation } from '#lib/location-draft.js';
	import { locationStepStates } from '#lib/location-steps.js';
	import { extractGooglePhotoUrls } from '#lib/map/places.js';
	import { openLocationHref } from '#lib/location-drawer.svelte.js';
	import LocationQuickStart from './LocationQuickStart.svelte';
	import LocationDetails from './LocationDetails.svelte';
	import LocationMedia from './LocationMedia.svelte';
	import LocationVisits from './LocationVisits.svelte';

	const dispatch = createEventDispatcher();

	// Store the initial visit date internally so it persists even if parent clears it
	let storedInitialVisitDate: string | null = $state(null);

	let modal: HTMLDialogElement;
	let details: ReturnType<typeof LocationDetails> | null = $state(null);
	let modalBox: HTMLDivElement;
	let confirmingDiscard = $state(false);
	let keepEditingButton: HTMLButtonElement | null = $state(null);
	let discardButton: HTMLButtonElement | null = $state(null);
	let focusBeforeDiscard: HTMLElement | null = null;
	let googleMapsEnabled = $state(false);
	let pendingGooglePhotoUrls: string[] = $state([]);

	// Whether a save/create occurred during this modal session
	let didSave = $state(false);

	interface Props {
		user?: User | null;
		collection?: Collection | null;
		initialLatLng?: { lat: number; lng: number } | null;
		initialVisitDate?: string | null;
		/** The trip day the place is planned on. The Immich picker opens on it until the place has a visit. */
		initialPhotoDate?: string | null;
		itineraryDayLabel?: string | null;
		/** Skip quick-start when opening with prefilled coordinates/name (e.g. map or recommendations). */
		skipQuickStart?: boolean;
		/** Open a specific step when editing an existing location (e.g. visits from card shortcut). */
		initialStep?: 'visits' | null;
		location?: Location;
		locationToEdit?: Location | null;
	}

	function hasPrefilledCoordinates(loc: Location | null | undefined): boolean {
		if (!loc) return false;
		const lat = loc.latitude;
		const lng = loc.longitude;
		return (
			typeof lat === 'number' &&
			typeof lng === 'number' &&
			Number.isFinite(lat) &&
			Number.isFinite(lng) &&
			Boolean(loc.name?.trim())
		);
	}

	let {
		user = null,
		collection = null,
		initialLatLng = null,
		initialVisitDate = null,
		initialPhotoDate = null,
		itineraryDayLabel = null,
		skipQuickStart = false,
		initialStep = null,
		location = $bindable(createEmptyLocation()),
		locationToEdit = null
	}: Props = $props();

	// Derive edit mode immediately so the first paint never mounts Quick Start when editing
	let isEditMode = $derived(Boolean(locationToEdit?.id));

	let immichDefaultDate = $derived.by(() => {
		const latest = (location.visits ?? [])
			.map((visit) => new Date(visit.end_date || visit.start_date))
			.filter((date) => !Number.isNaN(date.getTime()))
			.sort((a, b) => +b - +a)[0];
		if (latest) return latest.toISOString().split('T')[0];
		// A place with no visits yet: its planned day, else the trip's start, not today (#1255).
		const fallback = storedInitialVisitDate || initialPhotoDate || collection?.start_date;
		return fallback?.split('T')[0] ?? '';
	});

	function resolveInitialStepIndex(): number {
		if (locationToEdit?.id && initialStep === 'visits') return 3;
		if (locationToEdit?.id) return 1;
		if (skipQuickStart || hasPrefilledCoordinates(locationToEdit)) return 1;
		if (initialLatLng) return 1;
		return 0;
	}

	const initialStepIndex = resolveInitialStepIndex();

	let steps = $state([
		{
			name: $t('adventures.quick_start'),
			selected: initialStepIndex === 0,
			requires_id: false
		},
		{
			name: $t('adventures.details'),
			selected: initialStepIndex === 1,
			requires_id: false
		},
		{
			name: $t('settings.media'),
			selected: initialStepIndex === 2,
			requires_id: true
		},
		{
			name: $t('adventures.visits'),
			selected: initialStepIndex === 3,
			requires_id: true
		}
	]);

	let selectedStepIndex = $derived(
		Math.max(
			0,
			steps.findIndex((step) => step.selected)
		)
	);
	let stepStates = $derived(
		locationStepStates(selectedStepIndex, {
			saved: Boolean(location.id),
			imageCount: location.images?.length ?? 0,
			visitCount: location.visits?.length ?? 0
		})
	);

	// Details stays mounted, hidden, on Media and Visits: unsaved edits are there on coming back and
	// still count when closing. Quick Start starts the form over.
	let keepDetails = $state(initialStepIndex === 1);

	function setStep(stepIndex: number) {
		if (stepIndex === 1) keepDetails = true;
		else if (stepIndex === 0) keepDetails = false;
		steps = steps.map((step, index) => ({
			...step,
			selected: index === stepIndex
		}));
	}

	function handleStepSelect(stepIndex: number) {
		if (stepIndex === 0 && isEditMode) {
			return;
		}
		if (steps[stepIndex]?.requires_id && !location.id) {
			return;
		}
		setStep(stepIndex);
	}

	function handleDetailsBack() {
		if (isEditMode) {
			requestClose();
			return;
		}
		setStep(0);
	}

	function applyQuickStartPrefill(prefill: any) {
		if (!prefill) return;

		if (prefill.name) location.name = prefill.name;
		if (prefill.location) location.location = prefill.location;
		if (typeof prefill.latitude === 'number') location.latitude = prefill.latitude;
		if (typeof prefill.longitude === 'number') location.longitude = prefill.longitude;
		if (typeof prefill.rating === 'number') location.rating = prefill.rating;
		if (!location.link && (prefill.website || prefill.google_maps_url)) {
			location.link = prefill.website || prefill.google_maps_url;
		}
		if (!location.description && prefill.description) {
			location.description = prefill.description;
		}
		if ((!location.tags || location.tags.length === 0) && Array.isArray(prefill.types)) {
			location.tags = prefill.types.slice(0, 8);
		}
		if (prefill.selected_category && typeof prefill.selected_category === 'object') {
			location.category = prefill.selected_category;
		}
		pendingGooglePhotoUrls = extractGooglePhotoUrls(prefill.photos, prefill.images);
	}

	function initPendingGooglePhotosFromPrefill(loc: Location | null) {
		if (!loc) return;
		const photos = extractGooglePhotoUrls(
			(loc as Location & { photos?: string[] }).photos,
			loc.images
		);
		if (photos.length > 0) {
			pendingGooglePhotoUrls = photos;
		}
	}

	async function loadIntegrations() {
		try {
			const res = await fetch('/api/integrations/');
			if (!res.ok) return;
			const integrations = await res.json();
			googleMapsEnabled = Boolean(integrations?.google_maps);
		} catch {
			googleMapsEnabled = false;
		}
	}

	let previousLocationToEdit: Location | null | undefined = undefined;

	$effect.pre(() => {
		if (initialVisitDate && !storedInitialVisitDate) {
			storedInitialVisitDate = initialVisitDate;
		}
	});

	$effect.pre(() => {
		// Re-sync whenever the parent replaces locationToEdit (including same-id full fetch)
		if (locationToEdit === previousLocationToEdit) return;
		previousLocationToEdit = locationToEdit;

		// The location details page binds `location` and `locationToEdit` to the same
		// object. Copying it would replace that object, change this prop, and run this
		// effect again until Svelte throws effect_update_depth_exceeded.
		if (untrack(() => location) === locationToEdit) return;

		location = {
			id: locationToEdit?.id || '',
			name: locationToEdit?.name || '',
			link: locationToEdit?.link || null,
			description: locationToEdit?.description || null,
			tags: locationToEdit?.tags || [],
			rating: locationToEdit?.rating ?? NaN,
			rating_summary: locationToEdit?.rating_summary,
			price: locationToEdit?.price ?? null,
			price_currency: locationToEdit?.price_currency ?? null,
			is_public: locationToEdit?.is_public ?? false,
			// The point clicked on a map: set before Details mounts, so the form starts there.
			latitude: locationToEdit?.latitude ?? initialLatLng?.lat ?? NaN,
			longitude: locationToEdit?.longitude ?? initialLatLng?.lng ?? NaN,
			location: locationToEdit?.location || null,
			images: locationToEdit?.images || [],
			user: locationToEdit?.user || null,
			visits: locationToEdit?.visits || [],
			is_visited: locationToEdit?.is_visited ?? false,
			collections: locationToEdit?.collections || [],
			category: locationToEdit?.category || {
				id: '',
				name: '',
				display_name: '',
				icon: '',
				user: ''
			},
			trails: locationToEdit?.trails || [],
			attachments: locationToEdit?.attachments || []
		};
	});

	// List endpoints return a slim location without visits, trails or attachments, and a copy can be
	// stale. Opened with no visits, the Visits step would look empty, so load the full record.
	let hydratedFor: string | null = null;
	$effect(() => {
		const id = locationToEdit?.id;
		if (!id || hydratedFor === id) return;
		if ((untrack(() => locationToEdit?.visits?.length) ?? 0) > 0) return;
		hydratedFor = id;
		void fetch(`/api/locations/${id}/`)
			.then((res) => (res.ok ? res.json() : null))
			.then((full) => {
				if (!full || location.id !== id) return;
				// Never replace visits the user has added since the modal opened.
				if ((location.visits?.length ?? 0) === 0) location.visits = full.visits ?? [];
				if ((location.trails?.length ?? 0) === 0) location.trails = full.trails ?? [];
				if ((location.attachments?.length ?? 0) === 0)
					location.attachments = full.attachments ?? [];
				location.is_visited = full.is_visited ?? location.is_visited;
			})
			.catch(() => {
				// Keep what the caller passed.
			});
	});

	onMount(() => {
		modal = document.getElementById('my_modal_1') as HTMLDialogElement;
		modal?.showModal();

		if (!isEditMode && locationToEdit) {
			initPendingGooglePhotosFromPrefill(locationToEdit);
		}

		void loadIntegrations();
	});

	// A visit added, changed or removed, or its photos: the server works out the location's average
	// rating and its gallery (which holds the visits' photos), so read them again with the visits.
	async function reread() {
		const id = location.id;
		const res = await fetch(`/api/locations/${id}/`).catch(() => null);
		const full = res?.ok ? await res.json().catch(() => null) : null;
		if (!full || location.id !== id) return;
		location.rating_summary = full.rating_summary;
		location.images = full.images;
		location.visits = full.visits;
	}

	// Escape can reach close() twice (the box's keydown, then the dialog's own cancel): tell the parent once.
	let closed = false;

	/** An existing location was added to the trip instead of creating a new one: the trip refreshes as it does after a create. */
	function linkedExisting(linked: Location) {
		location = linked;
		pendingGooglePhotoUrls = [];
		didSave = true;
		close();
	}

	// "Open existing" on the duplicate prompt: the drawer would open behind this dialog, so close
	// first (asking over unsaved edits) and open it once closed.
	let openAfterClose: string | null = null;

	function openExisting(match: DuplicateLocationMatch) {
		openAfterClose = `/locations/${match.id}`;
		void requestClose();
	}

	function close() {
		if (closed) return;
		closed = true;
		// If a save occurred, notify the parent with appropriate event
		if (didSave) {
			if (locationToEdit) {
				dispatch('save', location);
			} else {
				dispatch('create', location);
			}
		}

		dispatch('close');
		if (openAfterClose) openLocationHref(openAfterClose);
	}

	// Escape, the dialog's cancel and X ask first when the Details step has unsaved edits.
	// Focus stays in the box while the confirm shows: every later Escape is the box's keydown, never
	// a dialog cancel the browser may refuse to let us prevent.
	async function requestClose() {
		if (confirmingDiscard) return;
		if (details?.isDirty()) {
			focusBeforeDiscard = document.activeElement as HTMLElement | null;
			confirmingDiscard = true;
			await tick();
			keepEditingButton?.focus();
			return;
		}
		close();
	}

	// Back to where the user was, or to the box, so focus never drops to the page.
	function keepEditing() {
		confirmingDiscard = false;
		openAfterClose = null;
		const target = focusBeforeDiscard;
		focusBeforeDiscard = null;
		if (target?.isConnected && target !== document.body) {
			target.focus();
		} else {
			modalBox.focus();
		}
	}

	function handleEscape() {
		if (confirmingDiscard) {
			keepEditing();
			return;
		}
		requestClose();
	}

	function handleKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape') {
			// Handled here, so the dialog does not also fire its cancel for the same press.
			event.preventDefault();
			handleEscape();
		} else if (event.key === 'Tab' && confirmingDiscard) {
			// The confirm's two buttons are the only stops while it shows.
			event.preventDefault();
			(document.activeElement === keepEditingButton ? discardButton : keepEditingButton)?.focus();
		}
	}
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<!-- Escape with focus anywhere (also on the page, once a removed row took it) is the dialog's cancel:
	close the same way as the Close button (asking first over unsaved edits), so the parent hears about
	saves and unmounts it. -->
<dialog
	id="my_modal_1"
	class="modal modal-bottom md:modal-middle backdrop-blur-xs"
	oncancel={(event) => {
		// The browser may make a repeated cancel non-cancelable and close the dialog anyway: then close
		// for real, so the parent is told.
		if (!event.cancelable) {
			close();
			return;
		}
		event.preventDefault();
		handleEscape();
	}}
	onclose={close}
>
	<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
	<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
	<div
		class="modal-box location-modal-box relative w-11/12 max-w-6xl bg-base-100 border border-base-300 shadow-2xl flex flex-col p-0 overflow-hidden rounded-none md:rounded-2xl"
		bind:this={modalBox}
		role="dialog"
		aria-labelledby="location-modal-title"
		onkeydown={handleKeydown}
		tabindex="0"
	>
		<div class="shrink-0 bg-base-100 border-b border-base-300 px-4 md:px-6 py-3 md:py-4">
			<div class="flex items-center justify-between gap-3">
				<div class="flex items-center gap-3 min-w-0">
					<div class="p-2 bg-primary/10 rounded-xl shrink-0">
						<svg class="w-8 h-8 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path
								stroke-linecap="round"
								stroke-linejoin="round"
								stroke-width="2"
								d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"
							/>
							<path
								stroke-linecap="round"
								stroke-linejoin="round"
								stroke-width="2"
								d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"
							/>
						</svg>
					</div>
					<div class="min-w-0">
						<h1
							id="location-modal-title"
							class="text-2xl md:text-3xl font-bold text-primary truncate"
						>
							{locationToEdit ? $t('adventures.edit_location') : $t('adventures.new_location')}
						</h1>
						<p class="text-sm text-base-content/80 truncate">
							{locationToEdit
								? $t('adventures.update_location_details')
								: $t('adventures.create_new_location')}
						</p>
					</div>
				</div>

				<ul
					class="timeline timeline-vertical timeline-compact hidden sm:flex sm:timeline-horizontal sm:timeline-normal"
				>
					{#each steps as step, index}
						<li>
							{#if index > 0}
								<hr class="bg-base-300" />
							{/if}
							<div class="timeline-middle">
								<svg
									xmlns="http://www.w3.org/2000/svg"
									viewBox="0 0 20 20"
									fill="currentColor"
									class="h-4 w-4 sm:h-5 sm:w-5 {step.selected
										? 'text-primary'
										: 'text-base-content/70'}"
								>
									<path
										fill-rule="evenodd"
										d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
										clip-rule="evenodd"
									/>
								</svg>
							</div>
							<button
								class="timeline-end timeline-box text-xs sm:text-sm px-2 py-1 sm:px-3 sm:py-2 {step.selected
									? 'bg-primary text-primary-content'
									: 'bg-base-200'} {step.requires_id && !location.id
									? 'opacity-50 cursor-not-allowed'
									: ''} {index === 0 && isEditMode
									? 'opacity-50 cursor-not-allowed'
									: 'hover:bg-primary/80 cursor-pointer'} transition-colors"
								onclick={() => handleStepSelect(index)}
								disabled={(step.requires_id && !location.id) || (index === 0 && isEditMode)}
							>
								<span class="hidden sm:inline">{step.name}</span>
								<span class="sm:hidden"
									>{step.name.substring(0, 8)}{step.name.length > 8 ? '...' : ''}</span
								>
							</button>
							{#if index < steps.length - 1}
								<hr class="bg-base-300" />
							{/if}
						</li>
					{/each}
				</ul>

				<button
					type="button"
					class="btn btn-ghost btn-square shrink-0"
					aria-label={$t('about.close')}
					title={$t('about.close')}
					onclick={requestClose}
				>
					<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							stroke-width="2"
							d="M6 18L18 6M6 6l12 12"
						/>
					</svg>
				</button>
			</div>

			<!-- Phones: one line with the current step, and a dot per step to jump to. -->
			<div class="mt-2 flex items-center justify-between gap-3 sm:hidden">
				<p class="min-w-0 truncate text-sm font-medium">
					{$t('adventures.step_n_of_total', {
						values: {
							n: selectedStepIndex + 1,
							total: steps.length,
							name: steps[selectedStepIndex]?.name
						}
					})}
				</p>
				<div class="flex shrink-0 items-center">
					{#each steps as step, index}
						{@const disabled = (step.requires_id && !location.id) || (index === 0 && isEditMode)}
						<button
							type="button"
							class="flex h-8 w-8 items-center justify-center disabled:cursor-not-allowed"
							aria-label="{step.name}: {$t(`adventures.step_state_${stepStates[index]}`)}"
							aria-current={stepStates[index] === 'current' ? 'step' : undefined}
							onclick={() => handleStepSelect(index)}
							{disabled}
						>
							<span
								class="block rounded-full {stepStates[index] === 'current'
									? 'h-3.5 w-3.5 bg-primary ring-2 ring-primary/30'
									: stepStates[index] === 'done'
										? 'h-3 w-3 bg-success'
										: 'h-3 w-3 border-2 border-base-content/40'} {disabled ? 'opacity-50' : ''}"
							></span>
						</button>
					{/each}
				</div>
			</div>
		</div>

		<div class="flex-1 min-h-0 overflow-hidden [&>*]:h-full [&>*]:min-h-0">
			{#if steps[0].selected && !isEditMode}
				<!-- Main Content -->
				<LocationQuickStart
					googleEnabled={googleMapsEnabled}
					collectionId={collection?.id || null}
					{collection}
					onOpenExisting={openExisting}
					itineraryDate={storedInitialVisitDate}
					itineraryLabel={itineraryDayLabel}
					basemapType={normalizeBasemapType(user?.map_style)}
					on:addDetails={(e) => {
						applyQuickStartPrefill(e.detail.prefill);
						setStep(1);
					}}
					on:manual={() => {
						setStep(1);
					}}
					on:quickAdded={(e) => {
						location = e.detail.location;
						pendingGooglePhotoUrls = [];
						didSave = true;
						dispatch('quickAddCreated', {
							location: e.detail.location,
							itineraryItem: e.detail.itineraryItem || null,
							itineraryDate: e.detail.itineraryDate || null
						});
						close();
					}}
					on:linked={(e) => linkedExisting(e.detail.location)}
					on:quickAddedEdit={(e) => {
						location = e.detail.location;
						pendingGooglePhotoUrls = [];
						didSave = true;
						setStep(1);
					}}
					on:quickAddedDone={(e) => {
						location = e.detail.location;
						pendingGooglePhotoUrls = [];
						didSave = true;
						close();
					}}
					on:cancel={() => close()}
				/>
			{/if}
			{#if keepDetails}
				<div class:hidden={!steps[1].selected}>
					<LocationDetails
						bind:this={details}
						currentUser={user}
						initialLocation={location}
						{collection}
						onOpenExisting={openExisting}
						bind:editingLocation={location}
						on:back={handleDetailsBack}
						on:linked={(e) => linkedExisting(e.detail.location)}
						on:save={async (e) => {
							location = {
								...location,
								...e.detail,
								tags: e.detail.tags || location.tags || [],
								images: e.detail.images || location.images || [],
								attachments: e.detail.attachments || location.attachments || [],
								trails: e.detail.trails || location.trails || [],
								visits: e.detail.visits || location.visits || []
							};

							// Mark that a save occurred so close() will notify parent
							didSave = true;

							if (location.id) {
								setStep(2);
							} else {
								// Stay on details if save failed (no ID returned)
								setStep(1);
							}
						}}
					/>
				</div>
			{/if}
			{#if steps[2].selected}
				<LocationMedia
					bind:images={location.images}
					bind:attachments={location.attachments}
					bind:trails={location.trails}
					bind:pendingGooglePhotoUrls
					itemName={location.name}
					userIsOwner={user?.uuid === location.user?.uuid}
					on:back={() => setStep(1)}
					itemId={location.id}
					on:next={() => setStep(3)}
					measurementSystem={user?.measurement_system || 'metric'}
					defaultDate={immichDefaultDate}
				/>
			{/if}
			{#if steps[3].selected}
				<LocationVisits
					bind:visits={location.visits}
					bind:trails={location.trails}
					objectId={location.id}
					ownerUuid={location.user?.uuid ?? user?.uuid ?? null}
					on:back={() => setStep(2)}
					on:close={requestClose}
					on:visitAdded={() => {
						didSave = true;
						void reread();
					}}
					on:visitRemoved={() => {
						didSave = true;
						void reread();
					}}
					on:photosChanged={() => void reread()}
					measurementSystem={user?.measurement_system || 'metric'}
					{collection}
				/>
			{/if}
		</div>

		{#if confirmingDiscard}
			<div
				class="absolute inset-0 z-50 flex items-center justify-center bg-base-300/70 p-4 backdrop-blur-xs"
			>
				<div
					class="card w-full max-w-sm bg-base-100 border border-base-300 shadow-2xl"
					role="alertdialog"
					aria-modal="true"
					aria-labelledby="discard-changes-title"
					aria-describedby="discard-changes-body"
				>
					<div class="card-body gap-3">
						<h2 id="discard-changes-title" class="card-title">
							{$t('adventures.discard_changes_title')}
						</h2>
						<p id="discard-changes-body" class="text-base-content/80">
							{$t('adventures.discard_changes_body')}
						</p>
						<div class="card-actions justify-end">
							<button
								bind:this={keepEditingButton}
								type="button"
								class="btn btn-ghost"
								onclick={keepEditing}
							>
								{$t('adventures.keep_editing')}
							</button>
							<button bind:this={discardButton} type="button" class="btn btn-error" onclick={close}>
								{$t('adventures.discard')}
							</button>
						</div>
					</div>
				</div>
			</div>
		{/if}
	</div>
</dialog>

<style>
	.location-modal-box {
		width: 100%;
		max-width: 100%;
		height: 100dvh;
		max-height: 100dvh;
	}

	@media (min-width: 768px) {
		.location-modal-box {
			width: min(96vw, 72rem);
			max-width: 72rem;
			height: min(90dvh, 56rem);
			max-height: 90dvh;
		}
	}
</style>
