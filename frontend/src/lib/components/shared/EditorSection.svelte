<!-- A titled group of fields in an editor. -->
<script lang="ts">
	import type { Component, Snippet } from 'svelte';

	interface Props {
		title: string;
		icon: Component<any>;
		/** Buttons for the whole group, next to its title. */
		actions?: Snippet;
		children: Snippet;
	}

	let { title, icon: Icon, actions, children }: Props = $props();
	const uid = $props.id();
	let heading: HTMLElement | undefined = $state();

	/** For when what had the focus in it is gone. */
	export function focus() {
		heading?.focus();
	}
</script>

<section
	class="rounded-box border border-base-300 bg-base-100 p-4 shadow-sm sm:p-5"
	aria-labelledby={uid}
>
	<div class="mb-4 flex flex-wrap items-center gap-3">
		<div class="rounded-lg bg-primary/10 p-2 text-primary"><Icon class="h-5 w-5" /></div>
		<h3 id={uid} class="flex-1 text-base font-bold" tabindex="-1" bind:this={heading}>{title}</h3>
		{@render actions?.()}
	</div>
	<div class="space-y-4">{@render children()}</div>
</section>
