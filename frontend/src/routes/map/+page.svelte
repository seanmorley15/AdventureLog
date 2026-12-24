<script lang="ts">
	import { run } from 'svelte/legacy';

	import { DefaultMarker, Marker, GeoJSON, LineLayer, Popup } from 'svelte-maplibre';
	import type { Map as MapLibreMap } from 'maplibre-gl';
	import MapNearbyRadiusLayer from '#lib/components/map/MapNearbyRadiusLayer.svelte';
	import { onDestroy, onMount, untrack } from 'svelte';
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
	import { afterNavigate, goto } from '$app/navigation';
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
		placeFromSearchParams,
		fetchRecommendations,
		nearbyRadiusOptions,
		placeToLocationPrefill,
		placeToQuickAddPayload,
		quickAddLocation,
		recommendationToLodgingPrefill,
		recommendationToLocationPrefill,
		recommendationToQuickAddPayload,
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
	import MapSearchBar from '#lib/components/map/MapSearchBar.svelte';
	import {
		RECOMMENDATION_CATEGORIES,
		isLodgingRecommendation,
		type RecommendationCategory
	} from '#lib/recommendations/categories.js';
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
	let sidebarCollapsed = $state(false);
	let sidebarMode: 'controls' | 'preview' = $state('controls');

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
	let mapViewportEl: HTMLElement | null = $state(null);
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
	let searchMode: MapSearchMode = $state('my');
	let searchQuery = $state('');
	let selected = $state<MapSelection | null>(null);
	let selectedPlace: PlaceSearchResult | null = $state(null);
	let recommendations: Recommendation[] = $state([]);
	// Nearby results saved this session; the list stays so the next one is a click away.
	let addedRecIds = $state(new Set<string>());
	let recCategory = $state<RecommendationCategory>('attractions');
	let recRadius = $state(5000);
	let recLoading = $state(false);
	let recError: string | null = $state(null);
	let showSearchThisArea = $state(false);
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

	async function fetchAllActivities() {
		const response = await fetch('/api/activities');
		// A day activity logged onto a visit comes with its copy: draw the track once.
		activities = withoutDrawnCopies(await response.json());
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

	function revealSidebar() {
		sidebarOpen = true;
		sidebarCollapsed = false;
	}

	async function loadPreviewForPin(pinId: string) {
		selected = { kind: 'pin', pinId };
		selectedPlace = null;
		sidebarMode = 'preview';
		revealSidebar();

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
		sidebarMode = 'controls';
	}

	function handlePinClick(pinId: string, setActive: (v: boolean) => void) {
		setActive(true);
		loadPreviewForPin(pinId);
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
		sidebarMode = 'preview';
		revealSidebar();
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
			mapViewportEl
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

	function flyTo(lat: number, lng: number, zoom = 14) {
		if (mapInstance) {
			mapInstance.easeTo({ center: [lng, lat], zoom, duration: 600 });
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
		revealSidebar();
		flyTo(lat, lng);
		await loadPreviewForPin(pin.id);
	}

	async function handleSelectPlace(event: CustomEvent<{ place: PlaceSearchResult }>) {
		await selectPlace(event.detail.place);
	}

	async function selectPlace(place: PlaceSearchResult) {
		selectedPlace = place;
		selected = { kind: 'place', place };
		sidebarMode = 'preview';
		revealSidebar();
		flyTo(place.lat, place.lng);
		if (place.place_id) {
			place = await enrichPlace(place);
			selectedPlace = place;
			selected = { kind: 'place', place };
		}
	}

	function selectRecommendation(item: Recommendation) {
		selected = { kind: 'recommendation', item };
		sidebarMode = 'preview';
		revealSidebar();
		flyTo(item.latitude, item.longitude, 15);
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

	async function searchThisArea() {
		if (!mapInstance) return;
		const { lat, lng } = getMapViewportCenter(mapInstance, mapViewportEl);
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
		const { zoom } = e.detail;
		const center = mapInstance ? getMapViewportCenter(mapInstance, mapViewportEl) : e.detail.center;
		viewportCenter = { lng: center.lng, lat: center.lat };
		// Do not update mapCenter/mapZoom here — that re-triggers FullMap easeTo and locks the map.
		persistMapView(center.lat, center.lng, zoom);
		updateUrlParams(center.lat, center.lng, zoom);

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
		if (selected?.kind === 'place' || selected?.kind === 'recommendation') return;
		newMarker = { lngLat: e.detail.lngLat };
		newLongitude = e.detail.lngLat.lng;
		newLatitude = e.detail.lngLat.lat;
	}

	function newAdventure() {
		initialLatLng = { lat: newLatitude!, lng: newLongitude! };
		modalLocationPrefill = null;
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

	async function openModalFromSelection() {
		initialLatLng = null;
		if (selected?.kind === 'place') {
			let place = selectedPlace ?? selected.place;
			if (place.place_id) {
				place = await enrichPlace(place);
				selectedPlace = place;
				selected = { kind: 'place', place };
			}
			modalLocationPrefill = {
				...placeToLocationPrefill(place),
				visits: [],
				collections: [],
				user: data.user ?? null,
				category: null,
				attachments: [],
				trails: [],
				is_public: false,
				is_visited: false
			} as Location;
		} else if (selected?.kind === 'recommendation') {
			modalLocationPrefill = {
				...recommendationToLocationPrefill(selected.item),
				visits: [],
				collections: [],
				user: data.user ?? null,
				category: null,
				attachments: [],
				trails: [],
				is_public: false,
				is_visited: false
			} as Location;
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
					? placeToQuickAddPayload(selected.place, placeCategory.current)
					: recommendationToQuickAddPayload(selected.item, placeCategory.current);
			const resolved = await resolveQuickAddPayload(payload);
			const created = await quickAddLocation(resolved);
			addToast('success', $t('map.quick_add'), undefined, {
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
			recommendations = [];
			recError = null;
			showSearchThisArea = false;
		}
	}

	function handleKeydown(e: KeyboardEvent) {
		if (e.key === 'Escape') clearSelection();
	}

	// A place named in the URL (Ctrl+K) opens, whether we just arrived or were already on /map.
	afterNavigate(() => {
		const place = placeFromSearchParams(page.url.searchParams);
		if (!place) return;
		void selectPlace(place);
		// Applied once: drop the place params so Back or a reload doesn't select it again.
		// The view (lat, lng, zoom) and anything else stays.
		// Plain history API: kit's replaceState throws if this runs before the router has started.
		const url = new URL(window.location.href);
		for (const key of ['name', 'place_id', 'address']) url.searchParams.delete(key);
		history.replaceState(history.state, '', `${url.pathname}${url.search}${url.hash}`);
	});

	onMount(() => {
		return () => {
			if (updateUrlTimeout) clearTimeout(updateUrlTimeout);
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
		if (showActivities && activities.length === 0) fetchAllActivities();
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
		if (syncViewportFromProps || !mapInstance) return;
		queueMicrotask(refreshMapLayout);
	});
</script>

<svelte:head>
	<title>{$t('navbar.map')} · AdventureLog</title>
	<meta name="description" content="View your travels on a map." />
</svelte:head>

<svelte:window onkeydown={handleKeydown} />

<div
	bind:this={mapPageEl}
	class={[
		'map-page w-full h-[calc(100dvh-4rem)] min-h-[24rem] bg-base-200 overflow-hidden',
		sidebarCollapsed && 'sidebar-collapsed'
	]}
>
	<div class="drawer map-page-drawer h-full w-full">
		<input id="map-drawer" type="checkbox" class="drawer-toggle" bind:checked={sidebarOpen} />

		<div
			class="drawer-content relative h-full min-h-0 w-full overflow-hidden"
			bind:this={mapViewportEl}
		>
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
											class="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 opacity-0 pointer-events-none group-hover:opacity-100 group-focus-within:opacity-100 transition-all duration-200 z-[9999]"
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
					class="absolute bottom-6 left-3 z-10 pointer-events-auto card card-sm bg-base-100 shadow-md border border-base-300"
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
					class="map-ui-center absolute bottom-6 left-1/2 -translate-x-1/2 z-20 w-[calc(100%-1.5rem)] max-w-sm pointer-events-auto"
				>
					<div
						class="bg-base-100/95 backdrop-blur-lg rounded-2xl shadow-xl border border-base-300 p-3 flex items-center gap-3"
						role="dialog"
						aria-label={$t('map.new_location_here')}
					>
						<div class="p-2 bg-primary/10 rounded-lg shrink-0">
							<PinIcon class="w-5 h-5 text-primary" />
						</div>
						<div class="min-w-0 flex-1">
							<p class="text-sm font-semibold leading-tight">{$t('map.new_location_here')}</p>
							<p class="text-xs text-base-content/70 font-mono truncate">
								{newMarker.lngLat.lat.toFixed(5)}, {newMarker.lngLat.lng.toFixed(5)}
							</p>
						</div>
						<button
							type="button"
							class="btn btn-primary btn-sm gap-1 shrink-0"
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

			<!-- Floating map toolbar -->
			<div
				class="map-ui-left absolute top-3 left-3 right-3 z-20 flex flex-col gap-2 lg:flex-row lg:flex-wrap lg:items-start pointer-events-none min-w-0"
			>
				<div
					class="relative z-10 flex items-start gap-1.5 lg:gap-2 min-w-0 w-full lg:flex-1 lg:max-w-xl pointer-events-none"
				>
					<button
						type="button"
						class="btn btn-ghost btn-square btn-sm bg-base-100/90 shadow-md pointer-events-auto lg:hidden shrink-0 mt-0 relative"
						onclick={() => (sidebarOpen = !sidebarOpen)}
						aria-label={$t('map.map_controls')}
					>
						<Filter class="w-5 h-5" />
						{#if categoryFilterNames.length > 0}
							<span class="absolute top-1 right-1 w-2 h-2 rounded-full bg-primary"></span>
						{/if}
					</button>

					<div
						class="flex-1 min-w-0 pointer-events-auto bg-base-100/90 backdrop-blur-lg rounded-xl shadow-md border border-base-300 p-2 sm:p-2.5"
					>
						<MapSearchBar
							mode={searchMode}
							bind:query={searchQuery}
							{filteredPins}
							randomDisabled={randomEligiblePins.length === 0}
							on:modeChange={(e) => handleSearchModeChange(e.detail)}
							on:queryChange={(e) => (searchQuery = e.detail)}
							on:selectPin={handleSelectPin}
							on:selectPlace={handleSelectPlace}
							on:random={selectRandomLocation}
						/>
					</div>
					{#if searchMode === 'nearby'}
						<div
							class="absolute top-full left-1/2 -translate-x-1/2 mt-2 pointer-events-none flex justify-center"
						>
							{#if recLoading}
								<div
									class="bg-base-100/95 backdrop-blur-md rounded-full px-4 py-2 shadow-lg border border-base-300/80 flex items-center gap-2.5 whitespace-nowrap"
								>
									<span class="loading loading-spinner loading-sm text-primary"></span>
									<span class="text-sm font-medium text-base-content"
										>{$t('map.searching_nearby')}</span
									>
								</div>
							{:else if showSearchThisArea}
								<button
									type="button"
									class="btn btn-primary btn-sm shadow-lg pointer-events-auto gap-2 whitespace-nowrap"
									onclick={searchThisArea}
								>
									<Compass class="w-4 h-4" />
									{$t('map.search_this_area')}
								</button>
							{/if}
						</div>
					{/if}
				</div>

				<div
					class="flex items-center gap-2 justify-end w-full lg:w-auto lg:ml-auto pointer-events-none shrink-0"
				>
					<div class="pointer-events-auto shrink-0">
						<MapFloatingControls
							embedded
							map={mapInstance}
							bind:basemapType
							fullscreenTarget={mapPageEl}
						/>
					</div>
				</div>
			</div>
		</div>

		<!-- Sidebar: overlay drawer on mobile, floating panel on desktop -->
		<div class="drawer-side z-40">
			<label
				for="map-drawer"
				class="drawer-overlay lg:hidden"
				class:pointer-events-none={!sidebarOpen}
				aria-hidden={!sidebarOpen}
			></label>
			<div
				class="map-controls-panel w-80 h-full max-h-[calc(100dvh-4rem)] bg-base-100/95 backdrop-blur-xl flex flex-col overflow-hidden lg:overflow-visible border-base-300/80 lg:border"
			>
				<button
					type="button"
					class="map-controls-toggle hidden lg:grid place-items-center h-10 w-8 bg-base-100/95 backdrop-blur-xl border border-base-300/80 border-l-0 rounded-r-xl text-base-content/70 hover:text-base-content hover:bg-base-200/80"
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
					class="p-6 flex-1 min-h-0 h-full flex flex-col overflow-hidden lg:rounded-[inherit]"
				>
					{#if sidebarMode === 'preview'}
						<div class="flex items-center gap-2 mb-4 shrink-0">
							<div class="p-2 bg-primary/10 rounded-lg">
								<PinIcon class="w-5 h-5 text-primary" />
							</div>
							<h2 class="text-lg font-bold">{$t('map.preview_panel')}</h2>
						</div>
						<div class="flex-1 min-h-0 overflow-hidden flex flex-col min-w-0">
							<MapDetailPanel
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
						</div>
					{:else}
						<div class="flex items-center gap-3 mb-6 shrink-0">
							<div class="p-2 bg-primary/10 rounded-lg">
								<Filter class="w-6 h-6 text-primary" />
							</div>
							<h2 class="text-xl font-bold">{$t('map.map_controls')}</h2>
						</div>

						<div class="flex-1 overflow-y-auto min-h-0 space-y-4">
							<div class="card bg-base-200/50 p-3">
								<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
									<MapIcon class="w-5 h-5" />
									{$t('map.stats')}
								</h3>
								<div class="grid grid-cols-3 gap-2">
									<div class="text-center min-w-0">
										<div class="text-[10px] uppercase tracking-wide text-base-content/70 truncate">
											{$t('locations.locations')}
										</div>
										<div class="text-lg font-bold leading-tight">{totalAdventures}</div>
									</div>
									<div class="text-center min-w-0">
										<div class="text-[10px] uppercase tracking-wide text-base-content/70 truncate">
											{$t('adventures.visited')}
										</div>
										<div class="text-lg font-bold leading-tight text-success">
											{visitedAdventures}
										</div>
									</div>
									<div class="text-center min-w-0">
										<div class="text-[10px] uppercase tracking-wide text-base-content/70 truncate">
											{$t('adventures.planned')}
										</div>
										<div class="text-lg font-bold leading-tight text-info">{plannedAdventures}</div>
									</div>
								</div>
								{#if totalAdventures > 0}
									<progress
										class="progress progress-primary progress-xs w-full mt-2"
										value={visitedAdventures}
										max={totalAdventures}
									></progress>
								{/if}
							</div>

							{#if searchMode === 'nearby'}
								<div class="card bg-base-200/50 p-4">
									<h3 class="font-semibold mb-3 flex items-center gap-2">
										<Compass class="w-5 h-5" />
										{$t('map.nearby_controls')}
									</h3>
									<div class="space-y-3">
										<div class="flex flex-col">
											<label class="field-label text-xs" for="rec-category"
												>{$t('map.recommendation_category')}</label
											>
											<select
												id="rec-category"
												class="select select-sm w-full"
												bind:value={recCategory}
											>
												{#each RECOMMENDATION_CATEGORIES as option (option.key)}
													<option value={option.key}>{option.emoji} {$t(option.labelKey)}</option>
												{/each}
											</select>
										</div>
										<div class="flex flex-col">
											<label class="field-label text-xs" for="rec-radius"
												>{$t('map.recommendation_radius')}</label
											>
											<select
												id="rec-radius"
												class="select select-sm w-full"
												bind:value={recRadius}
											>
												{#each recRadiusOptions as opt}
													<option value={opt.value}>{opt.label}</option>
												{/each}
											</select>
										</div>
										<button
											type="button"
											class="btn btn-primary btn-sm w-full"
											disabled={recLoading}
											onclick={searchThisArea}
										>
											{$t('map.search_this_area')}
										</button>
										{#if recError}
											<div class="alert alert-warning alert-soft py-2 text-xs">{recError}</div>
										{:else if recommendations.length > 0}
											<p class="text-xs text-base-content/70">
												{$t('map.recommendations_count', {
													values: { count: recommendations.length }
												})}
											</p>
											<ul class="flex flex-col gap-1 max-h-[22rem] overflow-y-auto -mx-1 px-1">
												{#each recommendations as rec (rec.id)}
													<li>
														<button
															type="button"
															class="w-full flex items-center gap-2.5 rounded-lg p-2 text-left transition-colors hover:bg-base-300/60 {selectedRecId ===
															rec.id
																? 'bg-warning/20 ring-1 ring-warning/50'
																: 'bg-base-100'} {addedRecIds.has(rec.id) ? 'opacity-60' : ''}"
															onmouseenter={() => (hoveredRecId = rec.id)}
															onmouseleave={() => (hoveredRecId = null)}
															onfocus={() => (hoveredRecId = rec.id)}
															onblur={() => (hoveredRecId = null)}
															onclick={() => selectRecommendation(rec)}
														>
															<span
																class="grid place-items-center w-8 h-8 rounded-full bg-accent/20 text-base shrink-0"
																>{recEmoji(rec)}</span
															>
															<span class="min-w-0 flex-1">
																<span class="block text-sm font-medium leading-tight truncate"
																	>{rec.name}</span
																>
																<span
																	class="flex items-center gap-1.5 text-xs text-base-content/70 truncate"
																>
																	{#if rec.rating != null}
																		<span class="font-medium text-base-content"
																			>{rec.rating.toFixed(1)} ★</span
																		>
																	{/if}
																	{#if rec.distance_km != null}
																		<span
																			>{formatDistance(
																				data.user?.measurement_system,
																				rec.distance_km * 1000
																			)}</span
																		>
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
										{/if}
									</div>
								</div>
							{/if}

							<div class="card bg-base-200/50 p-4">
								<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
									<Tag class="w-5 h-5" />
									{$t('adventures.categories')}
								</h3>
								<CategoryFilterDropdown bind:types={typeString} />
							</div>

							<div class="card bg-base-200/50 p-4">
								<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
									<Eye class="w-5 h-5" />
									{$t('map.display_options')}
								</h3>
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
							</div>
						</div>
					{/if}
				</div>
			</div>
		</div>
	</div>
</div>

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
		--map-float-width: 20rem;
		--map-float-gutter: calc(var(--map-float-inset) + var(--map-float-width) + 0.75rem);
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

	@media (min-width: 1024px) {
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
			right: 0;
			translate: 100% -50%;
			z-index: 2;
		}

		.map-ui-left,
		.map-ui-center {
			transition: left 0.28s cubic-bezier(0.22, 1, 0.36, 1);
		}

		.map-ui-left {
			left: var(--map-float-gutter);
		}

		.map-ui-center {
			left: calc(50% + (var(--map-float-gutter) / 2));
		}

		.sidebar-collapsed {
			--map-float-gutter: var(--map-float-inset);
		}

		.sidebar-collapsed .drawer-side > .map-controls-panel {
			translate: calc(-1 * (var(--map-float-width) + var(--map-float-inset)));
		}

		.sidebar-collapsed .map-controls-toggle {
			border-left-width: 1px;
			border-top-left-radius: 0.75rem;
			border-bottom-left-radius: 0.75rem;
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
