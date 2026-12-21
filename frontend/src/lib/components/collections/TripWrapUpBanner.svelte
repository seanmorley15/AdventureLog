<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { Collection } from '#lib/types.js';
	import { tripVisitState } from '#lib/collections/plan.js';
	import Close from '~icons/mdi/close';
	import FlagCheckered from '~icons/mdi/flag-checkered';

	/**
	 * Shown to editors once a trip has ended: how many planned locations nobody on the trip
	 * visited (with a review that ticks them), a way to the story, and Archive.
	 */
	interface Props {
		collection: Collection;
		canModify: boolean;
		/** Archiving is the owner's; an editor sees the rest of the wrap-up without it. */
		canArchive?: boolean;
		/** Review ends in a bulk remove, which needs a signed-in member (not a guest link). */
		canReview?: boolean;
		/** The ids of the planned locations with no visit of this trip by anyone on it. */
		onreview: (ids: string[]) => void;
		onviewstory: () => void;
		onarchive: () => void;
	}

	let {
		collection,
		canModify,
		canArchive = false,
		canReview = true,
		onreview,
		onviewstory,
		onarchive
	}: Props = $props();

	const keyFor = (id: string) => `adventurelog:wrapup-dismissed:${id}`;

	function readDismissed(id: string): boolean {
		try {
			return localStorage.getItem(keyFor(id)) === '1';
		} catch {
			return false;
		}
	}

	// Remembered per collection; a failed write (private mode) still hides it for this page.
	let dismissedNow = $state<Record<string, boolean>>({});
	// Read only in the browser, so the server render and first client render agree.
	let mounted = $state(false);
	onMount(() => (mounted = true));
	let dismissed = $derived(
		dismissedNow[collection.id] ?? (mounted ? readDismissed(collection.id) : true)
	);

	function dismiss() {
		dismissedNow[collection.id] = true;
		try {
			localStorage.setItem(keyFor(collection.id), '1');
		} catch {
			// storage unavailable
		}
	}

	// Not visited on this trip by anyone on it (``tripVisitState``), the trip page's one meaning.
	let unvisited = $derived(
		(collection.locations ?? [])
			.filter((loc) => !(tripVisitState(loc)?.anyone ?? loc.is_visited))
			.map((loc) => String(loc.id))
	);
	let show = $derived(
		mounted &&
			collection.type === 'trip' &&
			collection.status === 'completed' &&
			canModify &&
			!collection.is_archived &&
			!dismissed
	);
</script>

{#if show}
	<div
		role="status"
		class="alert alert-info alert-soft mx-3 mb-2 flex flex-wrap py-2 text-sm sm:mx-4"
	>
		<FlagCheckered class="h-4 w-4 shrink-0" />
		<div class="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
			{#if canReview && unvisited.length > 0}
				<span>{$t('collection.wrapup_unvisited', { values: { count: unvisited.length } })}</span>
				<button type="button" class="btn btn-ghost btn-xs" onclick={() => onreview(unvisited)}>
					{$t('collection.wrapup_review')}
				</button>
			{/if}
			<button type="button" class="btn btn-ghost btn-xs" onclick={onviewstory}>
				{$t('collection.wrapup_view_story')}
			</button>
			{#if canArchive}
				<button type="button" class="btn btn-ghost btn-xs" onclick={onarchive}>
					{$t('collection.wrapup_archive')}
				</button>
			{/if}
		</div>
		<button
			type="button"
			class="btn btn-ghost btn-xs btn-circle"
			aria-label={$t('collection.wrapup_dismiss')}
			onclick={dismiss}
		>
			<Close class="h-4 w-4" />
		</button>
	</div>
{/if}
