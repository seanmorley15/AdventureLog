<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { fetchMyDuplicates, type MyDuplicate } from '#lib/collections/merge-copies.js';
	import MergeCopiesDialog from './MergeCopiesDialog.svelte';
	import Close from '~icons/mdi/close';
	import Merge from '~icons/mdi/call-merge';

	/**
	 * For a member back on a trip they left: "You already have N copies of locations in this trip",
	 * with a review that merges them back. Asks the server once, when the page opens.
	 */
	interface Props {
		collectionId: string;
		/** Copies merged back: the trip's visits changed, so the page reloads them. */
		onmerged?: () => void;
	}

	let { collectionId, onmerged }: Props = $props();

	let copies = $state<MyDuplicate[]>([]);
	let dismissed = $state(false);
	let reviewing = $state(false);

	onMount(async () => {
		copies = await fetchMyDuplicates(collectionId);
	});

	function merged(ids: string[]) {
		if (!ids.length) return;
		const gone = new Set(ids);
		copies = copies.filter((copy) => !gone.has(copy.copy_id));
		onmerged?.();
	}
</script>

{#if copies.length > 0 && !dismissed}
	<div
		role="status"
		class="alert alert-info alert-soft mx-3 mb-2 flex flex-wrap py-2 text-sm sm:mx-4"
	>
		<Merge class="h-5 w-5 shrink-0" />
		<span class="flex-1">
			{$t('merge_copies.banner', { values: { count: copies.length } })}
		</span>
		<button type="button" class="btn btn-sm btn-primary" onclick={() => (reviewing = true)}>
			{$t('merge_copies.review')}
		</button>
		<button
			type="button"
			class="btn btn-sm btn-ghost btn-square"
			aria-label={$t('merge_copies.dismiss')}
			onclick={() => (dismissed = true)}
		>
			<Close class="h-4 w-4" />
		</button>
	</div>
{/if}

{#if reviewing}
	<MergeCopiesDialog
		{collectionId}
		{copies}
		onmerged={merged}
		onclose={() => (reviewing = false)}
	/>
{/if}
