<script lang="ts">
	import PlaceQuickStart from '../shared/PlaceQuickStart.svelte';

	interface Props {
		googleEnabled?: boolean;
		collectionId?: string | null;
		itineraryDate?: string | null;
		itineraryLabel?: string | null;
		basemapType?: string;
		near?: [lng: number, lat: number][];
	}

	let {
		googleEnabled = false,
		collectionId = null,
		itineraryDate = null,
		itineraryLabel = null,
		basemapType = 'default',
		near = []
	}: Props = $props();
</script>

<PlaceQuickStart
	mode="lodging"
	{googleEnabled}
	{collectionId}
	{itineraryDate}
	{itineraryLabel}
	{basemapType}
	{near}
	on:addDetails
	on:manual
	on:quickAdded
	on:quickAddedEdit
	on:quickAddedDone
	on:cancel
/>
