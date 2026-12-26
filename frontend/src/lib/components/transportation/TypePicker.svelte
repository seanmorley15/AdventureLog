<!-- How you travel: one of every type of transportation. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { TRANSPORTATION_TYPES_ICONS } from '#lib';
	import { getTransportationTypeIcon } from '#lib/typeIcons.js';

	interface Props {
		value: string;
		showMissing: boolean;
	}

	let { value = $bindable(), showMissing }: Props = $props();
	const uid = $props.id();
	const missing = $derived(showMissing && !value);
	let first: HTMLInputElement | undefined = $state();

	export function focus() {
		first?.focus();
	}
</script>

<fieldset aria-describedby={missing ? `${uid}-error` : undefined}>
	<legend class="field-label">
		{$t('transportation.type')} <span class="text-error">*</span>
	</legend>
	<div class="flex flex-wrap gap-2">
		{#each Object.keys(TRANSPORTATION_TYPES_ICONS) as type, index (type)}
			{@const Icon = getTransportationTypeIcon(type)}
			<label
				class={[
					'flex h-9 cursor-pointer items-center gap-1.5 rounded-field border px-2.5 text-sm has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary',
					value === type
						? 'border-primary bg-primary font-semibold text-primary-content'
						: missing
							? 'border-error'
							: 'border-base-300 bg-base-100 hover:bg-base-200'
				]}
			>
				{#if index === 0}
					<input
						type="radio"
						name="{uid}-type"
						class="sr-only"
						value={type}
						bind:group={value}
						bind:this={first}
					/>
				{:else}
					<input type="radio" name="{uid}-type" class="sr-only" value={type} bind:group={value} />
				{/if}
				<Icon class="h-4 w-4 {value === type ? '' : 'text-primary'}" />
				{$t(`transportation.modes.${type}`)}
			</label>
		{/each}
	</div>
	{#if missing}
		<p id="{uid}-error" class="mt-1 text-sm text-error" role="alert">
			{$t('lodging.type_required')}
		</p>
	{/if}
</fieldset>
