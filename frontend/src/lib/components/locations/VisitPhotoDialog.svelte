<script lang="ts">
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { ContentImage, Visit } from '#lib/types.js';
	import { parseImmichIntegration } from '#lib/integrations.js';
	import { visitLocalDates } from '#lib/visit-dates.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import ImageMultiple from '~icons/mdi/image-multiple';
	import ImageManagement from '#lib/components/ImageManagement.svelte';

	interface Props {
		visit: Pick<Visit, 'id' | 'start_date' | 'end_date' | 'timezone' | 'images'>;
		/** Shown under the title and searched for on Wikipedia, e.g. the location's name. */
		name?: string;
		onchange: (images: ContentImage[]) => void;
		onClose: () => void;
	}

	let { visit, name = '', onchange, onClose }: Props = $props();

	// The dialog's own copy: it is opened for one visit and closed again.
	// svelte-ignore state_referenced_locally
	let photos = $state<ContentImage[]>(visit.images ?? []);
	let immichIntegration = $state(false);
	let copyImmichLocally = $state(false);
	const day = $derived(visitLocalDates(visit).start ?? '');

	onMount(async () => {
		try {
			const res = await fetch('/api/integrations');
			if (!res.ok) return;
			const immich = parseImmichIntegration((await res.json()).immich);
			immichIntegration = immich.enabled;
			copyImmichLocally = immich.copyLocally;
		} catch (error) {
			console.error(error);
		}
	});
</script>

<!-- Whoever can edit the visit adds and removes its photos; they are never a cover. -->
<AppDialog
	size="lg"
	icon={ImageMultiple}
	title={$t('adventures.images')}
	subtitle={[name, day].filter(Boolean).join(' · ')}
	{onClose}
>
	<ImageManagement
		bind:images={photos}
		objectId={visit.id}
		contentType="visit"
		defaultSearchTerm={name}
		defaultDate={day}
		timezone={visit.timezone}
		{immichIntegration}
		{copyImmichLocally}
		allowPrimary={false}
		on:imagesUpdated={(event) => onchange(event.detail)}
	/>
	{#snippet footer({ close })}
		<button type="button" class="btn btn-primary" onclick={close}>{$t('adventures.done')}</button>
	{/snippet}
</AppDialog>
