<script lang="ts">
	import { t } from 'svelte-i18n';

	/** The bar that follows you while you pick locations in a collection. */
	interface Props {
		count: number;
		onadd: () => void;
		onremove: () => void;
		oncancel: () => void;
	}

	let { count, onadd, onremove, oncancel }: Props = $props();
</script>

<div
	class="sticky bottom-4 z-20 mx-auto flex w-fit max-w-full flex-wrap items-center justify-center gap-2 rounded-2xl border border-base-300 bg-base-100 px-3 py-2 shadow-lg"
	role="toolbar"
	aria-label={$t('collection.select_locations')}
>
	<span class="px-1 text-sm font-semibold" aria-live="polite">
		{$t('collection.n_selected', { values: { count } })}
	</span>
	<button type="button" class="btn btn-primary btn-sm" disabled={count === 0} onclick={onadd}>
		{$t('collection.add_to_collection_ellipsis')}
	</button>
	<button type="button" class="btn btn-warning btn-sm" disabled={count === 0} onclick={onremove}>
		{$t('collection.remove_from_this_collection')}
	</button>
	<button type="button" class="btn btn-ghost btn-sm" onclick={oncancel}>
		{$t('adventures.cancel')}
	</button>
</div>
