<script lang="ts">
	import { onMount } from 'svelte';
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

	let dialog: HTMLDialogElement;
	const uid = $props.id();
	const titleId = `last-traveler-${uid}`;
	let confirmed = false;

	onMount(() => dialog.showModal());

	function confirm() {
		confirmed = true;
		dialog.close();
	}
</script>

<!-- Closing (Cancel, Escape, the backdrop or the confirm) tells the parent which it was. -->
<dialog
	bind:this={dialog}
	class="modal"
	aria-labelledby={titleId}
	onclose={() => (confirmed ? onconfirm() : onclose())}
>
	<div class="modal-box max-w-md">
		<h3 id={titleId} class="text-lg font-bold">{$t('visits.delete_visit_title')}</h3>
		<p class="py-3 text-sm text-base-content/70">{$t('visits.last_traveler_warning')}</p>
		<div class="modal-action">
			<form method="dialog">
				<button class="btn btn-outline">{$t('adventures.cancel')}</button>
			</form>
			<button type="button" class="btn btn-error" onclick={confirm}>
				{$t('visits.remove_me_from_visit')}
			</button>
		</div>
	</div>
	<form method="dialog" class="modal-backdrop"><button>{$t('adventures.cancel')}</button></form>
</dialog>
