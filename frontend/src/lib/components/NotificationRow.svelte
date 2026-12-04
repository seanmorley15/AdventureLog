<script lang="ts">
	import { untrack } from 'svelte';
	import { t, locale } from 'svelte-i18n';
	import { intlLocale } from '#lib/i18n-locales.js';
	import type { NotificationItem } from '#lib/types.js';
	import type { Schemas } from '#lib/api/index.js';
	import { addToast } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { visitDateRange } from '#lib/visit-dates.js';
	import { aloneOnVisit, answerVisitConfirm } from '#lib/visit-confirm.js';
	import PersonAvatar from './collections/discussion/PersonAvatar.svelte';
	import LastTravelerConfirm from './locations/LastTravelerConfirm.svelte';
	import VisitChecklist from './locations/VisitChecklist.svelte';

	interface Props {
		item: NotificationItem;
		/** Called when the row's link is followed, so the inbox can close. */
		onnavigate?: () => void;
		/** Called once you are off the visit, so the inbox can drop this row. */
		onremoved?: (item: NotificationItem) => void;
	}

	let { item, onnavigate, onremoved }: Props = $props();

	let busy = $state(false);
	let removed = $state(false);
	// You are the only one on the visit, so leaving deletes it: asked first. ``leave`` is the
	// "Remove me" leave, ``answer_no`` the "No" to "Did you go?".
	let confirmingLast = $state<'leave' | 'answer_no' | null>(null);

	let name = $derived(item.actor.name || $t('notifications.someone'));
	let summary = $derived(item.count > 1);
	const added = $derived(item.kind === 'visit_traveler_added');
	const invited = $derived(item.kind === 'collection_invite');
	let href = $derived(
		invited
			? '/collections?view=invites'
			: summary
				? item.collection_id
					? `/collections/${item.collection_id}`
					: item.location_id
						? `/locations/${item.location_id}`
						: null
				: item.location_id
					? `/locations/${item.location_id}`
					: item.collection_id
						? `/collections/${item.collection_id}`
						: null
	);
	// Leaving needs the one visit, which only the single form names.
	let canRemove = $derived(added && !summary && Boolean(item.visit_id) && !removed);
	// Added to a visit that is still ahead (by date): worded as planned, never as one that happened.
	const planned = $derived(added && (item.start_date ?? '') > new Date().toLocaleDateString('sv'));
	let going = $state(false);
	let waiting = $derived(going ? 0 : item.pending);
	let canSayGoing = $derived(planned && !summary && Boolean(item.visit_id) && waiting > 0);
	let canAnswer = $derived(item.kind === 'visit_confirm' && Boolean(item.visit_id) && !removed);

	// The summary's visits, kept here so leaving some updates the row without a reload.
	let visits = $state<Schemas['NotificationVisit'][]>(untrack(() => [...(item.visits ?? [])]));
	const stillOn = $derived(visits.filter((visit) => visit.still_on));
	// Old rows have no visit list: they keep only the link.
	let canReview = $derived(added && summary && stillOn.length > 0 && !removed);
	let reviewing = $state(false);
	let picked = $state<string[]>([]);
	const uid = $props.id();
	const reviewId = `notification-review-${uid}`;

	let text = $derived.by(() => {
		if (invited) {
			return item.collection_name
				? $t('notifications.invited_you_to', { values: { name, trip: item.collection_name } })
				: $t('notifications.invited_you', { values: { name } });
		}
		if (item.kind === 'collection_member_removed') {
			const values = { name, trip: item.collection_name, copied: item.copied ?? 0 };
			return item.collection_name
				? $t('notifications.removed_you_from', { values })
				: $t('notifications.removed_you_from_unnamed', { values });
		}
		if (item.kind === 'visit_confirm') {
			return item.location_name
				? $t('notifications.did_you_go_to', { values: { place: item.location_name } })
				: $t('notifications.did_you_go');
		}
		if (item.kind === 'visit_traveler_removed') {
			if (summary) {
				const values = { name, count: item.count, trip: item.collection_name };
				return item.collection_name
					? $t('notifications.took_you_off_visits_on', { values })
					: $t('notifications.took_you_off_visits', { values });
			}
			return item.location_name
				? $t('notifications.took_you_off_visit_at', {
						values: { name, place: item.location_name }
					})
				: $t('notifications.took_you_off_visit', { values: { name } });
		}
		if (planned) {
			const values = { name, count: item.count, trip: item.collection_name };
			if (summary) {
				return item.collection_name
					? $t('notifications.added_you_to_planned_visits_on', { values })
					: $t('notifications.added_you_to_planned_visits', { values });
			}
			return item.location_name
				? $t('notifications.added_you_to_planned_visit_at', {
						values: { name, place: item.location_name }
					})
				: $t('notifications.added_you_to_planned_visit', { values: { name } });
		}
		if (summary) {
			return item.collection_name
				? $t('notifications.added_you_to_visits_on', {
						values: { name, count: item.count, trip: item.collection_name }
					})
				: $t('notifications.added_you_to_visits', { values: { name, count: item.count } });
		}
		return item.location_name
			? $t('notifications.added_you_to_visit_at', { values: { name, place: item.location_name } })
			: $t('notifications.added_you_to_visit', { values: { name } });
	});

	// Dates follow the app's language, not the browser's.
	// A malformed tag would make Intl throw: then the runtime's default.
	const lang = $derived(intlLocale($locale));

	let dates = $derived(visitDateRange(item.start_date, item.end_date, lang));

	const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
		['year', 31_536_000],
		['month', 2_592_000],
		['day', 86_400],
		['hour', 3_600],
		['minute', 60]
	];

	function ago(value: string) {
		const seconds = Math.round((new Date(value).getTime() - Date.now()) / 1000);
		const format = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' });
		for (const [unit, size] of UNITS) {
			if (Math.abs(seconds) >= size) return format.format(Math.round(seconds / size), unit);
		}
		return format.format(0, 'second');
	}

	async function askRemoveMe() {
		if (busy || !item.visit_id) return;
		busy = true;
		const alone = await aloneOnVisit(item.visit_id);
		busy = false;
		if (alone) confirmingLast = 'leave';
		else await removeMe();
	}

	async function removeMe() {
		busy = true;
		try {
			const response = await fetch(`/api/visits/${item.visit_id}/leave/`, { method: 'POST' });
			// 204: you were the last traveler, so the visit is gone. 200: the visit lost you.
			if (response.status === 204 || response.ok) {
				removed = true;
				onremoved?.(item);
				addToast('success', $t('notifications.removed'));
			} else {
				const data = await response.json().catch(() => null);
				addToast('error', apiErrorMessage(data, $t('notifications.remove_failed')));
			}
		} catch {
			addToast('error', $t('notifications.remove_failed'));
		} finally {
			busy = false;
		}
	}

	/** "Yes, I went" right away; "No" first checks whether it would delete the visit. */
	async function answer(went: boolean) {
		if (busy || !item.visit_id) return;
		if (!went) {
			busy = true;
			const alone = await aloneOnVisit(item.visit_id);
			busy = false;
			if (alone) {
				confirmingLast = 'answer_no';
				return;
			}
		}
		await sendAnswer(went);
	}

	async function sendAnswer(went: boolean) {
		if (!item.visit_id) return;
		busy = true;
		try {
			const result = await answerVisitConfirm(item.visit_id, went);
			if (result.ok) {
				removed = true;
				onremoved?.(item);
				addToast(
					'success',
					went ? $t('notifications.confirmed_went') : $t('notifications.removed')
				);
			} else {
				addToast('error', apiErrorMessage(result.error, $t('notifications.answer_failed')));
			}
		} finally {
			busy = false;
		}
	}

	/** Answer ahead of a planned visit: it then counts once it starts, with no "Did you go?". */
	async function sayGoing() {
		if (busy || !item.visit_id) return;
		busy = true;
		const result = await answerVisitConfirm(item.visit_id, true);
		if (result.ok) going = true;
		else addToast('error', apiErrorMessage(result.error, $t('notifications.answer_failed')));
		busy = false;
	}

	/** Take yourself off the visits picked in the review, in one request. */
	async function leavePicked() {
		if (busy || !picked.length) return;
		busy = true;
		try {
			const response = await fetch(`/api/notifications/${item.id}/leave-visits/`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ visit_ids: picked })
			});
			const data = await response.json().catch(() => null);
			if (!response.ok || !data) {
				addToast('error', apiErrorMessage(data, $t('notifications.remove_failed')));
				return;
			}
			const result = data as { left: string[]; deleted: string[]; skipped: string[] };
			const parts = [
				result.left.length
					? $t('notifications.left_visits', { values: { count: result.left.length } })
					: '',
				result.deleted.length
					? $t('notifications.deleted_visits', { values: { count: result.deleted.length } })
					: '',
				result.skipped.length
					? $t('notifications.skipped_visits', { values: { count: result.skipped.length } })
					: ''
			].filter(Boolean);
			addToast(
				result.left.length || result.deleted.length ? 'success' : 'warning',
				parts.join(' ')
			);
			// The row as it is now: deleted visits go, left ones are no longer yours.
			const gone = new Set(result.deleted);
			const left = new Set(result.left);
			visits = visits
				.filter((visit) => !gone.has(visit.id))
				.map((visit) => (left.has(visit.id) ? { ...visit, still_on: false } : visit));
			picked = [];
			if (!visits.some((visit) => visit.still_on)) {
				reviewing = false;
				removed = true;
				onremoved?.(item);
			}
		} catch {
			addToast('error', $t('notifications.remove_failed'));
		} finally {
			busy = false;
		}
	}
</script>

{#snippet body()}
	{#if item.read === false}
		<span
			class="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary"
			role="img"
			aria-label={$t('notifications.unread')}
		></span>
	{/if}
	{#if item.actor.username}
		<PersonAvatar person={item.actor} size="xs" linked={false} />
	{/if}
	<span class="min-w-0 flex-1">
		<span class="block text-sm">{text}</span>
		{#if dates}
			<span class="block text-xs text-base-content/60">{dates}</span>
		{/if}
		{#if going}
			<span class="block text-xs text-success">{$t('notifications.you_are_going')}</span>
		{:else if waiting && !removed}
			<span class="block text-xs text-warning">
				{summary
					? $t('notifications.pending_confirmations', { values: { count: waiting } })
					: planned
						? $t('notifications.pending_planned')
						: $t('notifications.pending_confirmation')}
			</span>
		{/if}
	</span>
	<span class="shrink-0 text-xs text-base-content/50">{ago(item.created_at)}</span>
{/snippet}

<div class="flex flex-col gap-1 rounded-lg px-3 py-2 hover:bg-base-200">
	{#if href}
		<a {href} class="flex items-start gap-2" onclick={onnavigate}>{@render body()}</a>
	{:else}
		<div class="flex items-start gap-2">{@render body()}</div>
	{/if}
	{#if canRemove}
		<div class="flex justify-end gap-1">
			<button type="button" class="btn btn-ghost btn-xs" disabled={busy} onclick={askRemoveMe}>
				{planned ? $t('notifications.not_going') : $t('notifications.remove_me')}
			</button>
			{#if canSayGoing}
				<button type="button" class="btn btn-primary btn-xs" disabled={busy} onclick={sayGoing}>
					{$t('notifications.im_going')}
				</button>
			{/if}
		</div>
	{:else if canAnswer}
		<div class="flex justify-end gap-1">
			<button
				type="button"
				class="btn btn-ghost btn-xs"
				disabled={busy}
				onclick={() => answer(false)}
			>
				{$t('notifications.answer_no')}
			</button>
			<button
				type="button"
				class="btn btn-primary btn-xs"
				disabled={busy}
				onclick={() => answer(true)}
			>
				{$t('notifications.yes_i_went')}
			</button>
		</div>
	{:else if canReview}
		<div class="flex justify-end">
			<button
				type="button"
				class="btn btn-ghost btn-xs"
				aria-expanded={reviewing}
				aria-controls={reviewing ? reviewId : undefined}
				onclick={() => (reviewing = !reviewing)}
			>
				{$t('notifications.review')}
			</button>
		</div>
		{#if reviewing}
			<div id={reviewId} class="flex flex-col gap-2 rounded-lg bg-base-200/60 p-2">
				<VisitChecklist
					visits={stillOn.map((visit) => ({
						...visit,
						warning: visit.only_traveler ? $t('notifications.only_traveler_warning') : undefined
					}))}
					bind:selected={picked}
					legend={$t('notifications.review_legend')}
				/>
				<div class="flex justify-end">
					<button
						type="button"
						class="btn btn-warning btn-xs"
						disabled={busy || picked.length === 0}
						onclick={leavePicked}
					>
						{#if busy}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t('notifications.remove_me_from_selected')}
					</button>
				</div>
			</div>
		{/if}
	{/if}
</div>

{#if confirmingLast}
	<LastTravelerConfirm
		onconfirm={() => {
			const which = confirmingLast;
			confirmingLast = null;
			if (which === 'leave') void removeMe();
			else if (which === 'answer_no') void sendAnswer(false);
		}}
		onclose={() => (confirmingLast = null)}
	/>
{/if}
