<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { isVisitAllDay, allDayDatePart } from '#lib';
	import { apiErrorCode, apiErrorMessage } from '#lib/api/index.js';
	import type { StravaActivity } from '#lib/types.js';
	import StravaActivityCard from '#lib/components/StravaActivityCard.svelte';
	import ArrowLeftIcon from '~icons/mdi/arrow-left';
	import LoadingIcon from '~icons/mdi/loading';

	interface Props {
		provider: 'strava' | 'endurain';
		/** The visit or day the activity belongs to; activities near it are listed. */
		dateStart?: string | null;
		dateEnd?: string | null;
		/** `external_service_id`s already saved here, so they are marked rather than imported twice. */
		importedIds?: string[];
		measurementSystem?: 'metric' | 'imperial';
		/** The id being fetched right now. */
		importingId?: string | null;
		onImport: (activity: StravaActivity) => void;
		onBack: () => void;
	}

	let {
		provider,
		dateStart = null,
		dateEnd = null,
		importedIds = [],
		measurementSystem = 'metric',
		importingId = null,
		onImport,
		onBack
	}: Props = $props();

	const providerName = $derived(provider === 'endurain' ? 'Endurain' : 'Strava');
	let activities = $state<StravaActivity[]>([]);
	let loading = $state(true);
	let failed = $state(false);
	// Load more failed: the list so far stays, with the reason under it.
	let moreFailed = $state(false);
	// The server's reason, and whether the fix is to connect the service again.
	let failedMessage = $state('');
	let needsReconnect = $state(false);
	const PER_PAGE = 30;
	let page = 1;
	let hasMore = $state(false);
	let loadingMore = $state(false);

	/** The visit or day, plus half a day either side for timezones and late uploads. */
	function window() {
		const startMs = dateStart ? Date.parse(dateStart) : Date.now() - 30 * 86400000;
		let endMs = dateEnd ? Date.parse(dateEnd) : Date.now();
		if (dateStart && dateEnd && isVisitAllDay(dateStart, dateEnd)) {
			endMs = Date.parse(`${allDayDatePart(dateEnd)}T23:59:59Z`);
		}
		return {
			start: new Date(startMs - 12 * 60 * 60 * 1000).toISOString(),
			end: new Date(endMs + 12 * 60 * 60 * 1000).toISOString()
		};
	}

	/** Page ``n`` of activities, added to the list. A full page means there may be another. */
	async function loadPage(n: number) {
		const { start, end } = window();
		const response = await fetch(
			`/api/integrations/${provider}/activities/?start_date=${start}&end_date=${end}&per_page=${PER_PAGE}&page=${n}`
		);
		if (!response.ok) {
			const body = await response.json().catch(() => null);
			const code = apiErrorCode(body);
			needsReconnect =
				provider === 'strava' &&
				(code === 'strava.not_authorized' || code === 'strava.refresh_failed');
			failedMessage = apiErrorMessage(body, '');
			throw new Error(String(response.status));
		}
		const data = await response.json();
		const batch: StravaActivity[] = data.activities ?? [];
		// A page can repeat an activity when new ones arrive between requests; the list is keyed by id.
		const known = new Set(activities.map((activity) => activity.id));
		activities = [...activities, ...batch.filter((activity) => !known.has(activity.id))];
		page = n;
		hasMore = batch.length >= PER_PAGE;
	}

	onMount(async () => {
		try {
			await loadPage(1);
		} catch (error) {
			console.error(error);
			failed = true;
		} finally {
			loading = false;
		}
	});

	async function loadMore() {
		loadingMore = true;
		moreFailed = false;
		try {
			await loadPage(page + 1);
		} catch (error) {
			console.error(error);
			moreFailed = true;
		} finally {
			loadingMore = false;
		}
	}
</script>

{#snippet failure()}
	<div class="alert alert-error flex-wrap">
		<span>
			{$t('activities.import_list_failed', { values: { provider: providerName } })}
			{failedMessage}
		</span>
		{#if needsReconnect}
			<a class="btn btn-sm" href="/settings?tab=integrations">{$t('activities.reconnect_strava')}</a
			>
		{/if}
	</div>
{/snippet}

<div class="space-y-3">
	<div class="flex items-center gap-2">
		<button
			type="button"
			class="btn btn-ghost btn-sm btn-circle"
			aria-label={$t('adventures.back')}
			onclick={onBack}
		>
			<ArrowLeftIcon class="h-4 w-4" />
		</button>
		<h3 class="font-semibold">
			{$t('activities.import_from', { values: { provider: providerName } })}
		</h3>
	</div>

	{#if loading}
		<div class="flex justify-center py-8">
			<LoadingIcon class="h-8 w-8 animate-spin text-primary" />
		</div>
	{:else if failed}
		{@render failure()}
	{:else if activities.length === 0}
		<p class="py-6 text-center text-base-content/70">
			{$t('activities.import_list_empty', { values: { provider: providerName } })}
		</p>
	{:else}
		<div class="space-y-3">
			{#each activities as activity (activity.id)}
				<StravaActivityCard
					{activity}
					{provider}
					{measurementSystem}
					importing={importingId === String(activity.id)}
					imported={importedIds.includes(String(activity.id))}
					{onImport}
				/>
			{/each}
		</div>
		{#if moreFailed}
			{@render failure()}
		{/if}
		{#if hasMore}
			<button
				type="button"
				class="btn btn-ghost btn-sm w-full"
				disabled={loadingMore}
				onclick={loadMore}
			>
				{#if loadingMore}<span class="loading loading-spinner loading-xs"></span>{/if}
				{$t('activities.load_more')}
			</button>
		{/if}
	{/if}
</div>
