from django.contrib import admin
from .models import User, Follow, MediaFile


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'is_verified', 'is_admin')
    list_editable = ('is_verified', 'is_admin')
    search_fields = ('name', 'email')


admin.site.register(Follow)
admin.site.register(MediaFile)
