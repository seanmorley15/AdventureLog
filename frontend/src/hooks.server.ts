import {
	sequence,
	type Handle,
	type HandleFetch,
	type HandleServerError
} from '@sveltejs/kit/hooks';
import { themes } from '#lib';
import { TIMEZONE_COOKIE } from '#lib/device-timezone.js';
import { supportedLocale, textDirection } from '#lib/i18n-locales.js';
import {
	clearSessionCookie,
	getServerEndpoint,
	setSessionFromResponse
} from '#lib/index.server.js';
import { climbsPath } from '#lib/server/path-guard.js';

const ALLOWED_THEME_NAMES = new Set(themes.map((theme) => theme.name));

/** Routes handled by the Django proxy (`routes/api/[...path]`). */
export function isBackendProxyPath(pathname: string): boolean {
	return pathname.startsWith('/api/');
}

/** Pages built to be shown inside other websites (`routes/embed/`). */
export function isEmbedPath(pathname: string): boolean {
	return pathname.startsWith('/embed/');
}

/** Route parameters go into backend addresses (the /api proxy, `[id]` pages): none may leave its place. */
export const pathGuardHook: Handle = async ({ event, resolve }) => {
	if (Object.values(event.params).some((param) => param && climbsPath(param))) {
		return Response.json({ detail: 'Invalid path.', code: 'invalid_path' }, { status: 400 });
	}
	return await resolve(event);
};

export const authHook: Handle = async ({ event, resolve }) => {
	event.cookies.delete('csrftoken', { path: '/' });
	event.locals.subscription = null;
	event.locals.hasAccess = true;
	event.locals.cloudMode = false;
	event.locals.pendingInviteCount = 0;
	event.locals.unreadCommentCount = 0;
	event.locals.unreadNotificationCount = 0;

	try {
		if (event.url.pathname.startsWith('/immich/')) {
			return await resolve(event);
		}

		// The /api routes only proxy to Django, which authenticates the session
		// itself. Looking the user up here would add a backend round-trip to every call.
		if (isBackendProxyPath(event.url.pathname)) {
			event.locals.user = null;
			return await resolve(event);
		}

		// An embed is shown to anyone, whoever is signed in here: it never reads the session.
		if (isEmbedPath(event.url.pathname)) {
			event.locals.user = null;
			return await resolve(event);
		}

		const sessionid = event.cookies.get('sessionid');

		if (!sessionid) {
			event.locals.user = null;
			return await resolve(event);
		}

		const serverEndpoint = getServerEndpoint();
		const cookie = event.request.headers.get('cookie') || '';

		const userFetch = await event.fetch(`${serverEndpoint}/api/account/`, {
			headers: { cookie }
		});

		if (!userFetch.ok) {
			if (userFetch.status === 429 || userFetch.status >= 500) {
				event.locals.user = null;
				return await resolve(event);
			}

			event.locals.user = null;
			clearSessionCookie(event);
			return await resolve(event);
		}

		const payload = await userFetch.json();
		event.locals.user = payload.user || null;
		event.locals.subscription = payload.subscription || null;
		event.locals.hasAccess = payload.has_access ?? true;
		event.locals.cloudMode = payload.cloud_mode ?? false;
		event.locals.pendingInviteCount = payload.pending_invite_count ?? 0;
		event.locals.unreadCommentCount = payload.unread_comment_count ?? 0;
		event.locals.unreadNotificationCount = payload.unread_notification_count ?? 0;
		setSessionFromResponse(event, userFetch);
	} catch (error) {
		console.error('Error in authHook:', error);
		event.locals.user = null;
		event.locals.subscription = null;
		event.locals.hasAccess = true;
		event.locals.cloudMode = false;
		// Preserve session on transient network errors — do not force logout.
	}

	return await resolve(event);
};

/** Let other websites frame the embed pages, and nothing else. */
export const embedHook: Handle = async ({ event, resolve }) => {
	const response = await resolve(event);
	if (isEmbedPath(event.url.pathname)) {
		response.headers.set('Content-Security-Policy', 'frame-ancestors *');
		response.headers.delete('X-Frame-Options');
	}
	return response;
};

export const themeHook: Handle = async ({ event, resolve }) => {
	const candidate = event.url.searchParams.get('theme') || event.cookies.get('colortheme');
	const theme = candidate && ALLOWED_THEME_NAMES.has(candidate) ? candidate : null;

	// Without a choice the attribute goes: light or dark then follows the visitor's system.
	return await resolve(event, {
		transformPageChunk: ({ html }) =>
			html.replace(' data-theme=""', theme ? ` data-theme="${theme}"` : '')
	});
};

export const i18nHook: Handle = async ({ event, resolve }) => {
	// Only a language the app has: a stale or hand-edited cookie falls back like no cookie.
	const locale = supportedLocale(event.cookies.get('locale'));
	if (!locale) {
		return await resolve(event);
	}
	event.locals.locale = locale;
	return await resolve(event, {
		transformPageChunk: ({ html }) =>
			html.replace('<html lang="en"', `<html lang="${locale}" dir="${textDirection(locale)}"`)
	});
};

export const handle = sequence(pathGuardHook, authHook, embedHook, themeHook, i18nHook);

/** `Area/City`, `UTC` or `Etc/GMT+5`: nothing else goes into a header. Django checks that it exists. */
const TIMEZONE_RE = /^[A-Za-z0-9_+/-]{1,50}$/;

/** Every call a page or the proxy makes to Django says which time zone the visitor's device is in. */
export const handleFetch: HandleFetch = async ({ event, request, fetch }) => {
	const timezone = event.cookies.get(TIMEZONE_COOKIE);
	if (
		timezone &&
		TIMEZONE_RE.test(timezone) &&
		new URL(request.url).origin === new URL(getServerEndpoint()).origin
	) {
		request.headers.set('X-AdventureLog-Timezone', timezone);
	}
	return fetch(request);
};

/**
 * An error nobody planned for (a crash, not an `error()` the code raised on purpose): the page
 * gets SvelteKit's safe message plus a short reference, and the details, which can contain
 * anything, go only to the server log under that same reference. Expected errors, such as a
 * missing page, pass through untouched.
 */
export const handleError: HandleServerError = (input) => {
	if (input.kind !== 'unknown') return;
	const errorId = crypto.randomUUID().slice(0, 8);
	console.error(
		`[${errorId}] ${input.event.request.method} ${input.event.url.pathname}`,
		input.error
	);
	return { errorId };
};
