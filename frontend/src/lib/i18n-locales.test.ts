import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { intlLocale, localeFromCookie, SUPPORTED_LOCALES, supportedLocale } from './i18n-locales';

describe('supportedLocale', () => {
	it('keeps a language the app has, whatever its case', () => {
		expect(supportedLocale('fr')).toBe('fr');
		expect(supportedLocale('PT-BR')).toBe('pt-br');
	});

	it('ignores anything else', () => {
		for (const value of ['xx', '', 'en-US', 'fr;', '%E0%A4%A', null, undefined, 3]) {
			expect(supportedLocale(value), String(value)).toBeNull();
		}
	});

	it('lists exactly the languages the layout registers', () => {
		const layout = readFileSync(join(import.meta.dirname, '../routes/+layout.svelte'), 'utf8');
		const registered = [...layout.matchAll(/register\('([^']+)'/g)].map((m) => m[1]);
		expect([...SUPPORTED_LOCALES].sort()).toEqual(registered.sort());
	});
});

describe('localeFromCookie', () => {
	it('reads a supported locale cookie and ignores an unknown one', () => {
		expect(localeFromCookie('theme=dark; locale=de; x=1')).toBe('de');
		expect(localeFromCookie('locale=klingon')).toBeNull();
		expect(localeFromCookie('theme=dark')).toBeNull();
	});
});

describe('intlLocale', () => {
	it('gives Intl a tag it accepts, or undefined for a malformed one', () => {
		expect(intlLocale('pt-br')).toBe('pt-BR');
		expect(intlLocale('en')).toBe('en');
		expect(intlLocale(null)).toBeUndefined();
		expect(intlLocale('en_US!!')).toBeUndefined();
		// What it guards: these would throw a RangeError.
		expect(() => new Date().toLocaleDateString('en_US!!')).toThrow(RangeError);
		expect(() => new Date().toLocaleDateString(intlLocale('en_US!!'))).not.toThrow();
	});
});
