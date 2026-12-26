<!--
	The frame of every dialog: header, scrolling body, fixed footer. Render it while it is open. Escape,
	X and a click outside all call `onClose`, after "Discard changes?" when `isDirty` says so.
-->
<script lang="ts">
	import type { Component, Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import DialogBody from './DialogBody.svelte';
	import DiscardConfirm from './DiscardConfirm.svelte';
	import Close from '~icons/mdi/close';

	interface Props {
		title: string;
		subtitle?: string;
		icon?: Component<any>;
		/** Colors the icon: red for a deletion, amber for a warning. */
		tone?: 'primary' | 'warning' | 'error';
		/** sm: a question. md: a short form. lg: an editor, full screen on phones. */
		size?: 'sm' | 'md' | 'lg';
		/** Work is under way: nothing closes it. */
		busy?: boolean;
		isDirty?: () => boolean;
		/** The content has steps, each with a `DialogBody` and footer of its own. */
		steps?: boolean;
		onClose: () => void;
		/** "Keep editing" was the answer to "Discard changes?". */
		onKeep?: () => void;
		children: Snippet;
		/** Stays put above the scrolling body: a search field, tabs. */
		toolbar?: Snippet;
		/** Cancel, then the main action. */
		footer?: Snippet<[{ close: () => void }]>;
	}

	let {
		title,
		subtitle,
		icon: Icon,
		tone = 'primary',
		size = 'md',
		busy = false,
		isDirty = () => false,
		steps = false,
		onClose,
		onKeep,
		children,
		toolbar,
		footer: actions
	}: Props = $props();

	const uid = $props.id();
	const tones = {
		primary: 'bg-primary/10 text-primary',
		warning: 'bg-warning/15 text-warning',
		error: 'bg-error/10 text-error'
	};
	// A soft wash of the same color behind the title.
	const washes = {
		primary: 'from-primary/15',
		warning: 'from-warning/20',
		error: 'from-error/15'
	};
	const sizes = {
		sm: 'sm:max-w-md',
		md: 'sm:max-w-2xl',
		lg: 'max-sm:h-dvh max-sm:max-h-dvh max-sm:rounded-none sm:h-[min(90dvh,56rem)] sm:max-w-6xl'
	};

	let discard: DiscardConfirm | null = $state(null);
	let asking = $state(false);

	/** Closes as X does: asks first when there are unsaved edits. */
	export function requestClose() {
		if (!busy) void discard?.requestClose();
	}

	function show(node: HTMLDialogElement) {
		// `cancel` and `close` also come from file pickers and dialogs inside this one.
		const cancel = (event: Event) => {
			if (event.target === node && busy && event.cancelable) event.preventDefault();
			else discard?.handleCancel(event);
		};
		const closed = (event: Event) => {
			if (event.target === node) onClose();
		};
		node.addEventListener('cancel', cancel);
		node.addEventListener('close', closed);
		const opener = document.activeElement as HTMLElement | null;
		node.showModal();
		return () => {
			node.removeEventListener('cancel', cancel);
			node.removeEventListener('close', closed);
			node.close();
			// The browser only does this for a dialog still on the page.
			if (!opener?.isConnected) return;
			// A menu that opens on focus stays shut until it is used again.
			const menu = opener.closest('.dropdown');
			menu?.classList.add('dropdown-close');
			opener.focus({ preventScroll: true });
			for (const type of ['focusout', 'click', 'keydown']) {
				menu?.addEventListener(type, () => menu.classList.remove('dropdown-close'), { once: true });
			}
		};
	}

	function handleKeydown(event: KeyboardEvent) {
		if (busy && event.key === 'Escape') {
			event.preventDefault();
			event.stopPropagation();
		} else discard?.handleKeydown(event);
	}
</script>

<dialog class="modal modal-bottom sm:modal-middle" aria-labelledby="{uid}-title" {@attach show}>
	<!-- svelte-ignore a11y_no_static_element_interactions -->
	<div
		class="modal-box relative flex max-h-[90dvh] w-full flex-col overflow-hidden border border-base-300 p-0 shadow-2xl {sizes[
			size
		]}"
		tabindex="-1"
		onkeydown={handleKeydown}
	>
		<div class="flex min-h-0 flex-1 flex-col" inert={asking}>
			<header
				class="shrink-0 border-b border-base-300 bg-gradient-to-r rtl:bg-gradient-to-l to-transparent to-70% px-4 py-3 sm:px-6 sm:py-4 {washes[
					tone
				]}"
			>
				<div class="flex items-center gap-3">
					{#if Icon}
						<div class="shrink-0 rounded-xl p-2 {tones[tone]}"><Icon class="h-6 w-6" /></div>
					{/if}
					<div class="min-w-0 flex-1">
						<h2 id="{uid}-title" class="text-xl font-bold wrap-anywhere">{title}</h2>
						{#if subtitle}<p class="text-sm text-base-content/70">{subtitle}</p>{/if}
					</div>
					<button
						type="button"
						class="btn btn-square btn-ghost btn-sm shrink-0 self-start"
						aria-label={$t('about.close')}
						title={$t('about.close')}
						disabled={busy}
						onclick={requestClose}
					>
						<Close class="h-5 w-5" />
					</button>
				</div>
			</header>

			{#if toolbar}
				<div class="shrink-0 border-b border-base-300 px-4 py-3 sm:px-6">{@render toolbar()}</div>
			{/if}

			{#if steps}
				{@render children()}
			{:else if actions}
				<DialogBody {children}>
					{#snippet footer()}{@render actions?.({ close: requestClose })}{/snippet}
				</DialogBody>
			{:else}
				<DialogBody {children} />
			{/if}
		</div>
		<DiscardConfirm bind:this={discard} bind:open={asking} {isDirty} {onClose} {onKeep} />
	</div>
	<button
		type="button"
		class="modal-backdrop"
		tabindex="-1"
		aria-label={$t('about.close')}
		onclick={requestClose}
	></button>
</dialog>
