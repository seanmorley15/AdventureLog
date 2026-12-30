<!-- Under a box for places, where Enter finds what typing did not: the same as pressing Enter.
     The focus stays in the box. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { PlaceSearch } from '#lib/map/place-search.svelte.js';
	import SearchIcon from '~icons/mdi/magnify';

	let { search }: { search: PlaceSearch } = $props();

	// There are quick results already, and Enter gives better ones.
	const better = $derived(search.results.length > 0);
</script>

<button
	type="button"
	class="btn h-auto min-h-9 w-full justify-start border-0 bg-primary/10 py-1.5 text-start font-medium btn-ghost btn-sm hover:bg-primary/20"
	onmousedown={(event) => event.preventDefault()}
	onclick={() => search.run()}
>
	<SearchIcon class="h-4 w-4 shrink-0 text-primary" />
	<span class="min-w-0 flex-1 wrap-anywhere">
		{$t(better ? 'search.better_matches_for' : 'search.search_places_for', {
			values: { query: search.waiting }
		})}
	</span>
	<kbd class="kbd shrink-0 kbd-sm pointer-coarse:hidden">Enter ↵</kbd>
</button>
