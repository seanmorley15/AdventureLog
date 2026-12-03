import type { Visit } from '#lib/types.js';

/**
 * Answer "Did you go?" for a visit someone put you on before it started. ``went: false`` takes you
 * off it, as leaving does. ``visit`` is null when the visit went with you or you can no longer read it.
 */
export async function answerVisitConfirm(
	visitId: string,
	went: boolean
): Promise<{ ok: true; visit: Visit | null } | { ok: false; error: unknown }> {
	try {
		const res = await fetch(`/api/visits/${visitId}/confirm/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ went })
		});
		if (res.status === 204) return { ok: true, visit: null };
		const data = await res.json().catch(() => null);
		if (res.ok) return { ok: true, visit: data as Visit };
		return { ok: false, error: data };
	} catch {
		return { ok: false, error: null };
	}
}

/** Whether you are the only traveler left on the visit, so leaving it deletes it. Unknown is false. */
export async function aloneOnVisit(visitId: string): Promise<boolean> {
	try {
		const response = await fetch(`/api/visits/${visitId}/`);
		if (!response.ok) return false;
		const visit = (await response.json()) as Visit;
		return Boolean(visit.travelers && visit.travelers.length <= 1);
	} catch {
		// Unknown: the server still answers.
		return false;
	}
}
