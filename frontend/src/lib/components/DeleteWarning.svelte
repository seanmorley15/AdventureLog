<script lang="ts">
	import { createEventDispatcher } from 'svelte';
	import { t } from 'svelte-i18n';
	import AppDialog from './shared/AppDialog.svelte';
	import AlertTriangle from '~icons/mdi/alert';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import HelpCircle from '~icons/mdi/help-circle';

	const dispatch = createEventDispatcher();
	const uid = $props.id();

	interface Props {
		title: string;
		button_text: string;
		description: string;
		is_warning?: boolean;
		/** Something is deleted for good: red, with a bin. */
		is_delete?: boolean;
		/** When set, the confirm button stays disabled until this exact text is typed. */
		confirm_text?: string;
		/** Label above the typed-confirmation input. */
		confirm_label?: string;
	}

	let {
		title,
		button_text,
		description,
		is_warning = false,
		is_delete = false,
		confirm_text,
		confirm_label
	}: Props = $props();

	let typed = $state('');
	let canConfirm = $derived(confirm_text === undefined || typed === confirm_text);

	// The caller may take a moment to remove the dialog: a second click must not confirm twice.
	let confirmed = false;

	function confirm() {
		if (confirmed || !canConfirm) return;
		confirmed = true;
		dispatch('close');
		dispatch('confirm');
	}
</script>

<AppDialog
	size="sm"
	{title}
	icon={is_delete ? DeleteIcon : is_warning ? AlertTriangle : HelpCircle}
	tone={is_delete ? 'error' : is_warning ? 'warning' : 'primary'}
	onClose={() => dispatch('close')}
>
	<p class="whitespace-pre-line text-base-content/80">{description}</p>
	{#if confirm_text !== undefined}
		<label class="field-label mt-4" for="{uid}-confirm">{confirm_label}</label>
		<!-- svelte-ignore a11y_autofocus -->
		<input
			id="{uid}-confirm"
			type="text"
			class="input w-full"
			placeholder={confirm_text}
			autocomplete="off"
			autofocus
			bind:value={typed}
			onkeydown={(e) => {
				if (e.key === 'Enter') confirm();
			}}
		/>
	{/if}

	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" onclick={close}>{$t('adventures.cancel')}</button>
		<button
			type="button"
			class="btn {is_delete ? 'btn-error' : 'btn-primary'}"
			onclick={confirm}
			disabled={!canConfirm}
		>
			{button_text}
		</button>
	{/snippet}
</AppDialog>
