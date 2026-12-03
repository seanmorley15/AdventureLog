import type { Schemas } from '#lib/api/index.js';

/** `GET …/my-duplicates/`: one of your copies of a location in this collection. */
export type MyDuplicate = Schemas['MyDuplicate'];
/** `POST …/merge-duplicates/`: what merged (or would) and what was left as it was. */
export type MergeResult = Schemas['MergeDuplicatesResult'];
export type SkipReason = Schemas['_Skipped']['reason'];

/** Your copies of this collection's locations, or none (also when the request fails). */
export async function fetchMyDuplicates(collectionId: string): Promise<MyDuplicate[]> {
	try {
		const res = await fetch(`/api/collections/${collectionId}/my-duplicates/`);
		if (!res.ok) return [];
		const data = await res.json();
		return Array.isArray(data) ? (data as MyDuplicate[]) : [];
	} catch {
		return [];
	}
}

/** Merge the copies back (``dryRun``: only say what would happen). The error body is for ``apiErrorMessage``. */
export async function mergeDuplicates(
	collectionId: string,
	copyIds: string[],
	dryRun: boolean
): Promise<{ ok: true; result: MergeResult } | { ok: false; error: unknown }> {
	try {
		const res = await fetch(
			`/api/collections/${collectionId}/merge-duplicates/${dryRun ? '?dry_run=1' : ''}`,
			{
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ copy_ids: copyIds })
			}
		);
		const data = await res.json().catch(() => null);
		if (res.ok && data) return { ok: true, result: data as MergeResult };
		return { ok: false, error: data };
	} catch {
		return { ok: false, error: null };
	}
}

/** The en.json key that says a skip reason in plain words. */
export function skipReasonKey(reason: SkipReason): string {
	return `merge_copies.reason_${reason}`;
}
