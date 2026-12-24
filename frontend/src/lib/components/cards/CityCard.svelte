<script lang="ts">
	import { addToast } from '#lib/toasts.js';
	import { toastVisitFailure } from '#lib/worldtravel.js';
	import type { City } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	import { t } from 'svelte-i18n';

	import Check from '~icons/mdi/check-circle-outline';
	import CheckFilled from '~icons/mdi/check-circle';

	const dispatch = createEventDispatcher();

	interface Props {
		city: City;
		visited: boolean;
	}

	let { city, visited = false }: Props = $props();
	let optimisticVisited = $state<boolean | null>(null);
	let isVisited = $derived(optimisticVisited ?? visited);

	async function markVisited(e: MouseEvent) {
		e.stopPropagation();
		const res = await fetch(`/api/visited-cities/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ city: city.id })
		});
		if (res.ok) {
			optimisticVisited = true;
			const data = await res.json();
			addToast(
				'success',
				`${$t('worldtravel.visit_to')} ${city.name} ${$t('worldtravel.marked_visited')}`
			);
			dispatch('visit', data);
		} else {
			addToast('error', `${$t('worldtravel.failed_to_mark_visit')} ${city.name}`);
		}
	}

	async function removeVisit(e: MouseEvent) {
		e.stopPropagation();
		const res = await fetch(`/api/visited-cities/${city.id}/`, {
			method: 'DELETE'
		});
		if (res.ok) {
			optimisticVisited = false;
			addToast('info', `${$t('worldtravel.visit_to')} ${city.name} ${$t('worldtravel.removed')}`);
			dispatch('remove', city);
		} else {
			await toastVisitFailure(res, `${$t('worldtravel.failed_to_remove_visit')} ${city.name}`, $t);
		}
	}
</script>

<div class="grid items-center gap-3 px-4 py-3 hover:bg-base-200/60 transition-colors city-row">
	<button
		type="button"
		class="btn btn-ghost btn-sm btn-square {isVisited
			? 'text-success'
			: 'text-base-content/30 hover:text-success'}"
		title={isVisited ? $t('adventures.remove') : $t('adventures.mark_visited')}
		aria-label={isVisited ? $t('adventures.remove') : $t('adventures.mark_visited')}
		onclick={isVisited ? removeVisit : markVisited}
	>
		{#if isVisited}
			<CheckFilled class="w-5 h-5" />
		{:else}
			<Check class="w-5 h-5" />
		{/if}
	</button>

	<span class="font-semibold truncate min-w-0">{city.name}</span>

	<span class="hidden xl:block text-sm text-base-content/70 truncate">
		{city.region_name}
	</span>

	<span class="hidden xl:block text-sm text-base-content/70 truncate">
		{city.country_name}
	</span>
</div>

<style>
	.city-row {
		grid-template-columns: 2.5rem minmax(0, 1fr);
	}

	@media (min-width: 80rem) {
		.city-row {
			grid-template-columns: 2.5rem minmax(12rem, 1fr) 9rem 7rem;
		}
	}
</style>
