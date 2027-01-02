from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.sessions.models import Session
from django.utils.html import format_html_join
from allauth.account.decorators import secure_admin_login

from core.admin import admin_image_preview
from users.legal import legal_links_required
from users.models import APIKey, CustomUser
from users.services.emails import ensure_email_address

admin.site.login = secure_admin_login(admin.site.login)


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    model = CustomUser
    list_display = (
        'username',
        'email',
        'is_staff',
        'is_active',
        'profile_visibility',
        'measurement_system',
        'default_currency',
        'date_format',
        'map_style',
        'profile_preview',
        'date_joined',
    )
    list_filter = (
        'is_staff',
        'is_active',
        'is_superuser',
        'profile_visibility',
        'measurement_system',
        'default_currency',
        'date_format',
        'map_style',
    )
    search_fields = ('username', 'email', 'first_name', 'last_name', 'uuid')
    ordering = ('username',)
    readonly_fields = (
        'uuid', 'profile_preview_large', 'last_login', 'date_joined', 'legal_consent_display', 'legacy_email_login',
    )
    filter_horizontal = ('groups', 'user_permissions')

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        # The admin form only sets user.email; Settings -> Emails reads allauth's records.
        ensure_email_address(obj)

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        if legal_links_required() or (obj and obj.legal_consent):
            fieldsets.append(
                (
                    'Legal consent',
                    {
                        'fields': ('legal_consent_display',),
                        'classes': ('collapse',),
                    },
                )
            )
        return fieldsets

    fieldsets = UserAdmin.fieldsets + (
        (
            'AdventureLog profile',
            {
                'fields': (
                    'profile_pic',
                    'profile_preview_large',
                    'uuid',
                    'profile_visibility',
                    'disable_password',
                    'legacy_email_login',
                    'measurement_system',
                    'default_currency',
                    'date_format',
                    'map_style',
                ),
            },
        ),
    )

    add_fieldsets = UserAdmin.add_fieldsets

    @admin.display(description='Avatar')
    def profile_preview(self, obj):
        return admin_image_preview(obj.profile_pic, 40, 40)

    @admin.display(description='Profile picture')
    def profile_preview_large(self, obj):
        return admin_image_preview(obj.profile_pic, 120, 120)

    @admin.display(description='Signup consent')
    def legal_consent_display(self, obj):
        if not obj.legal_consent:
            return '—'
        data = obj.legal_consent
        lines = []
        if data.get('accepted_at'):
            lines.append(f"Accepted: {data['accepted_at']}")
        if data.get('terms_of_service_url'):
            lines.append(f"Terms: {data['terms_of_service_url']}")
        if data.get('privacy_policy_url'):
            lines.append(f"Privacy: {data['privacy_policy_url']}")
        return format_html_join('<br>', '{}', ((line,) for line in lines))


@admin.register(APIKey)
class APIKeyAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'user',
        'key_prefix',
        'created_at',
        'last_used_at',
    )
    list_filter = ('user',)
    search_fields = ('name', 'key_prefix', 'user__username')
    autocomplete_fields = ('user',)
    readonly_fields = ('id', 'key_prefix', 'key_hash', 'key_hash_v2', 'created_at', 'last_used_at')
    ordering = ('-created_at',)

    fieldsets = (
        (None, {'fields': ('user', 'name')}),
        (
            'Key metadata',
            {
                'fields': ('id', 'key_prefix', 'key_hash', 'key_hash_v2', 'created_at', 'last_used_at'),
                'description': 'Plaintext API keys are only shown once at creation and are never stored.',
            },
        ),
    )

    def has_add_permission(self, request):
        return False


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    """
    For superusers only: a session key signs in as its owner, and it is in every link of these pages.
    They can end a session here, never make or change one.
    """

    list_display = ('expire_date', 'session_preview')
    fields = readonly_fields = ('expire_date', 'session_data_decoded')
    ordering = ('-expire_date',)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description='Session data')
    def session_preview(self, obj):
        data = obj.get_decoded()
        preview = str(data)
        return preview[:80] + ('…' if len(preview) > 80 else '')

    @admin.display(description='Decoded session')
    def session_data_decoded(self, obj):
        return obj.get_decoded()
