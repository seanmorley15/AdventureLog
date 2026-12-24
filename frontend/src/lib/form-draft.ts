/**
 * What a form holds, as text to compare: a form is dirty when this differs from what it was on
 * opening. Empty text, a missing value and "no rating" (NaN) all count as empty, so a field that was
 * only touched and cleared is not a change.
 */
export function formSnapshot(fields: Record<string, unknown>): string {
	return JSON.stringify(fields, (_key, value) =>
		value === '' || value === undefined || Number.isNaN(value) ? null : value
	);
}
