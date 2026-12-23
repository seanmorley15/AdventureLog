import { apiErrorMessage } from '#lib/api/index.js';
import type { PageServerLoad } from './$types';
const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
import type { Location } from '#lib/types.js';
import { defaultSortDirection } from '#lib/locations/sort.js';

import type { Actions } from '@sveltejs/kit';
import { backendApiUrl, failLoad, fetchCSRFToken, requireUser } from '#lib/index.server.js';

const serverEndpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

export const load = (async (event) => {
	event.depends('locations:list');

	requireUser(event);
	let count = 0;
	let visitedCount = 0;
	let plannedCount = 0;
	let adventures: Location[] = [];

	let typeString = event.url.searchParams.get('types');

	// If no type is specified, default to 'all'
	if (!typeString) {
		typeString = 'all';
	}

	const include_collections = event.url.searchParams.get('include_collections') || 'true';
	const requestedOrder = event.url.searchParams.get('order_by') || 'updated_at';
	const order_by = ['updated_at', 'created_at', 'name', 'date', 'rating'].includes(requestedOrder)
		? requestedOrder
		: 'updated_at';
	const order_direction =
		event.url.searchParams.get('order_direction') || defaultSortDirection(order_by);
	const q = (event.url.searchParams.get('q') || '').trim();
	const country = (event.url.searchParams.get('country') || '').trim().toUpperCase();
	const region = (event.url.searchParams.get('region') || '').trim();
	const page = event.url.searchParams.get('page') || '1';
	const is_visited = event.url.searchParams.get('is_visited') || 'all';
	const requestedOwnership = event.url.searchParams.get('ownership');
	const ownership =
		requestedOwnership === 'owned' || requestedOwnership === 'shared' ? requestedOwnership : 'all';

	// The page keeps its own URL parameters; the API takes `ordering` and plain filters.
	const params = new URLSearchParams({
		ordering: `${order_direction === 'asc' ? '' : '-'}${order_by}`,
		page
	});
	if (q) params.set('q', q);
	if (country) params.set('country', country);
	if (region) params.set('region', region);
	if (typeString !== 'all') params.set('category', typeString);
	if (is_visited === 'true' || is_visited === 'false') params.set('is_visited', is_visited);
	if (ownership !== 'all') params.set('ownership', ownership);
	if (include_collections === 'false') params.set('in_collection', 'false');

	// The country filter's options: every country, by name.
	let countries: { country_code: string; name: string }[] = [];
	try {
		const countriesRes = await event.fetch(backendApiUrl('/api/countries/'), {
			headers: { Cookie: `sessionid=${event.cookies.get('sessionid')}` }
		});
		if (countriesRes.ok) countries = await countriesRes.json();
	} catch {
		// The filter just has no options.
	}

	let initialFetch = await event.fetch(backendApiUrl('/api/locations/', params.toString()), {
		headers: {
			Cookie: `sessionid=${event.cookies.get('sessionid')}`
		},
		credentials: 'include'
	});

	if (!initialFetch.ok) {
		console.error('Failed to fetch locations', initialFetch.status);
		failLoad(event, initialFetch.status, 'Failed to load locations');
	}
	const res = await initialFetch.json();
	count = res.count;
	visitedCount = res.visited_count ?? 0;
	plannedCount = res.planned_count ?? 0;
	adventures = [...adventures, ...(res.results as Location[])];

	return {
		props: {
			adventures,
			count,
			visitedCount,
			plannedCount,
			order_by,
			order_direction,
			is_visited,
			ownership,
			q,
			country,
			region,
			countries,
			include_collections
		}
	};
}) satisfies PageServerLoad;

export const actions: Actions = {
	image: async (event) => {
		let formData = await event.request.formData();
		let csrfToken = await fetchCSRFToken();
		let sessionId = event.cookies.get('sessionid');
		let res = await fetch(`${serverEndpoint}/api/images/`, {
			method: 'POST',
			headers: {
				Cookie: `csrftoken=${csrfToken}; sessionid=${sessionId}`,
				'X-CSRFToken': csrfToken,
				Referer: event.url.origin // Include Referer header
			},
			body: formData
		});

		// Handle non-JSON responses gracefully (e.g. HTML error pages from backend)
		const contentType = res.headers.get('content-type') || '';
		if (!contentType.includes('application/json')) {
			const text = await res.text();
			console.error(`Image upload failed with status ${res.status}:`, text.substring(0, 200));
			return { error: `Image upload failed (status ${res.status})` };
		}

		let data = await res.json();
		// Callers read `error`; the API's message is `detail`.
		return res.ok
			? data
			: { error: apiErrorMessage(data, `Image upload failed (status ${res.status})`) };
	},
	attachment: async (event) => {
		let formData = await event.request.formData();
		let csrfToken = await fetchCSRFToken();
		let sessionId = event.cookies.get('sessionid');
		let res = await fetch(`${serverEndpoint}/api/attachments/`, {
			method: 'POST',
			headers: {
				Cookie: `csrftoken=${csrfToken}; sessionid=${sessionId}`,
				'X-CSRFToken': csrfToken,
				Referer: event.url.origin // Include Referer header
			},
			body: formData
		});
		let data = await res.json();
		return res.ok ? data : { error: apiErrorMessage(data, 'Attachment upload failed') };
	}
};
