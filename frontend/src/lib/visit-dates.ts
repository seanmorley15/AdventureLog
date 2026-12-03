/** "Jun 1, 2026" or "Jun 1, 2026 – Jun 3, 2026" from date-only strings, in ``lang``. */
export function visitDateRange(
	start: string | null | undefined,
	end: string | null | undefined,
	lang?: string
): string {
	if (!start) return '';
	if (!end || end === start) return dayLabel(start, lang);
	return `${dayLabel(start, lang)} – ${dayLabel(end, lang)}`;
}

function dayLabel(value: string, lang?: string): string {
	const [y, m, d] = value.slice(0, 10).split('-').map(Number);
	const options: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric', year: 'numeric' };
	try {
		return new Date(y, m - 1, d).toLocaleDateString(lang, options);
	} catch {
		// A malformed tag makes Intl throw: then the runtime's default.
		return new Date(y, m - 1, d).toLocaleDateString(undefined, options);
	}
}
