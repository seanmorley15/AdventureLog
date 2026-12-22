<script lang="ts">
	import { run } from 'svelte/legacy';

	import { createEventDispatcher } from 'svelte';
	import { CURRENCY_OPTIONS, currencyName } from '#lib/money.js';
	import { t, locale } from 'svelte-i18n';

	type CurrencyOption = { code: string; label?: string };

	interface Props {
		value?: string | null;
		options?: string[];
		placeholder?: string;
		disabled?: boolean;
		id?: string;
		defaultCurrency?: string | null;
	}

	let {
		value = null,
		options = CURRENCY_OPTIONS,
		placeholder = '',
		disabled = false,
		id,
		defaultCurrency = null
	}: Props = $props();

	const dispatch = createEventDispatcher<{ change: string | null }>();

	let open = $state(false);
	let panel: HTMLDivElement | null = $state(null);
	let trigger: HTMLButtonElement | null = $state(null);
	let search = $state('');
	let container: HTMLDivElement | null = $state(null);
	let normalizedOptions: CurrencyOption[] = $state([]);

	run(() => {
		normalizedOptions = options.map((code) => ({
			code,
			label: currencyName(code, $locale)
		}));
	});

	let filteredOptions = $derived.by(() => {
		const term = search.trim().toLowerCase();
		const matches = normalizedOptions.filter((option) => {
			if (!term) return true;
			return (
				option.code.toLowerCase().includes(term) ||
				(option.label || '').toLowerCase().includes(term)
			);
		});

		if (!defaultCurrency) return matches;

		const defaultIndex = matches.findIndex((option) => option.code === defaultCurrency);
		if (defaultIndex <= 0) return matches;

		const next = [...matches];
		const [preferred] = next.splice(defaultIndex, 1);
		next.unshift(preferred);
		return next;
	});

	function closeDropdown() {
		open = false;
		search = '';
	}

	function openDropdown() {
		if (disabled) return;
		open = true;
	}

	// The list is a popover (top layer, fixed), so a dialog's box can't clip it or shift it. It sits
	// under the button with its right edge aligned, or above it when there is more room there.
	function placePanel() {
		if (!panel || !trigger) return;
		const rect = trigger.getBoundingClientRect();
		const gap = 4;
		const margin = 8;
		const width = panel.offsetWidth;
		const height = panel.offsetHeight;
		const below = window.innerHeight - rect.bottom - margin;
		const above = rect.top - margin;
		const up = below < height && above > below;
		const left = Math.max(margin, Math.min(rect.right - width, window.innerWidth - width - margin));
		panel.style.left = `${left}px`;
		panel.style.top = up
			? `${Math.max(margin, rect.top - gap - height)}px`
			: `${rect.bottom + gap}px`;
	}

	$effect(() => {
		if (!panel) return;
		if (open) {
			panel.showPopover();
			placePanel();
			panel.querySelector('input')?.focus();
		} else if (panel.matches(':popover-open')) {
			panel.hidePopover();
		}
	});

	// The panel is fixed, so it would drift from its button when the dialog body scrolls or the
	// window gets narrower or wider: close it then (scrolling inside the list itself is fine). A
	// height-only resize is the phone keyboard opening for the search box: keep the list and move it.
	$effect(() => {
		if (!open) return;
		const width = window.innerWidth;
		const onScroll = (event: Event) => {
			if (!(event.target instanceof Node && panel?.contains(event.target))) closeDropdown();
		};
		const onResize = () => {
			if (window.innerWidth !== width) closeDropdown();
			else placePanel();
		};
		document.addEventListener('scroll', onScroll, true);
		window.addEventListener('resize', onResize);
		return () => {
			document.removeEventListener('scroll', onScroll, true);
			window.removeEventListener('resize', onResize);
		};
	});

	function toggleDropdown() {
		open ? closeDropdown() : openDropdown();
	}

	function handleFocusOut(event: FocusEvent) {
		const nextTarget = event.relatedTarget as Node | null;
		if (nextTarget && container?.contains(nextTarget)) return;
		closeDropdown();
	}

	function selectCurrency(code: string | null) {
		dispatch('change', code);
		closeDropdown();
		trigger?.focus();
	}

	function handleButtonKeydown(event: KeyboardEvent) {
		if (['ArrowDown', 'Enter', ' '].includes(event.key)) {
			event.preventDefault();
			openDropdown();
		}
	}

	// One handler on the container, so Escape from the button, search, an option or the panel all
	// land here. Escape closes only the list: not the dialog around it, which would lose what was typed.
	function handleContainerKeydown(event: KeyboardEvent) {
		if (event.key !== 'Escape' || !open) return;
		event.preventDefault();
		event.stopPropagation();
		closeDropdown();
		trigger?.focus();
	}

	function handleSearchKeydown(event: KeyboardEvent) {
		if (event.key === 'Enter' && filteredOptions.length) {
			event.preventDefault();
			selectCurrency(filteredOptions[0].code);
		}
	}
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
	class="flex shrink-0"
	bind:this={container}
	onfocusout={handleFocusOut}
	onkeydown={handleContainerKeydown}
>
	<button
		type="button"
		bind:this={trigger}
		class="btn join-item h-full min-w-24 gap-1 bg-base-100 px-3 font-mono font-normal"
		aria-haspopup="listbox"
		aria-expanded={open}
		aria-controls={id ? `${id}-listbox` : undefined}
		aria-label={value
			? `${value} ${currencyName(value, $locale)}`
			: $t('currencies.select_currency') || placeholder}
		title={value ? currencyName(value, $locale) : undefined}
		onclick={toggleDropdown}
		onkeydown={handleButtonKeydown}
		{disabled}
		{id}
	>
		<span class="font-mono text-sm truncate">{value || '—'}</span>
		<svg
			xmlns="http://www.w3.org/2000/svg"
			class={`h-4 w-4 shrink-0 transition-transform ${open ? 'rotate-180' : ''}`}
			fill="none"
			viewBox="0 0 24 24"
			stroke="currentColor"
			stroke-width="2"
			aria-hidden="true"
		>
			<path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7" />
		</svg>
	</button>

	<div
		tabindex="-1"
		popover="manual"
		bind:this={panel}
		class="fixed inset-auto m-0 w-80 max-w-[calc(100vw-2rem)] overflow-visible bg-transparent p-0 text-base-content [--join-ss:var(--radius-field)] [--join-se:var(--radius-field)] [--join-es:var(--radius-field)] [--join-ee:var(--radius-field)]"
	>
		<div class="card rounded-box border border-base-300 bg-base-100 shadow-xl">
			<div class="space-y-3 p-3">
				{#if defaultCurrency}
					<p class="text-xs text-base-content/70">
						{$t('currencies.default') || 'Default'}
						<span class="font-mono font-semibold text-base-content">{defaultCurrency}</span>
					</p>
				{/if}

				<label class="input input-sm w-full rounded-full">
					<svg
						xmlns="http://www.w3.org/2000/svg"
						class="h-4 w-4 text-base-content/70"
						fill="none"
						viewBox="0 0 24 24"
						stroke="currentColor"
						stroke-width="2"
						aria-hidden="true"
					>
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							d="M21 21l-4.35-4.35M17 10a7 7 0 11-14 0 7 7 0 0114 0z"
						/>
					</svg>
					<input
						class="grow"
						type="search"
						placeholder={$t('currencies.search') || 'Search currency'}
						bind:value={search}
						onkeydown={handleSearchKeydown}
						aria-label={$t('currencies.search') || 'Search currency'}
					/>
				</label>

				{#if filteredOptions.length}
					<ul
						class="w-full max-h-64 space-y-1 overflow-y-auto"
						role="listbox"
						id={id ? `${id}-listbox` : undefined}
					>
						{#each filteredOptions as option (option.code)}
							<li>
								<button
									type="button"
									class={[
										'flex w-full flex-col items-start gap-1 rounded-lg px-3 py-2 text-left transition-colors',
										value === option.code
											? 'bg-primary/10 font-semibold text-primary'
											: 'hover:bg-base-200/80'
									]}
									onclick={() => selectCurrency(option.code)}
									role="option"
									aria-selected={value === option.code}
								>
									<span class="flex items-center gap-2">
										<span class="font-mono text-sm">{option.code}</span>
										{#if option.code === defaultCurrency}
											<span class="badge badge-ghost badge-xs font-normal"
												>{$t('currencies.default') || 'Default'}</span
											>
										{/if}
									</span>
									{#if option.label}
										<span class="w-full text-xs font-normal text-base-content/70"
											>{option.label}</span
										>
									{/if}
								</button>
							</li>
						{/each}
					</ul>
				{:else}
					<div class="px-3 py-2 text-sm text-base-content/70">
						{$t('currencies.no_matches') || 'No matches'}
					</div>
				{/if}
			</div>
		</div>
	</div>
</div>
