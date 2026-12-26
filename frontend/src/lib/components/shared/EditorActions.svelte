<!-- The footer of an editor's details: back or cancel, then save. -->
<script lang="ts">
	import { t } from 'svelte-i18n';

	interface Props {
		/** Being added: the next step follows. Otherwise saving is all there is. */
		isNew: boolean;
		/** There is a step before this one to go back to. */
		canGoBack: boolean;
		saving: boolean;
		/** The details of a place are still being looked up. */
		locating?: boolean;
		onBack: () => void;
		onSave?: () => void;
		/** The id of the form that saving submits, in place of `onSave`. */
		form?: string;
	}

	let { isNew, canGoBack, saving, locating = false, onBack, onSave, form }: Props = $props();
</script>

<button type="button" class="btn btn-outline" disabled={saving} onclick={onBack}>
	{canGoBack ? $t('adventures.back') : $t('adventures.cancel')}
</button>
<button
	type={form ? 'submit' : 'button'}
	{form}
	class="btn btn-primary"
	disabled={saving || locating}
	onclick={onSave}
>
	{#if saving || locating}
		<span class="loading loading-spinner loading-sm"></span>
		{saving ? $t('adventures.saving') : $t('adventures.getting_location_details')}
	{:else}
		{isNew ? $t('adventures.continue') : $t('notes.save')}
	{/if}
</button>
