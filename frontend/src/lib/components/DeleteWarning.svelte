<script lang="ts">
	import { createEventDispatcher } from 'svelte';
	import { onMount, tick } from 'svelte';
	import { scale } from 'svelte/transition';
	import { quintOut } from 'svelte/easing';
	import { t } from 'svelte-i18n';

	// Icons
	import AlertTriangle from '~icons/mdi/alert';
	import DeleteIcon from '~icons/mdi/delete-outline';
	import HelpCircle from '~icons/mdi/help-circle';
	import Close from '~icons/mdi/close';
	import Check from '~icons/mdi/check';
	import Cancel from '~icons/mdi/cancel';

	const dispatch = createEventDispatcher();

	let modal: HTMLDialogElement;
	let isVisible = $state(false);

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
	let confirmInput: HTMLInputElement | undefined = $state();
	let canConfirm = $derived(confirm_text === undefined || typed === confirm_text);

	function getColorScheme(type: string) {
		switch (type) {
			case 'delete':
				return {
					icon: 'text-error',
					iconBg: 'bg-error/10',
					border: 'border-error/20',
					button: 'btn-error'
				};
			case 'warning':
				return {
					icon: 'text-warning',
					iconBg: 'bg-warning/10',
					border: 'border-warning/20',
					button: 'btn-warning'
				};
			default:
				return {
					icon: 'text-info',
					iconBg: 'bg-info/10',
					border: 'border-info/20',
					button: 'btn-primary'
				};
		}
	}

	onMount(() => {
		modal = document.getElementById('confirmation_modal') as HTMLDialogElement;
		if (modal) {
			modal.showModal();
			setTimeout(() => {
				isVisible = true;
				// The input renders with the box; focus it once it exists.
				tick().then(() => confirmInput?.focus());
			}, 50);
		}
	});

	function close() {
		isVisible = false;
		setTimeout(() => {
			modal?.close();
			dispatch('close');
		}, 150);
	}

	// The dialog stays up while it fades out: a second click must not confirm twice.
	let confirmed = false;

	function confirm() {
		if (confirmed || !canConfirm) return;
		confirmed = true;
		isVisible = false;
		setTimeout(() => {
			modal?.close();
			dispatch('close');
			dispatch('confirm');
		}, 150);
	}

	function handleKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape') {
			// Not also the editor this is asked from.
			event.stopPropagation();
			close();
		}
	}

	function handleBackdropClick(event: MouseEvent) {
		if (event.target === modal) {
			close();
		}
	}
	let modalType = $derived(is_delete ? 'delete' : is_warning ? 'warning' : 'info');
	let iconComponent = $derived(is_delete ? DeleteIcon : is_warning ? AlertTriangle : HelpCircle);
	let colorScheme = $derived(getColorScheme(modalType));
</script>

<!-- svelte-ignore a11y_click_events_have_key_events -->
<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<dialog
	id="confirmation_modal"
	class="modal backdrop-blur-xs"
	onclick={handleBackdropClick}
	onkeydown={handleKeydown}
>
	{#if isVisible}
		{@const SvelteComponent = iconComponent}
		<div
			class="modal-box max-w-md relative overflow-hidden border-2 {colorScheme.border} bg-base-100/95 backdrop-blur-lg shadow-2xl"
			transition:scale={{ duration: 150, easing: quintOut, start: 0.1 }}
			role="dialog"
			aria-labelledby="modal-title"
			aria-describedby="modal-description"
		>
			<!-- Close button -->
			<button
				class="btn btn-sm btn-circle btn-ghost absolute right-4 top-4 hover:bg-base-content/10 transition-colors"
				onclick={close}
				aria-label="Close modal"
			>
				<Close class="w-4 h-4" />
			</button>

			<!-- Content -->
			<div class="flex flex-col items-center text-center pt-6 pb-2">
				<!-- Icon -->
				<div
					class="w-16 h-16 rounded-full {colorScheme.iconBg} flex items-center justify-center mb-6 ring-4 ring-base-300/20"
				>
					<SvelteComponent class="w-8 h-8 {colorScheme.icon}" />
				</div>

				<!-- Title -->
				<h3 id="modal-title" class="text-2xl font-bold text-base-content mb-3">
					{title}
				</h3>

				<!-- Description -->
				<p
					id="modal-description"
					class="text-base-content/70 leading-relaxed mb-8 max-w-sm whitespace-pre-line"
				>
					{description}
				</p>

				{#if confirm_text !== undefined}
					<div class="form-control w-full mb-8 text-left">
						<label class="field-label" for="confirm-text-input">{confirm_label}</label>
						<input
							id="confirm-text-input"
							bind:this={confirmInput}
							type="text"
							class="input input-bordered w-full"
							placeholder={confirm_text}
							autocomplete="off"
							bind:value={typed}
							onkeydown={(e) => {
								if (e.key === 'Enter') confirm();
							}}
						/>
					</div>
				{/if}
			</div>

			<!-- Action Buttons -->
			<div class="flex flex-col sm:flex-row gap-3 sm:gap-4">
				<button
					class="btn {colorScheme.button} w-full sm:w-auto sm:flex-1 gap-2 shadow-lg hover:shadow-xl transition-all duration-200"
					onclick={confirm}
					disabled={!canConfirm}
				>
					{#if is_delete}
						<DeleteIcon class="w-4 h-4" />
					{:else}
						<Check class="w-4 h-4" />
					{/if}
					{button_text}
				</button>
				<button
					class="btn btn-ghost w-full sm:w-auto sm:flex-1 gap-2 hover:bg-base-content/10 transition-colors"
					onclick={close}
				>
					<Cancel class="w-4 h-4" />
					{$t('adventures.cancel')}
				</button>
			</div>

			<!-- Subtle gradient overlay for depth -->
			<div
				class="absolute inset-0 bg-gradient-to-br from-white/5 via-transparent to-black/5 pointer-events-none"
			></div>

			<!-- Decorative elements -->
			<div
				class="absolute -top-20 -right-20 w-40 h-40 {colorScheme.iconBg} rounded-full opacity-20 blur-3xl"
			></div>
			<div
				class="absolute -bottom-10 -left-10 w-32 h-32 {colorScheme.iconBg} rounded-full opacity-10 blur-2xl"
			></div>
		</div>
	{/if}
</dialog>

<style>
	/* Ensure modal appears above everything */
	dialog {
		z-index: 9999;
	}

	/* Custom backdrop blur effect */
	dialog::backdrop {
		backdrop-filter: blur(8px);
		background: rgba(0, 0, 0, 0.3);
	}

	/* Smooth modal entrance */
	.modal-box {
		transform-origin: center;
	}

	/* Enhanced button hover effects */
	.btn:hover {
		transform: translateY(-1px);
	}

	/* Focus styles for accessibility */
	.btn:focus-visible {
		outline: 2px solid currentColor;
		outline-offset: 2px;
	}
</style>
