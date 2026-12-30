<script lang="ts">
	import { createEventDispatcher, onMount, untrack } from 'svelte';
	import type { Collection, DuplicateLocationMatch, Location, User } from '#lib/types.js';
	import { t } from 'svelte-i18n';
	import { normalizeBasemapType } from '#lib';
	import { createEmptyLocation } from '#lib/location-draft.js';
	import { extractPlacePhotoUrls, tripPoints } from '#lib/map/places.js';
	import { openLocationHref } from '#lib/location-drawer.svelte.js';
	import LocationQuickStart from './LocationQuickStart.svelte';
	import LocationDetails from './LocationDetails.svelte';
	import LocationTrails from './LocationTrails.svelte';
	import LocationVisits from './LocationVisits.svelte';
	import AppDialog from '../shared/AppDialog.svelte';
	import EditorSteps from '../shared/EditorSteps.svelte';
	import MediaStep from '../shared/MediaStep.svelte';
	import Tabs from '../shared/Tabs.svelte';
	import PinIcon from '~icons/mdi/map-marker';
	import FormIcon from '~icons/mdi/text-box-edit-outline';
	import ImageIcon from '~icons/mdi/image-multiple';
	import CalendarIcon from '~icons/mdi/calendar';

	const dispatch = createEventDispatcher();

	// Store the initial visit date internally so it persists even if parent clears it
	let storedInitialVisitDate: string | null = $state(null);

	let dialog: AppDialog | null = $state(null);
	let details: ReturnType<typeof LocationDetails> | null = $state(null);
	let visitsStep: ReturnType<typeof LocationVisits> | null = $state(null);
	let googleMapsEnabled = $state(false);
	let pendingPlacePhotoUrls: string[] = $state([]);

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
		initialStep?: 'visits' | 'media' | null;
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

	// A location that exists shows its parts as tabs. A new one goes through them as steps, past the
	// place when it came with one (the map, a recommendation).
	const isEditMode = untrack(() => Boolean(locationToEdit?.id));
	const editedName = untrack(() => locationToEdit?.name ?? '');
	const near = untrack(() => tripPoints(collection));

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

	type Step = 'place' | 'details' | 'media' | 'visits';
	let step: Step = $state(
		untrack(() => {
			if (isEditMode) return initialStep ?? 'details';
			return skipQuickStart || hasPrefilledCoordinates(locationToEdit) || initialLatLng
				? 'details'
				: 'place';
		})
	);

	// Details and Visits stay mounted, hidden, on the other steps: unsaved edits are there on coming
	// back and still count when closing. The place step starts the form over.
	let keepDetails = $state(untrack(() => step === 'details'));
	let keepVisits = $state(untrack(() => step === 'visits'));

	function setStep(next: Step) {
		if (next === 'details') keepDetails = true;
		else if (next === 'visits') keepVisits = true;
		else if (next === 'place') keepDetails = keepVisits = false;
		step = next;
	}

	const stepNames = $derived({
		place: $t('place_search.step'),
		details: $t('adventures.details'),
		media: $t('detail.photos_and_files'),
		visits: $t('adventures.visits')
	});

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
		pendingPlacePhotoUrls = extractPlacePhotoUrls(prefill.photos, prefill.images);
	}

	function initPendingPhotosFromPrefill(loc: Location | null) {
		if (!loc) return;
		const photos = extractPlacePhotoUrls(
			(loc as Location & { photos?: string[] }).photos,
			loc.images
		);
		if (photos.length > 0) {
			pendingPlacePhotoUrls = photos;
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
		if (!isEditMode && locationToEdit) {
			initPendingPhotosFromPrefill(locationToEdit);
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
		location.is_visited = full.is_visited;
	}

	// The last reread, so closing right after a save hands the parent the location as it is now.
	let rereading: Promise<void> | null = null;

	function visitsChanged() {
		didSave = true;
		rereading = reread();
	}

	// Tell the parent once, whichever way it closes.
	let closed = false;

	/** An existing location was added to the trip instead of creating a new one: the trip refreshes as it does after a create. */
	function linkedExisting(linked: Location) {
		location = linked;
		pendingPlacePhotoUrls = [];
		didSave = true;
		close();
	}

	// "Open existing" on the duplicate prompt: the drawer would open behind this dialog, so close
	// first (asking over unsaved edits) and open it once closed.
	let openAfterClose: string | null = null;

	function requestClose() {
		dialog?.requestClose();
	}

	function openExisting(match: DuplicateLocationMatch) {
		openAfterClose = `/locations/${match.id}`;
		requestClose();
	}

	// Photos save as they are added: they count too.
	const imageIds = (images: { id: string }[] = []) => images.map((image) => image.id).join();
	const openedImages = untrack(() => imageIds(locationToEdit?.images));

	function close() {
		if (closed) return;
		closed = true;
		// If a save occurred, notify the parent with appropriate event
		if (didSave || (isEditMode && imageIds(location.images) !== openedImages)) {
			if (locationToEdit) {
				dispatch('save', location);
			} else {
				dispatch('create', location);
			}
		}

		dispatch('close');
		if (openAfterClose) openLocationHref(openAfterClose);
	}
</script>

{#snippet tabs()}
	<Tabs
		tabs={[
			{ id: 'details', label: stepNames.details, icon: FormIcon },
			{
				id: 'media',
				label: stepNames.media,
				icon: ImageIcon,
				count: (location.images?.length ?? 0) + (location.attachments?.length ?? 0)
			},
			{
				id: 'visits',
				label: stepNames.visits,
				icon: CalendarIcon,
				count: location.visits?.length ?? 0
			}
		]}
		value={step}
		label={$t('adventures.edit_location')}
		onChange={(id) => setStep(id as Step)}
	/>
{/snippet}

{#snippet progress()}
	<EditorSteps
		steps={[
			// Once it is saved there is nothing left to find.
			{ id: 'place', label: stepNames.place, disabled: Boolean(location.id) },
			{ id: 'details', label: stepNames.details },
			{ id: 'media', label: stepNames.media, disabled: !location.id },
			{ id: 'visits', label: stepNames.visits, disabled: !location.id }
		]}
		value={step}
		onChange={(id) => setStep(id as Step)}
	/>
{/snippet}

<AppDialog
	bind:this={dialog}
	size="lg"
	steps
	icon={PinIcon}
	title={isEditMode ? $t('adventures.edit_location') : $t('adventures.new_location')}
	subtitle={isEditMode ? editedName : undefined}
	isDirty={() => Boolean(details?.isDirty() || visitsStep?.hasDraft())}
	onClose={close}
	onKeep={() => (openAfterClose = null)}
	toolbar={isEditMode ? tabs : progress}
>
	{#if step === 'place'}
		<LocationQuickStart
			googleEnabled={googleMapsEnabled}
			collectionId={collection?.id || null}
			{collection}
			onOpenExisting={openExisting}
			itineraryDate={storedInitialVisitDate}
			itineraryLabel={itineraryDayLabel}
			basemapType={normalizeBasemapType(user?.map_style)}
			{near}
			on:addDetails={(e) => {
				applyQuickStartPrefill(e.detail.prefill);
				setStep('details');
			}}
			on:manual={() => setStep('details')}
			on:quickAdded={(e) => {
				location = e.detail.location;
				pendingPlacePhotoUrls = [];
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
				pendingPlacePhotoUrls = [];
				didSave = true;
				setStep('details');
			}}
			on:quickAddedDone={(e) => {
				location = e.detail.location;
				pendingPlacePhotoUrls = [];
				didSave = true;
				close();
			}}
			on:cancel={requestClose}
		/>
	{/if}
	{#if keepDetails}
		<div class={step === 'details' ? 'flex min-h-0 flex-1 flex-col' : 'hidden'}>
			<LocationDetails
				bind:this={details}
				currentUser={user}
				initialLocation={location}
				{collection}
				isNew={!isEditMode}
				{near}
				onPhotosFound={(photos) => (pendingPlacePhotoUrls = extractPlacePhotoUrls(photos))}
				onOpenExisting={openExisting}
				on:back={() => (isEditMode || location.id ? requestClose() : setStep('place'))}
				on:linked={(e) => linkedExisting(e.detail.location)}
				on:save={(e) => {
					location = {
						...location,
						...e.detail,
						tags: e.detail.tags || location.tags || [],
						images: e.detail.images || location.images || [],
						attachments: e.detail.attachments || location.attachments || [],
						trails: e.detail.trails || location.trails || [],
						visits: e.detail.visits || location.visits || []
					};
					// So that close() tells the parent.
					didSave = true;
					// A visit being filled in on the other tab is not lost with it: that is asked about.
					if (isEditMode) requestClose();
					else setStep('media');
				}}
			/>
		</div>
	{/if}
	{#if step === 'media'}
		<MediaStep
			bind:images={location.images}
			bind:attachments={location.attachments}
			bind:pendingPlacePhotoUrls
			itemName={location.name}
			itemId={location.id}
			contentType="location"
			defaultDate={immichDefaultDate}
			showBack={!isEditMode}
			doneLabel={isEditMode ? $t('adventures.done') : $t('adventures.continue')}
			on:back={() => setStep('details')}
			on:close={() => (isEditMode ? requestClose() : setStep('visits'))}
		>
			<LocationTrails
				bind:trails={location.trails}
				locationId={location.id}
				userIsOwner={user?.uuid === location.user?.uuid}
				measurementSystem={user?.measurement_system || 'metric'}
			/>
		</MediaStep>
	{/if}
	{#if keepVisits}
		<div class={step === 'visits' ? 'flex min-h-0 flex-1 flex-col' : 'hidden'}>
			<LocationVisits
				bind:this={visitsStep}
				bind:visits={location.visits}
				bind:trails={location.trails}
				objectId={location.id}
				ownerUuid={location.user?.uuid ?? user?.uuid ?? null}
				showBack={!isEditMode}
				on:back={() => setStep('media')}
				on:close={async () => {
					await rereading;
					requestClose();
				}}
				on:visitAdded={visitsChanged}
				on:visitRemoved={visitsChanged}
				on:photosChanged={() => void reread()}
				measurementSystem={user?.measurement_system || 'metric'}
				{collection}
			/>
		</div>
	{/if}
</AppDialog>
