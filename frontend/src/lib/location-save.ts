import { apiErrorMessage } from '#lib/api/index.js';
import { DEFAULT_CURRENCY, normalizeMoneyPayload } from '#lib/money.js';
import type { Location } from '#lib/types.js';

type SaveLocationInput = {
	location: Partial<Location>;
	locationToEdit?: { id: string } | null;
	collectionId?: string | null;
	defaultCurrency?: string;
};

function toFixedCoordinate(value: unknown): number | null {
	if (value === null || value === undefined) return null;
	const parsed = typeof value === 'string' ? Number(value) : Number(value);
	if (Number.isNaN(parsed)) return null;
	return Number(parsed.toFixed(6));
}

/** A link the form cannot save. The form shows it next to the field and keeps the saved link. */
export class InvalidLinkError extends Error {
	constructor(value: string) {
		super(`Not a web address: ${value}`);
		this.name = 'InvalidLinkError';
	}
}

/**
 * The link to save: blank is no link, a bare address like `www.example.com` gets `https://`,
 * and only http(s) links are kept, in the parsed form (`url.href`) the server's URL check accepts.
 * Anything else throws `InvalidLinkError`, never null, so a typo can't wipe the link already saved.
 */
export function normalizeLink(value: string): string | null {
	const trimmed = value.trim();
	if (!trimmed) return null;

	// `name:` starts a scheme, unless a digit follows (a port, as in example.com:8080).
	const hasScheme = /^[a-z][a-z\d+.-]*:(?!\d)/i.test(trimmed);
	let url: URL;
	try {
		url = new URL(hasScheme ? trimmed : `https://${trimmed}`);
	} catch {
		throw new InvalidLinkError(trimmed);
	}
	if (url.protocol !== 'http:' && url.protocol !== 'https:') throw new InvalidLinkError(trimmed);
	// A bare word ("hello") is not an address; a typed http(s):// link may be (http://localhost).
	if (!hasScheme && !url.hostname.includes('.')) throw new InvalidLinkError(trimmed);
	return url.href;
}

function parseApiError(errorData: unknown): string {
	return apiErrorMessage(errorData, 'Failed to save location');
}

export async function saveLocation({
	location,
	locationToEdit = null,
	collectionId = null,
	defaultCurrency = DEFAULT_CURRENCY
}: SaveLocationInput): Promise<Location> {
	const payload: Record<string, any> = {
		...location,
		latitude: toFixedCoordinate(location.latitude),
		longitude: toFixedCoordinate(location.longitude),
		link: normalizeLink(location.link ?? ''),
		description:
			typeof location.description === 'string' && location.description.trim()
				? location.description
				: null
	};

	// Visits are saved on their own through /api/visits/ (the Visits step). The server treats a
	// `visits` list sent with a place as the complete set and deletes every visit left out, so
	// a place opened from a list payload (which has no visits) would lose them all on save.
	delete payload.visits;

	// No category chosen: leave it out and the server files the place under General.
	if (!location.category) delete payload.category;

	const isUpdate = Boolean(locationToEdit?.id);

	// Membership is set on create only. Editing a place never rewrites its collections,
	// so a place shared across trips keeps every link.
	if (collectionId && !isUpdate) {
		payload.collections = [collectionId];
	}
	if (isUpdate) {
		delete payload.collections;
	}

	if (location.price === null || location.price === undefined) {
		payload.price = null;
		payload.price_currency = null;
	} else {
		const normalized = normalizeMoneyPayload(payload, 'price', 'price_currency', defaultCurrency);
		payload.price = normalized.price;
		payload.price_currency = normalized.price_currency;
	}

	const res = await fetch(isUpdate ? `/api/locations/${locationToEdit?.id}` : '/api/locations', {
		method: isUpdate ? 'PATCH' : 'POST',
		headers: {
			'Content-Type': 'application/json'
		},
		body: JSON.stringify(payload)
	});

	if (!res.ok) {
		const errorData = await res.json().catch(() => ({}));
		throw new Error(parseApiError(errorData));
	}

	return res.json();
}
