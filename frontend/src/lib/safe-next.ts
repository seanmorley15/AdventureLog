/**
 * Turns a `?next=` value into a path on this site, or null when it could leave it.
 * Browsers read `/\evil.com` and `/<tab>/evil.com` as `//evil.com`, so anything with
 * a backslash or control character is refused, and the result must resolve same-origin.
 */
export function safeNextPath(next: string | null | undefined, origin: string): string | null {
	if (!next || !next.startsWith('/')) return null;
	// eslint-disable-next-line no-control-regex
	if (/[\\\u0000-\u001f\u007f]/.test(next)) return null;
	try {
		const url = new URL(next, origin);
		if (url.origin !== origin) return null;
		// Dot segments collapse during parsing: `/.//evil.com` becomes `//evil.com`.
		if (url.pathname.startsWith('//')) return null;
		return url.pathname + url.search + url.hash;
	} catch {
		return null;
	}
}
