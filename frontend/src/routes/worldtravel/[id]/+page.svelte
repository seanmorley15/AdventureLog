<script lang="ts">
	import { t } from 'svelte-i18n';
	import PlacesPage from '#lib/components/worldtravel/PlacesPage.svelte';
	import { localName } from '#lib/worldtravel.js';
	import type { PageData } from './$types';
	import Flag from '~icons/mdi/flag';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	const country = $derived(data.props?.country);
</script>

<svelte:head>
	<meta
		name="description"
		content="View the regions in countries and mark them visited to track your world travel."
	/>
</svelte:head>

{#if country}
	<!-- One country can open another (the United States opening Puerto Rico): start afresh. -->
	{#key country.country_code}
		<PlacesPage
			kind="region"
			places={data.props?.regions ?? []}
			visitedIds={(data.props?.visitedRegions ?? []).map(({ region }) => region)}
			title={country.name}
			localTitle={localName(country.name, country.native_name)}
			trail={[{ label: $t('navbar.worldtravel'), href: '/worldtravel' }]}
			icon={Flag}
			image={country.flag_url}
			description={data.props?.description}
			user={data.user}
			locations={data.props?.locations ?? []}
			locationsCount={data.props?.locationsCount ?? 0}
			locationsHref="/locations?country={encodeURIComponent(country.country_code)}"
		/>
	{/key}
{/if}
