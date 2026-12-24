<script lang="ts">
	import { openLocationHref } from '#lib/location-drawer.svelte.js';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import type { DuplicateLocationMatch, Location } from '#lib/types.js';
	import {
		inTrip,
		linkExistingLocation,
		ownerFitsTrip,
		type DuplicateTrip
	} from '#lib/location-duplicates.js';

	import AlertIcon from '~icons/mdi/alert-circle-outline';
	import OpenIcon from '~icons/mdi/open-in-new';

	interface Props {
		matches?: DuplicateLocationMatch[];
		checking?: boolean;
		/** The trip being added to. Offers adding the existing location to it. */
		collection?: DuplicateTrip | null;
		/** The existing location was added to the trip. */
		onLinked?: (location: Location, match: DuplicateLocationMatch) => void;
		/** "It's a different place": the caller dismisses the warning or goes on creating. */
		onDifferent?: () => void;
		/** "Open existing": by default the drawer opens; a form in a dialog closes itself first. */
		onOpenExisting?: (match: DuplicateLocationMatch) => void;
	}

	let {
		matches = [],
		checking = false,
		collection = null,
		onLinked,
		onDifferent,
		onOpenExisting
	}: Props = $props();

	let linking = $state(false);
	let linkError = $state('');

	const measurementSystem = $derived(
		page.data?.user?.measurement_system === 'imperial' ? 'imperial' : 'metric'
	);
	const primaryMatch = $derived(matches[0] ?? null);
	const meta = $derived.by(() => {
		if (!primaryMatch) return '';
		const parts: string[] = [];
		const distance = formatDistance(primaryMatch.distance_meters, measurementSystem);
		if (distance) parts.push(distance);
		if (primaryMatch.location) parts.push(primaryMatch.location);
		return parts.join(' · ');
	});

	function formatDistance(
		meters: number | null | undefined,
		system: 'metric' | 'imperial'
	): string {
		if (meters === null || meters === undefined || !Number.isFinite(meters)) {
			return '';
		}

		if (system === 'imperial') {
			const miles = meters / 1609.34;
			if (miles < 0.1) {
				return $t('adventures.feet_away', { values: { distance: Math.round(miles * 5280) } });
			}
			return $t('adventures.miles_away', { values: { distance: miles.toFixed(1) } });
		}

		if (meters < 1000) {
			return $t('adventures.meters_away', { values: { distance: Math.round(meters) } });
		}
		return $t('adventures.kilometers_away', {
			values: { distance: (meters / 1000).toFixed(1) }
		});
	}

	const alreadyInTrip = $derived(
		!!primaryMatch && !!collection && inTrip(primaryMatch, collection)
	);
	// The server refuses a match whose owner is not in the trip: then only "Open existing" is offered.
	const canAddToTrip = $derived(
		!!primaryMatch &&
			!!collection &&
			!alreadyInTrip &&
			ownerFitsTrip(primaryMatch, collection, page.data?.user?.uuid)
	);

	async function addToTrip() {
		if (!primaryMatch || !collection || linking) return;
		linking = true;
		linkError = '';
		try {
			onLinked?.(await linkExistingLocation(primaryMatch.id, collection.id), primaryMatch);
		} catch (err) {
			linkError = (err instanceof Error && err.message) || $t('adventures.duplicate_link_failed');
			addToast('error', linkError);
		} finally {
			linking = false;
		}
	}

	function openExisting() {
		if (!primaryMatch) return;
		if (onOpenExisting) onOpenExisting(primaryMatch);
		else openLocationHref(`/locations/${primaryMatch.id}`);
	}
</script>

{#if checking || primaryMatch}
	<div
		class="alert alert-warning alert-soft alert-sm flex py-2 px-3 gap-2 items-center flex-wrap"
		role="status"
	>
		{#if checking && !primaryMatch}
			<span class="loading loading-spinner loading-xs text-warning shrink-0"></span>
			<span class="text-sm">{$t('adventures.checking_duplicates')}</span>
		{:else if primaryMatch}
			<AlertIcon class="w-4 h-4 text-warning shrink-0" />
			<div class="min-w-0 flex-1 basis-40">
				<p class="text-sm font-medium truncate">
					{$t('adventures.did_you_mean', { values: { name: primaryMatch.name } })}
				</p>
				{#if meta}
					<p class="text-xs text-base-content/70 truncate">{meta}</p>
				{/if}
				{#if alreadyInTrip && collection}
					<p class="text-xs text-base-content/70">
						{$t('adventures.already_in_trip', { values: { trip: collection.name } })}
					</p>
				{/if}
				{#if linkError}
					<p class="text-xs text-error" role="alert">{linkError}</p>
				{/if}
			</div>
			<div class="ml-auto flex flex-wrap items-center justify-end gap-2">
				{#if canAddToTrip && collection}
					<button
						type="button"
						class="btn btn-sm btn-primary gap-1"
						disabled={linking}
						onclick={addToTrip}
					>
						{#if linking}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t('adventures.add_existing_to_trip', { values: { trip: collection.name } })}
					</button>
				{/if}
				<button type="button" class="btn btn-sm btn-outline gap-1" onclick={openExisting}>
					<OpenIcon class="w-4 h-4" />
					{$t('adventures.open_existing_location')}
				</button>
				{#if onDifferent}
					<button type="button" class="btn btn-sm btn-ghost" onclick={onDifferent}>
						{$t('adventures.different_place')}
					</button>
				{/if}
			</div>
		{/if}
	</div>
{/if}
