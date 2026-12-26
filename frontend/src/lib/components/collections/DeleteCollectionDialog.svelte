<script lang="ts">
	import { t } from 'svelte-i18n';
	import ImpactDialog, { type ImpactPreview } from './ImpactDialog.svelte';
	import {
		fetchCollectionDeletePreview,
		type CollectionDeletePreview
	} from '#lib/traveler-impact.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { addToast } from '#lib/toasts.js';

	/** The delete flow for a collection, shared by the collections list and the trip page. */
	interface Props {
		collectionId: string;
		meUuid?: string | null;
		onclose: () => void;
		/** Runs after the server deleted it. */
		ondeleted: () => void;
	}

	let { collectionId, meUuid = null, onclose, ondeleted }: Props = $props();

	// What goes with the collection, as the preview counts it. Locations are not in this list: they stay.
	const DELETED_KINDS = [
		['lodging', 'adventures.delete_collection_lodging'],
		['transportation', 'adventures.delete_collection_transportation'],
		['notes', 'adventures.delete_collection_notes'],
		['checklists', 'adventures.delete_collection_checklists'],
		['day_files', 'adventures.delete_collection_day_files'],
		['comments', 'adventures.delete_collection_comments']
	] as const;

	function deletedCounts(preview: ImpactPreview) {
		const counts = preview as unknown as CollectionDeletePreview;
		return DELETED_KINDS.map(([key, message]) => ({ message, count: counts[key] ?? 0 })).filter(
			(row) => row.count > 0
		);
	}

	async function deleteCollection(): Promise<boolean> {
		const res = await fetch(`/api/collections/${collectionId}/`, { method: 'DELETE' });
		if (!res.ok) {
			const data = await res.json().catch(() => null);
			addToast('error', apiErrorMessage(data, $t('adventures.delete_collection_error')));
			return false;
		}
		addToast('success', $t('adventures.delete_collection_success'));
		ondeleted();
		return true;
	}
</script>

<ImpactDialog
	title={$t('adventures.delete_collection')}
	description={$t('adventures.delete_collection_warning')}
	confirmLabel={$t('adventures.delete')}
	{meUuid}
	danger
	load={() => fetchCollectionDeletePreview(collectionId)}
	onconfirm={deleteCollection}
	{onclose}
>
	{#snippet extra(preview)}
		{@const rows = deletedCounts(preview)}
		{#if rows.length > 0}
			<div class="mb-3 text-sm" data-testid="collection-delete-counts">
				<p class="font-medium">{$t('adventures.delete_collection_will_delete')}</p>
				<ul class="mt-1 list-inside list-disc text-base-content/80">
					{#each rows as row (row.message)}
						<li>{$t(row.message, { values: { count: row.count } })}</li>
					{/each}
				</ul>
			</div>
		{/if}
	{/snippet}
</ImpactDialog>
