<!-- Under a list that shows only its first rows. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { ROWS } from '#lib/worldtravel.js';

	interface Props {
		/** How many rows are shown now. */
		limit: number;
		total: number;
	}

	let { limit = $bindable(), total }: Props = $props();
</script>

{#if total > limit}
	<div class="flex justify-center pt-4">
		<button type="button" class="btn btn-outline bg-base-100" onclick={() => (limit += ROWS)}>
			{$t('worldtravel.show_n_more', { values: { count: Math.min(ROWS, total - limit) } })}
		</button>
	</div>
{/if}
