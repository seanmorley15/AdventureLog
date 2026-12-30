<!-- The first step of a new journey: how you travel, from where to where. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { getTransportationTypeIcon } from '#lib/typeIcons.js';
	import type { Route } from '#lib/transportation.js';
	import type { LngLat } from '#lib/map/routeArc.js';
	import MapStep from '../shared/MapStep.svelte';
	import TypePicker from './TypePicker.svelte';
	import RouteFields from './RouteFields.svelte';
	import RouteMap from './RouteMap.svelte';
	import LightningIcon from '~icons/mdi/lightning-bolt';
	import PencilIcon from '~icons/mdi/pencil';

	interface Props {
		route: Route;
		near: LngLat[];
		basemapType: string;
		itineraryDate: string | null;
		adding: boolean;
		onCancel: () => void;
		onDetails: () => void;
		onQuickAdd: () => void;
	}

	let {
		route = $bindable(),
		near,
		basemapType,
		itineraryDate,
		adding,
		onCancel,
		onDetails,
		onQuickAdd
	}: Props = $props();

	let fields: RouteFields | null = $state(null);
	let types: TypePicker | null = $state(null);
	let showMissing = $state(false);
	const Icon = $derived(getTransportationTypeIcon(route.type));
	const complete = $derived(Boolean(route.from.name.trim() && route.to.name.trim()));
	const started = $derived(Boolean(route.type || route.from.name || route.to.name));

	function quickAdd() {
		if (route.type) return onQuickAdd();
		showMissing = true;
		types?.focus();
	}
</script>

<MapStep {itineraryDate}>
	<div class="flex items-center gap-3">
		<div class="shrink-0 rounded-xl bg-primary/10 p-2.5 text-primary"><Icon class="h-6 w-6" /></div>
		<div class="min-w-0">
			<h3 class="text-lg font-bold">{$t('transportation.plan_route')}</h3>
			<p class="text-sm text-base-content/70">{$t('place_search.hint')}</p>
		</div>
	</div>
	<TypePicker bind:this={types} bind:value={route.type} {showMissing} />
	<RouteFields bind:this={fields} bind:route {near} />

	{#snippet map()}
		<RouteMap
			{route}
			{near}
			{basemapType}
			covered
			mapClass="h-full w-full min-h-72"
			ontap={(lat, lng) => fields?.drop(lat, lng)}
		/>
	{/snippet}

	{#snippet footer()}
		<button type="button" class="btn btn-outline" onclick={onCancel}>
			{$t('adventures.cancel')}
		</button>
		{#if complete}
			<button type="button" class="btn btn-outline" disabled={adding} onclick={onDetails}>
				<PencilIcon class="h-4 w-4 max-sm:hidden" />
				{$t('adventures.add_details')}
			</button>
			<button type="button" class="btn btn-primary" disabled={adding} onclick={quickAdd}>
				{#if adding}
					<span class="loading loading-spinner loading-xs"></span>
					{$t('adventures.saving')}
				{:else}
					<LightningIcon class="h-4 w-4 max-sm:hidden" />
					Quick Add
				{/if}
			</button>
		{:else}
			<button type="button" class="btn btn-primary" onclick={onDetails}>
				{started ? $t('adventures.continue') : $t('place_search.add_manually')}
			</button>
		{/if}
	{/snippet}
</MapStep>
