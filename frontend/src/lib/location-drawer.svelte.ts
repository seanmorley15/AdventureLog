import { pushState } from '$app/navigation';

export type LocationDrawerTarget = {
	id: string;
	hash: string;
};

export const locationDrawer = $state({
	target: null as LocationDrawerTarget | null
});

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

// Opening the drawer adds a history entry so the Back button closes it.
let pushedHistoryEntry = false;

function showTarget(target: LocationDrawerTarget) {
	if (!locationDrawer.target && typeof window !== 'undefined') {
		pushState('', {});
		pushedHistoryEntry = true;
	}
	locationDrawer.target = target;
}

export function openLocationDrawer(id: string, hash = '') {
	showTarget({
		id,
		hash: hash.startsWith('#') || hash === '' ? hash : `#${hash}`
	});
}

/** Closes the drawer from its own controls, and takes its history entry back out. */
export function closeLocationDrawer() {
	locationDrawer.target = null;
	if (pushedHistoryEntry) {
		pushedHistoryEntry = false;
		history.back();
	}
}

/** Closes the drawer because the page is navigating (Back or a link): the history already moved. */
export function dismissLocationDrawer() {
	locationDrawer.target = null;
	pushedHistoryEntry = false;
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
