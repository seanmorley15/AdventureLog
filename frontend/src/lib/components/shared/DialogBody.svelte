<!--
	The scrolling part of a dialog and its fixed footer. `AppDialog` has one; an editor with steps
	gives `AppDialog` the `steps` prop and has one of these in each step.
-->
<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		children: Snippet;
		/** The content fills it edge to edge, as a map does. */
		fill?: boolean;
		/** Cancel or Back, then the main action. */
		footer?: Snippet;
	}

	let { children, fill = false, footer }: Props = $props();
</script>

<div class="flex min-h-0 flex-1 flex-col">
	<!-- `relative` keeps visually hidden inputs inside: focusing one would scroll the whole dialog away. -->
	<div class={['relative min-h-0 flex-1 overflow-y-auto', !fill && 'px-4 py-4 sm:px-6 sm:py-5']}>
		{@render children()}
	</div>

	{#if footer}
		<footer
			class="flex shrink-0 flex-wrap justify-end gap-2 border-t border-base-300 bg-base-200/40 px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] max-sm:*:flex-1 sm:px-6"
		>
			{@render footer()}
		</footer>
	{/if}
</div>
