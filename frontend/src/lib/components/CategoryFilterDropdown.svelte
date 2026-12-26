<script lang="ts">
	import { run } from 'svelte/legacy';

	import type { Category } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	import { onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';

	let types_arr: string[] = $state([]);
	interface Props {
		types: string;
		/** Change this value to make the dropdown reload the categories (and their counts). */
		refreshKey?: number;
	}

	let { types = $bindable(), refreshKey = 0 }: Props = $props();
	let adventure_types: Category[] = $state([]);
	const dispatch = createEventDispatcher<{ change: { types: string } }>();

	let sortedAdventureTypes = $derived(
		[...adventure_types].sort((a, b) => {
			const usageDiff = (b.num_locations || 0) - (a.num_locations || 0);
			if (usageDiff !== 0) return usageDiff;
			return (a.display_name || '').localeCompare(b.display_name || '');
		})
	);

	/** The most used ones, and any that are ticked, until all are asked for. */
	const SHOWN_AT_FIRST = 6;
	let showAll = $state(false);
	let shownTypes = $derived(
		showAll
			? sortedAdventureTypes
			: sortedAdventureTypes.filter(
					(type, i) => i < SHOWN_AT_FIRST || types_arr.includes(type.name)
				)
	);

	async function loadCategories() {
		try {
			// The list and the map show locations you travelled to as well, so their categories too.
			const categoryFetch = await fetch('/api/categories/?include_traveled=1');
			const categoryData = await categoryFetch.json();
			adventure_types = Array.isArray(categoryData) ? categoryData : [];
		} catch (err) {
			console.error('Failed to load categories:', err);
			adventure_types = [];
		}
	}

	onMount(loadCategories);

	let lastRefreshKey = untrack(() => refreshKey);
	$effect(() => {
		if (refreshKey !== lastRefreshKey) {
			lastRefreshKey = refreshKey;
			loadCategories();
		}
	});

	run(() => {
		types_arr = types ? types.split(',').filter((item) => item !== '') : [];
	});

	function clearTypes() {
		types_arr = [];
		types = '';
		dispatch('change', { types: '' });
	}

	function toggleSelect(type: string) {
		if (types_arr.includes(type)) {
			types_arr = types_arr.filter((item) => item !== type);
		} else {
			types_arr = [...types_arr, type];
		}
		types = types_arr.join(',');
		dispatch('change', { types });
	}
</script>

<div>
	{#if types_arr.length > 0}
		<div class="flex justify-end mb-2">
			<button type="button" class="btn btn-ghost btn-xs h-auto min-h-0 px-2" onclick={clearTypes}>
				{$t('adventures.clear')}
			</button>
		</div>
	{/if}

	{#if adventure_types.length === 0}
		<p class="text-sm text-base-content/70 text-center py-2">
			{$t('categories.no_categories_found')}
		</p>
	{:else}
		<div class="flex flex-col">
			{#each shownTypes as type (type.id)}
				<label class="filter-option">
					<input
						type="checkbox"
						class="checkbox checkbox-primary"
						value={type.name}
						onchange={() => toggleSelect(type.name)}
						checked={types_arr.includes(type.name)}
					/>
					<span class="text-sm leading-snug min-w-0">
						{type.icon}
						{type.display_name}
						<span class="text-base-content/70">({type.num_locations})</span>
						{#if type.read_only}
							<span
								class="badge badge-ghost badge-xs align-middle ms-1"
								title={$t('categories.not_your_category')}
							>
								{$t('share.shared')}
							</span>
						{/if}
					</span>
				</label>
			{/each}
		</div>
		{#if sortedAdventureTypes.length > SHOWN_AT_FIRST}
			<button
				type="button"
				class="btn btn-ghost btn-sm mt-1 -ms-2 px-2"
				aria-expanded={showAll}
				onclick={() => (showAll = !showAll)}
			>
				{showAll
					? $t('collection.show_less')
					: $t('collection.show_all_n', { values: { count: sortedAdventureTypes.length } })}
			</button>
		{/if}
	{/if}
</div>
