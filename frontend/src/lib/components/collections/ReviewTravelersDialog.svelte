<script lang="ts">
	import AccountGroup from '~icons/mdi/account-group';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { untrack } from 'svelte';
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

	const uid = $props.id();
	// The dialog opens once per review, so it starts from the picks it was opened with.
	let picked = $state<string[]>(untrack(() => [...initial]));

	function confirm(event: SubmitEvent) {
		event.preventDefault();
		if (picked.length) onconfirm([...picked]);
	}
</script>

<AppDialog size="sm" icon={AccountGroup} title={$t('visits.who_was_there')} onClose={onclose}>
	<form id="{uid}-form" onsubmit={confirm}>
		<p class="mb-3 text-base-content/70">
			{$t('collection.review_who_went', { values: { count } })}
		</p>
		<TravelerPicker {candidates} bind:selected={picked} {currentUserUuid} hideLegend />
	</form>
	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" onclick={close}>{$t('adventures.cancel')}</button>
		<button type="submit" form="{uid}-form" class="btn btn-primary" disabled={picked.length === 0}>
			{$t('itinerary.log_visit')}
		</button>
	{/snippet}
</AppDialog>
