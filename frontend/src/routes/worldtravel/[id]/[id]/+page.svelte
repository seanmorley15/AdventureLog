<script lang="ts">
	import { t } from 'svelte-i18n';
	import PlacesPage from '#lib/components/worldtravel/PlacesPage.svelte';
	import { localName } from '#lib/worldtravel.js';
	import type { PageData } from './$types';
	import CityIcon from '~icons/mdi/city';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	const region = $derived(data.props?.region);
	let description = $state<string | null>(null);

	$effect(() => {
		description = null;
		if (!region) return;

		let cancelled = false;
		const query = new URLSearchParams({ name: region.name, code: region.id });
		fetch(`/api/places/description/?${query}`)
			.then((res) => (res.ok ? res.json() : null))
			.then((json) => {
				if (!cancelled && typeof json?.extract === 'string') description = json.extract;
			})
			.catch(() => {});

		return () => {
			cancelled = true;
		};
	});
</script>

<svelte:head>
	<meta
		name="description"
		content="View the cities in regions and mark them visited to track your world travel."
	/>
</svelte:head>

{#if region}
	{#key region.id}
		<PlacesPage
			kind="city"
			places={data.props?.cities ?? []}
			visitedIds={(data.props?.visitedCities ?? []).map(({ city }) => city)}
			title={region.name}
			localTitle={localName(region.name, region.native_name)}
			trail={[
				{ label: $t('navbar.worldtravel'), href: '/worldtravel' },
				{ label: region.country_name, href: `/worldtravel/${region.id.split('-')[0]}` }
			]}
			icon={CityIcon}
			{description}
			user={data.user}
			locations={data.props?.locations ?? []}
			locationsCount={data.props?.locationsCount ?? 0}
			locationsHref="/locations?region={encodeURIComponent(region.id)}"
		/>
	{/key}
{/if}
