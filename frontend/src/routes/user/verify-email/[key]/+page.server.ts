import { redirect } from '@sveltejs/kit';
import { djangoBrowserFetch, requireCsrf, setSessionFromResponse } from '#lib/index.server.js';
import { authScene } from '#lib/server/auth-scene.js';
import type { PageServerLoad } from './$types';

export const load = (async (event) => {
	const scene = authScene(event.cookies);
	const key = event.params.key;
	if (!key) {
		return { verified: false, scene };
	}

	let csrfToken: string;
	try {
		csrfToken = await requireCsrf();
	} catch {
		return { verified: false, scene };
	}

	const verifyFetch = await djangoBrowserFetch(event, '/api/auth/browser/v1/auth/email/verify', {
		method: 'POST',
		csrfToken,
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ key })
	});

	// 200: verified and authenticated (pending login/signup stage continued).
	// 401: verified successfully but not logged in (typical when opening the email link).
	if (verifyFetch.ok) {
		setSessionFromResponse(event, verifyFetch);
		throw redirect(302, '/');
	}

	if (verifyFetch.status === 401) {
		return { verified: true, scene };
	}

	try {
		const errorMessage = await verifyFetch.json();
		console.error('Failed to verify email', errorMessage);
	} catch {
		console.error('Failed to verify email');
	}

	return { verified: false, scene };
}) satisfies PageServerLoad;
