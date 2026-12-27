<!-- A card that, while you are picking several, is ticked by a click instead of opened. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { t } from 'svelte-i18n';

	interface Props {
		selecting: boolean;
		checked: boolean;
		name: string;
		ontoggle: () => void;
		children: Snippet;
	}

	let { selecting, checked, name, ontoggle, children }: Props = $props();
</script>

<div class="relative h-full">
	{#if selecting}
		<label
			class="absolute inset-0 z-10 cursor-pointer rounded-box ring-2 ring-offset-2 ring-offset-base-200 has-focus-visible:outline-2 has-focus-visible:outline-offset-4 has-focus-visible:outline-primary {checked
				? 'bg-primary/10 ring-primary'
				: 'ring-transparent hover:ring-primary/40'}"
		>
			<input
				type="checkbox"
				class="checkbox checkbox-primary absolute top-3 start-3 bg-base-100 checked:bg-primary"
				aria-label={$t('collection.select_location_named', { values: { name } })}
				{checked}
				onchange={ontoggle}
			/>
		</label>
	{/if}
	<div class="h-full" inert={selecting}>{@render children()}</div>
</div>
