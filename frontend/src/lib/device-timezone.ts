/** The cookie the server reads this device's time zone from. */
export const TIMEZONE_COOKIE = 'timezone';

/**
 * Tell the server which time zone this device is in, so "today" is the same day on both. True when
 * it did not know, or knew another one: what it sent for this page may then be a day off.
 */
export function rememberTimezone(): boolean {
	const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const cookie = `${TIMEZONE_COOKIE}=${zone}`;
	if (!zone || document.cookie.split('; ').includes(cookie)) return false;
	document.cookie = `${cookie}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
	return true;
}
