<!-- The trails of a location: links to other services, or from Wanderer. -->
<script lang="ts">
	import { safeHref } from '#lib/html-sanitize.js';
	import { onMount } from 'svelte';
	import { t } from 'svelte-i18n';
	import { page } from '$app/state';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { deferredDelete, hideFromList } from '#lib/deferred-delete.js';
	import { htmlToText } from '#lib/markdown.js';
	import { addToast } from '#lib/toasts.js';
	import type { Trail } from '#lib/types.js';
	import EditorSection from '../shared/EditorSection.svelte';
	import EmptyState from '../shared/EmptyState.svelte';
	import TrailComposer from '../trails/TrailComposer.svelte';
	import TrailDeleteConfirm from '../trails/TrailDeleteConfirm.svelte';
	import TrashIcon from '~icons/mdi/delete-outline';
	import EditIcon from '~icons/mdi/pencil';
	import CheckIcon from '~icons/mdi/check';
	import CloseIcon from '~icons/mdi/close';
	import Star from '~icons/mdi/star';
	import TrailIcon from '~icons/mdi/hiking';
	import LinkIcon from '~icons/mdi/link';
	import PlusIcon from '~icons/mdi/plus';
	import MapPin from '~icons/mdi/map-marker';
	import Clock from '~icons/mdi/clock';
	import TrendingUp from '~icons/mdi/trending-up';
	import Calendar from '~icons/mdi/calendar';
	import Users from '~icons/mdi/account-supervisor';
	import Camera from '~icons/mdi/camera';

	interface Props {
		trails: Trail[];
		locationId: string;
		measurementSystem?: 'metric' | 'imperial';
		userIsOwner?: boolean;
	}

	let {
		trails = $bindable(),
		locationId,
		measurementSystem = 'metric',
		userIsOwner = false
	}: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));

	let adding: 'link' | 'wanderer' | null = $state(null);
	let trailToEdit: Trail | null = $state(null);
	let editingTrailName = $state('');
	let editingTrailLink = $state('');
	let editingTrailWandererId = $state('');

	function startEditingTrail(trail: Trail) {
		trailToEdit = trail;
		editingTrailName = trail.name;
		editingTrailLink = trail.link || '';
		editingTrailWandererId = trail.wanderer_id || '';
	}

	function getDistance(meters: number) {
		// Convert meters to miles based measurement system
		if (measurementSystem === 'imperial') {
			return `${(meters * 0.000621371).toFixed(2)} mi`;
		} else {
			return `${(meters / 1000).toFixed(2)} km`;
		}
	}

	function getElevation(meters: number) {
		// Convert meters to feet based measurement system
		if (measurementSystem === 'imperial') {
			return `${(meters * 3.28084).toFixed(1)} ft`;
		} else {
			return `${meters.toFixed(1)} m`;
		}
	}

	// Wanderer reports trail duration in seconds
	function getDuration(seconds: number) {
		const totalMinutes = Math.round(seconds / 60);
		const hours = Math.floor(totalMinutes / 60);
		const mins = totalMinutes % 60;
		if (hours > 0) {
			return `${hours}h ${mins}m`;
		}
		return `${mins}m`;
	}

	function formatDate(dateString: string | number | Date) {
		const iso = typeof dateString === 'string' ? dateString : new Date(dateString).toISOString();
		return formatDisplayDate(iso, dateFormat);
	}

	function cancelEditingTrail() {
		trailToEdit = null;
		editingTrailName = '';
		editingTrailLink = '';
	}

	function validateEditTrailForm(): boolean {
		if (!editingTrailName.trim()) {
			return false;
		}

		const hasLink = editingTrailLink.trim() !== '';
		const hasWandererId = editingTrailWandererId.trim() !== '';

		if (hasLink && hasWandererId) {
			return false;
		}

		if (!hasLink && !hasWandererId) {
			return false;
		}

		return true;
	}

	async function saveTrailEdit() {
		if (!trailToEdit || !validateEditTrailForm()) return;

		const trailData = {
			name: editingTrailName.trim(),
			link: editingTrailLink.trim() || null,
			wanderer_id: editingTrailWandererId.trim() || null
		};

		try {
			const res = await fetch(`/api/trails/${trailToEdit.id}`, {
				method: 'PATCH',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify(trailData)
			});

			if (res.ok) {
				const updatedTrail = await res.json();
				trails = trails.map((trail) => (trail.id === trailToEdit!.id ? updatedTrail : trail));
				addToast('success', $t('adventures.trail_updated_successfully'));
				cancelEditingTrail();
			} else {
				throw new Error('Failed to update trail');
			}
		} catch (error) {
			console.error('Error updating trail:', error);
			addToast('error', $t('adventures.trail_update_failed'));
		}
	}

	// Deleting a trail: confirm, hide it with an Undo toast, and send the DELETE when the toast goes.
	let trailToDelete: Trail | null = $state(null);
	const trailDeletes = deferredDelete<Trail>({
		url: (trail) => `/api/trails/${trail.id}/`,
		hide: (trail) =>
			hideFromList(
				trail,
				() => trails,
				(next) => (trails = next)
			),
		message: () => $t('adventures.trail_removed_successfully'),
		undoLabel: () => $t('collection.undo'),
		failedMessage: () => $t('adventures.trail_removal_failed')
	});
	onMount(() => trailDeletes.listen());
</script>

<EditorSection title={$t('adventures.trails_management')} icon={TrailIcon}>
	{#snippet actions()}
		<button
			type="button"
			class="btn btn-outline btn-sm"
			onclick={() => (adding = adding === 'link' ? null : 'link')}
		>
			<PlusIcon class="h-4 w-4" />
			{$t('adventures.add_trail')}
		</button>
		{#if userIsOwner}
			<button type="button" class="btn btn-outline btn-sm" onclick={() => (adding = 'wanderer')}>
				<PlusIcon class="h-4 w-4" />
				{$t('adventures.add_wanderer_trail')}
			</button>
		{/if}
	{/snippet}

	{#if adding}
		<TrailComposer
			{userIsOwner}
			{locationId}
			mode={adding}
			onCreated={(trail) => {
				trails = [...trails, trail];
				adding = null;
			}}
			onCancel={() => (adding = null)}
		/>
	{/if}

	{#if trails.length > 0}
		<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
			{#each trails as trail (trail.id)}
				<div class="relative group">
					{#if trailToEdit?.id === trail.id}
						<!-- Edit Mode -->
						<div class="bg-warning/10 p-4 rounded-lg border border-warning/30">
							<div class="flex items-center gap-2 mb-3">
								<EditIcon class="w-4 h-4 text-warning" />
								<span class="text-sm font-medium">{$t('adventures.edit_trail')}</span>
							</div>
							<div class="grid gap-3">
								<input
									type="text"
									bind:value={editingTrailName}
									class="input input-sm"
									placeholder={$t('adventures.trail_name')}
								/>
								<input
									type="url"
									bind:value={editingTrailLink}
									class="input input-sm"
									placeholder={$t('adventures.external_link')}
									disabled={editingTrailWandererId.trim() !== ''}
								/>
							</div>
							<div class="flex gap-2 mt-3">
								<button
									class="btn btn-primary btn-xs flex-1"
									disabled={!validateEditTrailForm()}
									onclick={saveTrailEdit}
								>
									<CheckIcon class="w-3 h-3" />
									{$t('notes.save')}
								</button>
								<button class="btn btn-ghost btn-xs flex-1" onclick={cancelEditingTrail}>
									<CloseIcon class="w-3 h-3" />
									{$t('adventures.cancel')}
								</button>
							</div>
						</div>
					{:else}
						<!-- Normal Display -->
						<div
							class="bg-base-200/40 p-4 rounded-lg border border-base-300 hover:border-base-300 transition-colors"
						>
							<!-- Header -->
							<div class="flex items-center gap-3 mb-3">
								<div class="p-2 bg-primary/10 rounded-sm">
									{#if trail.wanderer_id}
										<Star class="w-4 h-4 text-primary" />
									{:else}
										<LinkIcon class="w-4 h-4 text-primary" />
									{/if}
								</div>
								<div class="flex-1 min-w-0">
									<div class="font-medium truncate">{trail.name}</div>
									<div class="text-xs text-base-content/70 mt-1">
										{trail.provider || 'External'}
									</div>
								</div>
							</div>

							<!-- Wanderer Trail Enhanced Data -->
							{#if trail.wanderer_data}
								<div class="mb-4 space-y-3">
									<!-- Trail Stats -->
									<div class="grid grid-cols-2 gap-3">
										<div class="flex items-center gap-2 text-sm">
											<MapPin class="w-3 h-3 text-base-content/60" />
											<span class="text-base-content/70">
												{getDistance(trail.wanderer_data.distance)}
											</span>
										</div>
										{#if trail.wanderer_data.duration > 0}
											<div class="flex items-center gap-2 text-sm">
												<Clock class="w-3 h-3 text-base-content/60" />
												<span class="text-base-content/70">
													{getDuration(trail.wanderer_data.duration)}
												</span>
											</div>
										{/if}
										{#if trail.wanderer_data.elevation_gain > 0}
											<div class="flex items-center gap-2 text-sm">
												<TrendingUp class="w-3 h-3 text-base-content/60" />
												<span class="text-base-content/70">
													{getElevation(trail.wanderer_data.elevation_gain)}
													{$t('adventures.gain')}
												</span>
											</div>
										{/if}
										<div class="flex items-center gap-2 text-sm">
											<Calendar class="w-3 h-3 text-base-content/60" />
											<span class="text-base-content/70">
												{formatDate(trail.wanderer_data.date)}
											</span>
										</div>
									</div>

									<!-- Difficulty Badge -->
									{#if trail.wanderer_data.difficulty}
										<div class="flex items-center gap-2">
											<span
												class="badge badge-sm"
												class:badge-success={trail.wanderer_data.difficulty === 'easy'}
												class:badge-warning={trail.wanderer_data.difficulty === 'moderate'}
												class:badge-error={trail.wanderer_data.difficulty === 'hard'}
											>
												{trail.wanderer_data.difficulty}
											</span>
											{#if trail.wanderer_data.like_count > 0}
												<div class="flex items-center gap-1 text-xs text-base-content/70">
													<Users class="w-3 h-3" />
													{trail.wanderer_data.like_count} likes
												</div>
											{/if}
										</div>
									{/if}

									<!-- Description -->
									{#if trail.wanderer_data.description}
										<div class="whitespace-pre-line text-sm text-base-content/70 leading-relaxed">
											{htmlToText(trail.wanderer_data.description)}
										</div>
									{/if}

									<!-- Location -->
									{#if trail.wanderer_data.location}
										<div class="text-xs text-base-content/70 flex items-center gap-1">
											<MapPin class="w-3 h-3" />
											{trail.wanderer_data.location}
										</div>
									{/if}

									<!-- Photos indicator -->
									{#if trail.wanderer_data.photos && trail.wanderer_data.photos.length > 0}
										<div class="flex items-center gap-1 text-xs text-base-content/70">
											<Camera class="w-3 h-3" />
											{trail.wanderer_data.photos.length} photo{trail.wanderer_data.photos.length >
											1
												? 's'
												: ''}
										</div>
									{/if}
								</div>
							{/if}

							<!-- External Link -->
							{#if trail.link}
								<a
									href={safeHref(trail.link)}
									target="_blank"
									rel="noopener noreferrer"
									class="text-xs mb-3 break-all block underline"
								>
									{trail.link}
								</a>
							{:else if !trail.wanderer_id}
								<div class="text-xs text-base-content/70 mb-3 italic">
									{$t('adventures.no_external_link')}
								</div>
							{/if}

							<!-- Trail Controls -->
							<div class="flex gap-2 justify-end">
								{#if !trail.wanderer_id}
									<button
										type="button"
										class="btn btn-ghost btn-sm btn-square tooltip tooltip-top"
										data-tip={$t('adventures.edit_trail')}
										aria-label={$t('adventures.edit_trail')}
										onclick={() => startEditingTrail(trail)}
									>
										<EditIcon class="w-3 h-3" />
									</button>
								{/if}
								<button
									type="button"
									class="btn btn-ghost btn-sm btn-square text-error tooltip tooltip-top"
									data-tip={$t('adventures.remove')}
									aria-label={$t('adventures.remove')}
									onclick={() => (trailToDelete = trail)}
								>
									<TrashIcon class="w-3 h-3" />
								</button>
							</div>
						</div>
					{/if}
				</div>
			{/each}
		</div>
	{:else if !adding}
		<EmptyState compact icon={TrailIcon} title={$t('adventures.no_trails_added')} />
	{/if}
</EditorSection>

{#if trailToDelete}
	<TrailDeleteConfirm
		trail={trailToDelete}
		onconfirm={trailDeletes.remove}
		onclose={() => (trailToDelete = null)}
	/>
{/if}
