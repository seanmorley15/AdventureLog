<script lang="ts">
	import { normalizeBasemapType } from '#lib';
	import CityCard from '#lib/components/cards/CityCard.svelte';
	import { addToast } from '#lib/toasts.js';
	import { localName, toastVisitFailure } from '#lib/worldtravel.js';
	import { invalidateAll } from '$app/navigation';
	import type { Location, City, VisitedCity } from '#lib/types.js';
	import LocationCard from '#lib/components/cards/LocationCard.svelte';
	import type { PageData } from './$types';
	import { t } from 'svelte-i18n';
	import ClusterMap from '#lib/components/ClusterMap.svelte';
	import type { ClusterOptions } from 'svelte-maplibre';

	// Icons
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import TravelProgress from '#lib/components/worldtravel/TravelProgress.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import MapMarker from '~icons/mdi/map-marker';
	import Search from '~icons/mdi/magnify';
	import Map from '~icons/mdi/map';
	import Check from '~icons/mdi/check-circle';
	import Cancel from '~icons/mdi/cancel';
	import Info from '~icons/mdi/information-outline';
	import CityIcon from '~icons/mdi/city';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	let locations: Location[] = $derived(data.props?.locations ?? []);
	let locationsCount: number = $derived(data.props?.locationsCount ?? 0);

	let searchQuery: string = $state('');
	let showGeo: boolean = true;
	let showMap: boolean = $state(false);
	let filterOption: string = $state('all');

	const allCities: City[] = $derived(data.props?.cities || []);
	const region = $derived(data.props?.region || null);
	const localRegionName = $derived(region ? localName(region.name, region.native_name) : null);
	let description = $state('');

	// The page is reused when one region opens another, and would keep the search and filter
	// typed into the first.
	let shownRegion = '';
	$effect.pre(() => {
		const id = region?.id ?? '';
		if (id !== shownRegion) {
			shownRegion = id;
			searchQuery = '';
			filterOption = 'all';
		}
	});

	let visitedCities = $derived(
		(data.props?.visitedCities || []).filter(
			(visitedCity, index, self) => index === self.findIndex((t) => t.city === visitedCity.city)
		)
	);

	$effect(() => {
		const name = region?.name;
		description = '';
		if (!name) return;

		let cancelled = false;
		fetch(`/api/places/description/?name=${encodeURIComponent(name)}`)
			.then((res) => (res.ok ? res.json() : null))
			.then((json) => {
				if (!cancelled && json && typeof json.extract === 'string') {
					description = json.extract;
				}
			})
			.catch(() => {});

		return () => {
			cancelled = true;
		};
	});

	let visitedCount = $derived(visitedCities.length);
	let notVisitedCount = $derived(allCities.length - visitedCount);

	let filteredCities = $derived.by(() => {
		let cities =
			searchQuery === ''
				? allCities
				: allCities.filter((city) => city.name.toLowerCase().includes(searchQuery.toLowerCase()));

		if (filterOption === 'visited') {
			cities = cities.filter((city) =>
				visitedCities.some((visitedCity) => visitedCity.city === city.id)
			);
		} else if (filterOption === 'not-visited') {
			cities = cities.filter(
				(city) => !visitedCities.some((visitedCity) => visitedCity.city === city.id)
			);
		}

		return cities;
	});

	function clearFilters() {
		searchQuery = '';
		filterOption = 'all';
	}

	function toggleVisited(city: City) {
		return () => {
			const visitedCity = visitedCities.find((visitedCity) => visitedCity.city === city.id);
			if (visitedCity) {
				visitedCities = visitedCities.filter((visitedCity) => visitedCity.city !== city.id);
				removeVisit(city);
			} else {
				markVisited(city);
			}
		};
	}

	async function markVisited(city: City) {
		let res = await fetch(`/api/visited-cities/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ city: city.id })
		});
		if (!res.ok) {
			console.error('Failed to mark city as visited');
			await toastVisitFailure(res, `${$t('worldtravel.failed_to_mark_visit')} ${city.name}`, $t);
			return;
		} else {
			visitedCities = [...visitedCities, await res.json()];
			addToast(
				'success',
				`${$t('worldtravel.visit_to')} ${city.name} ${$t('worldtravel.marked_visited')}`
			);
		}
	}

	async function removeVisit(city: City) {
		let res = await fetch(`/api/visited-cities/${city.id}/`, {
			headers: { 'Content-Type': 'application/json' },
			method: 'DELETE'
		});
		if (!res.ok) {
			await toastVisitFailure(res, `${$t('worldtravel.failed_to_mark_visit')} ${city.name}`, $t);
			// It was taken off the list before asking, so show what the server still has.
			await invalidateAll();
			return;
		} else {
			visitedCities = visitedCities.filter((visitedCity) => visitedCity.city !== city.id);
			addToast('info', `${$t('worldtravel.visit_to')} ${city.name} ${$t('worldtravel.removed')}`);
		}
	}

	// ClusterMap integration for cities
	type VisitStatus = 'visited' | 'not_visited';

	type CityFeatureProperties = {
		id: string | number;
		name: string;
		visitStatus: VisitStatus;
	};

	type CityFeature = {
		type: 'Feature';
		geometry: { type: 'Point'; coordinates: [number, number] };
		properties: CityFeatureProperties;
	};

	type CityFeatureCollection = { type: 'FeatureCollection'; features: CityFeature[] };

	function parseCoordinate(value: number | string | null | undefined): number | null {
		if (value === null || value === undefined) return null;
		const numeric = typeof value === 'number' ? value : Number(value);
		return Number.isFinite(numeric) ? numeric : null;
	}

	function hasCoordinates(item: {
		latitude: number | string | null;
		longitude: number | string | null;
	}) {
		const lat = parseCoordinate(item.latitude);
		const lon = parseCoordinate(item.longitude);
		if (lat === null || lon === null) return false;
		if (lat === 0 && lon === 0) return false;
		return true;
	}

	let hasMappableCities = $derived(allCities.some(hasCoordinates));

	function cityToFeature(city: City): CityFeature | null {
		if (!hasCoordinates(city)) return null;
		const lat = parseCoordinate(city.latitude);
		const lon = parseCoordinate(city.longitude);
		if (lat === null || lon === null) return null;
		const isVisited = visitedCities.some((vc) => vc.city === city.id);
		return {
			type: 'Feature',
			geometry: { type: 'Point', coordinates: [lon, lat] },
			properties: {
				id: city.id,
				name: city.name,
				visitStatus: isVisited ? 'visited' : 'not_visited'
			}
		};
	}

	const CITY_SOURCE_ID = 'worldtravel-cities';
	const cityClusterOptions: ClusterOptions = { radius: 300, maxZoom: 12, minPoints: 2 };

	let citiesGeoJson: CityFeatureCollection = $derived({
		type: 'FeatureCollection',
		features: allCities.map((c) => cityToFeature(c)).filter((f): f is CityFeature => f !== null)
	});

	function getMarkerProps(feature: any): CityFeatureProperties | null {
		return feature && feature.properties ? feature.properties : null;
	}

	function getVisitStatusClass(status: VisitStatus): string {
		return status === 'visited' ? 'bg-green-200' : 'bg-red-200';
	}

	function markerClassResolver(props: { visitStatus?: string } | null): string {
		if (!props?.visitStatus) return '';
		return getVisitStatusClass(props.visitStatus as VisitStatus);
	}

	function markerLabelResolver(props: { name?: string } | null): string {
		if (!props) return '';
		return showGeo ? (props.name ?? '') : '';
	}

	function handleMarkerSelect(event: CustomEvent<any>) {
		const id = event.detail?.markerProps?.id as string | number | undefined;
		if (id === undefined || id === null) return;
		const city = allCities.find((c) => String(c.id) === String(id));
		if (!city) return;
		const isVisited = visitedCities.some((vc) => vc.city === city.id);
		if (isVisited) {
			removeVisit(city);
		} else {
			markVisited(city);
		}
	}
</script>

<svelte:head>
	<meta
		name="description"
		content="View the cities in regions and mark them visited to track your world travel."
	/>
</svelte:head>

<ListPage
	title="{$t('worldtravel.cities_in')} {region?.name ?? ''}"
	icon={CityIcon}
	subtitle={[`${allCities.length} ${$t('worldtravel.cities')}`, localRegionName]
		.filter(Boolean)
		.join(' · ')}
	stats={[
		{ label: $t('adventures.visited'), value: visitedCount, icon: Check, tone: 'text-success' },
		{
			label: $t('worldtravel.remaining'),
			value: notVisitedCount,
			icon: MapMarker,
			tone: 'text-base-content/60'
		}
	]}
	filterCount={searchQuery ? 1 : 0}
	resultCount={filteredCities.length}
	onClearFilters={clearFilters}
>
	{#snippet actions()}
		{#if hasMappableCities}
			<button
				type="button"
				class={['btn btn-sm max-sm:px-2.5', showMap ? 'btn-primary' : 'btn-outline bg-base-100']}
				aria-label={showMap ? $t('worldtravel.hide_map') : $t('worldtravel.show_map')}
				aria-pressed={showMap}
				onclick={() => (showMap = !showMap)}
			>
				<Map class="h-5 w-5" />
				<span class="max-sm:hidden">
					{showMap ? $t('worldtravel.hide_map') : $t('worldtravel.show_map')}
				</span>
			</button>
		{/if}
	{/snippet}

	{#snippet controls()}
		<Tabs
			label={$t('adventures.status_filter')}
			tabs={[
				{ id: 'all', label: $t('adventures.all'), icon: MapMarker },
				{ id: 'visited', label: $t('adventures.visited'), icon: Check },
				{ id: 'not-visited', label: $t('adventures.not_visited'), icon: Cancel }
			]}
			value={filterOption}
			onChange={(id) => (filterOption = id)}
		/>
	{/snippet}

	{#snippet filters()}
		<FilterSection title={$t('navbar.search')} icon={Search}>
			<input
				type="search"
				class="input w-full"
				placeholder={$t('navbar.search')}
				aria-label={$t('navbar.search')}
				bind:value={searchQuery}
			/>
		</FilterSection>
		<TravelProgress
			visited={visitedCount}
			total={allCities.length}
			completed={$t('worldtravel.region_completed')}
		/>
	{/snippet}

	<div class="space-y-4">
		{#if description}
			<details class="group">
				<summary
					class="flex w-fit cursor-pointer list-none items-center gap-2 text-sm text-base-content/70 hover:text-primary"
				>
					<Info class="h-4 w-4" />
					{$t('worldtravel.about_region')}
				</summary>
				<p class="mt-2 max-w-prose text-sm leading-relaxed text-base-content/80">{description}</p>
			</details>
		{/if}

		<!-- Map Section -->
		{#if showMap && hasMappableCities}
			<div>
				<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
					<div
						class="flex items-center justify-between px-4 py-3 bg-base-200/50 border-b border-base-300"
					>
						<span class="font-semibold flex items-center gap-2">
							<Map class="w-5 h-5 text-primary" />
							{$t('worldtravel.interactive_map')}
						</span>
						<div class="flex items-center gap-4 text-sm text-base-content/70">
							<span class="flex items-center gap-1.5">
								<span class="w-3 h-3 bg-green-200 rounded-full border"></span>
								{$t('adventures.visited')}
							</span>
							<span class="flex items-center gap-1.5">
								<span class="w-3 h-3 bg-red-200 rounded-full border"></span>
								{$t('adventures.not_visited')}
							</span>
						</div>
					</div>
					<ClusterMap
						geoJson={citiesGeoJson}
						sourceId={CITY_SOURCE_ID}
						clusterOptions={cityClusterOptions}
						basemapType={normalizeBasemapType(data.user?.map_style)}
						mapClass="aspect-[16/10] w-full"
						fitLevel="city"
						on:markerSelect={handleMarkerSelect}
						{getMarkerProps}
						markerClass={markerClassResolver}
						markerLabel={markerLabelResolver}
					/>
				</div>
			</div>
		{/if}

		{#if filteredCities.length === 0}
			<EmptyState
				icon={CityIcon}
				title={$t('worldtravel.no_cities_found')}
				text={$t('worldtravel.no_countries_found_desc')}
				><button class="btn btn-primary" onclick={clearFilters}>
					{$t('worldtravel.clear_filters')}
				</button></EmptyState
			>
		{:else}
			<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
				<div
					class="hidden xl:grid items-center gap-3 px-4 py-2.5 text-xs font-semibold text-base-content/70 bg-base-200/50 border-b border-base-300 city-header"
				>
					<span></span>
					<span>{$t('adventures.city')}</span>
					<span>{$t('adventures.region')}</span>
					<span>Country</span>
				</div>
				<div class="divide-y divide-base-300/50">
					{#each filteredCities as city (city.id)}
						<CityCard
							{city}
							visited={visitedCities.some((visitedCity) => visitedCity.city === city.id)}
							on:visit={(e) => {
								visitedCities = [...visitedCities, e.detail];
							}}
							on:remove={() => {
								visitedCities = visitedCities.filter((visitedCity) => visitedCity.city !== city.id);
							}}
						/>
					{/each}
				</div>
			</div>
		{/if}

		{#if locations.length > 0}
			<h2 class="text-xl font-bold mt-10 mb-4">{$t('worldtravel.your_locations_here')}</h2>
			<div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-6">
				{#each locations as adventure (adventure.id)}
					<LocationCard user={data.user} {adventure} readOnly />
				{/each}
			</div>
			{#if region && locationsCount > locations.length}
				<a
					class="btn btn-ghost btn-sm mt-4"
					href="/locations?region={encodeURIComponent(region.id)}"
				>
					{$t('worldtravel.see_all_locations', { values: { count: locationsCount } })}
				</a>
			{/if}
		{/if}
	</div>
</ListPage>

<style>
	.city-header {
		grid-template-columns: 2.5rem 1fr 9rem 7rem;
	}
</style>
