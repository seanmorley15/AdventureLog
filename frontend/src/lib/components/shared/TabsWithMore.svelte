<script lang="ts">
	import { t } from 'svelte-i18n';
	import { tabsThatFit } from '#lib/utils/tabsThatFit.js';
	import Menu from './Menu.svelte';
	import Tabs, { type Tab } from './Tabs.svelte';
	import ChevronDown from '~icons/mdi/chevron-down';

	interface Props {
		tabs: Tab[];
		value: string;
		onChange: (id: string) => void;
		/** Names the row for screen readers. */
		label: string;
	}

	let { tabs, value, onChange, label }: Props = $props();

	let row: HTMLElement | null = $state(null);
	let ruler: HTMLElement | null = $state(null);
	let count = $state(Number.POSITIVE_INFINITY);

	const shown = $derived(tabs.slice(0, count));
	const rest = $derived(tabs.slice(count));
	const chosen = $derived(rest.find((tab) => tab.id === value));

	$effect(() => {
		if (!row || !ruler) return;
		const active = tabs.findIndex((tab) => tab.id === value);
		const [outer, inner] = [row, ruler];
		const measure = () => {
			const width = (element: Element) => element.getBoundingClientRect().width;
			const all = [...inner.querySelectorAll('[role="tab"]')].map(width);
			const more = inner.querySelector('[data-more]');
			// What the row adds around its tabs, and the gap before the menu.
			const frame = 16;
			count = tabsThatFit(all, active, outer.clientWidth - frame, more ? width(more) : 0);
		};
		const observer = new ResizeObserver(measure);
		observer.observe(outer);
		// Its width changes with the wording and when the font arrives.
		observer.observe(inner);
		return () => observer.disconnect();
	});
</script>

<!-- One row of tabs. Those that do not fit go in a menu at its end. -->
<div bind:this={row} class="relative flex min-w-0 items-center gap-1">
	<div class="absolute h-0 w-0 overflow-hidden" aria-hidden="true" inert>
		<div bind:this={ruler} class="flex w-max">
			<Tabs {tabs} {value} onChange={() => {}} {label} />
			<span data-more class="btn gap-1 px-3">
				{$t('collection.more_tab')}<ChevronDown class="h-4 w-4" />
			</span>
		</div>
	</div>
	<div class="min-w-0">
		<Tabs tabs={shown} {value} {onChange} {label} />
	</div>
	{#if rest.length > 0}
		<Menu
			label={chosen ? `${$t('collection.more_tab')}: ${chosen.label}` : $t('collection.more_tab')}
			triggerClass={['btn gap-1 px-3', chosen ? 'btn-primary' : 'btn-ghost'].join(' ')}
		>
			{#snippet trigger()}
				{chosen?.label ?? $t('collection.more_tab')}
				<ChevronDown class="h-4 w-4" />
			{/snippet}
			{#snippet children({ close })}
				{#each rest as tab (tab.id)}
					{@const Icon = tab.icon}
					<li>
						<button
							type="button"
							class={[value === tab.id && 'menu-active']}
							aria-current={value === tab.id ? 'page' : undefined}
							onclick={() => {
								close();
								onChange(tab.id);
							}}
						>
							{#if Icon}<Icon class="h-4 w-4 opacity-70" />{/if}
							{tab.label}
						</button>
					</li>
				{/each}
			{/snippet}
		</Menu>
	{/if}
</div>
