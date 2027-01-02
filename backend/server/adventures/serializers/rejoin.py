"""Merging your copies back into a trip you rejoined (``services/rejoin.py``)."""

from rest_framework import serializers

SKIP_REASONS = ['not_found', 'unmatched_visits', 'hidden_visits', 'other_travelers', 'changed_notes', 'changed_rating', 'changed_cost', 'own_files', 'in_collections']


class MyDuplicateSerializer(serializers.Serializer):
    copy_id = serializers.UUIDField(help_text='Your copy, made when you lost access to the place.')
    original_id = serializers.UUIDField(help_text='The place in this collection it was copied from.')
    name = serializers.CharField()
    my_visits = serializers.IntegerField(help_text="How many visits the copy has.")
    original_visits_matching = serializers.IntegerField(
        help_text="How many of the original's visits that you can see are on the same dates as one of the copy's."
    )
    unmatched_visits = serializers.IntegerField(
        help_text="How many of the copy's visits have no visit on the same dates to go back to. "
        'A copy with any is not merged.'
    )
    hidden_visits = serializers.IntegerField(
        help_text="How many of the copy's visits have a visit on the same dates that you can no longer see, "
        'so they cannot go back to it. A copy with any is not merged.'
    )


class MergeDuplicatesSerializer(serializers.Serializer):
    copy_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=100,
        help_text='Copies from `GET …/my-duplicates/` to merge back.',
    )


class MergeDuplicatesQuerySerializer(serializers.Serializer):
    dry_run = serializers.BooleanField(default=False, help_text='Say what would happen, changing nothing.')


class _MergedSerializer(serializers.Serializer):
    copy_id = serializers.UUIDField()
    original_id = serializers.UUIDField()
    visits_joined = serializers.IntegerField(help_text="The original's visits you were added to (not already on).")


class _SkippedSerializer(serializers.Serializer):
    copy_id = serializers.UUIDField()
    reason = serializers.ChoiceField(
        choices=SKIP_REASONS,
        help_text='`not_found`: not one of your copies of a place in this collection. `unmatched_visits`: one of '
        'its visits has no visit on the same dates. `hidden_visits`: the original has a visit on the same dates '
        "that you can no longer see (ask its owner to add you as a traveler). `other_travelers`: someone else is on "
        'one of its visits. '
        "`changed_notes`: one of its visits has notes the original's does not. `changed_rating`: one of its "
        "visits has a rating the original's does not. `changed_cost`: one of its visits has a cost the "
        "original's does not. `own_files`: it has photos, "
        "files or trails that are not the original's. `in_collections`: it is in a collection.",
    )


class MergeDuplicatesResultSerializer(serializers.Serializer):
    merged = _MergedSerializer(many=True)
    skipped = _SkippedSerializer(many=True, help_text='Copies left exactly as they were.')
