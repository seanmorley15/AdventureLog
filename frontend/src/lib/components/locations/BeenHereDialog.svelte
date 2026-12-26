<!-- "I've been here": pick one of your locations and note the visit, or add a new one. -->
<script lang="ts">
	import { invalidateAll } from '$app/navigation';
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import CountryFlag from '#lib/components/shared/CountryFlag.svelte';
	import { locationActions } from '#lib/locations/actions.js';
	import type { Location, User } from '#lib/types.js';
	import AddVisitDialog from './AddVisitDialog.svelte';
	import CalendarCheck from '~icons/mdi/calendar-check-outline';
	import CheckCircle from '~icons/mdi/check-circle';
	import Magnify from '~icons/mdi/magnify';
	import MapMarkerOutline from '~icons/mdi/map-marker-outline';
	import Plus from '~icons/mdi/plus';

	interface Props {
		user: User;
		onclose: () => void;
	}

	let { user, onclose }: Props = $props();

	let query = $state('');
	let locations = $state<Location[]>([]);
	let loading = $state(true);
	let failed = $state(false);
	let picked = $state<Location | null>(null);
	let search: ReturnType<typeof setTimeout> | undefined;
	let latest = 0;

	/** What is still planned; a search also finds what was visited before. */
	async function load() {
		const request = ++latest;
		const q = query.trim();
		loading = true;
		const params = new URLSearchParams({ ordering: '-updated_at', page_size: '30' });
		if (q) params.set('q', q);
		else params.set('is_visited', 'false');
		const res = await fetch(`/api/locations/?${params}`).catch(() => null);
		const data = res?.ok ? await res.json().catch(() => null) : null;
		if (request !== latest) return;
		failed = !data;
		locations = ((data?.results ?? []) as Location[]).filter((location) =>
			locationActions(location, { user }).includes('add_visit')
		);
		loading = false;
	}

	onMount(() => {
		void load();
		return () => clearTimeout(search);
	});
</script>

{#if picked}
	<AddVisitDialog
		location={picked}
		currentUserUuid={user.uuid}
		onadded={() => void invalidateAll()}
		{onclose}
	/>
{:else}
	<AppDialog
		icon={CalendarCheck}
		title={$t('visits.been_here')}
		subtitle={$t('visits.been_here_pick')}
		onClose={onclose}
	>
		{#snippet toolbar()}
			<label class="input w-full">
				<Magnify class="h-4 w-4 opacity-60" />
				<input
					type="search"
					placeholder={$t('map.search_locations')}
					aria-label={$t('map.search_locations')}
					bind:value={query}
					oninput={() => {
						clearTimeout(search);
						search = setTimeout(load, 250);
					}}
				/>
			</label>
		{/snippet}

		<div class="min-h-48" aria-busy={loading}>
			{#if failed}
				<p class="py-10 text-center text-error" role="alert">
					{$t('visits.been_here_failed')}
				</p>
			{:else if locations.length > 0}
				<ul class="-mx-2">
					{#each locations as location (location.id)}
						<li>
							<button
								type="button"
								class="flex w-full cursor-pointer items-center gap-3 rounded-box p-2 text-start hover:bg-base-200"
								onclick={() => (picked = location)}
							>
								<MapMarkerOutline class="icon-tile text-primary" />
								<span class="min-w-0 flex-1">
									<span class="block truncate font-semibold">{location.name}</span>
									{#if location.location}
										<span class="flex items-center gap-1.5 text-sm text-base-content/70">
											{#if location.country}
												<CountryFlag
													src={location.country.flag_url}
													code={location.country.country_code}
													name={location.country.name}
												/>
											{/if}
											<span class="truncate">{location.location}</span>
										</span>
									{/if}
								</span>
								{#if location.is_visited}
									<span class="flex shrink-0 items-center gap-1 text-sm text-primary">
										<CheckCircle class="h-4 w-4" />
										{$t('adventures.visited')}
									</span>
								{/if}
							</button>
						</li>
					{/each}
				</ul>
			{:else if loading}
				<div class="flex justify-center py-12">
					<span class="loading loading-lg loading-spinner text-primary"></span>
				</div>
			{:else}
				<p class="py-10 text-center text-base-content/70">
					{query.trim() ? $t('visits.been_here_no_match') : $t('visits.been_here_none_planned')}
				</p>
			{/if}
		</div>

		{#snippet footer()}
			<a href="/locations?new=visited" class="btn btn-outline">
				<Plus class="h-5 w-5" />
				{$t('visits.been_here_new')}
			</a>
		{/snippet}
	</AppDialog>
{/if}
