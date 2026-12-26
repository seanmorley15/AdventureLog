const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
import type { City, Location, Region, VisitedCity } from '#lib/types.js';
import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { requireUser } from '#lib/index.server.js';

const endpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

export const load = (async (event) => {
	const id = event.params.id.toUpperCase();
	const sessionId = event.cookies.get('sessionid');

	requireUser(event);

	const headers = {
		Cookie: `sessionid=${sessionId}`
	};

	const [citiesRes, regionRes, visitsRes] = await Promise.all([
		fetch(`${endpoint}/api/regions/${id}/cities/`, { method: 'GET', headers }),
		fetch(`${endpoint}/api/regions/${id}/`, { method: 'GET', headers }),
		fetch(`${endpoint}/api/visited-cities/?region=${id}`, { method: 'GET', headers })
	]);

	if (!citiesRes.ok) {
		console.error('Failed to fetch regions');
		return redirect(302, '/404');
	}

	if (!regionRes.ok) {
		console.error('Failed to fetch country');
		return { status: 500 };
	}

	if (!visitsRes.ok) {
		console.error('Failed to fetch visited regions');
		return { status: 500 };
	}

	const cities = (await citiesRes.json()) as City[];
	const region = (await regionRes.json()) as Region;
	const visitedCities = (await visitsRes.json()) as VisitedCity[];

	// Your own locations in the region, through the same filter /locations uses.
	let locations: Location[] = [];
	let locationsCount = 0;
	try {
		const locationsRes = await fetch(
			`${endpoint}/api/locations/?region=${encodeURIComponent(id)}&ordering=-updated_at`,
			{ headers: { Cookie: `sessionid=${sessionId}` } }
		);
		if (locationsRes.ok) {
			const body = await locationsRes.json();
			locations = (body.results ?? []) as Location[];
			locationsCount = body.count ?? locations.length;
		}
	} catch {
		// The list is an extra; the page works without it.
	}

	return {
		props: {
			locations,
			locationsCount,
			cities,
			region,
			visitedCities,
			description: null as string | null
		}
	};
}) satisfies PageServerLoad;
