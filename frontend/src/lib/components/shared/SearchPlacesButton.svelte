<!-- Under a box for places, where the server only searches when asked to: the same as pressing Enter.
     The focus stays in the box. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { PlaceSearch } from '#lib/map/place-search.svelte.js';
	import SearchIcon from '~icons/mdi/magnify';

	let { search }: { search: PlaceSearch } = $props();
</script>

<button
	type="button"
	class="btn h-auto min-h-9 w-full justify-start py-1.5 text-start font-medium btn-ghost btn-sm"
	onmousedown={(event) => event.preventDefault()}
	onclick={() => search.run()}
>
	<SearchIcon class="h-4 w-4 shrink-0 text-primary" />
	<span class="min-w-0 wrap-anywhere">
		{$t('search.search_places_for', { values: { query: search.waiting } })}
	</span>
</button>
