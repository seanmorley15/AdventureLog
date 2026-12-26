<script lang="ts" module>
	import type { Component } from 'svelte';

	export type Tab = {
		id: string;
		label: string;
		icon?: Component<any>;
		/** A small count next to the label. Omit or 0 to hide. */
		count?: number;
		/** A word next to the label instead, e.g. who can see it. */
		note?: string;
	};
</script>

<script lang="ts">
	import { isRightToLeft } from '#lib/i18n-locales.js';
	interface Props {
		tabs: Tab[];
		value: string;
		onChange: (id: string) => void;
		/** Names the row for screen readers. */
		label: string;
	}

	let { tabs, value, onChange, label }: Props = $props();

	// What is open may not have a tab here (a menu beside the row): the keyboard still gets in.
	const noneChosen = $derived(!tabs.some((tab) => tab.id === value));

	let row: HTMLDivElement | null = $state(null);
	let cutStart = $state(false);
	let cutEnd = $state(false);

	function measure() {
		if (!row) return;
		// Right-to-left rows scroll to negative values.
		const at = Math.abs(row.scrollLeft);
		cutStart = at > 1;
		cutEnd = at + row.clientWidth < row.scrollWidth - 1;
	}

	$effect(() => {
		if (!row) return;
		const observer = new ResizeObserver(measure);
		observer.observe(row);
		for (const tab of row.children) observer.observe(tab);
		return () => observer.disconnect();
	});

	// The chosen tab is in sight, also when a link opened the page on it. Only the row moves.
	$effect(() => {
		value;
		const chosen = row?.querySelector<HTMLElement>('[aria-selected="true"]');
		if (!row || !chosen) return;
		const [outer, inner] = [row.getBoundingClientRect(), chosen.getBoundingClientRect()];
		if (inner.left < outer.left) row.scrollLeft -= outer.left - inner.left + 32;
		else if (inner.right > outer.right) row.scrollLeft += inner.right - outer.right + 32;
	});

	function handleKeydown(event: KeyboardEvent) {
		const at = Math.max(
			0,
			tabs.findIndex((tab) => tab.id === value)
		);
		const forward = isRightToLeft() ? -1 : 1;
		const next = {
			ArrowRight: at + forward,
			ArrowLeft: at - forward,
			Home: 0,
			End: tabs.length - 1
		}[event.key];
		if (next === undefined) return;
		event.preventDefault();
		const to = (next + tabs.length) % tabs.length;
		onChange(tabs[to].id);
		(row?.children[to] as HTMLElement | undefined)?.focus();
	}
</script>

<!-- One row: it scrolls sideways when it is too narrow, and fades where it is cut. -->
<div
	bind:this={row}
	role="tablist"
	tabindex="-1"
	aria-label={label}
	onscroll={measure}
	onkeydown={handleKeydown}
	class={[
		'tabs tabs-box w-fit max-w-full flex-nowrap overflow-x-auto bg-base-200 [scrollbar-width:none]',
		cutStart && cutEnd && 'mask-x-from-[calc(100%-2rem)]',
		cutStart && !cutEnd && 'mask-l-from-[calc(100%-2rem)]',
		cutEnd && !cutStart && 'mask-r-from-[calc(100%-2rem)]'
	]}
>
	{#each tabs as tab, index (tab.id)}
		{@const Icon = tab.icon}
		<button
			type="button"
			role="tab"
			aria-selected={value === tab.id}
			tabindex={tab.id === value || (index === 0 && noneChosen) ? 0 : -1}
			class={[
				'tab shrink-0 gap-2',
				tabs.length > 3 && 'max-sm:gap-1 max-sm:px-1.5',
				value === tab.id && 'tab-active'
			]}
			onclick={() => onChange(tab.id)}
		>
			{#if Icon}
				<!-- On a phone four labels need the room more. -->
				<Icon class={['h-4 w-4', tabs.length > 3 && 'max-sm:hidden']} />
			{/if}
			{tab.label}
			{#if tab.note}<span class="badge badge-sm">{tab.note}</span>{/if}
			{#if tab.count}<span class="badge badge-sm">{tab.count}</span>{/if}
		</button>
	{/each}
</div>
