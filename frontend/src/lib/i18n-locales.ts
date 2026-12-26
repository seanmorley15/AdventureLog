/**
 * The languages the app has translations for (registered in `routes/+layout.svelte`), and guards
 * for a locale that comes from outside: the `locale` cookie, or a value handed to `Intl`.
 */
export const SUPPORTED_LOCALES = [
	'en',
	'es',
	'fr',
	'de',
	'it',
	'zh',
	'nl',
	'sv',
	'pl',
	'ko',
	'no',
	'ru',
	'ja',
	'ar',
	'pt',
	'pt-br',
	'ro',
	'sk',
	'tr',
	'uk',
	'hu',
	'ca',
	'cs',
	'ta',
	'sq',
	'id',
	'gsw',
	'lb'
] as const;

export type SupportedLocale = (typeof SUPPORTED_LOCALES)[number];

/** ``value`` when it names a language the app has, else null (a stale, mistyped or hostile cookie). */
export function supportedLocale(value: unknown): SupportedLocale | null {
	if (typeof value !== 'string') return null;
	let decoded = value;
	try {
		decoded = decodeURIComponent(value);
	} catch {
		return null;
	}
	const wanted = decoded.trim().toLowerCase();
	return SUPPORTED_LOCALES.find((loc) => loc === wanted) ?? null;
}

/** Which way a language reads. */
export function textDirection(locale: string | null | undefined): 'ltr' | 'rtl' {
	return locale === 'ar' ? 'rtl' : 'ltr';
}

/** The page is in a right-to-left language: "next" is to the left. */
export function isRightToLeft(): boolean {
	return document.documentElement.dir === 'rtl';
}

/** The value of the `locale` cookie in a `document.cookie` string, if it is a supported language. */
export function localeFromCookie(cookies: string): SupportedLocale | null {
	const entry = cookies
		.split(';')
		.map((cookie) => cookie.trim())
		.find((cookie) => cookie.startsWith('locale='));
	return entry ? supportedLocale(entry.slice('locale='.length)) : null;
}

/**
 * A tag `Intl` accepts for ``value``, or undefined (the runtime's default): `Intl` and
 * `toLocale*String` throw a RangeError on a malformed tag, which must never break a page.
 */
export function intlLocale(value: string | null | undefined): string | undefined {
	if (!value) return undefined;
	try {
		return Intl.getCanonicalLocales(value)[0];
	} catch {
		return undefined;
	}
}

/** Each language's own name, for the language picker. */
export const languageNames: Record<string, string> = {
	en: 'English',
	de: 'Deutsch',
	es: 'Español',
	fr: 'Français',
	it: 'Italiano',
	nl: 'Nederlands',
	sv: 'Svenska',
	zh: '中文',
	pl: 'Polski',
	ko: '한국어',
	no: 'Norsk',
	ru: 'Русский',
	ja: '日本語',
	ar: 'العربية',
	pt: 'Português',
	'pt-br': 'Português (Brasil)',
	ro: 'Română',
	sk: 'Slovenský',
	tr: 'Türkçe',
	uk: 'Українська',
	hu: 'Magyar',
	ca: 'Català',
	cs: 'Čeština',
	ta: 'தமிழ்',
	sq: 'Shqip',
	id: 'Bahasa Indonesia',
	gsw: 'Alemannisch',
	lb: 'Lëtzebuergesch'
};
