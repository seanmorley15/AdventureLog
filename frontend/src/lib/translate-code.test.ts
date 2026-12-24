import { describe, expect, it } from 'vitest';
import { translateCode } from './translate-code';

// As svelte-i18n does: an unknown key comes back as it is.
const texts: Record<string, string> = {
	'auth.username_taken': 'That username is taken.',
	'auth.signup_error': 'Could not sign up.'
};
const translate = (key: string) => texts[key] ?? key;

describe('translateCode', () => {
	it('gives the text of a code the app knows', () => {
		expect(translateCode(translate, 'auth.username_taken', 'auth.signup_error')).toBe(
			'That username is taken.'
		);
	});

	it('falls back for a code it does not know, or none at all', () => {
		for (const key of ['auth.brand_new_code', '', null, undefined]) {
			expect(translateCode(translate, key, 'auth.signup_error')).toBe('Could not sign up.');
		}
	});
});
