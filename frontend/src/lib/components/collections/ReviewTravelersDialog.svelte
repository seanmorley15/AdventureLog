<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import TravelerPicker from '#lib/components/locations/TravelerPicker.svelte';
	import type { TravelerLike } from '#lib/types.js';

	/**
	 * Asked once before the wrap-up review marks locations visited on a trip with company, when no
	 * picks are remembered: who was there, as Mark visited on one stop asks.
	 */
	interface Props {
		candidates: TravelerLike[];
		currentUserUuid: string | null;
		/** Who starts checked. */
		initial: string[];
		/** How many locations will be marked. */
		count: number;
		onconfirm: (uuids: string[]) => void;
		onclose: () => void;
	}

	let { candidates, currentUserUuid, initial, count, onconfirm, onclose }: Props = $props();

	let dialog: HTMLDialogElement;
	const uid = $props.id();
	const titleId = `review-travelers-${uid}`;
	// The dialog opens once per review, so it starts from the picks it was opened with.
	let picked = $state<string[]>(untrack(() => [...initial]));
	let confirmed = false;

	onMount(() => dialog.showModal());

	function confirm(event: SubmitEvent) {
		event.preventDefault();
		if (!picked.length) return;
		confirmed = true;
		dialog.close();
	}
</script>

<!-- Closing (Cancel, Escape, the backdrop or Mark visited) tells the parent which it was. -->
<dialog
	bind:this={dialog}
	class="modal"
	aria-labelledby={titleId}
	onclose={() => (confirmed ? onconfirm([...picked]) : onclose())}
>
	<form class="modal-box max-w-md" onsubmit={confirm}>
		<h3 id={titleId} class="text-lg font-bold">{$t('visits.who_was_there')}</h3>
		<p class="py-2 text-sm text-base-content/70">
			{$t('collection.review_who_went', { values: { count } })}
		</p>
		<TravelerPicker {candidates} bind:selected={picked} {currentUserUuid} hideLegend />
		<div class="modal-action">
			<button type="button" class="btn btn-ghost" onclick={() => dialog.close()}>
				{$t('adventures.cancel')}
			</button>
			<button type="submit" class="btn btn-success" disabled={picked.length === 0}>
				{$t('itinerary.log_visit')}
			</button>
		</div>
	</form>
	<form method="dialog" class="modal-backdrop"><button>{$t('adventures.cancel')}</button></form>
</dialog>
