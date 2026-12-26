import { fail, redirect, type RequestEvent } from '@sveltejs/kit';
import { safeNextPath } from '#lib/safe-next.js';
import type { Actions, PageServerLoad, RouteParams } from './$types';
import {
	csrfFail,
	djangoBrowserFetch,
	extractSessionIdFromResponse,
	fetchAuthConfig,
	requireCsrf,
	setSessionFromResponse
} from '#lib/index.server.js';
import { authScene } from '#lib/server/auth-scene.js';
import { hasPendingAllauthFlow } from '#lib/server/allauth-flows.js';
import { getServerEndpoint } from '#lib/server/django-proxy.js';

export const load: PageServerLoad = async (event) => {
	if (event.locals.user) {
		return redirect(302, '/');
	}

	const serverEndpoint = getServerEndpoint();

	let socialProviders: { name: string; url: string; provider: string; usage_required?: boolean }[] =
		[];

	try {
		socialProviders = (await fetchAuthConfig(event.fetch, serverEndpoint)).social_providers;
	} catch {
		// Degrade gracefully — login still works without social providers.
	}

	const usageRequired = socialProviders.length > 0 ? !!socialProviders[0].usage_required : false;

	if (usageRequired && socialProviders.length === 1) {
		return redirect(302, socialProviders[0].url, { external: true });
	}

	return { scene: authScene(event.cookies), socialProviders, socialOnly: usageRequired };
};

export const actions: Actions = {
	default: async (event) => {
		const formData = await event.request.formData();
		const formUsername = formData.get('username');
		const username = formUsername?.toString().toLowerCase();
		const password = formData.get('password');
		const totp = formData.get('totp');

		let csrfToken: string;
		try {
			csrfToken = await requireCsrf();
		} catch {
			return csrfFail();
		}

		const loginFetch = await djangoBrowserFetch(event, '/api/auth/browser/v1/auth/login', {
			method: 'POST',
			csrfToken,
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ username, password })
		});

		if (loginFetch.status === 200) {
			setSessionFromResponse(event, loginFetch);
			return redirect(302, resolvePostLoginRedirect(event));
		}

		if (loginFetch.status === 401) {
			const loginResponse = await loginFetch.json();

			if (hasPendingAllauthFlow(loginResponse, 'verify_email')) {
				return fail(401, {
					message: 'auth.user_email_verification_required',
					email_verification_required: true
				});
			}

			if (hasPendingAllauthFlow(loginResponse, 'mfa_authenticate')) {
				if (!totp) {
					return fail(401, {
						message: 'settings.mfa_required',
						mfa_required: true
					});
				}

				const sessionId = extractSessionIdFromResponse(loginFetch);
				if (!sessionId) {
					return fail(401, {
						message: 'settings.invalid_code',
						mfa_required: true
					});
				}

				const mfaLoginFetch = await djangoBrowserFetch(
					event,
					'/api/auth/browser/v1/auth/2fa/authenticate',
					{
						method: 'POST',
						csrfToken,
						sessionId,
						headers: { 'Content-Type': 'application/json' },
						body: JSON.stringify({ code: totp })
					}
				);

				if (mfaLoginFetch.ok) {
					setSessionFromResponse(event, mfaLoginFetch);
					return redirect(302, resolvePostLoginRedirect(event));
				}

				const mfaLoginResponse = await mfaLoginFetch.json();
				return fail(401, {
					message: mfaLoginResponse.error || 'settings.invalid_code',
					mfa_required: true
				});
			}

			return fail(400, { message: 'auth.login_error' });
		}

		// 400 is a wrong username or password; anything else is not about what was typed.
		return fail(loginFetch.status, {
			message: loginFetch.status === 400 ? 'auth.login_error' : 'settings.generic_error'
		});
	}
};

function resolvePostLoginRedirect(event: RequestEvent<RouteParams, '/login'>): string {
	return safeNextPath(event.url.searchParams.get('next'), event.url.origin) ?? '/';
}
