<script lang="ts">
	import { apiErrorMessage } from '#lib/api/index.js';
	import { createEventDispatcher, onDestroy, onMount, untrack } from 'svelte';
	import FullMap from '#lib/components/map/FullMap.svelte';
	import type { Map as MapLibreMap } from 'maplibre-gl';
	import { Marker } from 'svelte-maplibre';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import CategoryDropdown from '../CategoryDropdown.svelte';
	import type { Category, DuplicateLocationMatch, PlaceSearchResult } from '#lib/types.js';
	import type { DuplicateTrip } from '#lib/location-duplicates.js';
	import {
		enrichPlace,
		exactAddress,
		fetchFormattedLocation,
		nameAtPoint,
		type FormattedLocationData,
		viewAround
	} from '#lib/map/places.js';
	import { currentPosition } from '#lib/map/currentPosition.js';
	import MapStep from './MapStep.svelte';
	import NearbyPhotos from './NearbyPhotos.svelte';
	import NoPhoto from './NoPhoto.svelte';
	import PhotoCredits from './PhotoCredits.svelte';
	import FoundPlaceMarkers from '../map/FoundPlaceMarkers.svelte';
	import PlaceSearchField from './PlaceSearchField.svelte';
	import { LocationDuplicateChecker } from '#lib/location-duplicate-checker.svelte.js';
	import DuplicateLocationPrompt from '#lib/components/locations/DuplicateLocationPrompt.svelte';

	import BedIcon from '~icons/mdi/bed';
	import SearchIcon from '~icons/mdi/magnify';
	import LocationIcon from '~icons/mdi/crosshairs-gps';
	import CheckIcon from '~icons/mdi/check';
	import PinIcon from '~icons/mdi/map-marker';
	import StarIcon from '~icons/mdi/star';
	import LightningIcon from '~icons/mdi/lightning-bolt';
	import PencilIcon from '~icons/mdi/pencil';

	type SelectedPlace = PlaceSearchResult;

	const dispatch = createEventDispatcher();

	interface Props {
		mode?: 'location' | 'lodging';
		collectionId?: string | null;
		/** The trip, to offer its already-saved duplicates. */
		collection?: DuplicateTrip | null;
		/** "Open existing" on the duplicate prompt; without it the prompt opens the drawer itself. */
		onOpenExisting?: (match: DuplicateLocationMatch) => void;
		itineraryDate?: string | null;
		itineraryLabel?: string | null;
		basemapType?: string;
		/** Where the map opens: around these points, e.g. the trip's other stops. */
		near?: [lng: number, lat: number][];
	}

	let {
		mode = 'location',
		collectionId = null,
		collection = null,
		onOpenExisting,
		itineraryDate = null,
		itineraryLabel = null,
		basemapType = 'default',
		near = []
	}: Props = $props();

	let searchQuery = $state('');
	let selectedLocation: SelectedPlace | null = $state(null);
	const startView = untrack(() => viewAround(near)) ?? {
		center: [-20, 30] as [number, number],
		zoom: 1.5
	};
	let mapCenter: [number, number] = $state(startView.center);
	let mapZoom = $state(startView.zoom);
	let isReverseGeocoding = $state(false);
	let isEnrichingDescription = $state(false);
	let isQuickAdding = $state(false);
	let quickAddedLocation: any = $state(null);
	let selectedMarker: { lng: number; lat: number } | null = $state(null);
	let locationData: FormattedLocationData | null = $state(null);
	let selectedQuickAddCategory: Category | null = $state(null);
	const duplicates = new LocationDuplicateChecker();

	function needsDescriptionEnrichment(place: SelectedPlace | null) {
		if (!place?.place_id) {
			return false;
		}

		const text = (place.description || '').trim();
		return text.length < 220;
	}

	/** Fills in what more is known about the selected place. */
	async function addDetails() {
		const place = selectedLocation;
		if (!place) return;
		isEnrichingDescription = true;
		const details = await enrichPlace(place);
		// Another one was picked meanwhile.
		if (selectedLocation?.id !== place.id) return;
		isEnrichingDescription = false;
		selectedLocation = {
			...details,
			// The area may have been found in the meantime.
			location: place.place_id ? details.location : selectedLocation.location
		};
	}

	// A place from the map: its details cost nothing, so they are shown right away.
	let mapDetails: Promise<void> | undefined;
	function showMapDetails() {
		const fromMap = selectedLocation?.osm_id && !selectedLocation.place_id;
		isEnrichingDescription = false;
		mapDetails = fromMap ? addDetails() : undefined;
	}

	// Only the latest pick may fill the card.
	let latest = 0;
	let searchField: PlaceSearchField | undefined = $state();
	let foundPlaces: PlaceSearchResult[] = $state.raw([]);

	async function selectSearchResult(place: SelectedPlace) {
		selectedLocation = place;
		locationData = null;
		selectedMarker = { lng: place.lng, lat: place.lat };
		mapCenter = [place.lng, place.lat];
		mapZoom = 14;
		searchQuery = place.name;
		showMapDetails();
		await lookUpArea(place.lat, place.lng);
	}

	async function handleMapClick(e: {
		detail: { lngLat: { lng: number; lat: number }; target: MapLibreMap };
	}) {
		// The results close, and the map stays where they had moved it.
		const { lng, lat } = e.detail.target.getCenter();
		mapCenter = [lng, lat];
		mapZoom = e.detail.target.getZoom();
		await selectPoint(e.detail.lngLat.lat, e.detail.lngLat.lng);
	}

	/** A point on the map: the place there, with its photos when they are known. */
	async function selectPoint(lat: number, lng: number) {
		const mine = ++latest;
		searchField?.close();
		selectedMarker = { lng, lat };
		isReverseGeocoding = true;
		const here = await fetchFormattedLocation(lat, lng);
		if (mine !== latest) return;
		isReverseGeocoding = false;
		locationData = here;
		const area = here?.display_name?.trim() ?? '';
		selectedLocation = {
			...(here?.place ?? { id: `manual-${lat}-${lng}`, types: [], photos: [] }),
			name: nameAtPoint(here, lat, lng),
			lat,
			lng,
			location:
				(mode === 'lodging' ? exactAddress(here?.address || here?.place?.location, area) : area) ||
				`${lat.toFixed(4)}, ${lng.toFixed(4)}`
		};
		searchQuery = selectedLocation.name;
		showMapDetails();
	}

	/** The area around a place that search found. */
	async function lookUpArea(lat: number, lng: number) {
		const mine = ++latest;
		isReverseGeocoding = false;
		const here = await fetchFormattedLocation(lat, lng);
		if (mine !== latest || !selectedLocation) return;
		locationData = here;
		const area = here?.display_name?.trim() ?? '';
		selectedLocation = {
			...selectedLocation,
			location:
				mode === 'lodging'
					? exactAddress(selectedLocation.location || here?.address, area)
					: area || selectedLocation.location
		};
	}

	async function ensureAdventureLogFormattedLocation() {
		if (!selectedLocation) {
			return;
		}

		if (locationData?.display_name?.trim()) {
			return;
		}

		await lookUpArea(selectedLocation.lat, selectedLocation.lng);
	}

	async function useCurrentLocation() {
		const here = await currentPosition();
		if (!here) return;
		mapCenter = [here.lng, here.lat];
		mapZoom = 14;
		await selectPoint(here.lat, here.lng);
	}

	function clearSelection() {
		latest++;
		isReverseGeocoding = false;
		isEnrichingDescription = false;
		mapDetails = undefined;
		selectedLocation = null;
		selectedMarker = null;
		locationData = null;
		searchQuery = '';
		duplicates.reset();
		quickAddedLocation = null;
		selectedQuickAddCategory = null;
		mapCenter = startView.center;
		mapZoom = startView.zoom;
	}

	function buildPrefillPayload() {
		if (!selectedLocation) {
			return null;
		}

		const formattedLocation =
			mode === 'lodging'
				? exactAddress(selectedLocation.location, locationData?.display_name)
				: locationData?.display_name?.trim() || selectedLocation.location?.trim() || '';

		return {
			name: selectedLocation.name,
			latitude: selectedLocation.lat,
			longitude: selectedLocation.lng,
			location: formattedLocation,
			type: selectedLocation.type,
			category: selectedLocation.category,
			city: locationData?.city,
			region: locationData?.region,
			country: locationData?.country,
			display_name: locationData?.display_name,
			location_name: locationData?.location_name,
			photos: selectedLocation.photos || [],
			description: selectedLocation.description || null,
			website: selectedLocation.website || null,
			phone_number: selectedLocation.phone_number || null,
			place_id: selectedLocation.place_id || null,
			osm_id: selectedLocation.osm_id || null,
			google_maps_url: selectedLocation.google_maps_url || null,
			types: selectedLocation.types || [],
			selected_category: selectedQuickAddCategory
		};
	}

	async function continueWithDetails() {
		const chosen = selectedLocation?.id;
		await mapDetails;
		await ensureAdventureLogFormattedLocation();

		if (selectedLocation?.place_id && needsDescriptionEnrichment(selectedLocation)) {
			await addDetails();
		}
		// Another one was picked meanwhile.
		if (selectedLocation?.id !== chosen) return;

		const prefill = buildPrefillPayload();
		if (prefill) {
			dispatch('addDetails', { prefill });
			return;
		}

		dispatch('manual');
	}

	async function quickAdd() {
		if (isQuickAdding) return;
		const chosen = selectedLocation?.id;
		isQuickAdding = true;
		try {
			await mapDetails;
			await ensureAdventureLogFormattedLocation();
			// Another one was picked meanwhile.
			if (selectedLocation?.id !== chosen) return;

			const prefill = buildPrefillPayload();
			if (!prefill) {
				addToast('warning', $t('adventures.pick_place_first'));
				return;
			}

			const payload: Record<string, any> = {
				name: prefill.name,
				type: prefill.type,
				location: prefill.location,
				latitude: prefill.latitude,
				longitude: prefill.longitude,
				place_id: prefill.place_id,
				osm_id: prefill.osm_id,
				description: prefill.description,
				website: prefill.website,
				phone_number: prefill.phone_number,
				google_maps_url: prefill.google_maps_url,
				types: prefill.types || [],
				photos: prefill.photos || [],
				collection: collectionId,
				itinerary_date: itineraryDate,
				is_public: false
			};

			if (supportsCategory && selectedQuickAddCategory?.name) {
				payload.category = {
					name: selectedQuickAddCategory.name,
					display_name: selectedQuickAddCategory.display_name,
					icon: selectedQuickAddCategory.icon || '🌍'
				};
			}

			const res = await fetch(quickAddEndpoint, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify(payload)
			});

			if (!res.ok) {
				const errorData = await res.json().catch(() => null);
				throw new Error(apiErrorMessage(errorData, `Failed to create ${itemLabel}`));
			}

			quickAddedLocation = await res.json();
			const itineraryItem = quickAddedLocation?.quick_add_itinerary_item || null;

			addToast(
				'success',
				`${itemLabel[0].toUpperCase()}${itemLabel.slice(1)} created successfully`
			);
			duplicates.reset();
			dispatch('quickAdded', {
				location: quickAddedLocation,
				prefill,
				itineraryItem,
				itineraryDate
			});
		} catch (error) {
			addToast('error', error instanceof Error ? error.message : `Failed to create ${itemLabel}`);
		} finally {
			isQuickAdding = false;
		}
	}

	$effect(() => {
		if (mode !== 'location' || !selectedLocation || quickAddedLocation) {
			duplicates.reset();
			return;
		}

		duplicates.schedule(
			{
				name: selectedLocation.name,
				latitude: selectedLocation.lat,
				longitude: selectedLocation.lng,
				location: locationData?.display_name || selectedLocation.location
			},
			120
		);
	});

	onMount(() => {
		// Dialog is opened via the `open` attribute (no showModal), so focus the search box manually.
		const focusTimer = setTimeout(() => {
			document.getElementById('quickstart-search-location')?.focus();
		}, 50);
		return () => {
			clearTimeout(focusTimer);
		};
	});

	onDestroy(() => duplicates.destroy());
	let supportsCategory = $derived(mode === 'location');
	let itemLabel = $derived(mode === 'lodging' ? 'lodging' : 'location');
	let quickAddEndpoint = $derived(
		mode === 'lodging' ? '/api/lodgings/quick-add/' : '/api/locations/quick-add/'
	);
</script>

<MapStep {itineraryDate} {itineraryLabel}>
	{#if quickAddedLocation}
		<div class="rounded-box border border-success/30 bg-success/10">
			<div class="p-4 space-y-4">
				<div class="flex items-center gap-3">
					<div class="p-2 bg-success/20 rounded-lg">
						<CheckIcon class="w-5 h-5 text-success" />
					</div>
					<div>
						<h4 class="font-semibold text-success">
							{mode === 'lodging' ? 'Lodging added' : 'Location added'}
						</h4>
						<p class="text-sm text-base-content/70">{quickAddedLocation.name}</p>
					</div>
				</div>
				<div class="flex flex-wrap gap-2">
					<button
						class="btn btn-primary flex-1"
						onclick={() => dispatch('quickAddedEdit', { location: quickAddedLocation })}
					>
						<PencilIcon class="w-4 h-4" />
						{$t('adventures.add_details') || 'Add Details'}
					</button>
					<button
						class="btn btn-outline flex-1"
						onclick={() => dispatch('quickAddedDone', { location: quickAddedLocation })}
					>
						{$t('adventures.done') || 'Done'}
					</button>
				</div>
			</div>
		</div>
	{/if}

	{#if selectedLocation && selectedMarker}
		<div>
			{#if selectedLocation.photos && selectedLocation.photos.length > 0}
				<img
					src={selectedLocation.photos[0]}
					alt=""
					class="h-32 w-full rounded-field object-cover sm:h-44"
				/>
				<PhotoCredits
					credits={[selectedLocation.photo_credits?.[selectedLocation.photos[0]]]}
					class="mt-1"
				/>
			{:else}
				<div class="h-32 w-full overflow-hidden rounded-field sm:h-44">
					<NoPhoto
						icon={mode === 'lodging' ? BedIcon : selectedQuickAddCategory?.icon || PinIcon}
						name={selectedLocation.name}
					/>
				</div>
			{/if}
			<h3 class="mt-3 text-lg font-bold wrap-anywhere">{selectedLocation.name}</h3>
			{#if selectedLocation.rating}
				<p class="mt-0.5 flex items-center gap-1 text-sm">
					<StarIcon class="h-4 w-4 text-warning" />
					{selectedLocation.rating}
					{#if selectedLocation.review_count}
						<span class="text-base-content/70">({selectedLocation.review_count})</span>
					{/if}
				</p>
			{/if}
			<p class="mt-2 flex items-start gap-2 text-sm text-base-content/70">
				<PinIcon class="mt-0.5 h-4 w-4 shrink-0 text-primary" />
				<span class="min-w-0 wrap-anywhere">{selectedLocation.location}</span>
			</p>
			{#if isReverseGeocoding || isEnrichingDescription}
				<p class="mt-2 flex items-center gap-2 text-xs text-base-content/70">
					<span class="loading loading-spinner loading-xs"></span>
					{$t('adventures.getting_location_details')}
				</p>
			{/if}
			<div class="mt-3">
				<NearbyPhotos
					lat={selectedLocation.lat}
					lng={selectedLocation.lng}
					photos={selectedLocation.photos ?? []}
					wait={isReverseGeocoding || isEnrichingDescription}
					onpick={(picked) => {
						if (selectedLocation) selectedLocation = { ...selectedLocation, ...picked };
					}}
				/>
			</div>
			<button type="button" class="btn btn-outline btn-sm mt-3" onclick={clearSelection}>
				<SearchIcon class="h-4 w-4" />
				{$t('place_search.choose_another')}
			</button>
		</div>

		{#if supportsCategory}
			<div>
				<label class="field-label" for="quick-add-category">{$t('adventures.category')}</label>
				<CategoryDropdown
					id="quick-add-category"
					bind:selected_category={selectedQuickAddCategory}
				/>
			</div>
		{/if}
	{:else}
		<div class="flex items-center gap-3">
			<div class="shrink-0 rounded-xl bg-primary/10 p-2.5 text-primary">
				{#if mode === 'lodging'}<BedIcon class="h-6 w-6" />{:else}<PinIcon class="h-6 w-6" />{/if}
			</div>
			<div class="min-w-0">
				<h3 class="text-lg font-bold">
					{mode === 'lodging'
						? $t('place_search.lodging_title')
						: $t('place_search.location_title')}
				</h3>
				<p class="text-sm text-base-content/70">{$t('place_search.hint')}</p>
			</div>
		</div>

		<PlaceSearchField
			bind:this={searchField}
			onfound={(places) => (foundPlaces = places)}
			id="quickstart-search-location"
			bind:value={searchQuery}
			label={$t('adventures.search_location')}
			placeholder={mode === 'lodging'
				? $t('place_search.lodging_placeholder')
				: $t('place_search.location_placeholder')}
			busy={isReverseGeocoding}
			onpick={selectSearchResult}
			onclear={clearSelection}
			{near}
		>
			{#snippet empty()}
				<button
					type="button"
					class="btn btn-ghost btn-sm mt-2 -ms-2 justify-start text-primary"
					onclick={useCurrentLocation}
				>
					<LocationIcon class="h-4 w-4" />
					{$t('adventures.use_current_location')}
				</button>
			{/snippet}
		</PlaceSearchField>
	{/if}

	{#snippet map()}
		<FullMap
			{basemapType}
			mapClass="h-full w-full min-h-72"
			center={foundPlaces.length ? undefined : mapCenter}
			zoom={foundPlaces.length ? undefined : mapZoom}
			on:mapClick={handleMapClick}
		>
			<FoundPlaceMarkers places={foundPlaces} onpick={(place) => searchField?.pick(place)} />
			{#if selectedMarker}
				<Marker
					lngLat={[selectedMarker.lng, selectedMarker.lat]}
					class="grid h-9 w-9 place-items-center rounded-full border-2 border-white bg-primary shadow-lg"
				>
					<PinIcon class="h-5 w-5 text-primary-content" />
				</Marker>
			{/if}
		</FullMap>
	{/snippet}

	{#snippet footer()}
		{#if mode === 'location' && !quickAddedLocation && duplicates.visible}
			<div class="basis-full!">
				<DuplicateLocationPrompt
					matches={duplicates.matches}
					checking={duplicates.checking}
					{collection}
					onDifferent={duplicates.ignoreCurrent}
					onLinked={(linked) => dispatch('linked', { location: linked })}
					{onOpenExisting}
				/>
			</div>
		{/if}
		<button class="btn btn-outline" onclick={() => dispatch('cancel')}>
			{$t('adventures.cancel') || 'Cancel'}
		</button>

		{#if selectedLocation && selectedMarker}
			<button class="btn btn-outline" onclick={continueWithDetails}>
				<PencilIcon class="h-4 w-4 max-sm:hidden" />
				{$t('adventures.add_details') || 'Add Details'}
			</button>
			<button class="btn btn-primary" onclick={quickAdd} disabled={isQuickAdding}>
				{#if isQuickAdding}
					<span class="loading loading-spinner loading-xs"></span>
					{$t('adventures.processing') || 'Processing'}...
				{:else}
					<LightningIcon class="h-4 w-4 max-sm:hidden" />
					Quick Add
				{/if}
			</button>
		{:else}
			<button class="btn btn-primary" onclick={continueWithDetails} disabled={isReverseGeocoding}>
				{#if isReverseGeocoding}
					<span class="loading loading-spinner loading-xs"></span>
					{$t('adventures.getting_location_details') || 'Getting details...'}
				{:else}
					{selectedMarker ? $t('adventures.continue') : $t('place_search.add_manually')}
				{/if}
			</button>
		{/if}
	{/snippet}
</MapStep>
