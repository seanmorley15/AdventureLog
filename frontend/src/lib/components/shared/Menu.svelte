<script lang="ts">
	import { onMount, tick, type Snippet } from 'svelte';
	import DotsHorizontal from '~icons/mdi/dots-horizontal';
	import { shouldFlipDropdownUp } from '#lib/utils/flipDropdown.js';

	interface Props {
		/** Accessible name for the trigger button. */
		label: string;
		/** Keeps the menu open (e.g. while an item inside it is loading). */
		busy?: boolean;
		/** Lines the panel up with the trigger's left edge instead of its right one. */
		alignStart?: boolean;
		triggerClass?: string;
		/** What the trigger shows. Three dots when left out. */
		trigger?: Snippet;
		/** Menu items: `<li>`s. Links close the menu; call `close()` from any other item. */
		children: Snippet<[{ close: () => void }]>;
	}

	let {
		label,
		busy = false,
		alignStart = false,
		triggerClass = 'btn btn-ghost btn-square btn-sm',
		trigger,
		children
	}: Props = $props();

	// One shared event so opening a menu closes the others.
	const CLOSE_EVENT = 'app-menu-close';

	let open = $state(false);
	let openUpward = $state(false);
	let root: HTMLDivElement | null = $state(null);
	let button: HTMLButtonElement | null = $state(null);
	let panel: HTMLUListElement | null = $state(null);
	let wasBusy = false;

	function close() {
		if (busy) return;
		// Focus goes back to the trigger, not to the page, when an item had it.
		if (panel?.contains(document.activeElement)) button?.focus();
		open = false;
	}

	async function show() {
		if (busy || open) return;
		window.dispatchEvent(new CustomEvent(CLOSE_EVENT));
		openUpward = false;
		open = true;
		// Measured once it is there, before it is painted.
		await tick();
		openUpward = shouldFlipDropdownUp(root);
	}

	function toggle(event: MouseEvent) {
		event.stopPropagation();
		if (open) close();
		else void show();
	}

	function items(): HTMLElement[] {
		return [
			...(panel?.querySelectorAll<HTMLElement>('a[href], button:not(:disabled), select') ?? [])
		];
	}

	async function handleKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape' && open) {
			// Only the menu, not a dialog or drawer it is in.
			event.preventDefault();
			event.stopPropagation();
			close();
			button?.focus();
			return;
		}
		// A select uses the arrows itself.
		if (event.target instanceof HTMLSelectElement) return;
		if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
		if (!open) {
			if (event.key !== 'ArrowDown') return;
			event.preventDefault();
			await show();
			items()[0]?.focus();
			return;
		}
		event.preventDefault();
		const list = items();
		const at = list.indexOf(document.activeElement as HTMLElement);
		const next =
			event.key === 'Home'
				? 0
				: event.key === 'End' || (event.key === 'ArrowUp' && at < 0)
					? list.length - 1
					: at + (event.key === 'ArrowDown' ? 1 : -1);
		list[(next + list.length) % list.length]?.focus();
	}

	function handlePanelClick(event: MouseEvent) {
		if ((event.target as HTMLElement).closest('a[href]')) close();
	}

	function handleDocumentClick(event: MouseEvent) {
		if (!open || busy) return;
		// The path as dispatched: an item that removed itself is still inside.
		if (root && !event.composedPath().includes(root)) open = false;
	}

	onMount(() => {
		document.addEventListener('click', handleDocumentClick);
		window.addEventListener(CLOSE_EVENT, close);
		return () => {
			document.removeEventListener('click', handleDocumentClick);
			window.removeEventListener(CLOSE_EVENT, close);
		};
	});

	$effect(() => {
		if (busy) {
			open = true;
			// The pressed item is disabled while it loads: the trigger holds the focus, also for the
			// dialog that may open next.
			if (!wasBusy) button?.focus();
			wasBusy = true;
		} else if (wasBusy) {
			open = false;
			wasBusy = false;
		}
	});
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
	class={[
		'dropdown relative',
		open && 'dropdown-open z-40',
		openUpward && 'dropdown-top',
		!alignStart && 'dropdown-end'
	]}
	bind:this={root}
	onkeydown={handleKeydown}
>
	<button
		type="button"
		class={triggerClass}
		aria-haspopup="menu"
		aria-expanded={open}
		aria-label={label}
		title={label}
		bind:this={button}
		onclick={toggle}
	>
		{#if trigger}{@render trigger()}{:else}<DotsHorizontal class="h-5 w-5" />{/if}
	</button>
	{#if open}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
		<ul
			tabindex="-1"
			bind:this={panel}
			onclick={handlePanelClick}
			class="dropdown-content menu my-1 max-h-[min(36rem,calc(100dvh-5rem))] w-max min-w-40 max-w-[min(18rem,calc(100vw-1.5rem))] flex-nowrap overflow-y-auto rounded-box border border-base-300 bg-base-100 p-2 text-base-content shadow-lg"
		>
			{@render children({ close })}
		</ul>
	{/if}
</div>
