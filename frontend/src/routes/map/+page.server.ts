import type { PageServerLoad } from './$types';
const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
import type { Pin, VisitedRegion } from '#lib/types.js';
import { failLoad, requireUser } from '#lib/index.server.js';
const endpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

export const load = (async (event) => {
	requireUser(event);
	const sessionId = event.cookies.get('sessionid');
	const fetchOptions = {
		headers: {
			Cookie: `sessionid=${sessionId}`
		},
		signal: event.request.signal
	};

	// The two requests do not depend on each other: run them together.
	const [pinFetch, visitedRegionsFetch] = await Promise.all([
		event.fetch(`${endpoint}/api/locations/pins/`, fetchOptions),
		event.fetch(`${endpoint}/api/visited-regions/`, fetchOptions)
	]);

	if (!visitedRegionsFetch.ok) {
		console.error('Failed to fetch visited regions', visitedRegionsFetch.status);
		failLoad(event, visitedRegionsFetch.status, 'Failed to load the map');
	}
	if (!pinFetch.ok) {
		console.error('Failed to fetch location pins', pinFetch.status);
		failLoad(event, pinFetch.status, 'Failed to load the map');
	}

	const visitedRegions = (await visitedRegionsFetch.json()) as VisitedRegion[];
	const pins = (await pinFetch.json()) as Pin[];

	return {
		props: {
			visitedRegions,
			pins
		}
	};
}) satisfies PageServerLoad;
