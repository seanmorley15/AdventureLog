import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import { apiErrorMessage } from '#lib/api/index.js';
import type {
	Category,
	Location,
	Lodging,
	PhotoCredit,
	PlaceSearchResult,
	Recommendation,
	RecommendationResponse
} from '#lib/types.js';
import { placeContentImage } from '#lib/images.js';
import type { RecommendationCategory } from '#lib/recommendations/categories.js';

export type PlacesSearchMeta = {
	provider_used?: string;
	providers_attempted?: string[];
	results: PlaceSearchResult[];
	/** The same search with Enter may find more than while typing. */
	more: boolean;
};

export function toPlaceResult(result: Record<string, unknown>): PlaceSearchResult {
	const lat = parseFloat(String(result.lat ?? ''));
	const lng = parseFloat(String(result.lon ?? ''));
	return {
		id: String(result.place_id || `${result.name || 'place'}-${result.lat}-${result.lon}`),
		name: String(result.name ?? ''),
		lat: Number.isFinite(lat) ? lat : 0,
		lng: Number.isFinite(lng) ? lng : 0,
		location: String(result.display_name ?? ''),
		type: result.type ? String(result.type) : undefined,
		category: result.category ? String(result.category) : undefined,
		types: Array.isArray(result.types) ? (result.types as string[]) : [],
		rating: (result.rating as number | null | undefined) ?? null,
		review_count: (result.review_count as number | null | undefined) ?? null,
		photos: Array.isArray(result.photos) ? (result.photos as string[]) : [],
		opening_hours: (result.opening_hours as string[] | null | undefined) ?? null,
		description: (result.description as string | null | undefined) ?? null,
		website: (result.website as string | null | undefined) ?? null,
		phone_number: (result.phone_number as string | null | undefined) ?? null,
		place_id: (result.place_id as string | null | undefined) ?? null,
		osm_id: (result.osm_id as string | null | undefined) ?? null,
		google_maps_url: (result.google_maps_url as string | null | undefined) ?? null,
		powered_by: result.powered_by ? String(result.powered_by) : undefined,
		provider: result.provider
			? String(result.provider)
			: result.powered_by
				? String(result.powered_by)
				: undefined
	};
}

/** Who found it, as shown under search results. */
export function providerLabel(provider?: string | null): string | null {
	const known: Record<string, string> = {
		google: 'Google Maps',
		photon: 'Photon (OpenStreetMap)',
		osm: 'OpenStreetMap',
		nominatim: 'OpenStreetMap',
		mixed: 'Google Maps + OpenStreetMap',
		'google+wikipedia': 'Google Maps + Wikipedia',
		wikipedia: 'Wikipedia'
	};
	return known[(provider || '').trim().toLowerCase()] ?? (provider || null);
}

/** `typing`: a quick search, made while someone types. `near`: what is there comes first. */
export async function searchPlaces(
	query: string,
	typing = false,
	near: { lat: number; lng: number } | null = null
): Promise<PlacesSearchMeta> {
	const params = new URLSearchParams({
		q: query,
		...(typing ? { typing: 'true' } : {}),
		// About a kilometre is enough to find what is nearby.
		...(near ? { lat: near.lat.toFixed(2), lon: near.lng.toFixed(2) } : {})
	});
	const response = await fetch(`/api/places/search/?${params}`);
	const payload = await response.json();
	if (!response.ok) {
		throw new Error(apiErrorMessage(payload, 'Place search failed'));
	}
	if (payload.failed) throw new Error(get(t)('map.search_error'));
	return {
		provider_used: payload.provider_used ?? undefined,
		providers_attempted: payload.providers_attempted,
		more: payload.more ?? false,
		results: (payload.results ?? []).map((r: Record<string, unknown>) => toPlaceResult(r))
	};
}

async function fetchPlaceDetails(place: PlaceSearchResult): Promise<Record<string, unknown>> {
	const params = new URLSearchParams(
		place.place_id ? { place_id: place.place_id, name: place.name } : { osm_id: place.osm_id ?? '' }
	);
	const response = await fetch(`/api/places/details/?${params}`);
	const details = await response.json();
	if (!response.ok) {
		throw new Error(apiErrorMessage(details, 'Unable to fetch place details'));
	}
	return details;
}

// Picking a place and then adding it needs the same details, which Google charges for each time.
const knownDetails = new Map<string, Promise<Record<string, unknown>>>();

function placeDetails(place: PlaceSearchResult): Promise<Record<string, unknown>> {
	const id = (place.place_id || place.osm_id)!;
	const known = knownDetails.get(id);
	if (known) return known;
	const asked = fetchPlaceDetails(place);
	knownDetails.set(id, asked);
	// A failed one may be tried again, and one without a photo: the service for those may have been down.
	asked.then(
		(details) => {
			if (!place.place_id && !(details.photos as string[] | undefined)?.length)
				knownDetails.delete(id);
		},
		() => knownDetails.delete(id)
	);
	return asked;
}

/** The place with what more is known about it: photos, a description, a website, opening hours. */
export async function enrichPlace(place: PlaceSearchResult): Promise<PlaceSearchResult> {
	if (!place.place_id && !place.osm_id) return place;
	try {
		const details = await placeDetails(place);
		return {
			...place,
			// The map's own record has the name in the local language, and no full address.
			name: String((place.place_id && details.name) || place.name),
			location: String((place.place_id && details.formatted_address) || place.location),
			...(place.photos?.length
				? {}
				: {
						photos: (details.photos as string[] | undefined) ?? [],
						photo_credits: (details.photo_credits as PlaceSearchResult['photo_credits']) ?? {}
					}),
			opening_hours:
				(details.opening_hours as string[] | null | undefined) ?? place.opening_hours ?? null,
			types:
				Array.isArray(details.types) && details.types.length > 0
					? (details.types as string[])
					: place.types,
			rating: (details.rating as number | null | undefined) ?? place.rating ?? null,
			review_count:
				(details.review_count as number | null | undefined) ?? place.review_count ?? null,
			description: (details.description as string | null | undefined) ?? place.description ?? null,
			website: (details.website as string | null | undefined) ?? place.website ?? null,
			phone_number:
				(details.phone_number as string | null | undefined) ?? place.phone_number ?? null,
			google_maps_url:
				(details.google_maps_url as string | null | undefined) ?? place.google_maps_url ?? null
		};
	} catch {
		return place;
	}
}

export type NearbyPhoto = { url: string; title: string; credit: PhotoCredit };

/** Free photos taken close to a point (`lat=…&lon=…`), or none when they cannot be loaded. */
export async function photosTakenNear(point: string): Promise<NearbyPhoto[]> {
	try {
		const response = await fetch(`/api/places/nearby-photos/?${point}`);
		return response.ok ? (await response.json()).photos : [];
	} catch {
		return [];
	}
}

export type FormattedLocationData = {
	city?: { name: string; id: string; visited: boolean };
	region?: { name: string; id: string; visited: boolean };
	country?: { name: string; country_code: string; visited: boolean };
	display_name?: string;
	location_name?: string;
	/** The street address, when the point is on a street. */
	address?: string;
	/** The place at the point itself, with its photos and website when they are known. */
	place?: PlaceSearchResult;
	provider?: string;
};

/**
 * Where to go for something you check in to: the street address a search found, not the area
 * around it ("Paris, Île-de-France, FR"). The area stands in when only coordinates were found.
 */
export function exactAddress(found: string | null | undefined, area?: string | null): string {
	const address = (found ?? '').trim();
	const known = address && !/^-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?$/.test(address);
	// As long as the server keeps.
	return ((known ? address : area?.trim()) || address).slice(0, 200);
}

/**
 * What a form field holds once something was found for it: the finding only goes into an empty field,
 * or over what was filled in the last time. What was typed stays.
 */
export function fillBlank(
	current: string,
	lastFilled: string,
	found: string | null | undefined
): string {
	return !current || current === lastFilled ? (found ?? '') : current;
}

/** Where a trip goes: its locations, and where you sleep. */
export function tripPoints(
	trip: { locations?: Location[]; lodging?: Lodging[] } | null | undefined
): [lng: number, lat: number][] {
	return [...(trip?.locations ?? []), ...(trip?.lodging ?? [])]
		.filter((item) => item.latitude && item.longitude)
		.map((item) => [Number(item.longitude), Number(item.latitude)]);
}

/** A map view that shows all of these points: the area of a trip. */
export function viewAround(
	points: [lng: number, lat: number][]
): { center: [number, number]; zoom: number } | null {
	if (!points.length) return null;
	const [lngs, lats] = [points.map((p) => p[0]), points.map((p) => p[1])];
	const [west, east] = [Math.min(...lngs), Math.max(...lngs)];
	const [south, north] = [Math.min(...lats), Math.max(...lats)];
	const span = Math.max(east - west, (north - south) * 2, 0.01);
	return {
		center: [(west + east) / 2, (south + north) / 2],
		zoom: Math.min(12, Math.max(1.5, Math.log2(360 / span)))
	};
}

/** From this zoom on, a map shows one area, such as a city and what is around it. */
const AREA_ZOOM = 8;

/** Where to look for places first: the middle of a map view, unless it shows half the world. */
export function searchArea(
	view: { center: [lng: number, lat: number]; zoom: number } | null
): { lat: number; lng: number } | null {
	if (!view || view.zoom < AREA_ZOOM) return null;
	// Past the date line a map counts on.
	const lng = view.center[0];
	return { lat: view.center[1], lng: Math.abs(lng) > 180 ? lng - 360 * Math.sign(lng) : lng };
}

const NEARBY_DEGREES = 1;

/** The corners of a view of the area with the most results: not of namesakes all over the world. */
export function resultBounds(
	places: { lat: number; lng: number }[]
): [[west: number, south: number], [east: number, north: number]] | null {
	if (!places.length) return null;
	const around = ({ lat, lng }: { lat: number; lng: number }) =>
		places.filter(
			(other) =>
				Math.abs(other.lat - lat) <= NEARBY_DEGREES && Math.abs(other.lng - lng) <= NEARBY_DEGREES
		);
	// With as many in several areas, that of the best result.
	const shown = places
		.map(around)
		.reduce((most, group) => (group.length > most.length ? group : most));
	const [lats, lngs] = [shown.map(({ lat }) => lat), shown.map(({ lng }) => lng)];
	return [
		[Math.min(...lngs), Math.min(...lats)],
		[Math.max(...lngs), Math.max(...lats)]
	];
}

export async function fetchFormattedLocation(
	lat: number,
	lng: number
): Promise<FormattedLocationData | null> {
	try {
		const response = await fetch(`/api/places/reverse/?lat=${lat}&lon=${lng}`);
		if (!response.ok) {
			return null;
		}

		const data = await response.json();
		const providerUsed = data.provider_used || data.provider || null;
		return {
			city: data.city
				? {
						name: data.city,
						id: data.city_id,
						visited: data.city_visited || false
					}
				: undefined,
			region: data.region
				? {
						name: data.region,
						id: data.region_id,
						visited: data.region_visited || false
					}
				: undefined,
			country: data.country
				? {
						name: data.country,
						country_code: data.country_id,
						visited: false
					}
				: undefined,
			display_name: data.display_name,
			location_name: data.location_name,
			address: data.address ?? undefined,
			place: data.place ? { ...toPlaceResult(data.place), lat, lng } : undefined,
			provider: providerUsed
		};
	} catch {
		return null;
	}
}

/** What a clicked point is called: the place there, else the nearest named thing or its area. */
export function nameAtPoint(here: FormattedLocationData | null, lat: number, lng: number): string {
	return (
		here?.place?.name ||
		here?.location_name?.trim() ||
		here?.display_name?.trim() ||
		coordinatePlaceholderName(lat, lng)
	);
}

export function resolveQuickAddLocationLabel(
	formatted: FormattedLocationData | null,
	fallbackLocation = ''
): string {
	return (formatted?.display_name || '').trim() || fallbackLocation.trim() || '';
}

export async function resolveQuickAddPayload(payload: QuickAddPayload): Promise<QuickAddPayload> {
	const formatted = await fetchFormattedLocation(payload.latitude, payload.longitude);
	return {
		...payload,
		location: resolveQuickAddLocationLabel(formatted, payload.location)
	};
}

export type QuickAddPayload = {
	name: string;
	latitude: number;
	longitude: number;
	location: string;
	place_id?: string | null;
	osm_id?: string | null;
	description?: string | null;
	website?: string | null;
	phone_number?: string | null;
	google_maps_url?: string | null;
	photos?: string[];
	type?: string;
	/** Provider place types. Sent for lodging only, to infer its type (hotel, hostel…); never location tags. */
	types?: string[];
	/** The category to file a new location under; the server defaults to "General" when absent. */
	category?: Category | null;
};

export type QuickAddOptions = {
	collectionId?: string | null;
	/** Also place it on the trip day with this date (YYYY-MM-DD). */
	itineraryDate?: string | null;
};

export type QuickAddResult<T> = T & { quick_add_itinerary_item?: Record<string, unknown> };

async function postQuickAdd<T>(
	endpoint: string,
	payload: QuickAddPayload,
	options: QuickAddOptions,
	failure: string,
	extra: Record<string, unknown> = {}
): Promise<QuickAddResult<T>> {
	const body: Record<string, unknown> = {
		name: payload.name,
		latitude: payload.latitude,
		longitude: payload.longitude,
		location: payload.location,
		place_id: payload.place_id,
		osm_id: payload.osm_id,
		description: payload.description,
		website: payload.website,
		phone_number: payload.phone_number,
		google_maps_url: payload.google_maps_url,
		photos: payload.photos || [],
		is_public: false,
		...extra
	};
	if (options.collectionId) body.collection = options.collectionId;
	if (options.itineraryDate) body.itinerary_date = options.itineraryDate;
	if (payload.type) body.type = payload.type;
	if (payload.category) body.category = payload.category;

	const res = await fetch(endpoint, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	});
	if (!res.ok) {
		const errorData = await res.json().catch(() => null);
		throw new Error(apiErrorMessage(errorData, failure));
	}
	return res.json();
}

/** `options` may also be a collection id, as older callers pass. */
export function quickAddLocation(
	payload: QuickAddPayload,
	options: QuickAddOptions | string | null = {}
): Promise<QuickAddResult<Location>> {
	const resolved =
		typeof options === 'string' || options === null ? { collectionId: options } : options;
	return postQuickAdd<Location>(
		'/api/locations/quick-add/',
		payload,
		resolved,
		'Failed to create location'
	);
}

export function quickAddLodging(
	payload: QuickAddPayload,
	options: QuickAddOptions = {}
): Promise<QuickAddResult<Lodging>> {
	return postQuickAdd<Lodging>(
		'/api/lodgings/quick-add/',
		payload,
		options,
		'Failed to create lodging',
		{ types: payload.types ?? [] }
	);
}

/**
 * Quick add keeps only what the person chose: the provider's rating, review count and place types
 * are not sent for a location, so they never become its own rating or tags. Lodging sends `types`
 * to infer its type (`quickAddLodging`).
 */
export function placeToQuickAddPayload(
	place: PlaceSearchResult,
	category: Category | null = null
): QuickAddPayload {
	return {
		name: place.name,
		latitude: place.lat,
		longitude: place.lng,
		location: place.location,
		place_id: place.place_id,
		osm_id: place.osm_id,
		description: place.description,
		website: place.website,
		phone_number: place.phone_number,
		google_maps_url: place.google_maps_url,
		photos: place.photos,
		type: place.type,
		category
	};
}

export function recommendationToQuickAddPayload(
	rec: Recommendation,
	category: Category | null = null
): QuickAddPayload {
	return {
		name: rec.name,
		latitude: rec.latitude,
		longitude: rec.longitude,
		location: rec.address || rec.description || '',
		place_id: rec.place_id,
		osm_id: rec.osm_id,
		description: rec.description,
		website: rec.website,
		phone_number: rec.phone_number,
		google_maps_url: rec.google_maps_url,
		photos: rec.photos,
		types: rec.types,
		category
	};
}

/**
 * A smaller copy of an app Google photo (`/api/places/photo/?...`) for thumbnails.
 * Other addresses are returned unchanged.
 */
export function placePhotoThumbnail(url: string, size = 200): string {
	if (!url.startsWith('/api/places/photo/')) return url;
	const [path, query = ''] = url.split('?');
	const params = new URLSearchParams(query);
	params.set('size', String(size));
	return `${path}?${params.toString()}`;
}

/** Photo URLs to import after save (matches LocationModal quick-start add-details flow). */
export function extractPlacePhotoUrls(
	photos?: string[] | null,
	images?: Array<{ image?: string | null }> | null
): string[] {
	const fromPhotos = (photos ?? []).filter((url) => typeof url === 'string' && url.trim());
	if (fromPhotos.length > 0) {
		return fromPhotos.slice(0, 5);
	}
	return (images ?? [])
		.map((img) => img?.image)
		.filter(
			(url): url is string =>
				typeof url === 'string' && /^(https?:\/\/|\/api\/places\/photo\/)/i.test(url.trim())
		)
		.slice(0, 5);
}

export function placeToLocationPrefill(place: PlaceSearchResult) {
	const photoUrls = extractPlacePhotoUrls(place.photos);
	return {
		id: '',
		name: place.name,
		location: place.location,
		latitude: place.lat,
		longitude: place.lng,
		description: place.description,
		rating: place.rating ?? NaN,
		link: place.website || place.google_maps_url || null,
		tags: place.types?.slice(0, 8) || [],
		photos: photoUrls,
		images: photoUrls.map((url, i) =>
			placeContentImage(`place-${i}`, url, i === 0, place.photo_credits)
		)
	};
}

export function recommendationToLocationPrefill(rec: Recommendation) {
	const photoUrls = extractPlacePhotoUrls(rec.photos);
	return {
		id: '',
		name: rec.name,
		location: rec.address || rec.description || '',
		latitude: rec.latitude,
		longitude: rec.longitude,
		description: rec.description,
		rating: rec.rating ?? NaN,
		link: rec.website || rec.google_maps_url || null,
		tags: rec.types?.slice(0, 8) || [],
		photos: photoUrls,
		images: photoUrls.map((url, i) =>
			placeContentImage(`rec-${i}`, url, i === 0, rec.photo_credits)
		)
	};
}

/** A `LodgingModal` prefill for a recommendation. */
export function recommendationToLodgingPrefill(
	rec: Recommendation,
	userId: string | null | undefined,
	collectionId: string | null
): Lodging {
	return {
		id: '',
		user: userId ?? '',
		name: rec.name,
		type: '',
		description: rec.description,
		rating: rec.rating,
		link: rec.website || rec.google_maps_url || null,
		check_in: null,
		check_out: null,
		timezone: null,
		reservation_number: null,
		price: null,
		price_currency: null,
		latitude: rec.latitude,
		longitude: rec.longitude,
		location: rec.address || rec.description || null,
		is_public: false,
		collection: collectionId,
		collection_name: null,
		created_at: '',
		updated_at: '',
		images: (rec.photos || []).map((url, i) =>
			placeContentImage(`rec-${i}`, url, i === 0, rec.photo_credits)
		),
		attachments: []
	} as Lodging;
}

export function nearbyRadiusOptions(isMetric: boolean): { value: number; label: string }[] {
	return isMetric
		? [
				{ value: 1000, label: '1 km' },
				{ value: 2000, label: '2 km' },
				{ value: 5000, label: '5 km' },
				{ value: 10000, label: '10 km' },
				{ value: 20000, label: '20 km' },
				{ value: 50000, label: '50 km' }
			]
		: [
				{ value: 1609, label: '1 mi' },
				{ value: 3219, label: '2 mi' },
				{ value: 8047, label: '5 mi' },
				{ value: 16093, label: '10 mi' },
				{ value: 32187, label: '20 mi' },
				{ value: 80467, label: '50 mi' }
			];
}

export async function fetchRecommendations(params: {
	lat: number;
	lon: number;
	radius: number;
	category: RecommendationCategory;
	limit?: number;
}): Promise<RecommendationResponse> {
	const searchParams = new URLSearchParams({
		lat: params.lat.toString(),
		lon: params.lon.toString(),
		radius: params.radius.toString(),
		category: params.category
	});
	if (params.limit) searchParams.set('limit', String(params.limit));
	const response = await fetch(`/api/recommendations/?${searchParams.toString()}`);
	const data = await response.json();
	if (!response.ok) {
		throw new Error(apiErrorMessage(data, 'Failed to fetch recommendations'));
	}
	return data as RecommendationResponse;
}

export async function refetchPins(): Promise<import('#lib/types.js').Pin[]> {
	const response = await fetch('/api/locations/pins/');
	if (!response.ok) return [];
	return response.json();
}

/** A /map link that flies to a searched place and opens it, even when /map is already showing. */
export function placeMapUrl(place: PlaceSearchResult, zoom = 14): string {
	const params = new URLSearchParams({
		lat: String(place.lat),
		lng: String(place.lng),
		zoom: String(zoom),
		name: place.name
	});
	if (place.place_id) params.set('place_id', place.place_id);
	else if (place.osm_id) params.set('osm_id', place.osm_id);
	if (place.location) params.set('address', place.location);
	return `/map?${params}`;
}

/** The place a /map link names, or null when it only carries a viewport. */
export function placeFromSearchParams(
	params: Pick<URLSearchParams, 'get'>
): PlaceSearchResult | null {
	const name = params.get('name');
	const lat = parseFloat(params.get('lat') ?? '');
	const lng = parseFloat(params.get('lng') ?? '');
	if (!name || !Number.isFinite(lat) || !Number.isFinite(lng)) return null;
	const placeId = params.get('place_id');
	return {
		id: placeId || `${name}-${lat}-${lng}`,
		name,
		lat,
		lng,
		location: params.get('address') ?? '',
		place_id: placeId || null,
		osm_id: params.get('osm_id')
	};
}

const PLACEHOLDER_PREFIX = 'Location at ';

/** The name given to a clicked point that no place was found for (the server knows it too). */
export function coordinatePlaceholderName(lat: number, lng: number): string {
	return `${PLACEHOLDER_PREFIX}${lat.toFixed(4)}, ${lng.toFixed(4)}`;
}
