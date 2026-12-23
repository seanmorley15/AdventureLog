<script lang="ts">
	import PlaceQuickStart from '../shared/PlaceQuickStart.svelte';

	interface Props {
		googleEnabled?: boolean;
		collectionId?: string | null;
		collection?: {
			id: string | number;
			name: string;
			locations?: { id: string | number }[];
		} | null;
		itineraryDate?: string | null;
		itineraryLabel?: string | null;
		basemapType?: string;
	}

	let {
		googleEnabled = false,
		collectionId = null,
		collection = null,
		itineraryDate = null,
		itineraryLabel = null,
		basemapType = 'default'
	}: Props = $props();
</script>

<PlaceQuickStart
	mode="location"
	{googleEnabled}
	{collectionId}
	{collection}
	{itineraryDate}
	{itineraryLabel}
	{basemapType}
	on:addDetails
	on:manual
	on:quickAdded
	on:linked
	on:quickAddedEdit
	on:quickAddedDone
	on:cancel
/>
