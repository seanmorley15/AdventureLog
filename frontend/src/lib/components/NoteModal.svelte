<script lang="ts">
	import { safeHref } from '#lib/html-sanitize.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import type { Collection, Note, User } from '#lib/types.js';
	import { createEventDispatcher } from 'svelte';
	const dispatch = createEventDispatcher();
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import MarkdownEditor from './MarkdownEditor.svelte';
	import { normalizeLink } from '#lib/location-save.js';
	import { renderMarkdown } from '#lib/markdown.js';
	import DayField from './shared/DayField.svelte';
	import EditorActions from './shared/EditorActions.svelte';
	import EditorSection from './shared/EditorSection.svelte';
	import NameField from './shared/NameField.svelte';
	import { formSnapshot } from '#lib/form-draft.js';
	import { apiErrorMessage } from '#lib/api/index.js';
	import { addToast } from '#lib/toasts.js';
	import CalendarIcon from '~icons/mdi/calendar';
	import LinkIcon from '~icons/mdi/link';
	import NoteIcon from '~icons/mdi/note-text';
	import CloseIcon from '~icons/mdi/close';

	interface Props {
		note?: Note | null;
		collection: Collection;
		user?: User | null;
		initialVisitDate?: string | null;
	}

	let { note = null, collection, user = null, initialVisitDate = null }: Props = $props();

	// The name is marked once saving without it was tried.
	let showMissing = $state(false);
	let nameField: NameField | null = $state(null);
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
		date: null as string | null,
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
			links: [...(note?.links ?? [])],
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

	let initialName = $derived(note?.name || '');

	const uid = $props.id();
	let isSaving = $state(false);

	function close() {
		dispatch('close');
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (isSaving || isReadOnly) return;
		if (!newNote.name.trim()) {
			showMissing = true;
			nameField?.focus();
			return;
		}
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
	<form
		id="{uid}-form"
		class="grid items-start gap-4 lg:grid-cols-[1fr_20rem]"
		method="post"
		novalidate
		onsubmit={save}
	>
		<EditorSection title={$t('adventures.note')} icon={NoteIcon}>
			<NameField
				bind:this={nameField}
				bind:value={newNote.name}
				placeholder={$t('notes.enter_note_title')}
				{showMissing}
				readonly={isReadOnly}
			/>
			{#if !isReadOnly}
				<MarkdownEditor
					label={$t('notes.content')}
					bind:text={newNote.content}
					editor_height="h-80"
				/>
			{:else if note}
				<article class="prose max-w-full">{@html renderMarkdown(note.content || '')}</article>
			{/if}
		</EditorSection>

		<div class="space-y-4">
			<EditorSection title={$t('adventures.details')} icon={CalendarIcon}>
				<DayField bind:value={newNote.date} {collection} readonly={isReadOnly} />
				{#if !isReadOnly}
					<label class="flex cursor-pointer items-start gap-2 text-sm">
						<input
							type="checkbox"
							class="toggle toggle-primary toggle-sm mt-0.5"
							bind:checked={newNote.is_private}
						/>
						<span>
							{$t('share.private_from_story')}
							<span class="block text-base-content/70">{$t('notes.private_from_story_hint')}</span>
						</span>
					</label>
				{/if}
			</EditorSection>

			{#if !isReadOnly || newNote.links.length > 0}
				<EditorSection title={$t('adventures.links')} icon={LinkIcon}>
					{#if !isReadOnly}
						<div>
							<div class="join w-full">
								<input
									type="text"
									inputmode="url"
									aria-label={$t('adventures.links')}
									class={['input join-item min-w-0 flex-1', warning && 'input-error']}
									placeholder="https://example.com"
									bind:value={newLink}
									aria-invalid={warning ? 'true' : undefined}
									aria-describedby={warning ? `${uid}-link-error` : undefined}
									oninput={() => (warning = null)}
									onkeydown={(e) => {
										if (e.key === 'Enter') {
											e.preventDefault();
											addLink();
										}
									}}
								/>
								<button type="button" class="btn btn-outline join-item" onclick={addLink}>
									{$t('adventures.add')}
								</button>
							</div>
							{#if warning}
								<p id="{uid}-link-error" class="mt-1 text-sm text-error" role="alert">{warning}</p>
							{/if}
						</div>
					{/if}
					{#if newNote.links.length > 0}
						<ul class="divide-y divide-base-300">
							{#each newNote.links as link (link)}
								<li class="flex items-center gap-2 py-1.5">
									<a
										href={safeHref(link)}
										class="link link-primary min-w-0 flex-1 truncate text-sm"
										target="_blank"
										rel="noopener noreferrer">{link.split('//')[1] ?? link}</a
									>
									{#if !isReadOnly}
										<button
											type="button"
											class="btn btn-square btn-ghost btn-sm"
											aria-label={$t('adventures.remove')}
											title={$t('adventures.remove')}
											onclick={() => (newNote.links = newNote.links.filter((l) => l !== link))}
										>
											<CloseIcon class="h-4 w-4" />
										</button>
									{/if}
								</li>
							{/each}
						</ul>
					{/if}
				</EditorSection>
			{/if}
		</div>
	</form>
	{#snippet footer({ close })}
		{#if isReadOnly}
			<button type="button" class="btn btn-outline" onclick={close}>{$t('about.close')}</button>
		{:else}
			<EditorActions
				isNew={false}
				canGoBack={false}
				saving={isSaving}
				onBack={close}
				form="{uid}-form"
			/>
		{/if}
	{/snippet}
</AppDialog>
