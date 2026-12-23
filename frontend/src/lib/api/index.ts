/**
 * The shapes every AdventureLog API endpoint shares. See backend/server/API.md.
 *
 * `schema.d.ts` is generated from the backend's OpenAPI document (`pnpm run api:types`).
 * Use `Schemas['Name']` for a response or request body; CI fails when it is stale.
 */

import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import type { components } from './schema';

/** Every component of the API schema, by name. */
export type Schemas = components['schemas'];

/** `GET /api/account/`: the signed-in user with subscription and header badges. */
export type Account = Schemas['HostedAccount'];

/** `GET /api/server-info/`. */
export type ServerInfo = Schemas['ServerInfo'];

/** `GET /api/places/search/`. */
export type PlaceSearchResponse = Schemas['PlaceSearchResponse'];

/** `GET /api/locations/suggest/`. */
export type LocationSuggestResponse = Schemas['LocationSuggestResponse'];

/** Every error response: a message for people, a stable code for programs, and per-field messages on 400s. */
export type ApiError = Schemas['Error'] & {
	fields?: Schemas['ValidationError']['fields'];
	[extra: string]: unknown;
};

/** `?page=&page_size=` lists. */
export type Paginated<T> = {
	count: number;
	next: string | null;
	previous: string | null;
	results: T[];
};

/** `?limit=&offset=` lists (search and pickers). */
export type LimitOffset<T> = {
	count: number;
	results: T[];
};

/**
 * Stable error codes whose message the app says in the user's language (keys in en.json): the
 * server's `detail` is English, and some name request parameters (`for_everyone=1`).
 */
export const TRANSLATED_ERROR_CODES = {
	visit_has_travelers: 'api_errors.visit_has_travelers',
	traveler_required: 'api_errors.traveler_required',
	traveler_not_allowed: 'api_errors.traveler_not_allowed',
	not_a_traveler: 'api_errors.not_a_traveler',
	permission_denied: 'api_errors.permission_denied',
	no_visits_to_take: 'api_errors.no_visits_to_take',
	media_quota_exceeded: 'api_errors.media_quota_exceeded',
	traveler_removal_not_allowed: 'api_errors.traveler_removal_not_allowed',
	visit_not_editable: 'api_errors.visit_not_editable',
	visit_not_in_trip: 'api_errors.visit_not_in_trip',
	owner_not_in_collection: 'api_errors.owner_not_in_collection'
} as const satisfies Record<string, string>;

/**
 * DRF's own message for a `PermissionDenied` raised without one (`rest_framework.exceptions`). Every
 * `PermissionDenied` has the code `permission_denied`, most with a specific message of their own, so
 * only this generic one is replaced by the app's translation; a specific one is shown as it is.
 */
export const DRF_DEFAULT_PERMISSION_DENIED = 'You do not have permission to perform this action.';

/** Codes translated only when the server sent no message of its own for them. */
const GENERIC_ONLY: Partial<Record<keyof typeof TRANSLATED_ERROR_CODES, string>> = {
	permission_denied: DRF_DEFAULT_PERMISSION_DENIED
};

/** The translated message for a known code, or null (an unknown code, or i18n not set up, as on the server). */
function translatedCode(code: unknown, detail: unknown): string | null {
	if (typeof code !== 'string' || !Object.hasOwn(TRANSLATED_ERROR_CODES, code)) return null;
	const generic = GENERIC_ONLY[code as keyof typeof TRANSLATED_ERROR_CODES];
	if (generic !== undefined && typeof detail === 'string' && detail && detail !== generic) {
		return null;
	}
	const key = TRANSLATED_ERROR_CODES[code as keyof typeof TRANSLATED_ERROR_CODES];
	try {
		const text = get(t)(key);
		return text && text !== key ? text : null;
	} catch {
		return null;
	}
}

/**
 * The message to show for an error response body: a known code in the app's language, else the
 * server's `detail`, else the first field message, else `fallback`. `permission_denied` is
 * translated only for DRF's generic message (see `DRF_DEFAULT_PERMISSION_DENIED`).
 */
export function apiErrorMessage(data: unknown, fallback: string): string {
	if (!data || typeof data !== 'object') return fallback;
	const body = data as Partial<ApiError>;
	const translated = translatedCode(body.code, body.detail);
	if (translated) return translated;
	if (typeof body.detail === 'string' && body.detail) return body.detail;
	for (const messages of Object.values(body.fields ?? {})) {
		if (Array.isArray(messages) && typeof messages[0] === 'string') return messages[0];
	}
	return fallback;
}

/** The machine-readable code of an error response body, if it has one. */
export function apiErrorCode(data: unknown): string | null {
	if (!data || typeof data !== 'object') return null;
	const body = data as Partial<ApiError>;
	const code = body.code;
	if (code === 'validation_error') {
		// A serializer error that carries its own `code` field: the specific code is in `fields.code`.
		const fieldCode = (body.fields as Record<string, unknown> | undefined)?.code;
		if (Array.isArray(fieldCode) && typeof fieldCode[0] === 'string') return fieldCode[0];
	}
	return typeof code === 'string' ? code : null;
}
