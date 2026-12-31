<!--
	A visit in one short form: when, who, a rating and a note, then its photos if asked for. Times and
	activities stay in the editor.
-->
<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import DateInput from '#lib/components/shared/DateInput.svelte';
	import ImagePlus from '~icons/mdi/image-plus';
	import CalendarCheck from '~icons/mdi/calendar-check-outline';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { markableToday } from '#lib/collections/plan.js';
	import { localTimeZone } from '#lib/dateUtils.js';
	import { addToast } from '#lib/toasts.js';
	import type { Location, TravelerSummary, Visit } from '#lib/types.js';
	import TravelerPicker from './TravelerPicker.svelte';
	import VisitPhotoDialog from './VisitPhotoDialog.svelte';
	import VisitDetailsFields, { visitCostValue } from './VisitDetailsFields.svelte';

	interface Props {
		location: Pick<Location, 'id' | 'name'>;
		currentUserUuid: string;
		onadded: (visit: Visit) => void;
		onclose: () => void;
	}

	let { location, currentUserUuid, onadded, onclose }: Props = $props();

	const uid = $props.id();
	const today = markableToday(null);
	let start = $state<string | null>(today);
	let end = $state<string | null>(null);
	let rating = $state<number | null>(null);
	let notes = $state('');
	let cost = $state(visitCostValue());
	let candidates = $state<TravelerSummary[]>([]);
	let travelers = $state(untrack(() => [currentUserUuid]));
	let saving = $state(false);
	/** The saved visit, while its photos are added: photos need a visit to belong to. */
	let saved = $state<Visit | null>(null);

	const hasCompany = $derived(candidates.some((person) => person.uuid !== currentUserUuid));
	const endsBeforeStart = $derived(Boolean(start && end && end < start));
	const ready = $derived(Boolean(start) && !endsBeforeStart && travelers.length > 0);
	const isDirty = () =>
		start !== today || Boolean(end || rating || notes.trim() || cost.amount != null);

	onMount(async () => {
		const res = await fetch(`/api/locations/${location.id}/traveler-candidates/`).catch(() => null);
		if (res?.ok) candidates = await res.json().catch(() => []);
	});

	function finish(visit: Visit) {
		onadded(visit);
		onclose();
	}

	async function save(withPhotos: boolean) {
		if (!ready || saving) return;
		saving = true;
		try {
			const res = await fetch('/api/visits/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					location: location.id,
					start_date: `${start}T00:00:00Z`,
					end_date: `${end || start}T00:00:00Z`,
					device_timezone: localTimeZone(),
					notes: notes.trim(),
					rating,
					cost: cost.amount,
					cost_currency: cost.currency,
					traveler_uuids: travelers
				})
			});
			const data = await res.json().catch(() => null);
			if (!res.ok) {
				addToast('error', apiErrorMessage(data, $t('adventures.visit_add_failed')));
				return;
			}
			addToast('success', $t('adventures.visit_added'));
			if (withPhotos) saved = data as Visit;
			else finish(data as Visit);
		} catch {
			addToast('error', $t('adventures.save_offline'));
		} finally {
			saving = false;
		}
	}
</script>

{#if saved}
	{@const visit = saved}
	<VisitPhotoDialog
		{visit}
		name={location.name}
		onchange={(images) => (saved = { ...visit, images })}
		onClose={() => finish(visit)}
	/>
{:else}
	<AppDialog
		size="md"
		icon={CalendarCheck}
		title={$t('adventures.add_visit')}
		subtitle={location.name}
		busy={saving}
		{isDirty}
		onClose={onclose}
	>
		<form
			id="{uid}-form"
			class="flex flex-col gap-4"
			onsubmit={(event) => {
				event.preventDefault();
				void save(false);
			}}
		>
			<div class="grid gap-3 sm:grid-cols-2">
				<div>
					<label class="field-label" for="{uid}-start">{$t('itinerary.visit_date')}</label>
					<DateInput
						id="{uid}-start"
						bind:value={start}
						max={today}
						clearable={false}
						describedby="{uid}-start-hint"
					/>
					<p id="{uid}-start-hint" class="mt-1 text-xs text-base-content/70">
						{$t('visits.start_hint')}
					</p>
				</div>
				<div>
					<label class="field-label" for="{uid}-end">{$t('visits.last_day_optional')}</label>
					<DateInput
						id="{uid}-end"
						bind:value={end}
						min={start ?? undefined}
						defaultView={start}
						error={endsBeforeStart}
						describedby={endsBeforeStart ? `${uid}-end-error` : undefined}
					/>
					{#if endsBeforeStart}
						<p id="{uid}-end-error" class="mt-1 text-sm text-error">
							{$t('visits.last_day_before_first')}
						</p>
					{/if}
				</div>
			</div>
			{#if hasCompany}
				<TravelerPicker {candidates} bind:selected={travelers} {currentUserUuid} />
			{/if}
			<VisitDetailsFields bind:notes bind:rating bind:cost disabled={saving} />
			<div>
				<span class="field-label">{$t('adventures.photos')}</span>
				<button
					type="button"
					class="mt-1 flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-base-content/30 px-4 py-4 text-sm font-medium text-base-content/70 transition-colors hover:border-primary hover:bg-primary/5 hover:text-primary disabled:opacity-50"
					disabled={!ready || saving}
					onclick={() => save(true)}
				>
					<ImagePlus class="h-5 w-5" />
					{$t('visits.save_and_add_photos')}
				</button>
			</div>
		</form>
		{#snippet footer({ close })}
			<button type="button" class="btn btn-outline" disabled={saving} onclick={close}>
				{$t('adventures.cancel')}
			</button>
			<button type="submit" form="{uid}-form" class="btn btn-primary" disabled={!ready || saving}>
				{#if saving}<span class="loading loading-spinner loading-sm"></span>{/if}
				{$t('notes.save')}
			</button>
		{/snippet}
	</AppDialog>
{/if}
