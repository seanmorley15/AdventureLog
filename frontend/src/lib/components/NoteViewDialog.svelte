<script lang="ts">
	import { safeHref } from '#lib/html-sanitize.js';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { t } from 'svelte-i18n';
	import type { Note, User } from '#lib/types.js';
	import { renderMarkdown } from '#lib/markdown.js';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import NoteTextOutline from '~icons/mdi/note-text-outline';
	import LinkVariant from '~icons/mdi/link-variant';
	import FileDocumentEdit from '~icons/mdi/file-document-edit';

	interface Props {
		note: Note;
		user?: User | null;
		/** Shows the Edit button when set. */
		onEdit?: (() => void) | null;
		onClose: () => void;
	}

	let { note, user = null, onEdit = null, onClose }: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(user));
	const hasDate = $derived(Boolean(note.date && note.date !== ''));
	const links = $derived(note.links ?? []);
</script>

<AppDialog
	icon={NoteTextOutline}
	title={note.name}
	subtitle={[
		$t('adventures.note'),
		hasDate && formatDisplayDate(note.date as string, dateFormat, { timeZone: 'UTC' })
	]
		.filter(Boolean)
		.join(' · ')}
	{onClose}
>
	{#if note.content && note.content.length > 0}
		<article
			class="prose prose-sm max-w-none text-base-content prose-headings:mb-2 prose-headings:mt-5 prose-headings:text-base-content first:prose-headings:mt-0 prose-h1:text-xl prose-h2:text-lg prose-h3:text-base prose-p:my-2 prose-li:my-0.5 prose-a:text-primary prose-strong:text-base-content prose-code:text-base-content"
		>
			{@html renderMarkdown(note.content)}
		</article>
	{:else}
		<p class="py-6 text-center text-sm text-base-content/70">{$t('notes.no_content')}</p>
	{/if}

	{#if links.length > 0}
		<div class="mt-5 space-y-2 border-t border-base-300 pt-4">
			<p class="text-sm font-semibold">{$t('adventures.links')}</p>
			<div class="flex flex-wrap gap-2">
				{#each links as link}
					<a
						class="badge badge-outline gap-1 hover:badge-primary"
						href={safeHref(link)}
						target="_blank"
						rel="noopener noreferrer"
					>
						<LinkVariant class="h-3 w-3 shrink-0" />
						<span class="max-w-64 truncate">{link.split('//')[1] ?? link}</span>
					</a>
				{/each}
			</div>
		</div>
	{/if}

	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" onclick={close}>{$t('about.close')}</button>
		{#if onEdit}
			<button type="button" class="btn btn-primary" onclick={onEdit}>
				<FileDocumentEdit class="h-4 w-4" />
				{$t('lodging.edit')}
			</button>
		{/if}
	{/snippet}
</AppDialog>
