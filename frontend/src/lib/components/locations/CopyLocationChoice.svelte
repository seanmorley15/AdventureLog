<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';

	/**
	 * Asked when you copy someone else's location that you have visits on: copy the location only,
	 * or move your visits to the copy too (``take_my_visits``).
	 */
	interface Props {
		visitCount: number;
		onchoose: (takeMyVisits: boolean) => void;
		onclose: () => void;
	}

	let { visitCount, onchoose, onclose }: Props = $props();

	let dialog: HTMLDialogElement;
	const uid = $props.id();
	const titleId = `copy-location-${uid}`;
	let choice: boolean | null = null;

	onMount(() => dialog.showModal());

	function choose(takeMyVisits: boolean) {
		choice = takeMyVisits;
		dialog.close();
	}
</script>

<!-- Closing (a choice, Cancel, Escape or the backdrop) tells the parent which it was. -->
<dialog
	bind:this={dialog}
	class="modal"
	aria-labelledby={titleId}
	onclose={() => (choice === null ? onclose() : onchoose(choice))}
>
	<div class="modal-box max-w-md">
		<h3 id={titleId} class="text-lg font-bold">{$t('adventures.copy_to_my_locations')}</h3>
		<p class="py-3 text-sm text-base-content/70">
			{$t('copy_location.you_have_visits', { values: { count: visitCount } })}
		</p>
		<div class="flex flex-col gap-3">
			<div>
				<button
					type="button"
					class="btn btn-primary w-full"
					aria-describedby="{titleId}-only"
					onclick={() => choose(false)}
				>
					{$t('copy_location.location_only')}
				</button>
				<p id="{titleId}-only" class="mt-1 text-xs text-base-content/60">
					{$t('copy_location.location_only_hint')}
				</p>
			</div>
			<div>
				<button
					type="button"
					class="btn btn-outline btn-primary w-full"
					aria-describedby="{titleId}-move"
					onclick={() => choose(true)}
				>
					{$t('copy_location.move_visits')}
				</button>
				<p id="{titleId}-move" class="mt-1 text-xs text-base-content/60">
					{$t('copy_location.move_visits_hint')}
				</p>
			</div>
		</div>
		<div class="modal-action">
			<form method="dialog">
				<button class="btn btn-ghost">{$t('adventures.cancel')}</button>
			</form>
		</div>
	</div>
	<form method="dialog" class="modal-backdrop"><button>{$t('adventures.cancel')}</button></form>
</dialog>
