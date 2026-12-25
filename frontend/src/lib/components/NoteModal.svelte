<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import type { Collection, Note, User } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	const dispatch = createEventDispatcher();
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import MarkdownEditor from './MarkdownEditor.svelte';
	import { normalizeLink } from '#lib/location-save.js';
	import { renderMarkdown } from '#lib/markdown.js';
	import DateInput from './shared/DateInput.svelte';
	import { formSnapshot } from '#lib/form-draft.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { addToast } from '#lib/toasts.js';
	import InfoIcon from '~icons/mdi/information';
	import CalendarIcon from '~icons/mdi/calendar';
	import LinkIcon from '~icons/mdi/link';
	import NoteIcon from '~icons/mdi/note-text';
	import CloseIcon from '~icons/mdi/close';
	import FileIcon from '~icons/mdi/file-document-outline';

	interface Props {
		note?: Note | null;
		collection: Collection;
		user?: User | null;
		initialVisitDate?: string | null;
	}

	let { note = null, collection, user = null, initialVisitDate = null }: Props = $props();

	let constrainDates: boolean = $state(true);
	// What the form held on opening.
	let untouched = '';

	let isReadOnly = $derived(
		!(note && user?.uuid == note?.user) &&
			!(
				user &&
				collection &&
				collection.shared_with &&
				collection.shared_with.includes(user.uuid)
			) &&
			!!note
	);

	let warning: string | null = $state('');

	let newLink: string = $state('');

	/** Moves the typed link into the note's links; false when it is not a web address. */
	function addLink(): boolean {
		let link: string | null;
		try {
			link = normalizeLink(newLink);
		} catch {
			warning = $t('adventures.invalid_link');
			return false;
		}
		warning = null;
		if (link && !newNote.links.includes(link)) newNote.links = [...newNote.links, link];
		newLink = '';
		return true;
	}

	const getSeedDate = (): string | null => {
		// Prefer the existing note date, otherwise fall back to the itinerary day we launched from
		if (note?.date) return note.date;
		if (initialVisitDate) return initialVisitDate;
		return null;
	};

	let newNote = $state({
		name: '',
		content: '',
		date: null as string | null | undefined,
		links: [] as string[],
		collection: '',
		is_public: false,
		is_private: false
	});
	let previousNoteId: string | null | undefined = undefined;

	$effect.pre(() => {
		const sourceId = note?.id ?? null;
		if (sourceId === previousNoteId) return;

		previousNoteId = sourceId;
		newNote = {
			name: note?.name || '',
			content: note?.content || '',
			date: getSeedDate() || null,
			links: note?.links || [],
			collection: collection.id,
			// A collection's visibility no longer sets its notes' own flag.
			is_public: note?.is_public ?? false,
			is_private: note?.is_private ?? false
		};
		untouched = untrack(() => formSnapshot({ ...newNote, newLink }));
	});

	function isDirty(): boolean {
		return !isReadOnly && formSnapshot({ ...newNote, newLink }) !== untouched;
	}

	const hasVisitDateSuggestion = $derived(!!initialVisitDate && !note?.date);

	function useVisitDate() {
		if (isReadOnly) return;
		if (initialVisitDate) {
			newNote = { ...newNote, date: initialVisitDate };
		}
	}

	let initialName = $derived(note?.name || '');

	const uid = $props.id();
	let isSaving = $state(false);

	function close() {
		dispatch('close');
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (isSaving || isReadOnly) return;
		// A link typed but not added yet belongs to the note too.
		if (newLink.trim() && !addLink()) return;
		// handles empty date
		if (newNote.date == '') {
			newNote.date = null;
		}

		isSaving = true;
		try {
			const res = await fetch(note?.id ? `/api/notes/${note.id}` : `/api/notes/`, {
				method: note?.id ? 'PATCH' : 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify(newNote)
			});
			const data = await res.json().catch(() => null);
			if (res.ok && data) {
				dispatch(note?.id ? 'save' : 'create', data);
			} else {
				addToast('error', apiErrorMessage(data, $t('notes.failed_to_save')));
			}
		} catch {
			addToast('error', $t('adventures.save_offline'));
		} finally {
			isSaving = false;
		}
	}
</script>

<AppDialog
	size="lg"
	icon={NoteIcon}
	title={$t(
		!note?.id ? 'notes.create_new_note' : isReadOnly ? 'notes.note_viewer' : 'notes.editing_note'
	)}
	subtitle={initialName}
	busy={isSaving}
	{isDirty}
	onClose={close}
>
	<form id="{uid}-form" class="space-y-6" method="post" onsubmit={save}>
		<section>
			<div class="grid grid-cols-1 lg:grid-cols-2 gap-x-6 gap-y-4">
				<div class="space-y-4">
					<div class="flex flex-col">
						<label class="field-label" for="name">
							{$t('adventures.name')}<span class="text-error ml-1">*</span>
						</label>
						<input
							type="text"
							id="name"
							name="name"
							readonly={isReadOnly}
							bind:value={newNote.name}
							class="input w-full"
							placeholder={$t('notes.enter_note_title')}
							required
						/>
					</div>

					<div class="flex flex-col">
						<label class="field-label flex items-center gap-2" for="date">
							<CalendarIcon class="w-4 h-4" />
							{$t('adventures.date')}
						</label>
						{#if !isReadOnly && hasVisitDateSuggestion}
							<div class="flex flex-wrap items-center gap-2 mb-2 text-xs text-base-content/70">
								<span class="badge badge-primary badge-soft">Itinerary day</span>
								<span>Prefilled to match your selected day.</span>
								<button type="button" class="btn btn-ghost btn-xs" onclick={useVisitDate}>
									Reapply date
								</button>
							</div>
						{/if}
						{#if collection && collection.start_date && collection.end_date && !isReadOnly}
							<label class="field-toggle mb-2">
								<input
									type="checkbox"
									class="toggle toggle-primary toggle-sm"
									id="constrain_dates"
									name="constrain_dates"
									bind:checked={constrainDates}
								/>
								<span class="text-sm text-base-content/70">{$t('adventures.date_constrain')}</span>
							</label>
						{/if}
						<DateInput
							id="date"
							name="date"
							readonly={isReadOnly}
							min={constrainDates ? collection.start_date || undefined : undefined}
							max={constrainDates ? collection.end_date || undefined : undefined}
							bind:value={newNote.date}
							clearable={!isReadOnly}
						/>
					</div>
				</div>

				<div class="space-y-4">
					<div class="flex flex-col">
						<label class="field-label flex items-center gap-2" for="new-link">
							<LinkIcon class="w-4 h-4" />
							{$t('adventures.links')}
						</label>
						{#if !isReadOnly}
							<div class="join w-full">
								<input
									type="text"
									inputmode="url"
									id="new-link"
									class="input join-item flex-1"
									placeholder="https://example.com"
									bind:value={newLink}
									onkeydown={(e) => {
										if (e.key === 'Enter') {
											e.preventDefault();
											addLink();
										}
									}}
								/>
								<button
									type="button"
									class="btn btn-primary join-item"
									aria-label={$t('adventures.add')}
									title={$t('adventures.add')}
									onclick={addLink}
								>
									{$t('adventures.add')}
								</button>
							</div>
						{/if}
					</div>

					{#if newNote.links.length > 0}
						<div class="space-y-2">
							{#each newNote.links as link, i (link)}
								<div
									class="flex items-center gap-2 p-3 bg-base-200/50 rounded-xl border border-base-300/50"
								>
									<LinkIcon class="w-4 h-4 text-primary shrink-0" />
									<a
										href={link}
										class="link link-primary text-sm truncate flex-1"
										target="_blank"
										rel="noopener noreferrer"
									>
										{link}
									</a>
									{#if !isReadOnly}
										<button
											type="button"
											class="btn btn-ghost btn-xs text-error"
											aria-label={$t('adventures.remove')}
											title={$t('adventures.remove')}
											onclick={() => {
												newNote.links = newNote.links.filter((_, index) => index !== i);
											}}
										>
											<CloseIcon class="w-4 h-4" />
										</button>
									{/if}
								</div>
							{/each}
						</div>
					{/if}
				</div>
			</div>
		</section>

		<section>
			<div class="flex items-center gap-3 mb-3">
				<div class="p-2 bg-primary/10 rounded-lg">
					<FileIcon class="w-5 h-5 text-primary" />
				</div>
				<h2 class="text-lg font-bold">{$t('notes.content')}</h2>
			</div>

			{#if !isReadOnly}
				<MarkdownEditor bind:text={newNote.content} editor_height="h-96" />
			{:else if note}
				<div class="bg-base-100 border border-base-300/50 rounded-xl p-6 max-h-96 overflow-y-auto">
					<article class="prose max-w-full">
						{@html renderMarkdown(note.content || '')}
					</article>
				</div>
			{/if}
		</section>

		{#if warning}
			<div role="alert" class="alert alert-error rounded-xl border border-error/20">
				<InfoIcon class="h-6 w-6 shrink-0" />
				<span class="font-medium">{warning}</span>
			</div>
		{/if}

		{#if !isReadOnly}
			<label class="field-toggle">
				<input
					type="checkbox"
					class="toggle toggle-primary toggle-sm"
					name="is_private"
					bind:checked={newNote.is_private}
				/>
				<span>
					<span class="font-semibold text-base-content">{$t('share.private_from_story')}</span>
					<span class="field-hint block">{$t('notes.private_from_story_hint')}</span>
				</span>
			</label>
		{/if}
	</form>
	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" onclick={close}>
			{$t(isReadOnly ? 'about.close' : 'adventures.cancel')}
		</button>
		{#if !isReadOnly}
			<button type="submit" form="{uid}-form" class="btn btn-primary" disabled={isSaving}>
				{#if isSaving}<span class="loading loading-spinner loading-sm"></span>{/if}
				{$t('notes.save')}
			</button>
		{/if}
	{/snippet}
</AppDialog>
