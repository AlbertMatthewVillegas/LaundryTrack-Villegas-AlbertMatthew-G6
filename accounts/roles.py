"""Role checks shared by every view. `User.role` decides what a person can do."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import User


def is_shop_admin(user):
    return user.is_authenticated and (user.is_superuser or user.role == User.Role.ADMIN)


def is_shop_staff(user):
    """Staff actions are also open to the Admin, who has full access."""
    return is_shop_admin(user) or (user.is_authenticated and user.role == User.Role.STAFF)


def get_dashboard_url(user):
    """Name of the landing page for this user's role."""
    if is_shop_admin(user):
        return 'admin_dashboard'
    if is_shop_staff(user):
        return 'staff_dashboard'
    return 'customer_dashboard'


def _require(check):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not check(request.user):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return login_required(wrapped)

    return decorator


staff_required = _require(is_shop_staff)
admin_required = _require(is_shop_admin)


def roles(request):
    """Template context: lets pages hide links the user cannot open."""
    return {
        'is_shop_admin': is_shop_admin(request.user),
        'is_shop_staff': is_shop_staff(request.user),
    } if hasattr(request, 'user') else {}
