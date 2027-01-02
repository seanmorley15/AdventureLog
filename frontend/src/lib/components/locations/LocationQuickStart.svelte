<script lang="ts">
	import PlaceQuickStart from '../shared/PlaceQuickStart.svelte';
	import type { DuplicateTrip } from '#lib/location-duplicates.js';
	import type { DuplicateLocationMatch } from '#lib/types.js';

	interface Props {
		googleEnabled?: boolean;
		collectionId?: string | null;
		collection?: DuplicateTrip | null;
		onOpenExisting?: (match: DuplicateLocationMatch) => void;
		itineraryDate?: string | null;
		itineraryLabel?: string | null;
		basemapType?: string;
		near?: [lng: number, lat: number][];
	}

	let {
		googleEnabled = false,
		collectionId = null,
		collection = null,
		onOpenExisting,
		itineraryDate = null,
		itineraryLabel = null,
		basemapType = 'default',
		near = []
	}: Props = $props();
</script>

<PlaceQuickStart
	mode="location"
	{googleEnabled}
	{collectionId}
	{collection}
	{onOpenExisting}
	{itineraryDate}
	{itineraryLabel}
	{basemapType}
	{near}
	on:addDetails
	on:manual
	on:quickAdded
	on:linked
	on:quickAddedEdit
	on:quickAddedDone
	on:cancel
/>
