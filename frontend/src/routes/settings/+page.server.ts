import { fail, redirect, type Actions } from '@sveltejs/kit';
import type { ServerInfo } from '#lib/api/index.js';
import type { PageServerLoad } from '../$types';
import type {
	APIKey,
	EndurainIntegration,
	ImmichIntegration,
	MediaUsage,
	User,
	WandererIntegration,
	AuthUserSession
} from '#lib/types.js';
import {
	clearSessionCookie,
	djangoBrowserFetch,
	djangoSessionFetch,
	djangoSessionJson,
	failLoad,
	fetchAuthConfig,
	fetchCSRFToken,
	fetchPasswordPolicy,
	getServerEndpoint,
	isPasswordLongEnough,
	mapAllauthPasswordError,
	requireCsrf,
	requireUser
} from '#lib/index.server.js';

const endpoint = getServerEndpoint();

type MFAAuthenticatorResponse = {
	status: number;
	data: {
		type: string;
		created_at: number;
		last_used_at: number | null;
		total_code_count?: number;
		unused_code_count?: number;
	}[];
};

type EmailListResponse = {
	status: number;
	data: { email: string; verified: boolean; primary: boolean }[];
};

type SessionsListResponse = {
	status: number;
	data: AuthUserSession[];
};

type IntegrationsSummary = {
	google_maps: boolean;
	photon?: boolean;
	strava: { global: boolean; user: boolean };
	wanderer: { exists: boolean };
	endurain?: { exists: boolean };
};

export const load: PageServerLoad = async (event) => {
	requireUser(event);

	const sessionId = event.cookies.get('sessionid');

	// User profile is already hydrated in event.locals.user via the auth hook.
	// Fetch everything else in parallel instead of serial round-trips.
	const authConfig = fetchAuthConfig(event.fetch, endpoint);
	const [
		emailResponse,
		mfaAuthenticatorResponse,
		integrations,
		publicUrlJson,
		socialProviders,
		immichIntegration,
		apiKeys,
		mediaUsage,
		passwordPolicy,
		wandererIntegration,
		endurainIntegration,
		sessionsResponse
	] = await Promise.all([
		djangoSessionJson<EmailListResponse>(event, '/api/auth/browser/v1/account/email'),
		djangoSessionJson<MFAAuthenticatorResponse>(
			event,
			'/api/auth/browser/v1/account/authenticators'
		),
		djangoSessionJson<IntegrationsSummary>(event, '/api/integrations/'),
		event
			.fetch(`${endpoint}/api/server-info/`)
			.then(async (res) => (res.ok ? ((await res.json()) as ServerInfo) : null)),
		authConfig.then((config) => config.social_providers),
		djangoSessionJson<ImmichIntegration>(event, '/api/integrations/immich/'),
		djangoSessionJson<APIKey[]>(event, '/api/account/api-keys/').then((data) => data ?? []),
		djangoSessionJson<MediaUsage>(event, '/api/account/media-usage/'),
		authConfig.then((config) => config.password_policy),
		djangoSessionJson<WandererIntegration>(event, '/api/integrations/wanderer/'),
		djangoSessionJson<EndurainIntegration>(event, '/api/integrations/endurain/'),
		djangoSessionJson<SessionsListResponse>(event, '/api/auth/browser/v1/auth/sessions')
	]);

	if (!emailResponse || !integrations || !publicUrlJson) {
		failLoad(event, 502, 'Failed to load settings');
	}

	const authenticators = (mfaAuthenticatorResponse?.data.length ?? 0) > 0;

	return {
		props: {
			emails: emailResponse.data,
			authenticators,
			immichIntegration,
			publicUrl: publicUrlJson.public_url,
			allowPublicAccess: publicUrlJson.allow_public_access ?? true,
			socialProviders,
			googleMapsEnabled: integrations.google_maps,
			photonEnabled: integrations.photon ?? false,
			stravaGlobalEnabled: integrations.strava.global,
			stravaUserEnabled: integrations.strava.user,
			wandererEnabled: integrations.wanderer.exists,
			wandererIntegration,
			endurainEnabled: integrations.endurain?.exists ?? false,
			endurainIntegration,
			apiKeys,
			mediaUsage,
			passwordPolicy,
			sessions: sessionsResponse?.data ?? []
		}
	};
};

export const actions: Actions = {
	changePassword: async (event) => {
		requireUser(event);
		let sessionId = event.cookies.get('sessionid');

		const formData = await event.request.formData();

		const password1 = formData.get('password1') as string | null | undefined;
		const password2 = formData.get('password2') as string | null | undefined;
		let current_password = formData.get('current_password') as string | null | undefined;

		if (password1 !== password2) {
			return fail(400, { changePasswordError: 'settings.password_does_not_match' });
		}

		if (!current_password) {
			current_password = null;
		}

		const passwordPolicy = await fetchPasswordPolicy(event.fetch, endpoint);
		if (password1 && !isPasswordLongEnough(password1, passwordPolicy)) {
			return fail(400, {
				changePasswordError: 'auth.password_too_short',
				changePasswordValues: { min: passwordPolicy.min_length }
			});
		}

		let csrfToken: string;
		try {
			csrfToken = await requireCsrf();
		} catch {
			return fail(500, { changePasswordError: 'settings.csrf_failed' });
		}

		const body = current_password
			? { current_password, new_password: password1 }
			: { new_password: password1 };

		const res = await djangoBrowserFetch(event, '/api/auth/browser/v1/account/password/change', {
			method: 'POST',
			csrfToken,
			sessionId,
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body)
		});

		if (!res.ok) {
			const errorResponse = await res.json();
			const mapped = mapAllauthPasswordError(errorResponse, {
				minLength: passwordPolicy.min_length
			});
			return fail(res.status, {
				changePasswordError: mapped.message,
				changePasswordValues: mapped.values
			});
		}

		try {
			await djangoBrowserFetch(event, '/api/auth/browser/v1/auth/session', {
				method: 'DELETE',
				csrfToken,
				sessionId,
				headers: { 'Content-Type': 'application/json' }
			});
		} catch {
			// Still clear the local session after a successful password change.
		}

		clearSessionCookie(event);
		throw redirect(303, '/login');
	},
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
			const confirm = formData.get('confirm') as string | null | undefined;

			if (!file || file.size === 0) {
				return fail(400, { message: 'adventures.no_file_selected' });
			}

			if (confirm !== 'yes') {
				return fail(400, { message: 'settings.confirmation_required' });
			}

			let csrfToken = await fetchCSRFToken();

			const apiFormData = new FormData();
			apiFormData.append('file', file);
			apiFormData.append('confirm', 'yes');

			// The restore runs in a background job; the page follows it (see lib/jobs.ts).
			let res = await fetch(`${endpoint}/api/backup/import/`, {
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
				return { restoreJobId: job.id as string };
			}

			return { success: true };
		} catch (error) {
			console.error('Restore error:', error);
			return fail(500, { message: 'settings.generic_error' });
		}
	},
	deleteAccount: async (event) => {
		if (!event.locals.user) {
			return redirect(302, '/');
		}
		const sessionId = event.cookies.get('sessionid');
		if (!sessionId) {
			return redirect(302, '/');
		}

		const formData = await event.request.formData();
		const confirmation = (formData.get('confirmation') as string | null)?.trim() ?? '';
		const password = (formData.get('password') as string | null)?.trim() ?? '';

		const csrfToken = await fetchCSRFToken();
		const body: { confirmation: string; password?: string } = { confirmation };
		if (password) {
			body.password = password;
		}

		const res = await fetch(`${endpoint}/api/account/`, {
			method: 'DELETE',
			headers: {
				Referer: event.url.origin,
				Cookie: `sessionid=${sessionId}; csrftoken=${csrfToken}`,
				'X-CSRFToken': csrfToken,
				'Content-Type': 'application/json'
			},
			body: JSON.stringify(body)
		});

		if (res.status === 204) {
			clearSessionCookie(event);
			throw redirect(303, '/');
		}

		const error = await res.json().catch(() => ({}));
		const fields = error.fields ?? {};
		if (fields.confirmation || fields.password) {
			const messages = [fields.confirmation, fields.password].filter(Boolean).flat();
			return fail(res.status, {
				deleteAccountError: messages[0] || 'settings.delete_account_error'
			});
		}
		if (res.status === 403) {
			return fail(403, { deleteAccountError: 'settings.delete_account_staff_blocked' });
		}
		return fail(res.status, {
			deleteAccountError: error.detail || 'settings.delete_account_error'
		});
	}
};
