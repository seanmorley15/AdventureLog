<script lang="ts">
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { addToast, type ToastAction } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		linkLocationToCollection,
		unlinkLocationFromCollection
	} from '#lib/collection-membership.js';
	import { fetchUnlinkPreview, hasTravelerImpact } from '#lib/traveler-impact.js';
	import ImpactDialog, { type ImpactPreview } from './ImpactDialog.svelte';

	/**
	 * Taking a place out of a trip, from anywhere. Asks the server who would lose their way to it
	 * (they get their own copy) before anything happens. With nobody affected and at most
	 * ``quietPlacements`` stops on the plan it just does it.
	 */
	interface Props {
		locationId: string;
		collectionId: string;
		collectionName: string;
		meUuid?: string | null;
		/** Someone other than its owner added it, so it stays with the owner: said in the intro. */
		addedByCollaborator?: boolean;
		/** Stops on the plan the removal drops without asking, when nobody else is affected. */
		quietPlacements?: number;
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
		/** Undo put the place back: hosts show it again, the way they dropped it on unlinking. */
		onrelinked?: () => void;
		onclose: () => void;
	}

	let {
		locationId,
		collectionId,
		collectionName,
		meUuid = null,
		addedByCollaborator = false,
		quietPlacements = 0,
		ownerUuid = null,
		canDelete = false,
		ondelete,
		onunlinked,
		onrelinked,
		onclose
	}: Props = $props();

	// The row this dialog previews and acts on, fixed when it opens: a host that switches rows
	// while the preview loads must not get another row unlinked unpreviewed.
	const target = untrack(() => ({ locationId, collectionId, collectionName }));

	async function confirm(): Promise<boolean> {
		const change = await unlinkLocationFromCollection(target.locationId, target.collectionId);
		if (!change.ok) {
			addToast(
				'error',
				apiErrorMessage(change.error, $t('adventures.collection_remove_location_error'))
			);
			return false;
		}
		// Undo cannot bring back plan stops, so it is only offered when none went (by the server's count).
		onunlinked(change.removed, wasQuiet && change.removed === 0 ? buildUndo() : undefined);
		return true;
	}

	/** The last preview was quiet: nothing asked, so the way back is an Undo on a toast. */
	let wasQuiet = false;

	/**
	 * Undo outlives this dialog (the toast stays up after it closes), so it holds no component
	 * state: only the fixed target, the host's callback and a once-flag.
	 */
	function buildUndo(): ToastAction {
		const { locationId: loc, collectionId: col } = target;
		const relinked = onrelinked;
		const message = $t('adventures.collection_link_location_error');
		let used = false;
		return {
			label: $t('collection.undo'),
			run: async () => {
				if (used) return;
				used = true;
				const back = await linkLocationToCollection(loc, col);
				if (!back.ok) {
					addToast('error', apiErrorMessage(back.error, message));
					return;
				}
				relinked?.();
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
		$t('traveler_impact.unlink_intro', { values: { name: target.collectionName } }),
		addedByCollaborator ? $t('traveler_impact.unlink_added_by_collaborator') : ''
	]
		.filter(Boolean)
		.join(' ')}
	confirmLabel={$t('adventures.remove')}
	{meUuid}
	load={() => fetchUnlinkPreview(target.locationId, target.collectionId)}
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
