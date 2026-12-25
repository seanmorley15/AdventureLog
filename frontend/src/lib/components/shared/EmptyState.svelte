<script lang="ts">
	import type { Component, Snippet } from 'svelte';

	interface Props {
		icon: Component<any>;
		/** One sentence: what is missing. */
		title: string;
		/** What to do about it, when the title does not say so. */
		text?: string;
		/** Something went wrong, rather than nothing being there yet. */
		failed?: boolean;
		/** For a section of a page instead of the whole of it. */
		compact?: boolean;
		/** The button. */
		children?: Snippet;
	}

	let { icon: Icon, title, text, failed = false, compact = false, children }: Props = $props();
</script>

<div
	class={['flex flex-col items-center gap-2 px-4 text-center', compact ? 'py-8' : 'py-14']}
	role={failed ? 'alert' : undefined}
>
	<div class={['bg-primary/10', compact ? 'rounded-xl p-2.5' : 'mb-3 rounded-3xl p-5']}>
		<Icon class="{compact ? 'h-6 w-6' : 'h-12 w-12'} {failed ? 'text-warning' : 'text-primary'}" />
	</div>
	{#if compact}
		<p class="max-w-md text-sm text-base-content/70">{title}</p>
	{:else}
		<h2 class="max-w-md text-xl font-bold">{title}</h2>
	{/if}
	{#if text}<p class="max-w-md text-sm text-base-content/70">{text}</p>{/if}
	{#if children}<div class="mt-3">{@render children()}</div>{/if}
</div>
