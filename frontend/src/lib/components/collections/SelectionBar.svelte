<script lang="ts">
	import { t } from 'svelte-i18n';
	import Close from '~icons/mdi/close';

	/** The bar that follows you while you pick locations, in a collection or the whole list. */
	interface Props {
		count: number;
		/** Select every item currently shown. */
		onselectall?: () => void;
		/** Names that button when not everything is on the page. */
		selectAllLabel?: string;
		onadd: () => void;
		/** Take them out of the collection you are in. */
		onremove?: () => void;
		oncancel: () => void;
		/** The wrap-up review: mark the picked locations visited on their days. */
		onmarkvisited?: () => void;
		/** Mark visited is running. */
		marking?: boolean;
	}

	let {
		count,
		onselectall,
		selectAllLabel,
		onadd,
		onremove,
		oncancel,
		onmarkvisited,
		marking = false
	}: Props = $props();
</script>

<div
	class="sticky bottom-[calc(1rem+var(--dock-h))] z-20 mx-auto flex w-fit max-w-full flex-wrap max-sm:w-full items-center justify-center gap-1 rounded-2xl sm:gap-2 border border-base-300 bg-base-100 px-3 py-2 shadow-lg"
	role="toolbar"
	data-selection-bar
	aria-label={$t('collection.select_locations')}
>
	<span class="px-1 text-sm font-semibold" aria-live="polite">
		{$t('collection.n_selected', { values: { count } })}
	</span>
	{#if onselectall}
		<button type="button" class="btn btn-ghost btn-sm max-sm:ms-auto" onclick={onselectall}>
			{selectAllLabel ?? $t('collection.select_all')}
		</button>
	{/if}
	{#if onmarkvisited}
		<button
			type="button"
			class="btn btn-success btn-sm"
			disabled={count === 0 || marking}
			onclick={onmarkvisited}
		>
			{#if marking}
				<span class="loading loading-spinner loading-xs"></span>
			{/if}
			{$t('itinerary.log_visit')}
		</button>
	{/if}
	<button
		type="button"
		class="btn btn-primary btn-sm max-sm:grow"
		disabled={count === 0}
		onclick={onadd}
	>
		{$t('collection.add_to_collection_ellipsis')}
	</button>
	{#if onremove}
		<button type="button" class="btn btn-warning btn-sm" disabled={count === 0} onclick={onremove}>
			{$t('collection.remove_from_this_collection')}
		</button>
	{/if}
	<button
		type="button"
		class="btn btn-ghost btn-sm max-sm:order-first max-sm:btn-square"
		aria-label={$t('adventures.cancel')}
		title={$t('adventures.cancel')}
		onclick={oncancel}
	>
		<Close class="h-5 w-5 sm:hidden" />
		<span class="max-sm:hidden">{$t('adventures.cancel')}</span>
	</button>
</div>
