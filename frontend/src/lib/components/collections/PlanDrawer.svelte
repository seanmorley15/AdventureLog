<script lang="ts">
	import type { Component, Snippet } from 'svelte';
	import ChevronDown from '~icons/mdi/chevron-down';

	/**
	 * One line of the plan that opens over its items: Ideas, notes and checklists. Closed, its list
	 * still covers the line, so a stop can be dropped on it.
	 */
	interface Props {
		id: string;
		title: string;
		hint: string;
		icon: Component<any>;
		iconClass: string;
		count: number;
		open: boolean;
		highlighted?: boolean;
		actions?: Snippet;
		children: Snippet;
	}

	let {
		id,
		title,
		hint,
		icon: Icon,
		iconClass,
		count,
		open = $bindable(),
		highlighted = false,
		actions,
		children
	}: Props = $props();
</script>

<section
	id="plan-section-{id}"
	data-plan-section={id}
	class={[
		'relative rounded-box border border-base-300 bg-base-200',
		open && 'col-span-full',
		highlighted && 'ring-2 ring-primary'
	]}
>
	<div class="flex items-center gap-1 p-2 pe-2.5">
		<h3 class="min-w-0 flex-1">
			<button
				type="button"
				class="flex w-full cursor-pointer items-center gap-2.5 rounded-lg text-start"
				aria-expanded={open}
				aria-controls="plan-drawer-{id}"
				title={hint}
				onclick={() => (open = !open)}
			>
				<Icon class="icon-tile {iconClass}" />
				<span class="min-w-0 leading-snug font-bold">{title}</span>
				{#if count > 0}<span class="badge badge-sm bg-base-100 font-medium">{count}</span>{/if}
				<ChevronDown
					class={['ms-auto h-5 w-5 shrink-0 opacity-60 transition-transform', open && 'rotate-180']}
				/>
			</button>
		</h3>
		{@render actions?.()}
	</div>
	<div
		id="plan-drawer-{id}"
		class={open ? 'space-y-2 px-3 pb-3' : 'pointer-events-none absolute inset-0'}
		inert={!open}
	>
		{@render children()}
	</div>
</section>
