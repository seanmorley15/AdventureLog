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
	import MapMarker from '~icons/mdi/map-marker';
	import Search from '~icons/mdi/magnify';
	import Clear from '~icons/mdi/close';
	import Filter from '~icons/mdi/filter-variant';
	import Map from '~icons/mdi/map';
	import Check from '~icons/mdi/check-circle';
	import Cancel from '~icons/mdi/cancel';
	import Trophy from '~icons/mdi/trophy';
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
	let sidebarOpen = $state(false);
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
	let completionPercentage = $derived(
		allCities.length > 0 ? Math.round((visitedCount / allCities.length) * 100) : 0
	);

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

	function toggleSidebar() {
		sidebarOpen = !sidebarOpen;
	}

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
	<title>{region?.name ?? $t('navbar.worldtravel')} · AdventureLog</title>
	<meta
		name="description"
		content="View the cities in regions and mark them visited to track your world travel."
	/>
</svelte:head>

<div class="min-h-screen bg-gradient-to-br from-base-200 via-base-100 to-base-200">
	<div class="drawer lg:drawer-open">
		<input id="cities-drawer" type="checkbox" class="drawer-toggle" bind:checked={sidebarOpen} />

		<div class="drawer-content">
			<!-- Header Section -->
			<div class="sticky top-0 z-40 bg-base-100/80 backdrop-blur-lg border-b border-base-300">
				<div class="container mx-auto px-6 py-4">
					<div class="flex items-center justify-between">
						<div class="flex items-center gap-4">
							<button class="btn btn-ghost btn-square lg:hidden" onclick={toggleSidebar}>
								<Filter class="w-5 h-5" />
							</button>
							<div class="flex items-center gap-3">
								<div class="p-2 bg-primary/10 rounded-xl">
									<CityIcon class="w-8 h-8 text-primary" />
								</div>
								<div>
									<h1 class="text-3xl font-bold bg-clip-text text-primary">
										{$t('worldtravel.cities_in')}
										{region?.name}
										{#if localRegionName}
											<span class="text-xl font-normal text-base-content/70"
												>· {localRegionName}</span
											>
										{/if}
									</h1>
									<p class="text-sm text-base-content/70">
										{filteredCities.length}
										{$t('worldtravel.of')}
										{allCities.length}
										{$t('worldtravel.cities')} ·
										<span class="text-success">{visitedCount} {$t('adventures.visited')}</span>
									</p>
								</div>
							</div>
						</div>

						<div class="hidden md:flex items-center gap-2">
							{#if completionPercentage === 100}
								<div class="badge badge-success gap-2 px-3">
									<Trophy class="w-4 h-4" />
									{$t('worldtravel.complete')}
								</div>
							{:else}
								<div class="badge badge-primary gap-2 px-3">
									{completionPercentage}%
								</div>
							{/if}
						</div>
					</div>

					{#if description}
						<details class="mt-3 group">
							<summary
								class="text-sm text-base-content/70 cursor-pointer hover:text-primary flex items-center gap-2 list-none"
							>
								<Info class="w-4 h-4" />
								{$t('worldtravel.about_region')}
							</summary>
							<p
								class="text-sm text-base-content/70 mt-2 pl-6 leading-relaxed max-h-32 overflow-y-auto"
							>
								{description}
							</p>
						</details>
					{/if}

					<!-- Search and Filters -->
					<div class="mt-4 flex flex-col lg:flex-row lg:items-center gap-4">
						<div class="relative flex-1 max-w-md">
							<Search
								class="pointer-events-none absolute left-3 z-10 top-1/2 -translate-y-1/2 w-4 h-4 text-base-content/70"
							/>
							<input
								type="text"
								placeholder={$t('navbar.search')}
								class="input w-full pl-10 pr-10 bg-base-100/80"
								bind:value={searchQuery}
							/>
							{#if searchQuery.length > 0}
								<button
									class="absolute right-3 top-1/2 z-10 -translate-y-1/2 text-base-content/70 hover:text-base-content"
									onclick={() => (searchQuery = '')}
								>
									<Clear class="w-4 h-4" />
								</button>
							{/if}
						</div>

						{#if hasMappableCities}
							<button
								class="btn btn-outline gap-2 {showMap ? 'btn-active' : ''}"
								onclick={() => (showMap = !showMap)}
							>
								<Map class="w-4 h-4" />
								<span class="hidden sm:inline">
									{showMap ? $t('worldtravel.hide_map') : $t('worldtravel.show_map')}
								</span>
							</button>
						{/if}

						<!-- Filter Chips -->
						<div class="flex flex-wrap items-center gap-2">
							<span class="text-sm font-medium text-base-content/70"
								>{$t('worldtravel.filter_by')}:</span
							>
							<div class="tabs tabs-box bg-base-200">
								<button
									class="tab tab-sm gap-2 {filterOption === 'all' ? 'tab-active' : ''}"
									onclick={() => (filterOption = 'all')}
								>
									<MapMarker class="w-3 h-3" />
									{$t('adventures.all')}
								</button>
								<button
									class="tab tab-sm gap-2 {filterOption === 'visited' ? 'tab-active' : ''}"
									onclick={() => (filterOption = 'visited')}
								>
									<Check class="w-3 h-3" />
									{$t('adventures.visited')}
								</button>
								<button
									class="tab tab-sm gap-2 {filterOption === 'not-visited' ? 'tab-active' : ''}"
									onclick={() => (filterOption = 'not-visited')}
								>
									<Cancel class="w-3 h-3" />
									{$t('adventures.not_visited')}
								</button>
							</div>

							{#if searchQuery || filterOption !== 'all'}
								<button class="btn btn-ghost btn-xs gap-1" onclick={clearFilters}>
									<Clear class="w-3 h-3" />
									{$t('worldtravel.clear_all')}
								</button>
							{/if}
						</div>
					</div>
				</div>
			</div>

			<!-- Map Section -->
			{#if showMap && hasMappableCities}
				<div class="container mx-auto px-6 py-4">
					<div class="card bg-base-100 shadow-xl overflow-hidden">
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

			<!-- Main Content -->
			<div class="container mx-auto px-6 py-6">
				{#if filteredCities.length === 0}
					<div class="flex flex-col items-center justify-center py-16">
						<div class="p-6 bg-base-200/50 rounded-2xl mb-6">
							<CityIcon class="w-16 h-16 text-base-content/30" />
						</div>
						<h3 class="text-xl font-semibold text-base-content/70 mb-2">
							{$t('worldtravel.no_cities_found')}
						</h3>
						<p class="text-base-content/70 text-center max-w-md mb-6">
							{$t('worldtravel.no_countries_found_desc')}
						</p>
						<button class="btn btn-primary gap-2" onclick={clearFilters}>
							<Clear class="w-4 h-4" />
							{$t('worldtravel.clear_filters')}
						</button>
					</div>
				{:else}
					<div class="card bg-base-100 shadow-xl overflow-hidden">
						<div
							class="hidden xl:grid items-center gap-3 px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-base-content/70 bg-base-200/50 border-b border-base-300 city-header"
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
										visitedCities = visitedCities.filter(
											(visitedCity) => visitedCity.city !== city.id
										);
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
		</div>

		<!-- Sidebar -->
		<div class="drawer-side z-50">
			<label for="cities-drawer" class="drawer-overlay"></label>
			<div class="w-80 min-h-full bg-base-100 shadow-2xl">
				<div class="p-6">
					<div class="flex items-center gap-3 mb-8">
						<div class="p-2 bg-primary/10 rounded-lg">
							<Filter class="w-6 h-6 text-primary" />
						</div>
						<h2 class="text-xl font-bold">{$t('worldtravel.progress_and_stats')}</h2>
					</div>

					<div class="card bg-base-200/50 p-4 mb-6">
						<h3 class="font-semibold text-lg mb-4 flex items-center gap-2">
							<CityIcon class="w-5 h-5" />
							{region?.name}
						</h3>

						<div class="space-y-4">
							<div class="stat p-0">
								<div class="stat-title text-sm">{$t('worldtravel.total_cities')}</div>
								<div class="stat-value text-2xl">{allCities.length}</div>
							</div>

							<div class="grid grid-cols-2 gap-4">
								<div class="stat p-0">
									<div class="stat-title text-xs">{$t('adventures.visited')}</div>
									<div class="stat-value text-lg text-success">{visitedCount}</div>
								</div>
								<div class="stat p-0">
									<div class="stat-title text-xs">{$t('worldtravel.remaining')}</div>
									<div class="stat-value text-lg text-error">{notVisitedCount}</div>
								</div>
							</div>

							<div class="space-y-2">
								<div class="flex justify-between text-sm">
									<span>{$t('worldtravel.progress')}</span>
									<span>{completionPercentage}%</span>
								</div>
								<progress
									class="progress progress-primary w-full"
									value={visitedCount}
									max={allCities.length || 1}
								></progress>
							</div>

							{#if completionPercentage === 100}
								<div class="alert alert-success py-2">
									<Trophy class="w-4 h-4" />
									<span class="text-sm">{$t('worldtravel.region_completed')}!</span>
								</div>
							{/if}
						</div>
					</div>

					{#if hasMappableCities}
						<div class="space-y-3">
							<button class="btn btn-outline w-full gap-2" onclick={() => (showMap = !showMap)}>
								<Map class="w-4 h-4" />
								{showMap ? $t('worldtravel.hide_map') : $t('worldtravel.show_map')}
							</button>
						</div>
					{/if}
				</div>
			</div>
		</div>
	</div>
</div>

<style>
	.city-header {
		grid-template-columns: 2.5rem 1fr 9rem 7rem;
	}
</style>
