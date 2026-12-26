const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
import type { Country } from '#lib/types.js';
import type { PageServerLoad } from './$types';
import { failLoad, requireUser } from '#lib/index.server.js';

const endpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

export const load = (async (event) => {
	requireUser(event);
	const res = await event.fetch(`${endpoint}/api/countries/`, {
		method: 'GET',
		headers: {
			Cookie: `sessionid=${event.cookies.get('sessionid')}`
		},
		credentials: 'include'
	});
	if (!res.ok) {
		console.error('Failed to fetch countries');
		failLoad(event, res.status, 'Failed to load countries');
	}
	const countries = (await res.json()) as Country[];
	return {
		props: {
			countries
		}
	};
}) satisfies PageServerLoad;
