<script lang="ts">
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import { run } from 'svelte/legacy';

	import { DefaultMarker, Marker, GeoJSON, LineLayer, Popup } from 'svelte-maplibre';
	import type { Map as MapLibreMap } from 'maplibre-gl';
	import MapNearbyRadiusLayer from '#lib/components/map/MapNearbyRadiusLayer.svelte';
	import { onDestroy, onMount, tick, untrack } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import { browser } from '$app/env';
	import { t } from 'svelte-i18n';
	import type {
		Activity,
		Location,
		VisitedCity,
		VisitedRegion,
		Pin,
		MapSelection,
		MapSearchMode,
		PlaceSearchResult,
		Recommendation,
		Lodging
	} from '#lib/types.js';
	import { LocationDuplicateChecker } from '#lib/location-duplicate-checker.svelte.js';
	import { createEmptyLocation } from '#lib/location-draft.js';
	import type { ClusterOptions } from 'svelte-maplibre';
	import { afterNavigate, goto, pushState } from '$app/navigation';
	import { openLocationDrawer, openLocationHref } from '#lib/location-drawer.svelte.js';
	import {
		formatDistance,
		getActivityColor,
		getActivityLabel,
		normalizeBasemapType,
		osmTagToEmoji
	} from '#lib';
	import { withoutDrawnCopies } from '#lib/activity-tracks.js';
	import { page } from '$app/state';
	import { addToast } from '#lib/toasts.js';
	import { placeCategory } from '#lib/collections/place-category.svelte.js';
	import { bindMapViewportCenterSync, getMapViewportCenter } from '#lib/map/viewportCenter.js';
	import { safeMapResize } from '#lib/map/renderGuard.js';
	import {
		enrichPlace,
		fetchFormattedLocation,
		nameAtPoint,
		type FormattedLocationData,
		placeFromSearchParams,
		fetchRecommendations,
		nearbyRadiusOptions,
		placeToLocationPrefill,
		placeToQuickAddPayload,
		quickAddLocation,
		recommendationToLodgingPrefill,
		recommendationToLocationPrefill,
		recommendationToQuickAddPayload,
		searchArea,
		resolveQuickAddPayload
	} from '#lib/map/places.js';

	import MapIcon from '~icons/mdi/map';
	import Filter from '~icons/mdi/filter-variant';
	import Plus from '~icons/mdi/plus';
	import Clear from '~icons/mdi/close';
	import Eye from '~icons/mdi/eye';
	import PinIcon from '~icons/mdi/map-marker';
	import FlagIcon from '~icons/mdi/flag';
	import CityIcon from '~icons/mdi/city';
	import CameraIcon from '~icons/mdi/camera';
	import NewLocationModal from '#lib/components/locations/LocationModal.svelte';
	import LodgingModal from '#lib/components/lodging/LodgingModal.svelte';
	import FullMap from '#lib/components/map/FullMap.svelte';
	import FoundPlaceMarkers from '#lib/components/map/FoundPlaceMarkers.svelte';
	import MapSearchBar from '#lib/components/map/MapSearchBar.svelte';
	import {
		RECOMMENDATION_CATEGORIES,
		isLodgingRecommendation,
		type RecommendationCategory
	} from '#lib/recommendations/categories.js';
	import MapBottomSheet from '#lib/components/map/MapBottomSheet.svelte';
	import MapDetailPanel from '#lib/components/map/MapDetailPanel.svelte';
	import MapRecommendationsLayer from '#lib/components/map/MapRecommendationsLayer.svelte';
	import ImageMapPinPopup from '#lib/components/map/ImageMapPinPopup.svelte';
	import {
		fetchImageMapPins,
		imagePinPropsToSelection,
		mapImagePinSelectionToProps,
		type ImageMapPin,
		type ImagePinProperties
	} from '#lib/map/imagePins.js';
	import MapFloatingControls from '#lib/components/map/MapFloatingControls.svelte';
	import CollectionPicker from '#lib/components/collections/CollectionPicker.svelte';
	import CategoryFilterDropdown from '#lib/components/CategoryFilterDropdown.svelte';
	import Compass from '~icons/mdi/compass';
	import ListIcon from '~icons/mdi/format-list-bulleted';
	import Tag from '~icons/mdi/tag';
	import ChevronLeft from '~icons/mdi/chevron-left';
	import ChevronRight from '~icons/mdi/chevron-right';

	interface Props {
		data: any;
		initialLatLng?: { lat: number; lng: number } | null;
	}

	let { data, initialLatLng = $bindable(null) }: Props = $props();

	let createModalOpen = $state(false);
	let lodgingModalOpen = $state(false);
	let showRegions = $state(false);
	let showActivities = $state(false);
	let showImagePins = $state(false);
	let showCities = $state(false);
	let sidebarOpen = $state(false);
	let filtersButton: HTMLButtonElement | undefined = $state();
	let closeFilters: HTMLButtonElement | undefined = $state();
	// Over the map on a phone: focus goes in, and back to its button when it closes.
	$effect(() => {
		if (!sidebarOpen) return;
		void tick().then(() => closeFilters?.focus());
		return () => filtersButton?.focus();
	});
	let sidebarCollapsed = $state(false);
	// Below 1024 px details and nearby results are a sheet under the map, not the side panel.
	const narrowScreen = new MediaQuery('(width < 64rem)', false);
	let narrow = $derived(narrowScreen.current);

	let basemapType: string = $state(normalizeBasemapType(undefined));
	$effect.pre(() => {
		basemapType = normalizeBasemapType(data.user?.map_style);
	});

	const MAP_VIEW_STORAGE_KEY = 'adventurelog.map.view';

	function viewFromSearchParams(
		params: Pick<URLSearchParams, 'get'>
	): { center: [number, number]; zoom: number } | null {
		const lat = params.get('lat');
		const lng = params.get('lng');
		const zoom = params.get('zoom');
		if (!lat || !lng || zoom === null) return null;
		const parsedLat = parseFloat(lat);
		const parsedLng = parseFloat(lng);
		const parsedZoom = parseFloat(zoom);
		if (
			!Number.isFinite(parsedLat) ||
			!Number.isFinite(parsedLng) ||
			!Number.isFinite(parsedZoom)
		) {
			return null;
		}
		return { center: [parsedLng, parsedLat], zoom: parsedZoom };
	}

	function readStoredMapView(): { center: [number, number]; zoom: number } | null {
		if (typeof window === 'undefined') return null;
		try {
			const storedValue = window.localStorage.getItem(MAP_VIEW_STORAGE_KEY);
			if (!storedValue) return null;
			const parsed = JSON.parse(storedValue) as { center?: [number, number]; zoom?: number };
			if (
				!Array.isArray(parsed.center) ||
				parsed.center.length < 2 ||
				typeof parsed.zoom !== 'number'
			) {
				return null;
			}
			return { center: [parsed.center[0], parsed.center[1]], zoom: parsed.zoom };
		} catch {
			return null;
		}
	}

	function getInitialMapView(): { center: [number, number]; zoom: number } | null {
		if (!browser) return null;
		return viewFromSearchParams(page.url.searchParams) ?? readStoredMapView();
	}

	const initialView = getInitialMapView();
	let mapZoom: number = $state(initialView?.zoom ?? 2);
	let mapCenter: [number, number] = $state(initialView?.center ?? [0, 0]);
	/** When true, center/zoom props drive FullMap. Disabled after load so pan/zoom is not fought by easeTo. */
	let syncViewportFromProps = $state(true);
	let mapInstance: MapLibreMap | undefined = $state(undefined);
	/** The part of the map no panel, sheet or toolbar covers. */
	let freeAreaEl: HTMLElement | null = $state(null);
	let toolbarHeight = $state(0);
	let mapPageEl: HTMLElement | null = $state(null);
	let updateUrlTimeout: NodeJS.Timeout | null = null;

	let visitedRegions: VisitedRegion[] = $derived(data.props.visitedRegions ?? []);
	let visitedCities: VisitedCity[] = $state([]);
	let pins: Pin[] = $state<Pin[]>([]);
	$effect.pre(() => {
		pins = data.props.pins;
	});
	let activities: Activity[] = $state([]);
	// The sport types on the map, for the legend.
	let trackSportTypes = $derived([
		...new Set(activities.filter((a) => a.geojson).map((a) => a.sport_type))
	]);

	// Where a track's popup leads: its visit on the place's page, else the trip's plan or Ideas.
	function trackHref(activity: Activity): string | null {
		if (activity.visit_location) {
			const visit = activity.visit ? `#visit-${activity.visit}` : '';
			return `/locations/${activity.visit_location}${visit}`;
		}
		if (activity.day_collection) return `/collections/${activity.day_collection}?view=plan`;
		if (activity.collection) return `/collections/${activity.collection}`;
		return null;
	}
	let imageMapPins: ImageMapPin[] = $state([]);
	let imagePinsLoaded = $state(false);
	let imagePinsLoading = false;
	let filteredPins = $state<Pin[]>([]);

	let showVisited = $state(true);
	let showPlanned = $state(true);
	let typeString = $state('');
	let searchMode = $state<MapSearchMode>('my');
	let searchQuery = $state('');
	let selected = $state<MapSelection | null>(null);
	let selectedPlace: PlaceSearchResult | null = $state(null);
	let foundPlaces: PlaceSearchResult[] = $state.raw([]);
	let searchBar: MapSearchBar | undefined = $state();
	let recommendations: Recommendation[] = $state([]);
	// Nearby results saved this session; the list stays so the next one is a click away.
	let addedRecIds = $state(new Set<string>());
	let recCategory = $state<RecommendationCategory>('attractions');
	let recRadius = $state(5000);
	let recLoading = $state(false);
	let recError: string | null = $state(null);
	let showSearchThisArea = $state(false);
	/** On phones: whether the nearby results are open under the map. */
	let resultsOpen = $state(false);
	let hoveredRecId = $state<string | null>(null);

	function recEmoji(rec: Recommendation): string {
		const raw = rec.primary_type || rec.types?.[0] || '';
		if (!raw) return '📍';
		return osmTagToEmoji(raw.trim().toLowerCase().replace(/-/g, '_').replace(/\s+/g, '_'));
	}

	let lastRecSearchCenter: [number, number] | null = null;
	let viewportCenter: { lng: number; lat: number } = $state({ lng: 0, lat: 0 });
	let unbindViewportCenter: (() => void) | null = null;

	let newMarker: { lngLat: { lng: number; lat: number } } | null = $state(null);
	let newLongitude: number | null = $state(null);
	let newLatitude: number | null = $state(null);

	let locationCache: Map<string, Location> = new Map();
	let locationRequests: Map<string, Promise<Location | null>> = new Map();
	let previewLocation: Location | null = $state(null);
	let previewLoading = $state(false);
	let previewError: string | null = $state(null);
	let previewRequestSeq = 0;

	let isQuickAdding = $state(false);
	let pickerFor: { id: string; name: string } | null = $state(null);
	const duplicates = new LocationDuplicateChecker();
	let locationBeingUpdated = $state(createEmptyLocation());
	let modalLocationPrefill: Location | null = $state(null);
	let modalLodgingPrefill: Lodging | null = $state(null);
	let modalSkipQuickStart = $state(false);

	const PIN_SOURCE_ID = 'map-pins';
	const pinClusterOptions: ClusterOptions = { radius: 300, maxZoom: 8, minPoints: 2 };

	type VisitStatus = 'visited' | 'planned';
	type ClusteredPinKind = 'location' | 'region' | 'city' | 'image';

	type PinFeatureProperties = {
		id: string;
		name: string;
		kind: ClusteredPinKind;
		visitStatus: VisitStatus;
		categoryIcon?: string;
		categoryName?: string;
		subtitle?: string;
		href?: string;
		imageUrl?: string;
		imageId?: string;
		parentType?: string;
		parentId?: string;
		isPrimary?: boolean;
		source?: ImagePinProperties['source'];
	};

	type ClusteredMapPin = PinFeatureProperties & {
		latitude: number;
		longitude: number;
	};

	function parseCoordinate(value: number | string | null | undefined): number | null {
		if (value === null || value === undefined) return null;
		const numeric = typeof value === 'number' ? value : Number(value);
		return Number.isFinite(numeric) ? numeric : null;
	}

	let mappableVisitedRegions = $derived(
		visitedRegions.flatMap((region) => {
			const lat = parseCoordinate(region.latitude);
			const lon = parseCoordinate(region.longitude);
			if (lat === null || lon === null || (lat === 0 && lon === 0)) return [];
			return [{ ...region, latitude: lat, longitude: lon }];
		})
	);
	let mappableVisitedCities = $derived(
		visitedCities.flatMap((city) => {
			const lat = parseCoordinate(city.latitude);
			const lon = parseCoordinate(city.longitude);
			if (lat === null || lon === null || (lat === 0 && lon === 0)) return [];
			return [{ ...city, latitude: lat, longitude: lon }];
		})
	);

	let clusteredMapPins = $derived.by((): ClusteredMapPin[] => {
		const items: ClusteredMapPin[] = [];
		for (const pin of filteredPins) {
			const lat = parseCoordinate(pin.latitude);
			const lon = parseCoordinate(pin.longitude);
			if (lat === null || lon === null) continue;
			items.push({
				id: pin.id,
				name: pin.name,
				latitude: lat,
				longitude: lon,
				kind: 'location',
				visitStatus: pin.is_visited ? 'visited' : 'planned',
				categoryIcon: pin.category?.icon || '📍',
				categoryName: pin.category?.display_name || pin.category?.name || ''
			});
		}
		if (showRegions) {
			for (const region of mappableVisitedRegions) {
				const regionId = String(region.region);
				items.push({
					id: `region:${region.id}`,
					name: region.name,
					latitude: region.latitude,
					longitude: region.longitude,
					kind: 'region',
					visitStatus: 'visited',
					categoryName: $t('profile.visited_regions'),
					subtitle: regionId,
					href: regionWorldtravelHref(regionId)
				});
			}
		}
		if (showCities) {
			for (const city of mappableVisitedCities) {
				const cityId = String(city.city);
				items.push({
					id: `city:${city.id}`,
					name: city.name,
					latitude: city.latitude,
					longitude: city.longitude,
					kind: 'city',
					visitStatus: 'visited',
					categoryName: $t('map.show_visited_cities'),
					subtitle: cityId,
					href: cityWorldtravelHref(cityId)
				});
			}
		}
		if (showImagePins) {
			for (const pin of imageMapPins) {
				const lat = parseCoordinate(pin.latitude);
				const lon = parseCoordinate(pin.longitude);
				if (lat === null || lon === null) continue;
				items.push({
					id: `image:${pin.id}`,
					name: pin.parent_name || $t('images.map_pin_title'),
					latitude: lat,
					longitude: lon,
					kind: 'image',
					visitStatus: 'visited',
					categoryName: $t('map.photos'),
					imageUrl: pin.image,
					imageId: pin.id,
					parentType: pin.parent_type,
					parentId: pin.parent_id,
					isPrimary: pin.is_primary,
					source: pin.source
				});
			}
		}
		return items;
	});

	function countryCodeFromGeoId(id: string): string {
		return id.split('-')[0] ?? '';
	}

	function regionWorldtravelHref(regionId: string): string {
		const countryCode = countryCodeFromGeoId(regionId);
		if (!countryCode || !regionId) return '/worldtravel';
		return `/worldtravel/${countryCode}/${regionId}`;
	}

	function cityWorldtravelHref(cityId: string): string {
		const parts = cityId.split('-');
		const countryCode = parts[0] ?? '';
		const regionId = parts.length >= 2 ? parts.slice(0, -1).join('-') : cityId;
		if (!countryCode || !regionId) return '/worldtravel';
		return `/worldtravel/${countryCode}/${regionId}`;
	}

	function pinToFeature(item: ClusteredMapPin) {
		return {
			type: 'Feature' as const,
			geometry: {
				type: 'Point' as const,
				coordinates: [item.longitude, item.latitude] as [number, number]
			},
			properties: {
				id: item.id,
				name: item.name,
				kind: item.kind,
				visitStatus: item.visitStatus,
				categoryIcon: item.categoryIcon,
				categoryName: item.categoryName,
				subtitle: item.subtitle,
				href: item.href,
				imageUrl: item.imageUrl,
				imageId: item.imageId,
				parentType: item.parentType,
				parentId: item.parentId,
				isPrimary: item.isPrimary,
				source: item.source
			}
		};
	}

	function pinToFeatureUnknown(item: unknown) {
		return pinToFeature(item as ClusteredMapPin);
	}

	function getMarkerProps(feature: unknown) {
		const f = feature as { properties?: PinFeatureProperties } | null;
		return f?.properties ?? null;
	}

	function getMarkerId(markerProps: Record<string, unknown> | null): string | null {
		if (!markerProps || markerProps.id == null) return null;
		return String(markerProps.id);
	}

	function clusteredPinKind(props: { kind?: unknown } | null): ClusteredPinKind {
		if (props?.kind === 'region' || props?.kind === 'city' || props?.kind === 'image') {
			return props.kind;
		}
		return 'location';
	}

	function clusteredToImagePinProps(
		props: PinFeatureProperties | Record<string, unknown> | null
	): ImagePinProperties | null {
		if (!props || clusteredPinKind(props) !== 'image') return null;
		const imageId =
			props.imageId != null ? String(props.imageId) : String(props.id ?? '').replace(/^image:/, '');
		if (!imageId) return null;
		return {
			imageId,
			imageUrl: String(props.imageUrl ?? ''),
			source: (props.source as ImagePinProperties['source']) ?? 'upload',
			isPrimary: Boolean(props.isPrimary),
			parentType: String(props.parentType ?? 'location'),
			parentId: String(props.parentId ?? ''),
			parentName: String(props.name ?? '')
		};
	}

	function getVisitStatusClass(status: VisitStatus): string {
		switch (status) {
			case 'visited':
				return 'bg-gradient-to-br from-emerald-400 to-emerald-600';
			case 'planned':
				return 'bg-gradient-to-br from-blue-400 to-blue-600';
			default:
				return 'bg-gray-200';
		}
	}

	function markerClassResolver(
		props: { visitStatus?: string; kind?: string } | null,
		isSelected: boolean
	): string {
		const kind = clusteredPinKind(props);
		const fill =
			kind === 'region'
				? 'bg-gradient-to-br from-teal-400 to-teal-600'
				: kind === 'city'
					? 'bg-gradient-to-br from-amber-400 to-amber-600'
					: kind === 'image'
						? 'bg-gradient-to-br from-rose-400 to-rose-600'
						: getVisitStatusClass((props?.visitStatus as VisitStatus) || 'planned');
		if (isSelected) return 'ring-2 ring-primary ring-offset-2 ' + fill;
		return fill;
	}

	function markerLabelResolver(props: { categoryIcon?: string } | null): string {
		return props?.categoryIcon || '📍';
	}

	function getVisitStatusLabel(status: unknown): string {
		return status === 'visited' ? $t('adventures.visited') : $t('adventures.planned');
	}

	async function ensureImageMapPinsLoaded() {
		if (!browser || imagePinsLoaded || imagePinsLoading) return;
		imagePinsLoading = true;
		try {
			imageMapPins = await fetchImageMapPins();
			imagePinsLoaded = true;
		} catch (error) {
			console.error('Failed to load image map pins:', error);
		} finally {
			imagePinsLoading = false;
		}
	}

	let activitiesRequested = false;
	async function ensureActivitiesLoaded() {
		if (!browser || activitiesRequested) return;
		activitiesRequested = true;
		try {
			await fetchAllActivities();
		} catch (error) {
			console.error('Failed to load activity tracks:', error);
			activitiesRequested = false;
		}
	}

	async function fetchAllActivities() {
		// Each comes with its whole track, so they are read, and drawn, a part at a time.
		const limit = 100;
		let all: typeof activities = [];
		for (let offset = 0; ; offset += limit) {
			const response = await fetch(`/api/activities?limit=${limit}&offset=${offset}`);
			if (!response.ok) throw new Error(response.statusText);
			const rows = await response.json();
			all = [...all, ...rows];
			// A day activity logged onto a visit comes with its copy: draw the track once.
			activities = withoutDrawnCopies(all);
			if (rows.length < limit) return;
		}
	}

	async function fetchVisitedCities() {
		const response = await fetch('/api/visited-cities/');
		visitedCities = await response.json();
	}

	async function fetchLocationDetails(locationId: string): Promise<Location | null> {
		if (locationCache.has(locationId)) {
			return locationCache.get(locationId)!;
		}
		const existing = locationRequests.get(locationId);
		if (existing) return existing;

		const request = (async () => {
			try {
				const response = await fetch(`/api/locations/${locationId}`);
				if (!response.ok) throw new Error(response.statusText);
				const location: Location = await response.json();
				locationCache.set(locationId, location);
				return location;
			} catch (error) {
				console.error('Error fetching location details:', error);
				return null;
			} finally {
				locationRequests.delete(locationId);
			}
		})();

		locationRequests.set(locationId, request);
		return request;
	}

	function revealDetails() {
		newMarker = null;
		sidebarOpen = false;
		if (!narrow) sidebarCollapsed = false;
	}

	async function loadPreviewForPin(pinId: string) {
		selected = { kind: 'pin', pinId };
		selectedPlace = null;
		revealDetails();

		const cached = locationCache.get(pinId) ?? null;
		previewLocation = cached;
		previewError = null;
		if (cached) {
			previewLoading = false;
			return;
		}

		const seq = ++previewRequestSeq;
		previewLoading = true;
		const location = await fetchLocationDetails(pinId);
		if (seq !== previewRequestSeq || selected?.kind !== 'pin' || selected.pinId !== pinId) return;
		previewLoading = false;
		if (!location) {
			previewError = $t('map.search_error');
			return;
		}
		previewLocation = location;
	}

	// The pins load again after a drawer save: drop what was cached and show the saved values.
	let knownPins: Pin[] = [];
	$effect(() => {
		const loadedPins: Pin[] = data.props.pins;
		untrack(() => {
			const previousPins = knownPins;
			knownPins = loadedPins;
			locationCache.clear();
			if (selected?.kind !== 'pin') return;
			const pinId = selected.pinId;
			// Deleted from the drawer. One opened from its photo may never have had a pin.
			const isPin = (pin: Pin) => pin.id === pinId;
			if (previousPins.some(isPin) && !loadedPins.some(isPin)) return clearSelection();
			void fetchLocationDetails(pinId).then((location) => {
				if (location && selected?.kind === 'pin' && selected.pinId === pinId) {
					previewLocation = location;
				}
			});
		});
	});

	function clearSelection() {
		selected = null;
		selectedPlace = null;
		previewLocation = null;
		previewError = null;
		previewLoading = false;
	}

	function handlePinClick(pinId: string, setActive: (v: boolean) => void) {
		setActive(true);
		loadPreviewForPin(pinId);
		void keepPinInView(pinId);
	}

	function handleClusteredPinClick(
		props: PinFeatureProperties | Record<string, unknown> | null,
		setActive: (v: boolean) => void
	) {
		if (!props || props.id == null) return;
		const kind = clusteredPinKind(props);
		if (kind === 'region' || kind === 'city') {
			setActive(true);
			if (typeof props.href === 'string' && props.href) goto(props.href);
			return;
		}
		if (kind === 'image') {
			setActive(true);
			const imageProps = clusteredToImagePinProps(props);
			if (imageProps) selectImagePin(imageProps);
			void keepPinInView(String(props.id));
			return;
		}
		handlePinClick(String(props.id), setActive);
	}

	function selectImagePin(imageProps: ImagePinProperties) {
		if (imageProps.parentType === 'location' && imageProps.parentId) {
			loadPreviewForPin(imageProps.parentId);
			return;
		}

		selected = imagePinPropsToSelection(imageProps);
		selectedPlace = null;
		previewLocation = null;
		previewError = null;
		previewLoading = false;
		revealDetails();
	}

	function handleViewImageParent(event: CustomEvent<{ href: string }>) {
		if (!openLocationHref(event.detail.href)) goto(event.detail.href);
	}

	function attachViewportCenterSync() {
		if (!mapInstance) return;
		unbindViewportCenter?.();
		unbindViewportCenter = bindMapViewportCenterSync(
			mapInstance,
			(center) => {
				viewportCenter = center;
			},
			freeAreaEl
		);
	}

	function refreshMapLayout() {
		safeMapResize(mapInstance);
	}

	function handleMapLoad() {
		const intended = getInitialMapView() ?? { center: mapCenter, zoom: mapZoom };
		mapCenter = intended.center;
		mapZoom = intended.zoom;
		if (mapInstance && syncViewportFromProps) {
			mapInstance.jumpTo({ center: intended.center, zoom: intended.zoom });
		}
		syncViewportFromProps = false;
		attachViewportCenterSync();
		queueMicrotask(refreshMapLayout);
	}

	/** Where the uncovered part of the map is, in the map's own pixels. */
	function freeArea() {
		const map = mapInstance?.getContainer().getBoundingClientRect();
		const free = freeAreaEl?.getBoundingClientRect();
		if (!map || !free) return null;
		const [left, top] = [free.left - map.left, free.top - map.top];
		return {
			left,
			top,
			right: left + free.width,
			bottom: top + free.height,
			/** From the middle of the map to the middle of its uncovered part. */
			offset: [left + (free.width - map.width) / 2, top + (free.height - map.height) / 2] as [
				number,
				number
			]
		};
	}

	/** A pin the details would cover moves to the middle of what is left of the map. */
	async function keepPinInView(pinId: string) {
		const pin = clusteredMapPins.find((item) => item.id === pinId);
		await tick();
		const free = freeArea();
		if (!pin || !mapInstance || !free) return;
		const at = mapInstance.project([pin.longitude, pin.latitude]);
		const EDGE_PX = 32;
		if (
			at.x > free.left + EDGE_PX &&
			at.x < free.right - EDGE_PX &&
			at.y > free.top + EDGE_PX &&
			at.y < free.bottom - EDGE_PX
		)
			return;
		mapInstance.easeTo({
			center: [pin.longitude, pin.latitude],
			offset: free.offset,
			duration: 400
		});
	}

	function flyTo(lat: number, lng: number, zoom = 14) {
		if (mapInstance) {
			// The details open in the same moment: aim for what they leave free.
			void tick().then(() =>
				mapInstance?.easeTo({
					center: [lng, lat],
					zoom,
					offset: freeArea()?.offset ?? [0, 0],
					duration: 600
				})
			);
			return;
		}
		mapCenter = [lng, lat];
		mapZoom = zoom;
		syncViewportFromProps = true;
	}

	async function handleSelectPin(event: CustomEvent<{ pinId: string }>) {
		const pin = pins.find((p) => p.id === event.detail.pinId);
		if (pin) {
			const lat = parseCoordinate(pin.latitude);
			const lng = parseCoordinate(pin.longitude);
			if (lat !== null && lng !== null) flyTo(lat, lng);
		}
		await loadPreviewForPin(event.detail.pinId);
	}

	async function selectRandomLocation() {
		if (randomEligiblePins.length === 0) {
			addToast('info', $t('map.no_locations_to_explore'));
			return;
		}
		const pin = randomEligiblePins[Math.floor(Math.random() * randomEligiblePins.length)];
		const lat = parseCoordinate(pin.latitude);
		const lng = parseCoordinate(pin.longitude);
		if (lat === null || lng === null) return;
		sidebarOpen = false;
		flyTo(lat, lng);
		await loadPreviewForPin(pin.id);
	}

	async function handleSelectPlace(event: CustomEvent<{ place: PlaceSearchResult }>) {
		await selectPlace(event.detail.place);
	}

	let lookingUp = $state(false);

	async function selectPlace(place: PlaceSearchResult) {
		selectedPlace = place;
		selected = { kind: 'place', place };
		revealDetails();
		flyTo(place.lat, place.lng);
		lookingUp = true;
		const enriched = await enrichPlace(place);
		// Another one was picked meanwhile.
		if (selected?.kind !== 'place' || selected.place.id !== place.id) return;
		lookingUp = false;
		selectedPlace = enriched;
		selected = { kind: 'place', place: enriched };
	}

	function selectRecommendation(item: Recommendation) {
		selected = { kind: 'recommendation', item };
		revealDetails();
		flyTo(item.latitude, item.longitude, 15);
	}

	function pickPhotos(picked: Pick<Recommendation, 'photos' | 'photo_credits'>) {
		if (selected?.kind === 'place') {
			selected = { kind: 'place', place: { ...selected.place, ...picked } };
		} else if (selected?.kind === 'recommendation') {
			selected = { kind: 'recommendation', item: { ...selected.item, ...picked } };
		}
	}

	function handleSelectRecommendation(event: CustomEvent<{ item: Recommendation }>) {
		selectRecommendation(event.detail.item);
	}

	function handleViewFull(event: CustomEvent<{ pinId: string }>) {
		openLocationDrawer(event.detail.pinId);
	}

	function backToControls() {
		clearSelection();
	}

	// The map moves to the results. Typing on still looks where the person was, until it moves elsewhere.
	let searchedArea: { at: ReturnType<typeof searchArea> } | null = null;
	$effect(() => {
		const map = mapInstance;
		const moved = (event: object) => {
			if (!('showsResults' in event)) searchedArea = null;
		};
		map?.on('movestart', moved);
		return () => map?.off('movestart', moved);
	});

	function shownArea() {
		if (!mapInstance) return null;
		const { lat, lng } = getMapViewportCenter(mapInstance, freeAreaEl);
		searchedArea ??= { at: searchArea({ center: [lng, lat], zoom: mapInstance.getZoom() }) };
		return searchedArea.at;
	}

	async function searchThisArea() {
		if (!mapInstance) return;
		const { lat, lng } = getMapViewportCenter(mapInstance, freeAreaEl);
		if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;

		recLoading = true;
		recError = null;
		showSearchThisArea = false;
		lastRecSearchCenter = [lng, lat];

		try {
			const data = await fetchRecommendations({
				lat,
				lon: lng,
				radius: recRadius,
				category: recCategory
			});
			recommendations = data.results || [];
			resultsOpen = recommendations.length > 0;
			if (narrow && resultsOpen) {
				// The list covers the lower part: move what was searched into what is left.
				await tick();
				mapInstance?.easeTo({
					center: [lng, lat],
					offset: freeArea()?.offset ?? [0, 0],
					duration: 400
				});
			}
			if (recommendations.length === 0) {
				recError = $t('map.recommendations_empty');
			}
		} catch (err) {
			recommendations = [];
			recError = err instanceof Error ? err.message : $t('map.recommendations_error');
		} finally {
			recLoading = false;
		}
	}

	function handleMapMove(e: CustomEvent<{ center: { lng: number; lat: number }; zoom: number }>) {
		const { zoom, center: mapMiddle } = e.detail;
		const center = mapInstance ? getMapViewportCenter(mapInstance, freeAreaEl) : e.detail.center;
		viewportCenter = { lng: center.lng, lat: center.lat };
		// Do not update mapCenter/mapZoom here — that re-triggers FullMap easeTo and locks the map.
		persistMapView(mapMiddle.lat, mapMiddle.lng, zoom);
		updateUrlParams(mapMiddle.lat, mapMiddle.lng, zoom);

		if (searchMode === 'nearby') {
			const prev = lastRecSearchCenter;
			if (!prev) {
				showSearchThisArea = true;
			} else {
				const moved =
					Math.abs(prev[0] - center.lng) > 0.002 || Math.abs(prev[1] - center.lat) > 0.002;
				showSearchThisArea = moved || recommendations.length === 0;
			}
		}
	}

	function addMarker(e: CustomEvent<{ lngLat: { lng: number; lat: number } }>) {
		if (narrow && selected) return clearSelection();
		if (selected?.kind === 'place' || selected?.kind === 'recommendation') return;
		newMarker = { lngLat: e.detail.lngLat };
		lookUpMarker(e.detail.lngLat);
		newLongitude = e.detail.lngLat.lng;
		newLatitude = e.detail.lngLat.lat;
	}

	let markerInfo: FormattedLocationData | null = $state(null);
	let markerLooking = $state(false);
	let markerTimer: ReturnType<typeof setTimeout> | undefined;

	/** What is at the clicked point. It waits a moment, so clicking around does not look up each one. */
	function lookUpMarker({ lat, lng }: { lat: number; lng: number }) {
		clearTimeout(markerTimer);
		markerInfo = null;
		markerLooking = true;
		const marker = newMarker;
		markerTimer = setTimeout(async () => {
			const found = await fetchFormattedLocation(lat, lng);
			if (newMarker !== marker) return;
			markerInfo = found;
			markerLooking = false;
		}, 600);
	}

	function newAdventure() {
		initialLatLng = { lat: newLatitude!, lng: newLongitude! };
		modalLocationPrefill = markerInfo
			? locationDraft(
					placeToLocationPrefill({
						...(markerInfo.place ?? { id: '' }),
						name: nameAtPoint(markerInfo, newLatitude!, newLongitude!),
						location: markerInfo.display_name ?? '',
						lat: newLatitude!,
						lng: newLongitude!
					})
				)
			: null;
		modalSkipQuickStart = Boolean(initialLatLng);
		createModalOpen = true;
	}

	function duplicateCheckInputFromSelection(sel: MapSelection | null) {
		if (sel?.kind === 'place') {
			return {
				name: sel.place.name,
				latitude: sel.place.lat,
				longitude: sel.place.lng,
				location: sel.place.location
			};
		}
		if (sel?.kind === 'recommendation') {
			return {
				name: sel.item.name,
				latitude: sel.item.latitude,
				longitude: sel.item.longitude,
				location: sel.item.address || sel.item.description || null
			};
		}
		return null;
	}

	$effect(() => {
		const input = duplicateCheckInputFromSelection(selected);
		if (!input) {
			duplicates.reset();
			return;
		}
		duplicates.schedule(input, 80);
	});

	function locationDraft(prefill: Partial<Location>): Location {
		return {
			...prefill,
			visits: [],
			collections: [],
			user: data.user ?? null,
			category: null,
			attachments: [],
			trails: [],
			is_public: false,
			is_visited: false
		} as unknown as Location;
	}

	async function openModalFromSelection() {
		initialLatLng = null;
		if (selected?.kind === 'place') {
			const place = await enrichPlace(selected.place);
			// Another one was picked meanwhile.
			if (selected?.kind !== 'place' || selected.place.id !== place.id) return;
			selectedPlace = place;
			selected = { kind: 'place', place };
			modalLocationPrefill = locationDraft(placeToLocationPrefill(place));
		} else if (selected?.kind === 'recommendation') {
			modalLocationPrefill = locationDraft(recommendationToLocationPrefill(selected.item));
		} else {
			return;
		}
		modalSkipQuickStart = true;
		createModalOpen = true;
	}

	function openLodgingFromRecommendation() {
		if (selected?.kind !== 'recommendation') return;
		modalLodgingPrefill = recommendationToLodgingPrefill(selected.item, data.user?.uuid, null);
		lodgingModalOpen = true;
	}

	async function handleQuickAdd() {
		if (!selected || selected.kind === 'pin' || selected.kind === 'image') return;
		isQuickAdding = true;
		const addedRecId = selected.kind === 'recommendation' ? selected.item.id : null;
		try {
			const payload =
				selected.kind === 'place'
					? placeToQuickAddPayload(await enrichPlace(selected.place), placeCategory.current)
					: recommendationToQuickAddPayload(selected.item, placeCategory.current);
			const resolved = await resolveQuickAddPayload(payload);
			const created = await quickAddLocation(resolved);
			addToast('success', $t('map.location_added'), undefined, {
				label: $t('collection.save_to_collection'),
				run: () => {
					pickerFor = { id: created.id, name: created.name };
				}
			});
			const newPin: Pin = {
				id: created.id,
				name: created.name,
				latitude: created.latitude?.toString() || '',
				longitude: created.longitude?.toString() || '',
				is_visited: created.is_visited,
				category: created.category
			};
			pins = [newPin, ...pins];
			locationCache.set(created.id, created);
			selectedPlace = null;
			if (addedRecId) addedRecIds = new Set(addedRecIds).add(addedRecId);
			await loadPreviewForPin(created.id);
		} catch (err) {
			addToast('error', err instanceof Error ? err.message : $t('map.search_error'));
		} finally {
			isQuickAdding = false;
		}
	}

	function createNewAdventure(event: CustomEvent) {
		const location: Location = event.detail;
		const newPin: Pin = {
			id: location.id,
			name: location.name,
			latitude: location.latitude?.toString() || '',
			longitude: location.longitude?.toString() || '',
			is_visited: location.is_visited,
			category: location.category
		};
		// The bound draft may have put this pin on the map already.
		pins = [...pins.filter((pin) => pin.id !== location.id), newPin];
		locationCache.set(location.id, location);
		newMarker = null;
		createModalOpen = false;
		modalLocationPrefill = null;
		loadPreviewForPin(location.id);
	}

	function clearMarker() {
		newMarker = null;
	}

	function zoomToFilteredPins() {
		if (filteredPins.length === 0) return;
		const lngs = filteredPins
			.map((pin) => parseCoordinate(pin.longitude))
			.filter((lng): lng is number => lng !== null);
		const lats = filteredPins
			.map((pin) => parseCoordinate(pin.latitude))
			.filter((lat): lat is number => lat !== null);
		if (lngs.length === 0 || lats.length === 0) return;

		if (filteredPins.length === 1) {
			flyTo(lats[0], lngs[0], 12);
			return;
		}

		const minLng = Math.min(...lngs);
		const maxLng = Math.max(...lngs);
		const minLat = Math.min(...lats);
		const maxLat = Math.max(...lats);

		if (mapInstance) {
			mapInstance.fitBounds(
				[
					[minLng, minLat],
					[maxLng, maxLat]
				],
				{ padding: 48, duration: 600 }
			);
			return;
		}

		mapCenter = [(minLng + maxLng) / 2, (minLat + maxLat) / 2];
		const maxDiff = Math.max(maxLng - minLng, maxLat - minLat);
		if (maxDiff > 50) mapZoom = 3;
		else if (maxDiff > 20) mapZoom = 4;
		else if (maxDiff > 10) mapZoom = 5;
		else if (maxDiff > 5) mapZoom = 6;
		else if (maxDiff > 2) mapZoom = 7;
		else if (maxDiff > 1) mapZoom = 8;
		else mapZoom = 10;
		syncViewportFromProps = true;
	}

	function updateUrlParams(lat: number, lng: number, zoom: number) {
		if (typeof window === 'undefined') return;
		if (updateUrlTimeout) clearTimeout(updateUrlTimeout);
		updateUrlTimeout = setTimeout(() => {
			// The sheet's entry keeps the URL it was opened with, and the view is written when it closes.
			if (page.state.mapSheet) return;
			const url = new URL(window.location.href);
			url.searchParams.set('lat', lat.toFixed(6));
			url.searchParams.set('lng', lng.toFixed(6));
			url.searchParams.set('zoom', zoom.toFixed(2));
			history.replaceState(history.state, '', `${url.pathname}${url.search}${url.hash}`);
		}, 500);
	}

	function persistMapView(lat: number, lng: number, zoom: number) {
		if (typeof window === 'undefined') return;
		try {
			window.localStorage.setItem(
				MAP_VIEW_STORAGE_KEY,
				JSON.stringify({ center: [lng, lat], zoom })
			);
		} catch {
			/* ignore */
		}
	}

	function handleSearchModeChange(mode: MapSearchMode) {
		searchMode = mode;
		if (mode === 'nearby') {
			showSearchThisArea = true;
			clearSelection();
			queueMicrotask(refreshMapLayout);
		} else {
			if (selected?.kind === 'recommendation') clearSelection();
			recommendations = [];
			recError = null;
			resultsOpen = false;
			showSearchThisArea = false;
		}
	}

	function handleKeydown(e: KeyboardEvent) {
		if (e.key !== 'Escape' || e.defaultPrevented || document.querySelector('dialog[open]')) return;
		if (narrow && sidebarOpen) sidebarOpen = false;
		else stepBack();
	}

	/** Closes the details, and after them the nearby results on a phone. */
	function stepBack() {
		if (selected) clearSelection();
		else resultsOpen = false;
	}

	let showResults = $derived(searchMode === 'nearby' && recommendations.length > 0);
	let sheetOpen = $derived(narrow && (!!selected || (showResults && resultsOpen)));

	// An open sheet has its own history entry, so Back closes it. The location drawer opens on top
	// with an entry of its own and gives this one back when it closes.
	let sheetHadEntry = false;
	let addingEntry = false;
	$effect(() => {
		const hasEntry = !!page.state.mapSheet;
		if (page.state.locationDrawer) return;
		void sheetOpen;
		untrack(() => {
			if (hasEntry) sheetHadEntry = true;
			else if (sheetHadEntry) {
				sheetHadEntry = false;
				if (sheetOpen) stepBack();
			}
			if (sheetOpen && !hasEntry && !addingEntry) {
				addingEntry = true;
				// The page's own URL: with another one, coming back to this entry loads the page again.
				pushState(page.url.href, { mapSheet: true })
					// The router has not started yet: the sheet works, only Back leaves the page.
					.catch(() => {})
					.finally(() => (addingEntry = false));
			} else if (!sheetOpen && hasEntry) {
				sheetHadEntry = false;
				history.back();
			} else if (!sheetOpen && mapInstance) {
				const { lat, lng } = mapInstance.getCenter();
				updateUrlParams(lat, lng, mapInstance.getZoom());
			}
		});
	});

	// A place named in the URL (Ctrl+K) opens, whether we just arrived or were already on /map.
	afterNavigate(() => {
		const place = placeFromSearchParams(page.url.searchParams);
		if (!place) return;
		void selectPlace(place);
		// Applied once: drop the place params so Back or a reload doesn't select it again.
		// The view (lat, lng, zoom) and anything else stays.
		// Plain history API: kit's replaceState throws if this runs before the router has started.
		const url = new URL(window.location.href);
		for (const key of ['name', 'place_id', 'osm_id', 'address']) url.searchParams.delete(key);
		history.replaceState(history.state, '', `${url.pathname}${url.search}${url.hash}`);
	});

	onMount(() => {
		return () => {
			if (updateUrlTimeout) clearTimeout(updateUrlTimeout);
			clearTimeout(markerTimer);
		};
	});

	onDestroy(() => {
		unbindViewportCenter?.();
		duplicates.destroy();
	});
	let imagePinCount = $derived(imageMapPins.length);
	run(() => {
		if (browser && showImagePins) {
			void ensureImageMapPinsLoaded();
		}
	});
	run(() => {
		if (locationBeingUpdated?.id) {
			const index = pins.findIndex((pin) => pin.id === locationBeingUpdated?.id);
			const pinData = {
				id: locationBeingUpdated.id,
				name: locationBeingUpdated.name,
				latitude: locationBeingUpdated.latitude?.toString() || '',
				longitude: locationBeingUpdated.longitude?.toString() || '',
				is_visited: locationBeingUpdated.is_visited,
				category: locationBeingUpdated.category
			};
			if (index !== -1) {
				pins[index] = pinData;
				pins = pins;
			} else {
				pins = [pinData, ...pins];
			}
			locationCache.set(locationBeingUpdated.id, locationBeingUpdated);
		}
	});
	let totalAdventures = $derived(pins.length);
	let visitedAdventures = $derived(pins.filter((pin) => pin.is_visited).length);
	let plannedAdventures = $derived(pins.filter((pin) => !pin.is_visited).length);
	let totalRegions = $derived(visitedRegions.length);
	let categoryFilterNames = $derived(
		typeString ? typeString.split(',').filter((item) => item !== '') : []
	);
	let isMetric = $derived(data.user?.measurement_system !== 'imperial');
	let recRadiusOptions = $derived(nearbyRadiusOptions(isMetric));
	$effect(() => {
		if (recRadiusOptions.some((o) => o.value === recRadius)) return;
		recRadius = recRadiusOptions.reduce((best, o) =>
			Math.abs(o.value - recRadius) < Math.abs(best.value - recRadius) ? o : best
		).value;
	});
	run(() => {
		const query = searchMode === 'my' ? searchQuery.toLowerCase().trim() : '';
		filteredPins = pins.filter((pin) => {
			const statusMatch =
				(showVisited && pin.is_visited === true) || (showPlanned && pin.is_visited !== true);

			if (!statusMatch) return false;
			if (categoryFilterNames.length > 0) {
				const categoryName = pin.category?.name;
				if (!categoryName || !categoryFilterNames.includes(categoryName)) return false;
			}
			if (!query) return true;

			return (
				pin.name?.toLowerCase().includes(query) ||
				pin.category?.display_name?.toLowerCase().includes(query)
			);
		});
		if (query && filteredPins.length > 0 && typeof window !== 'undefined') {
			zoomToFilteredPins();
		}
	});
	run(() => {
		if (!newMarker) {
			newLongitude = null;
			newLatitude = null;
		}
	});
	run(() => {
		if (showActivities) untrack(() => void ensureActivitiesLoaded());
	});
	run(() => {
		if (showCities && visitedCities.length === 0) fetchVisitedCities();
	});
	let selectedPinId = $derived(selected?.kind === 'pin' ? selected.pinId : null);
	let selectedRecId = $derived(selected?.kind === 'recommendation' ? selected.item.id : null);
	let selectedImagePinId = $derived(selected?.kind === 'image' ? selected.imageId : null);
	let previewImagePin = $derived(
		selected?.kind === 'image' ? mapImagePinSelectionToProps(selected) : null
	);
	let selectedPin = $derived(selectedPinId ? pins.find((p) => p.id === selectedPinId) : null);
	let randomEligiblePins = $derived(
		filteredPins.filter((pin) => {
			const lat = parseCoordinate(pin.latitude);
			const lng = parseCoordinate(pin.longitude);
			return lat !== null && lng !== null;
		})
	);
	let showLodgingAdd = $derived(
		selected?.kind === 'recommendation' && isLodgingRecommendation(selected.item)
	);
	$effect(() => {
		void sidebarOpen;
		void sidebarCollapsed;
		void sheetOpen;
		if (syncViewportFromProps || !mapInstance) return;
		queueMicrotask(refreshMapLayout);
	});
	let activeFilterCount = $derived(
		categoryFilterNames.length + (showVisited ? 0 : 1) + (showPlanned ? 0 : 1)
	);
</script>

<svelte:head>
	<title>{$t('navbar.map')} · AdventureLog</title>
	<meta name="description" content="View your travels on a map." />
</svelte:head>

<svelte:window onkeydown={handleKeydown} />

<div
	bind:this={mapPageEl}
	class={[
		'map-page w-full h-[calc(100dvh-var(--navbar-height)-var(--dock-h))] min-h-72 bg-base-200 overflow-hidden',
		sidebarCollapsed && 'sidebar-collapsed',
		sheetOpen && 'sheet-open'
	]}
>
	<h1 class="sr-only">{$t('navbar.map')}</h1>
	<div class="drawer map-page-drawer h-full w-full">
		<input
			id="map-drawer"
			type="checkbox"
			class="drawer-toggle"
			tabindex="-1"
			aria-hidden="true"
			bind:checked={sidebarOpen}
		/>

		<!-- Sidebar: overlay drawer on mobile, floating panel on desktop. Before the map, so the keyboard
		     reaches it without going through every pin. -->
		<!-- Visible at once when it opens: focus cannot go into something still hidden. -->
		<div class={['drawer-side z-40', sidebarOpen && 'visible transition-opacity']}>
			<label
				for="map-drawer"
				class="drawer-overlay lg:hidden"
				class:pointer-events-none={!sidebarOpen}
				aria-hidden={!sidebarOpen}
			></label>
			<div
				data-covers-map
				class="map-controls-panel w-80 h-full bg-base-100/95 backdrop-blur-xl flex flex-col overflow-hidden lg:overflow-visible border-base-300 lg:border"
			>
				<button
					type="button"
					class="map-controls-toggle hidden lg:grid place-items-center h-10 w-8 bg-base-100/95 backdrop-blur-xl border border-base-300 border-s-0 rounded-e-xl text-base-content/70 hover:text-base-content hover:bg-base-200/80"
					onclick={() => (sidebarCollapsed = !sidebarCollapsed)}
					aria-expanded={!sidebarCollapsed}
					aria-controls="map-controls-panel-body"
					aria-label={sidebarCollapsed ? $t('map.show_controls') : $t('map.hide_controls')}
				>
					{#if sidebarCollapsed}
						<ChevronRight class="w-5 h-5" />
					{:else}
						<ChevronLeft class="w-5 h-5" />
					{/if}
				</button>
				<div
					id="map-controls-panel-body"
					inert={!narrow && sidebarCollapsed}
					class="p-6 flex-1 min-h-0 h-full flex flex-col overflow-hidden lg:rounded-[inherit]"
				>
					{#if selected && !narrow}
						<div class="flex items-center gap-2 mb-4 shrink-0">
							<div class="p-2 bg-primary/10 rounded-lg">
								<PinIcon class="w-5 h-5 text-primary" />
							</div>
							<h2 class="text-lg font-bold">{$t('map.preview_panel')}</h2>
						</div>
						<div class="flex-1 min-h-0 flex flex-col min-w-0">
							{@render details()}
						</div>
					{:else}
						<div class="flex items-center gap-3 mb-6 shrink-0">
							<div class="p-2 bg-primary/10 rounded-lg">
								<Filter class="w-6 h-6 text-primary" />
							</div>
							<h2 class="flex-1 text-xl font-bold">{$t('adventures.filters')}</h2>
							<button
								type="button"
								class="btn btn-square btn-ghost btn-sm lg:hidden"
								aria-label={$t('about.close')}
								bind:this={closeFilters}
								onclick={() => (sidebarOpen = false)}
							>
								<Clear class="h-5 w-5" />
							</button>
						</div>

						<div
							class="scrollbar-slim -mx-6 min-h-0 flex-1 space-y-5 overflow-x-hidden overflow-y-auto px-6"
						>
							{#if showResults && !narrow}
								<FilterSection title={$t('map.nearby_controls')} icon={Compass}>
									<p class="text-xs text-base-content/70">
										{$t('map.recommendations_count', {
											values: { count: recommendations.length }
										})}
									</p>
									{@render nearbyResults()}
								</FilterSection>
							{/if}

							<FilterSection title={$t('map.stats')} icon={MapIcon}>
								<div class="grid grid-cols-3 gap-2">
									<div class="text-center min-w-0">
										<div class="text-xs text-base-content/70 truncate">
											{$t('locations.locations')}
										</div>
										<div class="text-lg font-bold leading-tight">{totalAdventures}</div>
									</div>
									<div class="text-center min-w-0">
										<div class="text-xs text-base-content/70 truncate">
											{$t('adventures.visited')}
										</div>
										<div class="text-lg font-bold leading-tight text-success">
											{visitedAdventures}
										</div>
									</div>
									<div class="text-center min-w-0">
										<div class="text-xs text-base-content/70 truncate">
											{$t('adventures.planned')}
										</div>
										<div class="text-lg font-bold leading-tight text-info">{plannedAdventures}</div>
									</div>
								</div>
								{#if totalAdventures > 0}
									<progress
										class="progress progress-primary w-full"
										value={visitedAdventures}
										max={totalAdventures}
									></progress>
								{/if}
							</FilterSection>

							<FilterSection title={$t('adventures.categories')} icon={Tag}>
								<CategoryFilterDropdown bind:types={typeString} />
							</FilterSection>

							<FilterSection title={$t('map.display_options')} icon={Eye}>
								<div class="flex flex-col">
									<label class="filter-option">
										<input
											type="checkbox"
											bind:checked={showVisited}
											class="checkbox checkbox-success"
										/>
										<span class="text-sm leading-snug min-w-0"
											>{$t('adventures.visited')} ({visitedAdventures})</span
										>
									</label>
									<label class="filter-option">
										<input
											type="checkbox"
											bind:checked={showPlanned}
											class="checkbox checkbox-info"
										/>
										<span class="text-sm leading-snug min-w-0"
											>{$t('adventures.planned')} ({plannedAdventures})</span
										>
									</label>
									<label class="filter-option">
										<input
											type="checkbox"
											bind:checked={showRegions}
											class="checkbox checkbox-accent"
										/>
										<span class="text-sm leading-snug min-w-0"
											>{$t('profile.visited_regions')} ({totalRegions})</span
										>
									</label>
									<label class="filter-option">
										<input
											type="checkbox"
											bind:checked={showCities}
											class="checkbox checkbox-warning"
										/>
										<span class="text-sm leading-snug min-w-0">{$t('map.show_visited_cities')}</span
										>
									</label>
									<label class="filter-option">
										<input
											type="checkbox"
											bind:checked={showImagePins}
											class="checkbox checkbox-secondary"
										/>
										<span class="text-sm leading-snug min-w-0">
											{$t('map.photos')}{#if imagePinsLoaded}
												{' '}({imagePinCount}){/if}
										</span>
									</label>
									<label class="filter-option">
										<input
											type="checkbox"
											bind:checked={showActivities}
											class="checkbox checkbox-error"
										/>
										<span class="text-sm leading-snug min-w-0">{$t('settings.activities')}</span>
									</label>
								</div>
							</FilterSection>
						</div>
						<button
							type="button"
							class="btn btn-primary mt-4 shrink-0 lg:hidden"
							onclick={() => (sidebarOpen = false)}
						>
							{$t('adventures.show_results', { values: { count: filteredPins.length } })}
						</button>
					{/if}
				</div>
			</div>
		</div>

		<div class="drawer-content relative h-full min-h-0 w-full overflow-hidden">
			<div
				bind:this={freeAreaEl}
				class="map-free-area invisible absolute inset-0"
				style:top="{toolbarHeight + 12}px"
			></div>
			<!-- Floating map toolbar -->
			<div
				bind:clientHeight={toolbarHeight}
				class="map-ui-left absolute top-3 start-3 end-3 z-20 grid grid-cols-[minmax(0,1fr)_auto] items-start gap-2 lg:grid-cols-[minmax(0,36rem)_auto] lg:justify-between pointer-events-none"
			>
				<!-- What the search finds opens over the rows below. -->
				<div class="z-10 col-span-2 flex min-w-0 items-start gap-1.5 lg:col-span-1">
					<button
						type="button"
						class="btn btn-ghost btn-square btn-sm relative shrink-0 bg-base-100/90 shadow-md pointer-events-auto lg:hidden"
						bind:this={filtersButton}
						onclick={() => (sidebarOpen = !sidebarOpen)}
						aria-label={$t('adventures.filters')}
						aria-expanded={sidebarOpen}
					>
						<Filter class="w-5 h-5" />
						{#if activeFilterCount > 0}
							<span class="badge badge-primary badge-xs absolute -top-1 -end-1"
								>{activeFilterCount}</span
							>
						{/if}
					</button>

					<div
						class="flex-1 min-w-0 pointer-events-auto bg-base-100/90 backdrop-blur-lg rounded-xl shadow-md border border-base-300 p-2 sm:p-2.5"
					>
						<MapSearchBar
							bind:this={searchBar}
							onfound={(places) => (foundPlaces = places)}
							mode={searchMode}
							bind:query={searchQuery}
							{filteredPins}
							area={shownArea}
							randomDisabled={randomEligiblePins.length === 0}
							on:random={selectRandomLocation}
							on:modeChange={(e) => handleSearchModeChange(e.detail)}
							on:queryChange={(e) => {
								searchQuery = e.detail;
								if (!searchQuery) searchedArea = null;
							}}
							on:selectPin={handleSelectPin}
							on:selectPlace={handleSelectPlace}
						>
							{#snippet nearby()}
								<div class="flex gap-1.5">
									<select
										class="select select-sm min-w-0 flex-1"
										aria-label={$t('map.recommendation_category')}
										bind:value={recCategory}
										onchange={() => (showSearchThisArea = true)}
									>
										{#each RECOMMENDATION_CATEGORIES as option (option.key)}
											<option value={option.key}>{option.emoji} {$t(option.labelKey)}</option>
										{/each}
									</select>
									<select
										class="select select-sm w-24 shrink-0"
										aria-label={$t('map.recommendation_radius')}
										bind:value={recRadius}
										onchange={() => (showSearchThisArea = true)}
									>
										{#each recRadiusOptions as opt}
											<option value={opt.value}>{opt.label}</option>
										{/each}
									</select>
								</div>
							{/snippet}
						</MapSearchBar>
					</div>
				</div>

				<div class="col-start-2 pointer-events-auto lg:row-start-1">
					<MapFloatingControls
						embedded
						map={mapInstance}
						bind:basemapType
						fullscreenTarget={mapPageEl}
					/>
				</div>

				{#if searchMode === 'nearby'}
					<div
						class="col-start-1 row-start-2 flex min-w-0 flex-wrap items-center gap-2 lg:justify-center"
					>
						{#if recLoading}
							<div
								class="flex items-center gap-2 rounded-full border border-base-300 bg-base-100/95 px-3 py-2 shadow-lg backdrop-blur-md"
							>
								<span class="loading loading-spinner loading-sm text-primary"></span>
								<span class="text-sm font-medium">{$t('map.searching_nearby')}</span>
							</div>
						{:else}
							{#if showSearchThisArea && !(narrow && selected)}
								<button
									type="button"
									class="btn btn-primary btn-sm h-auto min-h-9 gap-2 px-3 shadow-lg pointer-events-auto"
									onclick={searchThisArea}
								>
									<Compass class="w-4 h-4" />
									{$t('map.search_this_area')}
								</button>
							{/if}
							{#if narrow && showResults && !sheetOpen}
								<button
									type="button"
									class="btn btn-sm min-h-9 gap-2 px-3 shadow-lg pointer-events-auto"
									onclick={() => (resultsOpen = true)}
								>
									<ListIcon class="w-4 h-4" />
									{$t('map.list')}
									<span class="badge badge-sm">{recommendations.length}</span>
								</button>
							{/if}
							{#if recError}
								<div
									role="status"
									class="rounded-xl border border-base-300 bg-base-100/95 px-3 py-2 text-sm shadow-lg"
								>
									{recError}
								</div>
							{/if}
						{/if}
					</div>
				{:else if totalAdventures === 0 && !newMarker && !selected}
					<div
						class="pointer-events-auto col-start-1 row-start-2 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-box border border-base-300 bg-base-100/95 px-4 py-3 shadow-lg backdrop-blur-md lg:justify-self-center"
					>
						<p class="text-sm">{$t('map.empty')}</p>
						<a href="/locations?new=1" class="btn btn-primary btn-sm">
							{$t('dashboard.step_location')}
						</a>
					</div>
				{/if}
			</div>

			<!-- Map (behind UI); pointer-events pass through toolbar gaps -->
			<div class="absolute inset-0 z-0">
				<FullMap
					bind:map={mapInstance}
					bind:basemapType
					sourceId={PIN_SOURCE_ID}
					items={clusteredMapPins}
					toFeature={pinToFeatureUnknown}
					clusterEnabled={true}
					clusterOptions={pinClusterOptions}
					{getMarkerProps}
					{getMarkerId}
					mapClass="w-full h-full"
					showMapControls={false}
					zoom={syncViewportFromProps ? mapZoom : undefined}
					center={syncViewportFromProps ? mapCenter : undefined}
					on:load={handleMapLoad}
					on:mapClick={addMarker}
					on:mapMove={handleMapMove}
				>
					{#snippet marker({ markerProps, markerLngLat, isActive, setActive })}
						{#if markerProps && markerLngLat}
							{@const pinKind = clusteredPinKind(markerProps)}
							{@const imagePinProps = clusteredToImagePinProps(markerProps)}
							{@const isSelected =
								(pinKind === 'location' && selectedPinId === markerProps.id) ||
								(pinKind === 'image' && selectedImagePinId === imagePinProps?.imageId)}

							<Marker
								lngLat={markerLngLat}
								class={isActive || isSelected ? 'map-pin-active' : 'map-pin'}
							>
								<div class="relative group z-[1000] group-hover:z-[10000] focus-within:z-[10000]">
									<div
										class="map-pin-hit grid place-items-center w-8 h-8 rounded-full border-2 border-white shadow-lg text-base text-white cursor-pointer transition-all duration-200 group-hover:scale-110 {markerClassResolver(
											markerProps,
											isSelected
										)}"
										class:scale-110={isActive || isSelected}
										role="button"
										tabindex="0"
										aria-label={String(markerProps.name ?? '')}
										aria-pressed={isSelected}
										onmouseenter={() => setActive(true)}
										onmouseleave={() => {
											if (!isSelected) setActive(false);
										}}
										onfocus={() => setActive(true)}
										onblur={() => {
											if (!isSelected) setActive(false);
										}}
										onclick={(e) => {
											e.stopPropagation();
											handleClusteredPinClick(markerProps, setActive);
										}}
										onkeydown={(e) => {
											if (e.key !== 'Enter') return;
											e.stopPropagation();
											handleClusteredPinClick(markerProps, setActive);
										}}
									>
										{#if pinKind === 'region'}
											<FlagIcon class="h-4 w-4" />
										{:else if pinKind === 'city'}
											<CityIcon class="h-4 w-4" />
										{:else if pinKind === 'image'}
											<CameraIcon class="h-4 w-4" />
										{:else}
											{markerLabelResolver(markerProps)}
										{/if}
									</div>

									{#if pinKind === 'image' && imagePinProps}
										<ImageMapPinPopup props={imagePinProps} visible={isActive || isSelected} />
									{:else}
										<div
											class="map-pin-popup absolute bottom-full left-1/2 -translate-x-1/2 mb-2 opacity-0 pointer-events-none group-hover:opacity-100 group-focus-within:opacity-100 transition-all duration-200 z-[9999]"
											class:opacity-100={isActive || isSelected}
										>
											<div
												class="card card-sm bg-base-100 shadow-xl border border-base-300 min-w-48 max-w-72"
											>
												<div class="card-body gap-2 p-3">
													<h3 class="font-semibold text-sm leading-tight truncate">
														{markerProps.name}
													</h3>
													<div class="flex flex-wrap items-center gap-1.5">
														{#if pinKind === 'region'}
															<span class="badge badge-sm badge-accent">
																{$t('profile.visited_regions')}
															</span>
														{:else if pinKind === 'city'}
															<span class="badge badge-sm badge-warning">
																{$t('map.show_visited_cities')}
															</span>
														{:else}
															<span
																class="badge badge-sm {markerProps.visitStatus === 'visited'
																	? 'badge-success'
																	: 'badge-info'}"
															>
																{getVisitStatusLabel(markerProps.visitStatus)}
															</span>
														{/if}
														{#if markerProps.categoryName && pinKind === 'location'}
															<span class="badge badge-ghost badge-sm">
																{markerProps.categoryName}
															</span>
														{/if}
														{#if markerProps.subtitle}
															<span class="badge badge-ghost badge-sm">
																{markerProps.subtitle}
															</span>
														{/if}
													</div>
													<p class="text-xs text-base-content/70">
														{pinKind === 'location'
															? $t('map.view_details')
															: $t('navbar.worldtravel')}
													</p>
												</div>
											</div>
										</div>
									{/if}
								</div>
							</Marker>
						{/if}
					{/snippet}

					{#snippet overlays()}
						{#if newMarker}
							<DefaultMarker lngLat={newMarker.lngLat} />
						{/if}

						<FoundPlaceMarkers
							places={foundPlaces}
							onpick={(place) => searchBar?.selectPlace(place)}
						/>

						{#if selectedPlace}
							<DefaultMarker lngLat={[selectedPlace.lng, selectedPlace.lat]} />
						{/if}

						{#if searchMode === 'nearby'}
							<MapNearbyRadiusLayer
								visible={true}
								center={viewportCenter}
								radiusMeters={recRadius}
							/>
						{/if}

						<MapRecommendationsLayer
							{recommendations}
							selectedId={selectedRecId}
							highlightedId={hoveredRecId}
							addedIds={addedRecIds}
							on:select={handleSelectRecommendation}
						/>

						{#if showActivities}
							{#each activities as activity}
								{#if activity.geojson}
									<GeoJSON data={activity.geojson}>
										<LineLayer
											paint={{
												'line-color': getActivityColor(activity.sport_type),
												'line-width': 3,
												'line-opacity': 0.8
											}}
											hoverCursor="pointer"
										>
											<Popup openOn="click">
												<div class="text-base-content flex flex-col gap-1">
													<span class="font-semibold">{activity.name}</span>
													<span class="text-xs">
														{getActivityLabel(activity.sport_type)}{#if activity.distance}
															· {formatDistance(
																data.user?.measurement_system,
																activity.distance
															)}{/if}
													</span>
													{#if trackHref(activity)}
														<a class="link link-primary text-sm" href={trackHref(activity)}>
															{$t('map.view_details')}
														</a>
													{/if}
												</div>
											</Popup>
										</LineLayer>
									</GeoJSON>
								{/if}
							{/each}
						{/if}
					{/snippet}
				</FullMap>
			</div>

			{#if showActivities && trackSportTypes.length > 0}
				<div
					class="absolute bottom-6 start-3 z-10 pointer-events-auto card card-sm bg-base-100 shadow-md border border-base-300"
				>
					<div class="card-body p-3 gap-1">
						<span class="text-xs font-semibold">{$t('map.activity_tracks')}</span>
						{#each trackSportTypes as sport (sport)}
							<span class="flex items-center gap-2 text-xs">
								<span
									class="inline-block h-1 w-5 rounded"
									style="background-color: {getActivityColor(sport)}"
								></span>
								{getActivityLabel(sport)}
							</span>
						{/each}
					</div>
				</div>
			{/if}

			{#if newMarker}
				<div
					class="map-ui-center absolute bottom-12 left-1/2 -translate-x-1/2 z-20 w-[calc(100%-1.5rem)] max-w-sm pointer-events-auto"
				>
					<div
						class="bg-base-100/95 backdrop-blur-lg rounded-2xl shadow-xl border border-base-300 p-3 flex flex-wrap items-center gap-3"
						role="dialog"
						aria-label={$t('map.new_location_here')}
					>
						<div class="p-2 bg-primary/10 rounded-lg shrink-0">
							<PinIcon class="w-5 h-5 text-primary" />
						</div>
						<div class="min-w-0 flex-1">
							<p class="line-clamp-2 text-sm leading-tight font-semibold">
								{markerInfo
									? nameAtPoint(markerInfo, newMarker.lngLat.lat, newMarker.lngLat.lng)
									: $t('map.new_location_here')}
							</p>
							<p class="mt-0.5 truncate text-xs text-base-content/70" aria-live="polite">
								{#if markerLooking}
									{$t('map.searching')}
								{:else}
									{markerInfo?.address ||
										markerInfo?.display_name ||
										`${newMarker.lngLat.lat.toFixed(5)}, ${newMarker.lngLat.lng.toFixed(5)}`}
								{/if}
							</p>
						</div>
						<button
							type="button"
							class="btn btn-primary btn-sm order-last w-full gap-1"
							onclick={newAdventure}
						>
							<Plus class="w-4 h-4" />
							{$t('map.add_location')}
						</button>
						<button
							type="button"
							class="btn btn-ghost btn-sm btn-square shrink-0"
							onclick={clearMarker}
							aria-label={$t('map.clear_marker')}
						>
							<Clear class="w-4 h-4" />
						</button>
					</div>
				</div>
			{/if}

			{#if sheetOpen}
				<MapBottomSheet
					label={selected ? $t('map.preview_panel') : $t('map.nearby_controls')}
					onclose={stepBack}
				>
					{#if selected}
						{@render details()}
					{:else}
						<p class="px-4 pb-2 font-bold">
							{$t('map.recommendations_count', { values: { count: recommendations.length } })}
						</p>
						<div class="scrollbar-slim min-h-0 flex-1 overflow-y-auto px-3 pb-3">
							{@render nearbyResults()}
						</div>
					{/if}
				</MapBottomSheet>
			{/if}
		</div>
	</div>
</div>

{#snippet details()}
	<MapDetailPanel
		embedded={narrow}
		compact={narrow}
		selectionKind={selected?.kind ?? null}
		location={previewLocation}
		place={selected?.kind === 'place' ? selected.place : null}
		recommendation={selected?.kind === 'recommendation' ? selected.item : null}
		imagePin={previewImagePin}
		pinName={selectedPin?.name ?? ''}
		pinVisitStatus={selectedPin?.is_visited ? 'visited' : 'planned'}
		pinCategoryIcon={selectedPin?.category?.icon ?? ''}
		loading={previewLoading}
		error={previewError}
		lookingUp={selected?.kind === 'place' && lookingUp}
		onpickphotos={pickPhotos}
		{isQuickAdding}
		{showLodgingAdd}
		{isMetric}
		duplicateMatches={duplicates.matches}
		isCheckingDuplicates={duplicates.checking}
		showDuplicatePrompt={duplicates.visible}
		on:back={backToControls}
		on:viewFull={handleViewFull}
		on:viewImageParent={handleViewImageParent}
		on:quickAdd={handleQuickAdd}
		on:addDetails={openModalFromSelection}
		on:addLodging={openLodgingFromRecommendation}
	/>
{/snippet}

{#snippet nearbyResults()}
	<ul class="flex flex-col gap-1">
		{#each recommendations as rec (rec.id)}
			<li>
				<button
					type="button"
					class={[
						'flex w-full items-center gap-2.5 rounded-lg p-2 text-start transition-colors hover:bg-base-300/60',
						selectedRecId === rec.id && 'bg-warning/20 ring-1 ring-warning/50 ring-inset',
						addedRecIds.has(rec.id) && 'opacity-60'
					]}
					onmouseenter={() => (hoveredRecId = rec.id)}
					onmouseleave={() => (hoveredRecId = null)}
					onfocus={() => (hoveredRecId = rec.id)}
					onblur={() => (hoveredRecId = null)}
					onclick={() => selectRecommendation(rec)}
				>
					<span class="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent/20 text-base"
						>{recEmoji(rec)}</span
					>
					<span class="min-w-0 flex-1">
						<span class="block truncate text-sm leading-tight font-medium">{rec.name}</span>
						<span class="flex items-center gap-1.5 truncate text-xs text-base-content/70">
							{#if rec.rating != null}
								<span class="font-medium text-base-content">{rec.rating.toFixed(1)} ★</span>
							{/if}
							{#if rec.distance_km != null}
								<span>{formatDistance(data.user?.measurement_system, rec.distance_km * 1000)}</span>
							{/if}
							{#if rec.address}
								<span class="truncate">{rec.address}</span>
							{/if}
						</span>
					</span>
				</button>
			</li>
		{/each}
	</ul>
{/snippet}

{#if pickerFor}
	<CollectionPicker
		locationId={pickerFor.id}
		locationName={pickerFor.name}
		meUuid={data.user?.uuid ?? null}
		onclose={() => (pickerFor = null)}
	/>
{/if}

{#if createModalOpen}
	<NewLocationModal
		on:close={() => {
			createModalOpen = false;
			modalLocationPrefill = null;
			// Done with the draft: kept, it would overwrite this pin again after a reload.
			locationBeingUpdated = createEmptyLocation();
		}}
		on:save={createNewAdventure}
		on:create={createNewAdventure}
		{initialLatLng}
		user={data.user}
		locationToEdit={modalLocationPrefill}
		skipQuickStart={modalSkipQuickStart}
		bind:location={locationBeingUpdated}
	/>
{/if}

{#if lodgingModalOpen && modalLodgingPrefill}
	<LodgingModal
		user={data.user}
		lodgingToEdit={modalLodgingPrefill}
		on:close={() => {
			lodgingModalOpen = false;
			modalLodgingPrefill = null;
		}}
		on:save={() => {
			lodgingModalOpen = false;
			modalLodgingPrefill = null;
			addToast('success', $t('map.add_as_lodging'));
		}}
	/>
{/if}

<style>
	.map-page {
		--map-float-inset: 0.75rem;
		/* The side panel is on the side the text starts. */
		--map-side: 1;
		--map-float-width: 20rem;
		--map-float-gutter: calc(var(--map-float-inset) + var(--map-float-width) + 0.75rem);
	}

	.map-page:dir(rtl) {
		--map-side: -1;
	}

	.map-page:fullscreen,
	.map-page:-webkit-full-screen {
		width: 100%;
		height: 100%;
		max-height: none;
		min-height: 100%;
		background-color: var(--color-base-200);
	}

	.map-page:fullscreen .map-page-drawer,
	.map-page:-webkit-full-screen .map-page-drawer,
	.map-page:fullscreen .drawer-content,
	.map-page:-webkit-full-screen .drawer-content {
		width: 100%;
		height: 100%;
	}

	/* Without a mouse a tap opens the details, and the label would stay behind on the map. */
	@media (hover: none) {
		.map-page :global(.map-pin-popup) {
			display: none;
		}
	}

	/* With the sheet open: the pin's own label would only repeat it, and the credits sit above it. */
	.sheet-open :global(.map-pin-popup) {
		display: none;
	}

	.sheet-open .map-free-area {
		bottom: 45%;
	}

	.sheet-open :global(.maplibregl-ctrl-bottom-right) {
		bottom: 45%;
	}

	@media (max-height: 599px) and (max-width: 1023.98px) {
		.sheet-open .map-free-area,
		.sheet-open :global(.maplibregl-ctrl-bottom-right) {
			bottom: 0;
		}

		.sheet-open .map-free-area,
		.sheet-open .map-ui-left {
			inset-inline-start: calc(20rem + 0.75rem);
		}
	}

	@media (min-width: 1024px) {
		.map-free-area {
			inset-inline-start: var(--map-float-gutter);
		}

		.map-page-drawer {
			display: block;
			position: relative;
		}

		.drawer-content {
			width: 100%;
			height: 100%;
		}

		.drawer-side {
			pointer-events: none;
			visibility: visible;
			opacity: 1;
			position: absolute;
			inset: 0;
			width: 100%;
			height: 100%;
			overflow: visible;
			background: transparent;
			z-index: 30;
		}

		.drawer-overlay {
			display: none;
		}

		.drawer-side > .map-controls-panel {
			pointer-events: auto;
			translate: 0;
			will-change: transform;
			width: var(--map-float-width);
			height: calc(100% - (var(--map-float-inset) * 2));
			max-height: none;
			margin: var(--map-float-inset);
			border-radius: 1rem;
			overflow: visible;
			transition: translate 0.28s cubic-bezier(0.22, 1, 0.36, 1);
		}

		.map-controls-toggle {
			position: absolute;
			top: 50%;
			inset-inline-end: 0;
			translate: calc(100% * var(--map-side)) -50%;
			z-index: 2;
		}

		.map-ui-left,
		.map-ui-center {
			transition-property: left, right;
			transition-duration: 0.28s;
			transition-timing-function: cubic-bezier(0.22, 1, 0.36, 1);
		}

		.map-ui-left {
			inset-inline-start: var(--map-float-gutter);
		}

		.map-ui-center {
			left: calc(50% + (var(--map-float-gutter) / 2 * var(--map-side)));
		}

		.sidebar-collapsed {
			--map-float-gutter: var(--map-float-inset);
		}

		.sidebar-collapsed .drawer-side > .map-controls-panel {
			translate: calc(-1 * var(--map-side) * (var(--map-float-width) + var(--map-float-inset)));
		}

		.sidebar-collapsed .map-controls-toggle {
			border-inline-start-width: 1px;
			border-start-start-radius: 0.75rem;
			border-end-start-radius: 0.75rem;
		}
	}

	:global(.maplibregl-marker.map-pin),
	:global(.mapboxgl-marker.map-pin) {
		pointer-events: none;
	}

	:global(.maplibregl-marker.map-pin .map-pin-hit),
	:global(.mapboxgl-marker.map-pin .map-pin-hit) {
		pointer-events: auto;
	}
</style>
