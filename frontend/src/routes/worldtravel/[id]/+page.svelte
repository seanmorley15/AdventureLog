<script lang="ts">
	import { run } from 'svelte/legacy';

	import RegionCard from '#lib/components/cards/RegionCard.svelte';
	import type { Location, Region, VisitedRegion } from '#lib/types.js';
	import ClusterMap from '#lib/components/ClusterMap.svelte';
	import type { ClusterOptions } from 'svelte-maplibre';
	import LocationCard from '#lib/components/cards/LocationCard.svelte';
	import type { PageData } from './$types';
	import { addToast } from '#lib/toasts.js';
	import { localName, matchesName, toastVisitFailure } from '#lib/worldtravel.js';
	import { invalidateAll } from '$app/navigation';
	import { t } from 'svelte-i18n';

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
	import Info from '~icons/mdi/information-outline';
	import Cancel from '~icons/mdi/cancel';
	import Flag from '~icons/mdi/flag';
	import { normalizeBasemapType } from '#lib';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	let locations: Location[] = $derived(data.props?.locations ?? []);
	let locationsCount: number = $derived(data.props?.locationsCount ?? 0);

	let regions: Region[] = $derived(data.props?.regions || []);
	let visitedRegions: VisitedRegion[] = $state<VisitedRegion[]>([]);
	let description: string = $derived(data.props?.description || '');
	let filteredRegions: Region[] = $state([]);
	let searchQuery: string = $state('');
	let showGeo: boolean = true;
	let showMap: boolean = $state(false);
	let filterOption: string = $state('all');

	const country = $derived(data.props?.country || null);
	// Statistics
	let numRegions: number = $derived(country?.num_regions || 0);
	let localCountryName = $derived(country ? localName(country.name, country.native_name) : null);
	let numVisitedRegions: number = $state(0);

	$effect.pre(() => {
		visitedRegions = (data.props?.visitedRegions || []).filter(
			(visitedRegion, index, self) =>
				index === self.findIndex((t) => t.region === visitedRegion.region)
		);
		numVisitedRegions = country?.num_visits || 0;
	});

	// The page is reused when one country opens another (the United States opening Puerto Rico),
	// and would keep the search and filter typed into the first.
	let shownCountry = '';
	$effect.pre(() => {
		const code = country?.country_code ?? '';
		if (code !== shownCountry) {
			shownCountry = code;
			searchQuery = '';
			filterOption = 'all';
		}
	});

	let visitedCount = $derived(visitedRegions.length);
	let notVisitedCount = $derived(regions.length - visitedCount);

	// Filter regions based on search and filter options
	run(() => {
		if (searchQuery === '') {
			filteredRegions = regions;
		} else {
			filteredRegions = regions.filter((region) =>
				matchesName(searchQuery, region.name, region.native_name)
			);
		}

		if (filterOption === 'visited') {
			filteredRegions = filteredRegions.filter((region) =>
				visitedRegions.some((visitedRegion) => visitedRegion.region === region.id)
			);
		} else if (filterOption === 'not-visited') {
			filteredRegions = filteredRegions.filter(
				(region) => !visitedRegions.some((visitedRegion) => visitedRegion.region === region.id)
			);
		}
	});

	function clearFilters() {
		searchQuery = '';
		filterOption = 'all';
	}

	function togleVisited(region: Region) {
		return () => {
			const visitedRegion = visitedRegions.find(
				(visitedRegion) => visitedRegion.region === region.id
			);
			if (visitedRegion) {
				visitedRegions = visitedRegions.filter(
					(visitedRegion) => visitedRegion.region !== region.id
				);
				removeVisit(region);
			} else {
				markVisited(region);
			}
		};
	}

	async function markVisited(region: Region) {
		let res = await fetch(`/api/visited-regions/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ region: region.id })
		});
		if (!res.ok) {
			console.error('Failed to mark region as visited');
			await toastVisitFailure(res, `${$t('worldtravel.failed_to_mark_visit')} ${region.name}`, $t);
			return;
		} else {
			visitedRegions = [...visitedRegions, await res.json()];
			addToast(
				'success',
				`${$t('worldtravel.visit_to')} ${region.name} ${$t('worldtravel.marked_visited')}`
			);
		}
	}

	async function removeVisit(region: Region) {
		let res = await fetch(`/api/visited-regions/${region.id}/`, {
			headers: { 'Content-Type': 'application/json' },
			method: 'DELETE'
		});
		if (!res.ok) {
			await toastVisitFailure(res, `${$t('worldtravel.failed_to_mark_visit')} ${region.name}`, $t);
			// It was taken off the list before asking, so show what the server still has.
			await invalidateAll();
			return;
		} else {
			visitedRegions = visitedRegions.filter((visitedRegion) => visitedRegion.region !== region.id);
			addToast('info', `${$t('worldtravel.visit_to')} ${region.name} ${$t('worldtravel.removed')}`);
		}
	}

	// ClusterMap integration for regions
	type VisitStatus = 'visited' | 'not_visited';

	type RegionFeatureProperties = {
		id: string | number;
		name: string;
		visitStatus: VisitStatus;
	};

	type RegionFeature = {
		type: 'Feature';
		geometry: {
			type: 'Point';
			coordinates: [number, number];
		};
		properties: RegionFeatureProperties;
	};

	type RegionFeatureCollection = {
		type: 'FeatureCollection';
		features: RegionFeature[];
	};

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

	let hasMappableRegions = $derived(regions.some(hasCoordinates));

	function regionToFeature(region: Region): RegionFeature | null {
		if (!hasCoordinates(region)) return null;
		const lat = parseCoordinate(region.latitude);
		const lon = parseCoordinate(region.longitude);
		if (lat === null || lon === null) return null;

		const isVisited = visitedRegions.some((vr) => vr.region === region.id);
		return {
			type: 'Feature',
			geometry: { type: 'Point', coordinates: [lon, lat] },
			properties: {
				id: region.id,
				name: region.name,
				visitStatus: isVisited ? 'visited' : 'not_visited'
			}
		};
	}

	const REGION_SOURCE_ID = 'worldtravel-regions';
	const regionClusterOptions: ClusterOptions = { radius: 300, maxZoom: 8, minPoints: 2 };

	let regionsGeoJson: RegionFeatureCollection = $state({ type: 'FeatureCollection', features: [] });
	run(() => {
		// Explicitly depend on visitedRegions to trigger reactivity when visit status changes
		visitedRegions;
		regionsGeoJson = {
			type: 'FeatureCollection',
			features: regions.map((r) => regionToFeature(r)).filter((f): f is RegionFeature => f !== null)
		};
	});

	function getMarkerProps(feature: any): RegionFeatureProperties | null {
		return feature && feature.properties ? feature.properties : null;
	}

	function getVisitStatusClass(status: VisitStatus): string {
		switch (status) {
			case 'visited':
				return 'bg-green-200';
			case 'not_visited':
			default:
				return 'bg-red-200';
		}
	}

	function markerClassResolver(props: { visitStatus?: string } | null): string {
		if (!props?.visitStatus) return '';
		return getVisitStatusClass(props.visitStatus as VisitStatus);
	}

	function markerLabelResolver(props: { name?: string } | null): string {
		// Toggle label visibility while keeping marker visible
		if (!props) return '';
		return showGeo ? (props.name ?? '') : '';
	}

	function handleMarkerSelect(event: CustomEvent<any>) {
		const id = event.detail?.markerProps?.id as string | number | undefined;
		if (id === undefined || id === null) return;
		const region = regions.find((r) => String(r.id) === String(id));
		if (!region) return;
		// Toggle visit on click
		const isVisited = visitedRegions.some((vr) => vr.region === region.id);
		if (isVisited) {
			removeVisit(region);
		} else {
			markVisited(region);
		}
	}
</script>

<svelte:head>
	<meta
		name="description"
		content="View the regions in countries and mark them visited to track your world travel."
	/>
</svelte:head>

<ListPage
	title="{$t('worldtravel.regions_in')} {country?.name ?? ''}"
	icon={Flag}
	image={country?.flag_url}
	subtitle={[`${regions.length} ${$t('worldtravel.regions')}`, localCountryName]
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
	resultCount={filteredRegions.length}
	onClearFilters={clearFilters}
>
	{#snippet actions()}
		{#if hasMappableRegions}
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
			total={regions.length}
			completed={$t('worldtravel.country_completed')}
		/>
	{/snippet}

	<div class="space-y-4">
		{#if description}
			<details class="group">
				<summary
					class="flex w-fit cursor-pointer list-none items-center gap-2 text-sm text-base-content/70 hover:text-primary"
				>
					<Info class="h-4 w-4" />
					{$t('worldtravel.about_country')}
				</summary>
				<p class="mt-2 max-w-prose text-sm leading-relaxed text-base-content/80">{description}</p>
			</details>
		{/if}

		<!-- Map Section -->
		{#if showMap && hasMappableRegions}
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
						geoJson={regionsGeoJson}
						sourceId={REGION_SOURCE_ID}
						clusterOptions={regionClusterOptions}
						basemapType={normalizeBasemapType(data.user?.map_style)}
						mapClass="aspect-[16/10] w-full"
						fitLevel="region"
						on:markerSelect={handleMarkerSelect}
						{getMarkerProps}
						markerClass={markerClassResolver}
						markerLabel={markerLabelResolver}
					/>
				</div>
			</div>
		{/if}

		{#if filteredRegions.length === 0}
			<EmptyState
				icon={MapMarker}
				title={$t('worldtravel.no_regions_found')}
				text={$t('worldtravel.no_countries_found_desc')}
				><button class="btn btn-primary" onclick={clearFilters}>
					{$t('worldtravel.clear_filters')}
				</button></EmptyState
			>
		{:else}
			<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
				<div
					class="hidden sm:grid items-center gap-3 px-4 py-2.5 text-xs font-semibold text-base-content/70 bg-base-200/50 border-b border-base-300"
					style="grid-template-columns: 2.5rem 1fr 7rem 5rem 8rem"
				>
					<span></span>
					<span>{$t('map.regions')}</span>
					<span>Country</span>
					<span class="first-letter:uppercase">{$t('worldtravel.cities')}</span>
					<span></span>
				</div>
				<div class="divide-y divide-base-300/50">
					{#each filteredRegions as region (region.id)}
						<RegionCard
							{region}
							visited={visitedRegions.some((visitedRegion) => visitedRegion.region === region.id)}
							on:visit={(e) => {
								visitedRegions = [...visitedRegions, e.detail];
								numVisitedRegions++;
							}}
							on:remove={() => {
								visitedRegions = visitedRegions.filter(
									(visitedRegion) => visitedRegion.region !== region.id
								);
								numVisitedRegions--;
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
			{#if locationsCount > locations.length}
				<a
					class="btn btn-ghost btn-sm mt-4"
					href="/locations?country={encodeURIComponent(country?.country_code ?? '')}"
				>
					{$t('worldtravel.see_all_locations', { values: { count: locationsCount } })}
				</a>
			{/if}
		{/if}
	</div>
</ListPage>
