import type { PageServerLoad } from './$types';
import { requireUser } from '#lib/index.server.js';

const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
const endpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

function formatDate(date: Date): string {
	return date.toISOString().split('T')[0];
}

export const load = (async (event) => {
	const sessionId = event.cookies.get('sessionid');
	requireUser(event);

	// Everything from two months ago on: what comes next may be far ahead. Earlier months load as
	// they are opened.
	const now = new Date();
	const loadedFrom = formatDate(new Date(now.getFullYear(), now.getMonth() - 2, 1));

	const response = await fetch(`${endpoint}/api/calendar/events/?start=${loadedFrom}`, {
		headers: { Cookie: `sessionid=${sessionId}` }
	});

	let initialEvents: unknown[] = [];
	if (response.ok) {
		const payload = await response.json();
		initialEvents = payload.events || [];
	}

	return {
		props: {
			initialEvents,
			loadedFrom,
			failed: !response.ok
		}
	};
}) satisfies PageServerLoad;
