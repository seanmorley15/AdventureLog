<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import {
		deleteLocation,
		deleteWarningText,
		locationDeleteWarning,
		type DeletableLocation,
		type DeleteWarning as Warning
	} from '#lib/location-delete.js';
	import DeleteWarning from '../DeleteWarning.svelte';

	/**
	 * Deleting a location, from anywhere: checks who keeps a copy first (``loading`` while it does),
	 * then asks, then deletes. The same confirm as the location card's.
	 */
	interface Props {
		location: DeletableLocation;
		meUuid?: string | null;
		/** True while the preview loads, so the control that opened this can spin. */
		loading?: boolean;
		ondeleted: (id: string) => void;
		onclose: () => void;
	}

	let { location, meUuid = null, loading = $bindable(false), ondeleted, onclose }: Props = $props();

	const target = untrack(() => location);
	let warning = $state<Warning | null>(null);

	onMount(async () => {
		loading = true;
		try {
			warning = await locationDeleteWarning(target, meUuid);
		} finally {
			loading = false;
		}
	});

	const description = $derived(deleteWarningText($t, warning, target.name));

	async function confirm() {
		const result = await deleteLocation(target.id);
		if (result.ok) {
			addToast('success', $t('adventures.location_delete_success'));
			ondeleted(target.id);
		} else {
			addToast('error', apiErrorMessage(result.error, $t('adventures.location_delete_failed')));
		}
	}
</script>

{#if warning}
	<DeleteWarning
		title={$t('adventures.delete_location')}
		button_text={$t('adventures.delete_location')}
		{description}
		is_delete={true}
		on:close={onclose}
		on:confirm={confirm}
	/>
{/if}
