import { error, redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { requireUser } from '#lib/index.server.js';
const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
const serverEndpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

// Profiles live at /profile/<username>; keep old links working.
export const GET: RequestHandler = async (event) => {
	requireUser(event);
	const res = await fetch(`${serverEndpoint}/api/users/${event.params.uuid}/`, {
		headers: {
			Cookie: `sessionid=${event.cookies.get('sessionid')}`
		}
	});
	if (!res.ok) throw error(404, 'User not found');
	const user = await res.json();
	if (!user?.username) throw error(404, 'User not found');
	throw redirect(302, `/profile/${encodeURIComponent(user.username)}`);
};
