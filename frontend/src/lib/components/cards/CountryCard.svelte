<script lang="ts">
	import type { Country } from '#lib/types.js';
	import { localName } from '#lib/worldtravel.js';
	import { t } from 'svelte-i18n';

	import MapMarkerStar from '~icons/mdi/map-marker-star';
	import ChevronRight from '~icons/mdi/chevron-right';
	import Check from '~icons/mdi/check-circle';
	import ProgressIcon from '~icons/mdi/progress-check';

	interface Props {
		country: Country;
	}

	let { country }: Props = $props();

	let local = $derived(localName(country.name, country.native_name));
	let visitStatus = $derived(
		country.num_visits === 0
			? 'none'
			: country.num_visits >= country.num_regions
				? 'complete'
				: 'partial'
	);
	let progressPct = $derived(
		country.num_regions > 0 ? Math.round((country.num_visits / country.num_regions) * 100) : 0
	);
</script>

<a
	href="/worldtravel/{country.country_code}"
	class="w-full grid items-center gap-4 px-4 py-3 text-left text-inherit no-underline hover:bg-base-200/60 active:bg-base-200 transition-colors group country-row"
>
	<img
		src={country.flag_url}
		alt=""
		class="w-12 h-8 object-cover rounded-sm shadow-xs border border-base-300/50"
		loading="lazy"
	/>

	<div class="min-w-0">
		<span class="font-semibold truncate block group-hover:text-primary transition-colors">
			{country.name}
		</span>
		{#if local}
			<span class="text-sm text-base-content/70 truncate block">{local}</span>
		{/if}
		<span class="text-sm text-base-content/70 font-mono xl:hidden">{country.country_code}</span>
	</div>

	<span class="hidden xl:block text-sm text-base-content/70 truncate">
		{country.subregion ?? ''}
	</span>

	<span class="hidden xl:flex min-w-0 items-center gap-1.5 text-sm text-base-content/70">
		{#if country.capital}
			<MapMarkerStar class="w-4 h-4 shrink-0 opacity-60" />
			<span class="truncate" title={country.capital}>{country.capital}</span>
		{/if}
	</span>

	<div class="hidden xl:flex items-center gap-2">
		<progress
			class="progress progress-primary progress-sm flex-1 min-w-0"
			value={country.num_visits}
			max={country.num_regions || 1}
		></progress>
		<span class="text-sm tabular-nums text-base-content/70 shrink-0">
			{country.num_visits}/{country.num_regions}
		</span>
	</div>

	<div>
		{#if visitStatus === 'complete'}
			<span class="badge badge-success badge-sm gap-1">
				<Check class="w-3.5 h-3.5" />
				<span class="hidden xl:inline">{$t('adventures.visited')}</span>
			</span>
		{:else if visitStatus === 'partial'}
			<span class="badge badge-warning badge-sm gap-1">
				<ProgressIcon class="w-3.5 h-3.5" />
				{progressPct}%
			</span>
		{:else}
			<span class="badge badge-ghost badge-sm hidden whitespace-nowrap sm:inline-flex"
				>{$t('adventures.not_visited')}</span
			>
		{/if}
	</div>

	<ChevronRight class="w-5 h-5 text-base-content/30 group-hover:text-primary" />
</a>

<style>
	.country-row {
		grid-template-columns: 3rem minmax(0, 1fr) auto 1.5rem;
	}

	/* The full table, as its heading in the World Travel page, once every column fits. */
	@media (min-width: 80rem) {
		.country-row {
			grid-template-columns: 3rem minmax(12rem, 1fr) 9rem 9rem 8rem 7rem 1.5rem;
		}
	}
</style>
