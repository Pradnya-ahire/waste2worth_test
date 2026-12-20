"""Access control: stops one role from opening another role's pages."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def role_required(*allowed_roles):
    """
    Use above a view:   @role_required(User.Role.CUSTOMER)

    1. Not logged in            -> sent to the login page
    2. Account deactivated      -> logged out, sent to login (covers "deactivated while logged in")
    3. Logged in with wrong role-> 403 Forbidden page
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.can_login:
                logout(request)
                messages.error(request, 'Your account is not active. Please contact the admin.')
                return redirect('accounts:login')
            if user.role not in allowed_roles:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return login_required(wrapper)
    return decorator
