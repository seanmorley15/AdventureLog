/**
 * Whether a route parameter could climb out of the backend path it is put into, as `../admin` or a
 * still-encoded `%2e%2e/admin` would. SvelteKit decodes `%2F` inside a parameter, and `fetch()`
 * resolves `..`, treats `\\` as `/`, ends the path at `?` or `#` and drops tabs and line breaks, so
 * all of those count.
 */
export function climbsPath(param: string): boolean {
	let decoded = param;
	try {
		decoded = decodeURIComponent(param);
	} catch {
		// Not valid encoding as a whole: the pattern below still finds an encoded dot in it.
	}
	return [param, decoded].some((value) =>
		value
			.replace(/[\t\n\r]/g, '')
			.split(/[\\/?#]/)
			.some((segment) => /^(\.|%2e){1,2}$/i.test(segment))
	);
}
