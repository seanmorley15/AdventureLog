<script lang="ts">
	import { onMount, untrack } from 'svelte';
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

	let dialog: HTMLDialogElement;
	const uid = $props.id();
	const titleId = `add-to-visits-${uid}`;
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

	onMount(() => dialog.showModal());

	async function confirm() {
		if (busy || !selected.length) return;
		busy = true;
		try {
			if (await onconfirm([...selected])) dialog?.close();
		} finally {
			busy = false;
		}
	}
</script>

<dialog bind:this={dialog} class="modal" aria-labelledby={titleId} {onclose}>
	<div class="modal-box max-w-md">
		<h3 id={titleId} class="text-xl font-bold">{$t('share.add_to_visits_title')}</h3>
		<p class="py-3 text-sm text-base-content/70">
			{$t('share.add_to_visits_choose', { values: { name } })}
		</p>
		<VisitChecklist {visits} bind:selected legend={$t('share.add_to_visits_title')} />
		<div class="modal-action">
			<form method="dialog">
				<button class="btn btn-ghost" disabled={busy}>{$t('adventures.cancel')}</button>
			</form>
			<button class="btn btn-primary" disabled={busy || selected.length === 0} onclick={confirm}>
				{#if busy}
					<span class="loading loading-spinner loading-xs"></span>
				{/if}
				{$t('share.add_to_n_visits', { values: { count: selected.length } })}
			</button>
		</div>
	</div>
	<form method="dialog" class="modal-backdrop"><button>close</button></form>
</dialog>
