<script lang="ts">
	import { goto } from '$app/navigation';
	import CountryCard from '#lib/components/cards/CountryCard.svelte';
	import {
		ROWS,
		countryStatus,
		groupBySubregion,
		localName,
		matchesName,
		toPoints
	} from '#lib/worldtravel.js';
	import ClusterMap from '#lib/components/ClusterMap.svelte';
	import type { Country } from '#lib/types.js';
	import type { PageData } from './$types';
	import { t } from 'svelte-i18n';

	// Icons
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import ListControls from '#lib/components/worldtravel/ListControls.svelte';
	import ShowMore from '#lib/components/worldtravel/ShowMore.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import Dice from '~icons/mdi/dice-multiple';
	import Globe from '~icons/mdi/earth';
	import ChevronRight from '~icons/mdi/chevron-right';
	import Map from '~icons/mdi/map';
	import Pin from '~icons/mdi/map-marker';
	import Check from '~icons/mdi/check-circle';
	import Cancel from '~icons/mdi/cancel';
	import { normalizeBasemapType } from '#lib';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();
	const allCountries: Country[] = $derived(data.props?.countries || []);
	const worldSubregions = $derived(
		[...new Set(allCountries.map(({ subregion }) => subregion || ''))].filter(Boolean).sort()
	);

	let query = $state('');
	let tab = $state('all');
	let subregion = $state('');
	let limit = $state(ROWS);
	/** The parts of the world that are unfolded. */
	let openGroups: string[] = $state([]);
	let showMap = $state(false);
	let showGlobeSpin = $state(false);

	const withStatus = (status: string) =>
		allCountries.filter((country) => countryStatus(country) === status);
	const complete = $derived(withStatus('complete'));
	const partial = $derived(withStatus('partial'));
	const visitedCount = $derived(complete.length + partial.length);

	const matching = $derived(
		allCountries.filter(
			(country) =>
				(tab === 'all' || countryStatus(country) === tab) &&
				(!subregion || country.subregion === subregion) &&
				(!query.trim() || matchesName(query.trim(), country.name, country.native_name))
		)
	);
	const visited = $derived(matching.filter(({ num_visits }) => num_visits > 0));
	const notVisited = $derived(matching.filter(({ num_visits }) => num_visits === 0));
	// Looking for something shows it at once; otherwise what is left waits folded, by part of the world.
	const searching = $derived(Boolean(query.trim() || subregion));
	const rows = $derived(searching ? [...visited, ...notVisited] : visited);
	const groups = $derived(
		searching ? [] : groupBySubregion(notVisited, $t('worldtravel.elsewhere'))
	);

	// Where you have been, unless you ask for more or have not been anywhere yet.
	const points = $derived(
		toPoints(searching || visited.length === 0 ? matching : visited, (country) => ({
			name: country.name,
			country_code: country.country_code,
			flag_url: country.flag_url,
			visited: country.num_visits > 0
		}))
	);

	function show(change: { tab?: string; query?: string; subregion?: string }) {
		tab = change.tab ?? tab;
		query = change.query ?? query;
		subregion = change.subregion ?? subregion;
		limit = ROWS;
	}

	function clearFilters() {
		show({ tab: 'all', query: '', subregion: '' });
	}

	// Going back from a country finds the list as it was left.
	export const snapshot = {
		capture: () => ({ query, tab, subregion, limit, openGroups, showMap }),
		restore: (was: {
			query: string;
			tab: string;
			subregion: string;
			limit: number;
			openGroups: string[];
			showMap: boolean;
		}) => ({ query, tab, subregion, limit, openGroups, showMap } = was)
	};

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
</script>

<svelte:head>
	<meta name="description" content="Explore the world and add countries to your visited list!" />
</svelte:head>

<ListPage
	title={$t('navbar.worldtravel')}
	icon={Globe}
	subtitle={$t('worldtravel.n_countries', { values: { count: allCountries.length } })}
	stats={[
		{ label: $t('adventures.visited'), value: visitedCount, icon: Check, tone: 'text-success' },
		{
			label: $t('worldtravel.remaining'),
			value: allCountries.length - visitedCount,
			icon: Globe,
			tone: 'text-base-content/60'
		}
	]}
	filterCount={subregion ? 1 : 0}
	resultCount={matching.length}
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
		<ListControls
			tabs={[
				{ id: 'all', label: $t('adventures.all') },
				{ id: 'complete', label: $t('worldtravel.complete'), count: complete.length },
				{ id: 'partial', label: $t('worldtravel.partial'), count: partial.length },
				{ id: 'none', label: $t('adventures.not_visited') }
			]}
			bind:tab={() => tab, (tab) => show({ tab })}
			bind:query={() => query, (query) => show({ query })}
			placeholder={$t('worldtravel.search_countries')}
		/>
	{/snippet}

	{#snippet filters()}
		<FilterSection title={$t('adventures.region')} icon={Pin}>
			<div class="flex flex-col">
				<label class="filter-option">
					<input
						type="radio"
						name="region"
						class="radio radio-primary"
						checked={subregion === ''}
						onchange={() => show({ subregion: '' })}
					/>
					<span class="text-sm leading-snug min-w-0">{$t('worldtravel.all_regions')}</span>
				</label>
				{#each worldSubregions as part (part)}
					<label class="filter-option">
						<input
							type="radio"
							name="region"
							class="radio radio-primary"
							checked={subregion === part}
							onchange={() => show({ subregion: part })}
						/>
						<span class="text-sm leading-snug min-w-0">{part}</span>
					</label>
				{/each}
			</div>
		</FilterSection>
	{/snippet}

	<div class="space-y-4">
		{#if visitedCount === 0}
			<p class="text-sm text-base-content/70">{$t('worldtravel.no_visits_hint')}</p>
		{/if}

		<!-- Map Section -->
		{#if showMap}
			<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
				<ClusterMap
					geoJson={points}
					sourceId="worldtravel-countries"
					clusterOptions={{ radius: 550, maxZoom: 4, minPoints: 2 }}
					basemapType={normalizeBasemapType(data.user?.map_style)}
					mapClass="h-[min(28rem,60dvh)] w-full"
					fitLevel="country"
					on:markerSelect={({ detail }) => goto(`/worldtravel/${detail.countryCode}`)}
				>
					{#snippet marker({ markerProps })}
						<button
							type="button"
							class={[
								'block h-6 w-9 cursor-pointer overflow-hidden rounded-sm border-2 border-white shadow-md',
								!markerProps.visited && 'opacity-60'
							]}
							title={markerProps.name}
							aria-label={markerProps.name}
						>
							<img src={markerProps.flag_url} alt="" class="h-full w-full object-cover" />
						</button>
					{/snippet}
				</ClusterMap>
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

		{#if matching.length === 0}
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
		{/if}

		{#if rows.length > 0}
			<section>
				{#if !searching && tab === 'all'}
					<div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1">
						<h2 class="text-xl font-bold">{$t('worldtravel.your_countries')}</h2>
						<div class="flex min-w-40 flex-1 items-center gap-3 sm:max-w-xs">
							<progress
								class="progress h-2 flex-1 progress-primary"
								value={visitedCount}
								max={allCountries.length}
								aria-label={$t('worldtravel.progress')}
							></progress>
							<span class="text-sm font-semibold text-primary">
								{Math.round((visitedCount / allCountries.length) * 100)}%
							</span>
						</div>
					</div>
				{/if}
				<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
					<div
						class="hidden xl:grid items-center gap-4 px-4 py-2.5 text-xs font-semibold text-base-content/70 bg-base-200/50 border-b border-base-300"
						style="grid-template-columns: 3rem minmax(12rem, 1fr) 9rem 9rem 8rem 7rem 1.5rem"
					>
						<span></span>
						<span class="first-letter:uppercase">{$t('worldtravel.countries')}</span>
						<span>{$t('adventures.region')}</span>
						<span>{$t('worldtravel.capital')}</span>
						<span>{$t('worldtravel.progress')}</span>
						<span>{$t('adventures.visited')}</span>
						<span></span>
					</div>
					<div class="divide-y divide-base-300/50">
						{#each rows.slice(0, limit) as country (country.country_code)}
							<CountryCard {country} />
						{/each}
					</div>
				</div>
				<ShowMore bind:limit total={rows.length} />
			</section>
		{/if}

		{#if groups.length > 0}
			<section class={rows.length > 0 ? 'pt-4' : ''}>
				{#if tab === 'all'}
					<h2 class="mb-3 text-xl font-bold">{$t('worldtravel.other_countries')}</h2>
				{/if}
				<div
					class="divide-y divide-base-300 overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm"
				>
					{#each groups as group (group.name)}
						{@const open = openGroups.includes(group.name)}
						<div>
							<h3>
								<button
									type="button"
									class="flex min-h-13 w-full cursor-pointer items-center gap-3 px-4 py-2 text-start hover:bg-base-200/60"
									aria-expanded={open}
									onclick={() =>
										(openGroups = open
											? openGroups.filter((name) => name !== group.name)
											: [...openGroups, group.name])}
								>
									<ChevronRight
										class={[
											'h-5 w-5 shrink-0 text-base-content/60 transition-transform',
											open ? 'rotate-90' : 'rtl:rotate-180'
										]}
									/>
									<span class="min-w-0 flex-1 font-semibold wrap-anywhere">{group.name}</span>
									{#if !open}
										<span class="flex gap-1 max-sm:hidden" aria-hidden="true">
											{#each group.countries.slice(0, 5) as country (country.country_code)}
												<img
													src={country.flag_url}
													alt=""
													loading="lazy"
													class="h-4 w-6 rounded-xs border border-base-300/50 object-cover"
												/>
											{/each}
										</span>
									{/if}
									<span
										class="shrink-0 text-sm text-base-content/70 tabular-nums sm:w-24 sm:text-end"
									>
										{$t('worldtravel.n_countries', { values: { count: group.countries.length } })}
									</span>
								</button>
							</h3>
							{#if open}
								<ul class="grid gap-x-4 px-2 pb-3 sm:grid-cols-2 xl:grid-cols-3">
									{#each group.countries as country (country.country_code)}
										{@const local = localName(country.name, country.native_name)}
										<li>
											<a
												href="/worldtravel/{country.country_code}"
												class="flex min-h-12 items-center gap-3 rounded-field px-3 py-2 hover:bg-base-200"
											>
												<img
													src={country.flag_url}
													alt=""
													loading="lazy"
													class="h-6 w-9 shrink-0 rounded-xs border border-base-300/50 object-cover"
												/>
												<span class="min-w-0 wrap-anywhere">
													<span class="font-medium">{country.name}</span>
													{#if local}<span class="text-sm text-base-content/70">{local}</span>{/if}
												</span>
											</a>
										</li>
									{/each}
								</ul>
							{/if}
						</div>
					{/each}
				</div>
			</section>
		{/if}
	</div>
</ListPage>
