import { error, redirect } from '@sveltejs/kit';
import type { RequestEvent } from '@sveltejs/kit';

type UserEvent = Pick<RequestEvent, 'locals' | 'url'>;

function loginRedirect(event: UserEvent) {
	const next = event.url.pathname + event.url.search;
	const loginUrl = next && next !== '/login' ? `/login?next=${encodeURIComponent(next)}` : '/login';
	return redirect(302, loginUrl);
}

/** Redirect unauthenticated visitors to login. */
export function requireUser(event: UserEvent) {
	if (!event.locals.user) {
		throw loginRedirect(event);
	}
}

/**
 * A page load whose API call failed. An expired session (401) goes to login and comes back;
 * anything else shows the error page instead of pretending the person is signed out.
 */
export function failLoad(event: UserEvent, status: number, message: string): never {
	if (status === 401) throw loginRedirect(event);
	throw error(status >= 400 && status < 600 ? status : 500, message);
}
