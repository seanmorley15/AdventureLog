<!-- One setting: its name and what it does, and the control beside it (below it on phones). -->
<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		label: string;
		hint?: string;
		/** The control's id. */
		for: string;
		/** A switch is small enough to stay beside its name on phones. */
		inline?: boolean;
		children: Snippet;
	}

	let { label, hint, for: control, inline = false, children }: Props = $props();
</script>

<div
	class={[
		'flex gap-x-6 gap-y-2 py-4 first:pt-0 last:pb-0',
		inline ? 'items-start justify-between' : 'flex-col sm:flex-row sm:items-center'
	]}
>
	<div class="min-w-0 flex-1">
		<label class="block font-semibold" for={control}>{label}</label>
		{#if hint}<p id="{control}-hint" class="text-sm text-base-content/70">{hint}</p>{/if}
	</div>
	<div class={inline ? 'shrink-0' : 'w-full shrink-0 sm:w-64'}>{@render children()}</div>
</div>
