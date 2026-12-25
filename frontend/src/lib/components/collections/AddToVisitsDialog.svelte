<script lang="ts">
	import AccountPlus from '~icons/mdi/account-plus';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { AddTravelersCandidate } from '#lib/traveler-impact.js';
	import VisitChecklist from '#lib/components/locations/VisitChecklist.svelte';

	/**
	 * "Add to this trip's visits": the trip's visits as a checklist, every one ticked except those
	 * the person is already on, so the owner adds them to only some.
	 */
	interface Props {
		name: string;
		candidates: AddTravelersCandidate[];
		/** Adds them to these visits. Return false to stay open (say why with a toast first). */
		onconfirm: (visitIds: string[]) => Promise<boolean>;
		onclose: () => void;
	}

	let { name, candidates, onconfirm, onclose }: Props = $props();

	let selected = $state<string[]>(
		untrack(() => candidates.filter((visit) => !visit.already_on).map((visit) => visit.id))
	);
	let busy = $state(false);

	const visits = $derived(
		candidates.map((visit) => ({
			...visit,
			locked: visit.already_on,
			lockedNote: $t('share.already_on_visit', { values: { name } })
		}))
	);

	async function confirm() {
		if (busy || !selected.length) return;
		busy = true;
		try {
			if (await onconfirm([...selected])) onclose();
		} finally {
			busy = false;
		}
	}
</script>

<AppDialog
	size="sm"
	icon={AccountPlus}
	title={$t('share.add_to_visits_title')}
	{busy}
	onClose={onclose}
>
	<p class="mb-3 text-base-content/80">
		{$t('share.add_to_visits_choose', { values: { name } })}
	</p>
	<VisitChecklist {visits} bind:selected legend={$t('share.add_to_visits_title')} />
	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" disabled={busy} onclick={close}
			>{$t('adventures.cancel')}</button
		>
		<button
			type="button"
			class="btn btn-primary"
			disabled={busy || selected.length === 0}
			onclick={confirm}
		>
			{#if busy}<span class="loading loading-spinner loading-sm"></span>{/if}
			{$t('share.add_to_n_visits', { values: { count: selected.length } })}
		</button>
	{/snippet}
</AppDialog>
