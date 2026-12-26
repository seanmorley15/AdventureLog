<script lang="ts">
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { addToast, type ToastAction } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		linkLocationToCollection,
		unlinkLocationFromCollection,
		unlinkLocationsFromCollection
	} from '#lib/collection-membership.js';
	import { fetchUnlinkPreview, hasTravelerImpact, PreviewError } from '#lib/traveler-impact.js';
	import ImpactDialog, { type ImpactPreview } from './ImpactDialog.svelte';

	/**
	 * Taking a place out of a trip, from anywhere. Asks the server who would lose their way to it
	 * (they get their own copy) before anything happens. With nobody affected and at most
	 * ``quietPlacements`` stops on the plan it just does it.
	 */
	interface Props {
		locationId?: string;
		/** Several locations at once: previewed and removed together, in one request. */
		locationIds?: string[];
		collectionId: string;
		collectionName: string;
		meUuid?: string | null;
		/** Someone other than its owner added it, so it stays with the owner: said in the intro. */
		addedByCollaborator?: boolean;
		/** Stops on the plan the removal drops without asking, when nobody else is affected. */
		quietPlacements?: number;
		/** Its only stops are in Ideas, where Undo puts it back: nothing planned is lost. */
		ideasOnly?: boolean;
		/** Who owns the location. When a collaborator added it and you are not its owner, it lands on
		 * the owner's account, so the dialog always asks. */
		ownerUuid?: string | null;
		/** You may delete the location: the dialog offers that next to Remove. */
		canDelete?: boolean;
		/** Delete location was chosen instead: the host closes this and opens the delete confirm. */
		ondelete?: () => void;
		/** The place left the trip; ``removed`` stops went from the plan. */
		/**
		 * The place left the trip. After a removal nobody was asked about, ``undo`` is the action the
		 * host puts on its own "removed" toast (one toast, with Undo); it is left out when a dialog asked.
		 */
		onunlinked: (removed: number, undo?: ToastAction) => void;
		/** Undo put the place back (``ids``: those that did come back): hosts show it again, the way they dropped it on unlinking. */
		onrelinked?: (ids: string[]) => void;
		onclose: () => void;
	}

	let {
		locationId = '',
		locationIds,
		collectionId,
		collectionName,
		meUuid = null,
		addedByCollaborator = false,
		quietPlacements = 0,
		ideasOnly = false,
		ownerUuid = null,
		canDelete = false,
		ondelete,
		onunlinked,
		onrelinked,
		onclose
	}: Props = $props();

	// The row this dialog previews and acts on, fixed when it opens: a host that switches rows
	// while the preview loads must not get another row unlinked unpreviewed.
	const target = untrack(() => ({
		locationId,
		locationIds: locationIds ? [...locationIds] : null,
		collectionId,
		collectionName
	}));

	async function confirm(): Promise<boolean> {
		const change = target.locationIds
			? await unlinkLocationsFromCollection(target.collectionId, target.locationIds).then((c) =>
					c.ok ? { ok: true as const, removed: c.result.removed_placements ?? 0 } : c
				)
			: await unlinkLocationFromCollection(target.locationId, target.collectionId);
		if (!change.ok) {
			addToast(
				'error',
				apiErrorMessage(change.error, $t('adventures.collection_remove_location_error'))
			);
			return false;
		}
		// Undo cannot bring back stops on days, so it is only offered when none went (by the server's count).
		onunlinked(
			change.removed,
			wasQuiet && (change.removed === 0 || ideasOnly) ? buildUndo() : undefined
		);
		return true;
	}

	/** The last preview was quiet: nothing asked, so the way back is an Undo on a toast. */
	let wasQuiet = false;

	async function loadPreview(): Promise<ImpactPreview> {
		if (!target.locationIds) return fetchUnlinkPreview(target.locationId, target.collectionId);
		const change = await unlinkLocationsFromCollection(target.collectionId, target.locationIds, {
			preview: true
		});
		if (!change.ok) throw new PreviewError(apiErrorMessage(change.error, ''));
		return change.result;
	}

	/**
	 * Undo outlives this dialog (the toast stays up after it closes), so it holds no component
	 * state: only the fixed target, the host's callback and a once-flag.
	 */
	function buildUndo(): ToastAction {
		const { locationId: single, locationIds: many, collectionId: col } = target;
		const ids = many ?? [single];
		const relinked = onrelinked;
		const message = $t('adventures.collection_link_location_error');
		let used = false;
		return {
			label: $t('collection.undo'),
			run: async () => {
				if (used) return;
				used = true;
				const back: string[] = [];
				let firstError: unknown = null;
				let failures = 0;
				for (const id of ids) {
					const change = await linkLocationToCollection(id, col);
					if (change.ok) back.push(id);
					else {
						failures++;
						firstError ??= change.error;
					}
				}
				// One error for the lot, not one per location.
				if (failures > 0) {
					addToast(
						'error',
						ids.length === 1
							? apiErrorMessage(firstError, message)
							: $t('collection.n_locations_not_restored', {
									values: { failed: failures, count: ids.length }
								})
					);
				}
				if (back.length > 0) relinked?.(back);
			}
		};
	}

	// A collaborator taking their own addition out leaves it on the owner's account: always say so.
	const staysWithOwner = untrack(
		() => addedByCollaborator && Boolean(ownerUuid) && Boolean(meUuid) && ownerUuid !== meUuid
	);

	const quiet = (preview: ImpactPreview) => {
		wasQuiet =
			!staysWithOwner &&
			!hasTravelerImpact(preview) &&
			(preview.removed_placements ?? 0) <= quietPlacements;
		return wasQuiet;
	};
</script>

<ImpactDialog
	title={$t('collection.remove_from_named', { values: { name: target.collectionName } })}
	description={[
		target.locationIds
			? $t('traveler_impact.unlink_bulk_intro', {
					values: { count: target.locationIds.length, name: target.collectionName }
				})
			: $t('traveler_impact.unlink_intro', { values: { name: target.collectionName } }),
		addedByCollaborator ? $t('traveler_impact.unlink_added_by_collaborator') : ''
	]
		.filter(Boolean)
		.join(' ')}
	confirmLabel={$t('adventures.remove')}
	{meUuid}
	load={loadPreview}
	onconfirm={confirm}
	{onclose}
	{quiet}
>
	{#snippet altAction({ busy }: { busy: boolean })}
		{#if canDelete && ondelete}
			<button type="button" class="btn btn-ghost text-error" disabled={busy} onclick={ondelete}>
				{$t('adventures.delete_location_short')}
			</button>
		{/if}
	{/snippet}
	{#snippet extra(preview)}
		{#if (preview.removed_placements ?? 0) > 0}
			<p class="pb-2 text-sm">
				{$t('traveler_impact.plan_stops', {
					values: { count: preview.removed_placements ?? 0, name: target.collectionName }
				})}
			</p>
		{/if}
	{/snippet}
</ImpactDialog>
