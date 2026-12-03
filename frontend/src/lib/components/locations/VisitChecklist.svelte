<script lang="ts" module>
	/** One visit to tick: where and when, and whether it is fixed (``locked``) or needs a warning. */
	export type ChecklistVisit = {
		id: string;
		location_name: string;
		start_date: string | null;
		end_date: string | null;
		/** Shown ticked and disabled, with ``lockedNote`` (they are already on it). */
		locked?: boolean;
		lockedNote?: string;
		/** A warning under the row, such as "Removing yourself deletes this visit". */
		warning?: string;
	};
</script>

<script lang="ts">
	import { t, locale } from 'svelte-i18n';
	import { intlLocale } from '#lib/i18n-locales.js';
	import { visitDateRange } from '#lib/visit-dates.js';

	interface Props {
		visits: ChecklistVisit[];
		/** The ids ticked, never a locked one. */
		selected?: string[];
		legend: string;
	}

	let { visits, selected = $bindable([]), legend }: Props = $props();

	const lang = $derived(intlLocale($locale));
	const open = $derived(visits.filter((visit) => !visit.locked));
	const allSelected = $derived(
		open.length > 0 && open.every((visit) => selected.includes(visit.id))
	);

	function toggleAll() {
		selected = allSelected ? [] : open.map((visit) => visit.id);
	}

	function toggle(id: string, checked: boolean) {
		if (checked) {
			if (!selected.includes(id)) selected = [...selected, id];
		} else {
			selected = selected.filter((entry) => entry !== id);
		}
	}
</script>

<fieldset class="space-y-2">
	<legend class="sr-only">{legend}</legend>
	<div class="flex items-center justify-between gap-2">
		<span class="text-xs text-base-content/60" aria-live="polite">
			{$t('visits.selected_count', { values: { count: selected.length, total: open.length } })}
		</span>
		{#if open.length > 1}
			<button type="button" class="btn btn-xs btn-ghost" onclick={toggleAll}>
				{allSelected ? $t('visits.select_none') : $t('visits.select_all')}
			</button>
		{/if}
	</div>
	<ul class="max-h-72 space-y-1 overflow-y-auto">
		{#each visits as visit (visit.id)}
			{@const dates = visitDateRange(visit.start_date, visit.end_date, lang)}
			<li>
				<label
					class="flex cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 hover:bg-base-200 {visit.locked
						? 'cursor-default opacity-70'
						: ''}"
				>
					<input
						type="checkbox"
						class="checkbox checkbox-primary checkbox-sm mt-0.5"
						checked={visit.locked || selected.includes(visit.id)}
						disabled={visit.locked}
						onchange={(event) => toggle(visit.id, event.currentTarget.checked)}
					/>
					<span class="min-w-0 flex-1">
						<span class="block text-sm font-medium">{visit.location_name}</span>
						{#if dates || (visit.locked && visit.lockedNote)}
							<span class="block text-xs text-base-content/60">
								{[dates, visit.locked ? visit.lockedNote : ''].filter(Boolean).join(' · ')}
							</span>
						{/if}
						{#if visit.warning}
							<span class="block text-xs text-warning">{visit.warning}</span>
						{/if}
					</span>
				</label>
			</li>
		{/each}
	</ul>
</fieldset>
