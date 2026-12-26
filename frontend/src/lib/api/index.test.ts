import { describe, expect, it } from 'vitest';
import { addMessages, init } from 'svelte-i18n';
import en from '../../locales/en.json';
import {
	apiErrorCode,
	apiErrorMessage,
	DRF_DEFAULT_PERMISSION_DENIED,
	TRANSLATED_ERROR_CODES
} from './index';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

describe('apiErrorMessage', () => {
	it('says a known code in the app language, not the server English', () => {
		const body = {
			detail:
				'Other people travelled on this visit. Delete it for everyone (for_everyone=1) to remove it.',
			code: 'visit_has_travelers'
		};
		const message = apiErrorMessage(body, 'Failed');
		expect(message).toBe(en.api_errors.visit_has_travelers);
		expect(message).not.toContain('for_everyone');
	});

	it('has a translated message for every mapped code', () => {
		for (const [code, key] of Object.entries(TRANSLATED_ERROR_CODES)) {
			const [group, name] = key.split('.');
			const text = (en as unknown as Record<string, Record<string, string>>)[group]?.[name];
			expect(text, code).toBeTruthy();
			const detail = code === 'permission_denied' ? DRF_DEFAULT_PERMISSION_DENIED : 'x';
			expect(apiErrorMessage({ detail, code }, 'Failed')).toBe(text);
		}
	});

	it("translates permission_denied only for DRF's generic message", () => {
		expect(
			apiErrorMessage(
				{ detail: 'You do not have permission to perform this action.', code: 'permission_denied' },
				'Failed'
			)
		).toBe(en.api_errors.permission_denied);
		expect(apiErrorMessage({ code: 'permission_denied' }, 'Failed')).toBe(
			en.api_errors.permission_denied
		);
		// Every PermissionDenied has this code; a specific message says more than the generic one.
		const specific = 'Only the owner can delete this location.';
		expect(apiErrorMessage({ detail: specific, code: 'permission_denied' }, 'Failed')).toBe(
			specific
		);
	});

	it('covers the traveler, visit edit, confirm, permission, quota and collection-owner codes', () => {
		expect(Object.keys(TRANSLATED_ERROR_CODES).sort()).toEqual(
			[
				'media_quota_exceeded',
				'no_visits_to_take',
				'not_a_traveler',
				'owner_not_in_collection',
				'permission_denied',
				'traveler_not_allowed',
				'traveler_removal_not_allowed',
				'traveler_required',
				'visit_has_travelers',
				'visit_not_editable',
				'visit_not_in_trip'
			].sort()
		);
	});

	it("shows the server's detail for any other code", () => {
		expect(apiErrorMessage({ detail: 'Not found.', code: 'not_found' }, 'Failed')).toBe(
			'Not found.'
		);
	});

	it('falls back to the first field message, then the fallback', () => {
		expect(apiErrorMessage({ code: 'invalid', fields: { name: ['Too long.'] } }, 'Failed')).toBe(
			'Too long.'
		);
		expect(apiErrorMessage(null, 'Failed')).toBe('Failed');
		expect(apiErrorMessage({}, 'Failed')).toBe('Failed');
	});
});

describe('apiErrorCode', () => {
	it('returns the top-level code', () => {
		expect(apiErrorCode({ code: 'visit_not_editable' })).toBe('visit_not_editable');
	});

	it('uses the field code when the top-level code is validation_error', () => {
		expect(
			apiErrorCode({
				code: 'validation_error',
				fields: { day_count: ['x'], code: ['destination_required'] }
			})
		).toBe('destination_required');
	});

	it('keeps validation_error when no field code is given', () => {
		expect(apiErrorCode({ code: 'validation_error', fields: { name: ['x'] } })).toBe(
			'validation_error'
		);
		expect(apiErrorCode(null)).toBeNull();
		expect(apiErrorCode({})).toBeNull();
	});
});
