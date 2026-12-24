/**
 * The text for a key built from a code the server sent (`auth.${code}`), or the fallback's text when
 * the app has none for it: svelte-i18n returns an unknown key as it is, which people would then read.
 */
export function translateCode(
	translate: (key: string, options?: { values?: Record<string, any> }) => string,
	key: string | null | undefined,
	fallbackKey: string,
	values?: Record<string, any>
): string {
	if (!key) return translate(fallbackKey);
	const text = translate(key, { values: values ?? {} });
	return !text || text === key ? translate(fallbackKey) : text;
}
