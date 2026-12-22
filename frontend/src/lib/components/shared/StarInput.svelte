<script lang="ts">
	import { t } from 'svelte-i18n';
	import Star from '~icons/mdi/star';
	import StarOutline from '~icons/mdi/star-outline';

	interface Props {
		/** 0–5, or null when not rated. */
		value: number | null;
		/** A star picks that many; picking the current one again clears the rating (null). */
		onchange: (value: number | null) => void;
		/** What is being rated, read out for the group. */
		label: string;
		disabled?: boolean;
	}

	let { value, onchange, label, disabled = false }: Props = $props();

	// A fractional rating (4.5) fills to the nearest star; only the exact value counts as picked.
	const filled = $derived(value === null ? 0 : Math.round(value));
</script>

<div class="inline-flex items-center" role="group" aria-label={label}>
	{#each [1, 2, 3, 4, 5] as star (star)}
		<button
			type="button"
			class="btn btn-ghost btn-xs btn-square text-warning"
			aria-label={$t('visits.rate_stars', { values: { count: star } })}
			aria-pressed={value === star}
			{disabled}
			onclick={() => onchange(value === star ? null : star)}
		>
			{#if star <= filled}
				<Star class="h-4 w-4" />
			{:else}
				<StarOutline class="h-4 w-4 opacity-60" />
			{/if}
		</button>
	{/each}
</div>
