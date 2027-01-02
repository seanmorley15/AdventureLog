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
		/** lg: in a form, as tall as its other fields. */
		size?: 'sm' | 'lg';
	}

	let { value, onchange, label, disabled = false, size = 'sm' }: Props = $props();

	// A fractional rating (4.5) fills to the nearest star; only the exact value counts as picked.
	const iconSize = $derived(size === 'lg' ? 'h-6 w-6' : 'h-4 w-4');
	const filled = $derived(value === null ? 0 : Math.round(value));
</script>

<div class="inline-flex items-center" role="group" aria-label={label}>
	{#each [1, 2, 3, 4, 5] as star (star)}
		<button
			type="button"
			class={['btn btn-ghost btn-square text-warning', size === 'lg' ? 'btn-md' : 'btn-xs']}
			aria-label={$t('visits.rate_stars', { values: { count: star } })}
			aria-pressed={value === star}
			{disabled}
			onclick={() => onchange(value === star ? null : star)}
		>
			{#if star <= filled}
				<Star class={iconSize} />
			{:else}
				<StarOutline class={[iconSize, 'opacity-60']} />
			{/if}
		</button>
	{/each}
</div>
