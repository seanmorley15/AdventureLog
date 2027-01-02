<script lang="ts">
	import Alert from '~icons/mdi/alert';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { t } from 'svelte-i18n';

	/**
	 * Asked before you take yourself off a visit nobody else is on: the server deletes such a
	 * visit, with any photos or activities on it.
	 */
	interface Props {
		onconfirm: () => void;
		onclose: () => void;
	}

	let { onconfirm, onclose }: Props = $props();
</script>

<AppDialog
	size="sm"
	tone="error"
	icon={Alert}
	title={$t('visits.delete_visit_title')}
	onClose={onclose}
>
	<p class="text-base-content/70">{$t('visits.last_traveler_warning')}</p>
	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" onclick={close}>{$t('adventures.cancel')}</button>
		<button type="button" class="btn btn-error" onclick={onconfirm}>
			{$t('visits.remove_me_from_visit')}
		</button>
	{/snippet}
</AppDialog>
