<script lang="ts">
	import ContentCopy from '~icons/mdi/content-copy';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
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

	const uid = $props.id();
</script>

<AppDialog
	size="sm"
	icon={ContentCopy}
	title={$t('adventures.copy_to_my_locations')}
	onClose={onclose}
>
	<p class="mb-4 text-base-content/80">
		{$t('copy_location.you_have_visits', { values: { count: visitCount } })}
	</p>
	<div class="flex flex-col gap-3">
		<div>
			<button
				type="button"
				class="btn btn-primary w-full"
				aria-describedby="{uid}-only"
				onclick={() => onchoose(false)}
			>
				{$t('copy_location.location_only')}
			</button>
			<p id="{uid}-only" class="mt-1 text-xs text-base-content/70">
				{$t('copy_location.location_only_hint')}
			</p>
		</div>
		<div>
			<button
				type="button"
				class="btn btn-outline w-full"
				aria-describedby="{uid}-move"
				onclick={() => onchoose(true)}
			>
				{$t('copy_location.move_visits')}
			</button>
			<p id="{uid}-move" class="mt-1 text-xs text-base-content/70">
				{$t('copy_location.move_visits_hint')}
			</p>
		</div>
	</div>
	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" onclick={close}>{$t('adventures.cancel')}</button>
	{/snippet}
</AppDialog>
