import { fail, redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
import type { SlimCollection } from '#lib/types.js';

import type { Actions } from '@sveltejs/kit';
import { failLoad, fetchCSRFToken, requireUser } from '#lib/index.server.js';
import { checkLink } from '#lib';
import { nowAndNext } from '#lib/collections/nowAndNext.js';
import { collectionListQuery } from './listQuery';

const serverEndpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

export const load = (async (event) => {
	// The event's own fetch tells Django the visitor's time zone (`handleFetch`).
	const { fetch } = event;
	requireUser(event);

	const sessionId = event.cookies.get('sessionid');

	const { order_by, order_direction, status, type, page, ordering, params, plain } =
		collectionListQuery(event.url.searchParams);
	const currentPage = parseInt(page);

	// Common headers for all requests
	const headers = {
		Cookie: `sessionid=${sessionId}`
	};

	// The shared and archived tabs show everything, as before: one large page, in the chosen order.
	const allOf = (extra: Record<string, string>) =>
		new URLSearchParams({ ordering, page_size: '1000', ...extra });

	let collectionsRes: Response,
		sharedRes: Response,
		archivedRes: Response,
		invitesRes: Response,
		leadsRes: Response | null;
	try {
		// Execute all API calls in parallel
		[collectionsRes, sharedRes, archivedRes, invitesRes, leadsRes] = await Promise.all([
			fetch(`${serverEndpoint}/api/collections/?${params}`, { headers, credentials: 'include' }),
			fetch(`${serverEndpoint}/api/collections/?${allOf({ membership: 'shared' })}`, { headers }),
			fetch(`${serverEndpoint}/api/collections/?${allOf({ archived: 'true' })}`, { headers }),
			fetch(`${serverEndpoint}/api/collections/invitations/`, { headers }),
			// By status, the trips happening now come first and then the soonest.
			plain
				? fetch(`${serverEndpoint}/api/collections/?ordering=status&page_size=12`, { headers })
				: null
		]);
	} catch (error) {
		console.error('Error fetching data:', error);
		failLoad(event, 502, 'Failed to load collections');
	}

	// Check if main collections request failed (most critical)
	if (!collectionsRes.ok) {
		console.error('Failed to fetch collections:', collectionsRes.status);
		failLoad(event, collectionsRes.status, 'Failed to load collections');
	}

	// Parse responses in parallel
	const [collectionsData, sharedData, archivedData, invitesData, leadsData] = await Promise.all([
		collectionsRes.json(),
		sharedRes.ok ? sharedRes.json() : { results: [] },
		archivedRes.ok ? archivedRes.json() : { results: [] },
		invitesRes.ok ? invitesRes.json() : [],
		leadsRes?.ok ? leadsRes.json() : { results: [] }
	]);

	return {
		props: {
			adventures: collectionsData.results as SlimCollection[],
			leads: nowAndNext(leadsData.results as SlimCollection[]),
			plain,
			next: collectionsData.next,
			previous: collectionsData.previous,
			count: collectionsData.count,
			sharedCollections: sharedData.results as SlimCollection[],
			currentPage,
			order_by,
			order_direction,
			status,
			type,
			archivedCollections: archivedData.results as SlimCollection[],
			invites: invitesData
		}
	};
}) satisfies PageServerLoad;

export const actions: Actions = {
	restoreData: async (event) => {
		if (!event.locals.user) {
			return redirect(302, '/');
		}
		let sessionId = event.cookies.get('sessionid');
		if (!sessionId) {
			return redirect(302, '/');
		}
		try {
			const formData = await event.request.formData();
			const file = formData.get('file') as File | null | undefined;

			if (!file || file.size === 0) {
				return fail(400, { message: 'adventures.no_file_selected' });
			}

			let csrfToken = await fetchCSRFToken();

			// Create FormData for the API request
			const apiFormData = new FormData();
			apiFormData.append('file', file);
			// 'link' reuses places the user already has; 'create' makes new copies.
			const existingLocations = formData.get('existing_locations') === 'create' ? 'create' : 'link';
			apiFormData.append('existing_locations', existingLocations);

			// The import runs in a background job; the page follows it (see lib/jobs.ts).
			let res = await fetch(`${serverEndpoint}/api/collections/import/`, {
				method: 'POST',
				headers: {
					Referer: event.url.origin,
					Cookie: `sessionid=${sessionId}; csrftoken=${csrfToken}`,
					'X-CSRFToken': csrfToken,
					Prefer: 'respond-async'
				},
				body: apiFormData
			});

			if (!res.ok) {
				const errorData = await res.json();
				return fail(res.status, {
					message: 'settings.restore_error',
					values: { detail: errorData.detail ?? '' },
					details: errorData
				});
			}

			if (res.status === 202) {
				const job = await res.json();
				return { success: true, jobId: job.id as string };
			}

			return { success: true };
		} catch (error) {
			console.error('Restore error:', error);
			return fail(500, { message: 'settings.generic_error' });
		}
	}
};
