import type { PageServerLoad } from './$types';
import { failLoad, requireUser } from '#lib/index.server.js';
const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
const serverEndpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

export const load = (async (event) => {
	requireUser(event);
	const sessionId = event.cookies.get('sessionid');

	const res = await fetch(`${serverEndpoint}/api/users/`, {
		headers: {
			Cookie: `sessionid=${sessionId}`
		}
	});
	if (!res.ok) {
		failLoad(event, res.status, 'Failed to load users');
	}
	const data = await res.json();
	return {
		props: {
			users: data
		}
	};
}) satisfies PageServerLoad;
