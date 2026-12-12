class ViewOnlyMixin:
    """Totals, status, and history stay correct only when changed through the LaundryTrack pages."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
