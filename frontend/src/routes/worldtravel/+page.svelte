<script lang="ts">
	import { run } from 'svelte/legacy';

	import { goto } from '$app/navigation';
	import CountryCard from '#lib/components/cards/CountryCard.svelte';
	import { matchesName } from '#lib/worldtravel.js';
	import ClusterMap from '#lib/components/ClusterMap.svelte';
	import type { Country } from '#lib/types.js';
	import type { PageData } from './$types';
	import { t } from 'svelte-i18n';
	import type { ClusterOptions } from 'svelte-maplibre';

	// Icons
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import TravelProgress from '#lib/components/worldtravel/TravelProgress.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import Dice from '~icons/mdi/dice-multiple';
	import Globe from '~icons/mdi/earth';
	import Search from '~icons/mdi/magnify';
	import Map from '~icons/mdi/map';
	import Pin from '~icons/mdi/map-marker';
	import Check from '~icons/mdi/check-circle';
	import Progress from '~icons/mdi/progress-check';
	import Cancel from '~icons/mdi/cancel';
	import { normalizeBasemapType } from '#lib';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();
	let searchQuery: string = $state('');
	let filteredCountries: Country[] = $state([]);
	const allCountries: Country[] = $derived(data.props?.countries || []);
	let worldSubregions: string[] = $derived(
		[
			...new Set(
				allCountries
					.map((country) => country.subregion)
					.filter((subregion): subregion is string => subregion !== null)
			)
		].filter((subregion) => subregion !== '')
	);
	let showMap: boolean = $state(false);
	let showGlobeSpin: boolean = $state(false);

	type VisitStatus = 'not_visited' | 'partial' | 'complete';

	type CountryFeatureProperties = {
		id: string;
		name: string;
		country_code: string;
		visitStatus: VisitStatus;
		num_visits: number;
		num_regions: number;
	};

	type CountryFeature = {
		type: 'Feature';
		geometry: {
			type: 'Point';
			coordinates: [number, number];
		};
		properties: CountryFeatureProperties;
	};

	type CountryFeatureCollection = {
		type: 'FeatureCollection';
		features: CountryFeature[];
	};
	const COUNTRY_SOURCE_ID = 'worldtravel-countries';
	const countryClusterOptions: ClusterOptions = {
		radius: 300,
		maxZoom: 5,
		minPoints: 1
	};

	let countriesGeoJson: CountryFeatureCollection = $state({
		type: 'FeatureCollection',
		features: []
	});

	function parseCoordinate(value: number | string | null | undefined): number | null {
		if (value === null || value === undefined) {
			return null;
		}

		const numeric = typeof value === 'number' ? value : Number(value);
		return Number.isFinite(numeric) ? numeric : null;
	}

	function getCountryCoordinates(country: Country): [number, number] | null {
		const latitude = parseCoordinate(country.latitude);
		const longitude = parseCoordinate(country.longitude);

		if (latitude === null || longitude === null) {
			return null;
		}

		return [longitude, latitude];
	}

	function getVisitStatus(country: Country): VisitStatus {
		if (country.num_visits === 0) {
			return 'not_visited';
		}
		if (country.num_regions > 0 && country.num_visits >= country.num_regions) {
			return 'complete';
		}
		return 'partial';
	}

	function countryToFeature(country: Country, coordinates: [number, number]): CountryFeature {
		const visitStatus = getVisitStatus(country);
		return {
			type: 'Feature',
			geometry: {
				type: 'Point',
				coordinates
			},
			properties: {
				id: country.country_code,
				name: country.name,
				country_code: country.country_code,
				visitStatus,
				num_visits: country.num_visits,
				num_regions: country.num_regions
			}
		};
	}

	function getVisitStatusClass(status: VisitStatus): string {
		switch (status) {
			case 'not_visited':
				return 'bg-red-200';
			case 'complete':
				return 'bg-green-200';
			default:
				return 'bg-blue-200';
		}
	}

	function getMarkerProps(feature: any): CountryFeatureProperties | null {
		if (!feature) {
			return null;
		}

		return feature.properties ?? null;
	}

	function markerClassResolver(props: { visitStatus?: string } | null): string {
		if (!props?.visitStatus) {
			return '';
		}

		if (
			props.visitStatus === 'not_visited' ||
			props.visitStatus === 'partial' ||
			props.visitStatus === 'complete'
		) {
			return getVisitStatusClass(props.visitStatus);
		}

		return '';
	}

	function handleMarkerSelect(event: CustomEvent<{ countryCode?: string }>) {
		const countryCode = event.detail.countryCode;
		if (!countryCode) {
			return;
		}

		goto(`/worldtravel/${countryCode}`);
	}

	let filterOption: string = $state('all');
	let subRegionOption: string = $state('');

	// Statistics
	let totalCountries = $derived(allCountries.length);
	let visitedCountries = $derived(allCountries.filter((country) => country.num_visits > 0).length);
	let completeCountries = $derived(
		allCountries.filter((country) => country.num_visits === country.num_regions).length
	);
	let partialCountries = $derived(
		allCountries.filter(
			(country) => country.num_visits > 0 && country.num_visits < country.num_regions
		).length
	);
	let notVisitedCountries = $derived(
		allCountries.filter((country) => country.num_visits === 0).length
	);

	run(() => {
		if (searchQuery === '') {
			filteredCountries = allCountries;
		} else {
			filteredCountries = allCountries.filter((country) =>
				matchesName(searchQuery, country.name, country.native_name)
			);
		}

		if (filterOption === 'partial') {
			filteredCountries = filteredCountries.filter(
				(country) => country.num_visits > 0 && country.num_visits < country.num_regions
			);
		} else if (filterOption === 'complete') {
			filteredCountries = filteredCountries.filter(
				(country) => country.num_visits === country.num_regions
			);
		} else if (filterOption === 'not') {
			filteredCountries = filteredCountries.filter((country) => country.num_visits === 0);
		}

		if (subRegionOption !== '') {
			filteredCountries = filteredCountries.filter(
				(country) => country.subregion === subRegionOption
			);
		}
	});

	run(() => {
		countriesGeoJson = {
			type: 'FeatureCollection',
			features: filteredCountries
				.map((country) => {
					const coordinates = getCountryCoordinates(country);
					if (!coordinates) {
						return null;
					}

					return countryToFeature(country, coordinates);
				})
				.filter((feature): feature is CountryFeature => feature !== null)
		};
	});

	// when isGlobeSpin is enabled, fetch /api/globe-spin/
	type GlobeSpinData = {
		country: {
			flag_url: string;
			name: string;
			country_code: string;
			num_visits: number;
			subregion: string;
			capital: string;
			num_regions: number;
		};
		region: { name: string; num_cities: number };
		city: { name: string; region_name: string };
	};
	let globeSpinData: GlobeSpinData | null = $state(null);
	let isLoadingGlobeSpin = $state(false);

	async function fetchGlobeSpin() {
		isLoadingGlobeSpin = true;
		try {
			const response = await fetch('/api/globe-spin/');
			if (response.ok) {
				globeSpinData = await response.json();
			} else {
				console.error('Failed to fetch globe spin data');
			}
		} catch (error) {
			console.error('Error fetching globe spin data:', error);
		} finally {
			isLoadingGlobeSpin = false;
		}
	}

	function clearFilters() {
		searchQuery = '';
		filterOption = 'all';
		subRegionOption = '';
	}
</script>

<svelte:head>
	<meta name="description" content="Explore the world and add countries to your visited list!" />
</svelte:head>

<ListPage
	title={$t('navbar.worldtravel')}
	icon={Globe}
	subtitle="{totalCountries} {$t('worldtravel.countries')}"
	stats={[
		{ label: $t('adventures.visited'), value: visitedCountries, icon: Check, tone: 'text-success' },
		{
			label: $t('worldtravel.remaining'),
			value: notVisitedCountries,
			icon: Globe,
			tone: 'text-base-content/60'
		}
	]}
	filterCount={(searchQuery ? 1 : 0) + (subRegionOption ? 1 : 0)}
	resultCount={filteredCountries.length}
	onClearFilters={clearFilters}
>
	{#snippet actions()}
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
		<button
			type="button"
			class={[
				'btn btn-sm max-sm:px-2.5',
				showGlobeSpin ? 'btn-primary' : 'btn-outline bg-base-100'
			]}
			aria-label={showGlobeSpin
				? $t('worldtravel.hide_globe_spin')
				: $t('worldtravel.show_globe_spin')}
			aria-pressed={showGlobeSpin}
			onclick={() => {
				showGlobeSpin = !showGlobeSpin;
				if (showGlobeSpin) fetchGlobeSpin();
			}}
		>
			<Dice class="h-5 w-5" />
			<span class="max-sm:hidden">
				{showGlobeSpin ? $t('worldtravel.hide_globe_spin') : $t('worldtravel.show_globe_spin')}
			</span>
		</button>
	{/snippet}

	{#snippet controls()}
		<Tabs
			label={$t('adventures.status_filter')}
			tabs={[
				{ id: 'all', label: $t('adventures.all'), icon: Globe },
				{
					id: 'complete',
					label: $t('worldtravel.complete'),
					icon: Check,
					count: completeCountries
				},
				{
					id: 'partial',
					label: $t('worldtravel.partial'),
					icon: Progress,
					count: partialCountries
				},
				{ id: 'not', label: $t('adventures.not_visited'), icon: Cancel }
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
		<TravelProgress visited={visitedCountries} total={totalCountries} />
		<FilterSection title={$t('adventures.region')} icon={Pin}>
			<div class="flex flex-col">
				<label class="filter-option">
					<input
						type="radio"
						name="region"
						class="radio radio-primary"
						checked={subRegionOption === ''}
						onchange={() => (subRegionOption = '')}
					/>
					<span class="text-sm leading-snug min-w-0">{$t('worldtravel.all_regions')}</span>
				</label>
				{#each worldSubregions as subregion}
					<label class="filter-option">
						<input
							type="radio"
							name="region"
							class="radio radio-primary"
							checked={subRegionOption === subregion}
							onchange={() => (subRegionOption = subregion)}
						/>
						<span class="text-sm leading-snug min-w-0">{subregion}</span>
					</label>
				{/each}
			</div>
		</FilterSection>
	{/snippet}

	<div class="space-y-4">
		{#if visitedCountries === 0}
			<p class="text-sm text-base-content/70">{$t('worldtravel.no_visits_hint')}</p>
		{/if}

		<!-- Map Section -->
		{#if showMap}
			<div>
				<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
					<div class="card-body p-4">
						<ClusterMap
							geoJson={countriesGeoJson}
							sourceId={COUNTRY_SOURCE_ID}
							clusterOptions={countryClusterOptions}
							basemapType={normalizeBasemapType(data.user?.map_style)}
							mapClass="aspect-[16/10] w-full rounded-lg"
							fitLevel="country"
							on:markerSelect={handleMarkerSelect}
							{getMarkerProps}
							markerClass={markerClassResolver}
						/>
					</div>
				</div>
			</div>
		{/if}

		<!-- Globe Spin Section -->
		{#if showGlobeSpin}
			<div>
				<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
					<div class="card-body p-3 sm:p-4">
						{#if isLoadingGlobeSpin}
							<div class="flex items-center gap-3">
								<div
									class="w-10 h-10 rounded-full bg-primary/10 border border-primary/30 flex items-center justify-center shrink-0 animate-spin"
									style="animation-duration: 3s;"
								>
									<Globe class="w-5 h-5 text-primary" />
								</div>
								<div class="min-w-0">
									<p class="font-semibold text-primary leading-tight">
										{$t('worldtravel.spinning_globe') + '...'}
									</p>
									<p class="text-sm text-base-content/70">
										{$t('worldtravel.loading_globe_spin')}
									</p>
								</div>
							</div>
						{:else if globeSpinData}
							<div class="flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-4">
								<img
									src={globeSpinData.country.flag_url}
									alt="{globeSpinData.country.name} flag"
									class="w-28 h-[4.5rem] sm:w-32 sm:h-20 object-cover rounded-xl border border-base-300 shadow-md shrink-0"
								/>

								<div class="min-w-0 flex-1 space-y-1.5">
									<div class="flex flex-wrap items-center gap-x-2 gap-y-1">
										<h2 class="text-lg sm:text-xl font-bold text-primary leading-tight">
											{globeSpinData.country.name}
										</h2>
										<div class="badge badge-primary badge-sm">
											{globeSpinData.country.country_code}
										</div>
										{#if globeSpinData.country.num_visits > 0}
											<div class="badge badge-success badge-sm gap-1">
												<Check class="w-3 h-3" />
												{$t('adventures.visited')}
											</div>
										{/if}
										<div class="badge badge-outline badge-sm gap-1">
											<Pin class="w-3 h-3" />
											{globeSpinData.country.subregion}
										</div>
										{#if globeSpinData.country.capital}
											<div class="badge badge-outline badge-sm gap-1">
												<Globe class="w-3 h-3" />
												{globeSpinData.country.capital}
											</div>
										{/if}
										{#if globeSpinData.region}
											<div class="badge badge-accent badge-soft badge-sm gap-1">
												<Pin class="w-3 h-3" />
												{globeSpinData.region.name}
											</div>
										{/if}
										{#if globeSpinData.city}
											<div class="badge badge-success badge-soft badge-sm gap-1">
												<Map class="w-3 h-3" />
												{globeSpinData.city.name}
											</div>
										{/if}
									</div>

									<div class="flex items-center gap-2 max-w-md">
										<progress
											class="progress progress-primary h-2 flex-1"
											value={globeSpinData.country.num_visits}
											max={globeSpinData.country.num_regions}
										></progress>
										<span class="text-xs font-medium text-primary whitespace-nowrap">
											{globeSpinData.country.num_visits}/{globeSpinData.country.num_regions}
										</span>
										<span class="text-xs text-base-content/70 whitespace-nowrap hidden sm:inline">
											{globeSpinData.country.num_regions
												? Math.round(
														(globeSpinData.country.num_visits / globeSpinData.country.num_regions) *
															100
													)
												: 0}%
										</span>
									</div>
								</div>

								<div class="flex sm:flex-col gap-2 shrink-0">
									<a
										href="/worldtravel/{globeSpinData.country.country_code}"
										class="btn btn-primary btn-sm gap-1.5 flex-1 sm:flex-none"
									>
										<Globe class="w-4 h-4" />
										{$t('worldtravel.explore_country')}
									</a>
									<button
										class="btn btn-outline btn-sm gap-1.5 flex-1 sm:flex-none"
										onclick={fetchGlobeSpin}
									>
										<Dice class="w-4 h-4" />
										{$t('worldtravel.spin_again')}
									</button>
								</div>
							</div>
						{:else}
							<div class="flex flex-col sm:flex-row sm:items-center gap-3">
								<Cancel class="w-8 h-8 text-error/50 shrink-0" />
								<div class="min-w-0 flex-1">
									<p class="font-semibold leading-tight">
										{$t('worldtravel.no_globe_spin_data')}
									</p>
									<p class="text-sm text-base-content/70">
										{$t('worldtravel.globe_spin_error_desc')}
									</p>
								</div>
								<button class="btn btn-primary btn-sm gap-1.5 shrink-0" onclick={fetchGlobeSpin}>
									<Globe class="w-4 h-4" />
									{$t('worldtravel.try_again')}
								</button>
							</div>
						{/if}
					</div>
				</div>
			</div>
		{/if}

		{#if filteredCountries.length === 0}
			<EmptyState
				icon={Globe}
				title={$t('worldtravel.no_countries_found')}
				text={$t('worldtravel.no_countries_found_desc')}
				><button class="btn btn-primary" onclick={clearFilters}>
					{$t('worldtravel.clear_filters')}
				</button>

				{#if allCountries.length === 0}
					<div class="mt-8 text-center">
						<div class="alert alert-warning max-w-md">
							<div>
								<h4 class="font-bold">{$t('worldtravel.no_country_data_available')}</h4>
								<p class="text-sm">{$t('worldtravel.no_country_data_available_desc')}</p>
							</div>
						</div>
						<a
							class="link link-primary mt-4 inline-block"
							href="https://adventurelog.app/docs/configuration/updating.html#updating-the-region-data"
							target="_blank"
						>
							{$t('settings.documentation_link')}
						</a>
					</div>
				{/if}</EmptyState
			>
		{:else}
			<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
				<div
					class="hidden xl:grid items-center gap-4 px-4 py-2.5 text-xs font-semibold text-base-content/70 bg-base-200/50 border-b border-base-300"
					style="grid-template-columns: 3rem minmax(12rem, 1fr) 9rem 9rem 8rem 7rem 1.5rem"
				>
					<span></span>
					<span class="first-letter:uppercase">{$t('worldtravel.countries')}</span>
					<span>{$t('adventures.region')}</span>
					<span>Capital</span>
					<span>{$t('worldtravel.progress')}</span>
					<span>{$t('adventures.visited')}</span>
					<span></span>
				</div>
				<div class="divide-y divide-base-300/50">
					{#each filteredCountries as country (country.country_code)}
						<CountryCard {country} />
					{/each}
				</div>
			</div>
		{/if}
	</div>
</ListPage>
