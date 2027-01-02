import { pushState, replaceState } from '$app/navigation';
import { page } from '$app/state';

export type LocationDrawerTarget = {
	id: string;
	hash: string;
};

/** The drawer is open exactly when the current history entry carries a target in `page.state`. */
export function currentDrawerTarget(): LocationDrawerTarget | null {
	return page.state.locationDrawer ?? null;
}

const LOCATION_PATH = /^\/locations\/([^/]+)\/?$/;

export function parseLocationHref(href: string): LocationDrawerTarget | null {
	if (typeof window === 'undefined') return null;

	let url: URL;
	try {
		url = new URL(href, window.location.origin);
	} catch {
		return null;
	}

	if (url.origin !== window.location.origin) return null;

	const match = url.pathname.match(LOCATION_PATH);
	const id = match?.[1] ? decodeURIComponent(match[1]) : '';
	if (!id) return null;

	return { id, hash: url.hash };
}

// Opening pushes a same-URL history entry whose state holds the target, so Back (which
// SvelteKit handles as a shallow pop that restores the previous state) closes the drawer.
function showTarget(target: LocationDrawerTarget) {
	if (typeof window === 'undefined') return;
	if (currentDrawerTarget()) {
		replaceState('', { locationDrawer: target });
	} else {
		pushState('', { locationDrawer: target });
	}
}

export function openLocationDrawer(id: string, hash = '') {
	showTarget({
		id,
		hash: hash.startsWith('#') || hash === '' ? hash : `#${hash}`
	});
}

/** Closes the drawer from its own controls by stepping back off the entry opening it pushed. */
export function closeLocationDrawer() {
	if (currentDrawerTarget()) history.back();
}

/** Opens the drawer for a location URL. Returns false when the URL is not a location. */
export function openLocationHref(href: string): boolean {
	const target = parseLocationHref(href);
	if (!target) return false;

	const path = window.location.pathname.replace(/\/$/, '');
	if (path === `/locations/${target.id}` && window.location.hash === target.hash) {
		return false;
	}

	showTarget(target);
	return true;
}
