import { fail, redirect } from '@sveltejs/kit';
import {
	csrfFail,
	djangoBrowserFetch,
	fetchPasswordPolicy,
	isPasswordLongEnough,
	isPasswordResetSuccess,
	mapAllauthPasswordError,
	requireCsrf
} from '#lib/index.server.js';
import type { PageServerLoad, Actions } from './$types';
import { authScene } from '#lib/server/auth-scene.js';
import { getServerEndpoint } from '#lib/server/django-proxy.js';

export const load = (async ({ params, fetch, cookies }) => {
	const key = params.key;
	if (!key) {
		throw redirect(302, '/');
	}
	const endpoint = getServerEndpoint();
	const [passwordPolicy, keyWorks] = await Promise.all([
		fetchPasswordPolicy(fetch, endpoint),
		// Asked first, so nobody picks a password for a link that has expired. Only a clear no counts.
		fetch(`${endpoint}/api/auth/browser/v1/auth/password/reset`, {
			headers: { 'X-Password-Reset-Key': key }
		}).then(
			(response) => response.status !== 400,
			() => true
		)
	]);
	return { passwordPolicy, keyWorks, scene: authScene(cookies) };
}) satisfies PageServerLoad;

export const actions: Actions = {
	default: async (event) => {
		const formData = await event.request.formData();
		const password = formData.get('password');
		const confirm_password = formData.get('confirm_password');
		const key = event.params.key;

		if (!password || !confirm_password) {
			return fail(400, { message: 'auth.both_passwords_required' });
		}

		if (password !== confirm_password) {
			return fail(400, { message: 'settings.password_does_not_match' });
		}

		const passwordPolicy = await fetchPasswordPolicy(event.fetch, getServerEndpoint());
		if (!isPasswordLongEnough(password.toString(), passwordPolicy)) {
			return fail(400, {
				message: 'auth.password_too_short',
				values: { min: passwordPolicy.min_length }
			});
		}

		let csrfToken: string;
		try {
			csrfToken = await requireCsrf();
		} catch {
			return csrfFail();
		}

		const response = await djangoBrowserFetch(event, '/api/auth/browser/v1/auth/password/reset', {
			method: 'POST',
			csrfToken,
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ key, password })
		});

		let body: unknown = null;
		try {
			body = await response.json();
		} catch {
			body = null;
		}

		if (isPasswordResetSuccess(response, body)) {
			return redirect(302, '/login?reset');
		}

		return fail(
			response.status,
			mapAllauthPasswordError(body as Parameters<typeof mapAllauthPasswordError>[0], {
				minLength: passwordPolicy.min_length,
				fallbackKey: 'auth.reset_failed'
			})
		);
	}
};
