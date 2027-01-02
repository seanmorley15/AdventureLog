<!-- The name in an editor: required, and marked once saving without it was tried. -->
<script lang="ts">
	import { t } from 'svelte-i18n';

	interface Props {
		value: string;
		placeholder: string;
		showMissing: boolean;
		readonly?: boolean;
	}

	let { value = $bindable(), placeholder, showMissing, readonly = false }: Props = $props();
	const missing = $derived(showMissing && !value);
	let input: HTMLInputElement | undefined = $state();

	export function focus() {
		input?.focus();
	}
</script>

<div>
	<label class="field-label" for="name">
		{$t('adventures.name')} <span class="text-error">*</span>
	</label>
	<input
		type="text"
		id="name"
		bind:this={input}
		bind:value
		maxlength="200"
		class={['input w-full', missing && 'input-error']}
		{placeholder}
		{readonly}
		aria-invalid={missing ? 'true' : undefined}
		aria-describedby={missing ? 'name-error' : undefined}
		required
	/>
	{#if missing}
		<p id="name-error" class="mt-1 text-sm text-error" role="alert">
			{$t('lodging.name_required')}
		</p>
	{/if}
</div>
