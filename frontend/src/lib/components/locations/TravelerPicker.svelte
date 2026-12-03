<script lang="ts">
	import { t } from 'svelte-i18n';
	import PersonAvatar from '#lib/components/collections/discussion/PersonAvatar.svelte';
	import { travelerName, travelerPerson } from '#lib/travelers.js';
	import type { TravelerLike } from '#lib/types.js';

	interface Props {
		/** The people a visit here can name. */
		candidates: TravelerLike[];
		/** The uuids of the people who were there. A visit needs at least one. */
		selected?: string[];
		/** Hide the legend visually (still read by screen readers) when a title already sits above. */
		hideLegend?: boolean;
		/** The id of the "pick someone" message, for controls elsewhere that it explains. */
		messageId?: string;
		/** Nobody checked is fine here (saving sends no travelers), so it is not flagged. */
		allowEmpty?: boolean;
		/** The signed-in user, named "You" like everywhere else a visit lists who was there. */
		currentUserUuid?: string | null;
	}

	const uid = $props.id();
	let {
		candidates,
		selected = $bindable([]),
		hideLegend = false,
		messageId = `traveler-picker-${uid}`,
		allowEmpty = false,
		currentUserUuid = null
	}: Props = $props();
	// Nobody checked is invalid, not locked: whoever uses the picker disables saving while it is.
	const invalid = $derived(!allowEmpty && selected.length === 0);

	const allSelected = $derived(
		candidates.length > 0 && candidates.every((person) => selected.includes(person.uuid))
	);

	function toggleAll() {
		selected = allSelected ? [] : candidates.map((person) => person.uuid);
	}

	function toggle(uuid: string, checked: boolean) {
		if (checked) {
			if (!selected.includes(uuid)) selected = [...selected, uuid];
		} else {
			selected = selected.filter((id) => id !== uuid);
		}
	}
</script>

<fieldset class="space-y-2">
	<legend class={hideLegend ? 'sr-only' : 'field-label'}>{$t('visits.who_was_there')}</legend>
	{#if candidates.length > 2}
		<button type="button" class="btn btn-xs btn-ghost" onclick={toggleAll}>
			{allSelected ? $t('visits.select_none') : $t('visits.select_all')}
		</button>
	{/if}
	<div
		class="flex flex-wrap gap-2 rounded-box {invalid ? 'border border-error p-1' : ''}"
		data-invalid={invalid ? 'true' : undefined}
	>
		{#each candidates as person (person.uuid)}
			{@const checked = selected.includes(person.uuid)}
			<label
				class="flex cursor-pointer items-center gap-2 rounded-full border px-2 py-1 text-sm {checked
					? 'border-primary/40 bg-primary/10'
					: 'border-base-300 bg-base-100'}"
			>
				<input
					type="checkbox"
					class="checkbox checkbox-primary checkbox-xs {invalid ? 'border-error' : ''}"
					{checked}
					aria-invalid={invalid ? 'true' : undefined}
					aria-describedby={invalid ? messageId : undefined}
					onchange={(event) => toggle(person.uuid, event.currentTarget.checked)}
				/>
				<PersonAvatar person={travelerPerson(person)} size="xs" linked={false} />
				<span>{person.uuid === currentUserUuid ? $t('visits.you') : travelerName(person)}</span>
			</label>
		{/each}
	</div>
	{#if invalid}
		<p id={messageId} role="alert" class="text-xs text-error">{$t('visits.pick_one_traveler')}</p>
	{:else if candidates.length > 1}
		<p class="text-xs text-base-content/60">{$t('traveler_impact.picker_hint')}</p>
	{/if}
	<p class="text-xs text-base-content/60">{$t('visits.companions_hint')}</p>
</fieldset>
