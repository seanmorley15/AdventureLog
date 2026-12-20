<script lang="ts">
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { Trail } from '#lib/types.js';
	import DeleteWarning from '../DeleteWarning.svelte';

	/** Asked before a trail is deleted: its activities stay, unlinked (Q15). */
	interface Props {
		trail: Trail;
		onconfirm: (trail: Trail) => void;
		onclose: () => void;
	}

	let { trail, onconfirm, onclose }: Props = $props();

	// DeleteWarning reports close before confirm, so the trail is held here, not read from the parent.
	const asked = untrack(() => trail);
</script>

<DeleteWarning
	title={$t('adventures.trail_delete_title', { values: { name: asked.name } })}
	button_text={$t('adventures.delete')}
	description={$t('adventures.trail_delete_keeps_activities', {
		values: { count: asked.activity_count ?? 0 }
	})}
	is_warning={true}
	on:close={onclose}
	on:confirm={() => onconfirm(asked)}
/>
