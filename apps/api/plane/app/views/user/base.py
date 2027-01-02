# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import uuid
import json
import logging
import secrets

# Django imports
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Q, When
from django.contrib.auth import logout
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from django.views.decorators.vary import vary_on_cookie
from django.core.validators import validate_email
from django.core.cache import cache

# Third party imports
from rest_framework import status
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

# Module imports
from plane.app.serializers import (
    AccountSerializer,
    IssueActivitySerializer,
    ProfileSerializer,
    UserMeSerializer,
    UserMeSettingsSerializer,
    UserSerializer,
)
from plane.app.views.base import BaseAPIView, BaseViewSet
from plane.app.views.workspace.user import _visible_issues_q
from plane.db.models import (
    Account,
    IssueActivity,
    Profile,
    ProjectMember,
    User,
    WorkspaceMember,
    WorkspaceMemberInvite,
    Session,
)
from plane.license.models import Instance, InstanceAdmin
from plane.utils.paginator import BasePaginator
from plane.utils.order_queryset import ACTIVITY_ORDER_BY_ALLOWLIST, sanitize_order_by
from plane.authentication.utils.email_change import change_account_email, email_change_code_keys
from plane.authentication.utils.host import user_ip
from plane.bgtasks.user_deactivation_email_task import user_deactivation_email
from plane.utils.host import base_host
from plane.bgtasks.user_email_update_task import send_email_update_magic_code, send_email_update_confirmation
from plane.authentication.rate_limit import AuthenticationThrottle, EmailVerificationThrottle
from plane.authentication.provider.credentials.magic_code import MagicCodeProvider


logger = logging.getLogger("plane")

# Email-change codes issued per target address, across all accounts, per window.
EMAIL_UPDATE_CODES_PER_TARGET = 5
EMAIL_UPDATE_CODES_WINDOW = 3600
# Email-change codes sent to an account's current address, per account, in the same window.
EMAIL_UPDATE_CURRENT_CODES_PER_USER = 5
# Code guesses per account, across all target addresses and codes; issuing a new code does not reset it.
# The confirmation from the current account (code or password) has its own count with the same limit.
EMAIL_UPDATE_GUESSES_PER_USER = 20
EMAIL_UPDATE_GUESSES_WINDOW = 86400


class UserEndpoint(BaseViewSet):
    serializer_class = UserSerializer
    model = User
    use_read_replica = True

    def get_object(self):
        return self.request.user

    def get_throttles(self):
        """
        Apply rate limiting to specific endpoints.
        """
        if self.action == "generate_email_verification_code":
            return [EmailVerificationThrottle(), AuthenticationThrottle()]
        if self.action == "update_email":
            return [AuthenticationThrottle()]
        return super().get_throttles()

    @method_decorator(cache_control(private=True, max_age=12))
    @method_decorator(vary_on_cookie)
    def retrieve(self, request):
        serialized_data = UserMeSerializer(request.user).data
        return Response(serialized_data, status=status.HTTP_200_OK)

    @method_decorator(cache_control(private=True, max_age=12))
    @method_decorator(vary_on_cookie)
    def retrieve_user_settings(self, request):
        serialized_data = UserMeSettingsSerializer(request.user).data
        return Response(serialized_data, status=status.HTTP_200_OK)

    def retrieve_instance_admin(self, request):
        instance = Instance.objects.first()
        is_admin = InstanceAdmin.objects.filter(instance=instance, user=request.user).exists()
        return Response({"is_instance_admin": is_admin}, status=status.HTTP_200_OK)

    def partial_update(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)

    def _validate_new_email(self, user, new_email):
        """
        Validate the new email address.

        Args:
            user: The User instance
            new_email: The new email address to validate

        Returns:
            Response object with error if validation fails, None if validation passes
        """
        if not new_email:
            return Response(
                {"error": "Email is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate email format
        try:
            validate_email(new_email)
        except Exception:
            return Response(
                {"error": "Invalid email format"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if email is the same as current email
        if new_email == user.email:
            return Response(
                {"error": "New email must be different from current email"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if email already exists in the User model
        if User.objects.filter(email=new_email).exclude(id=user.id).exists():
            return Response(
                {"error": "An account with this email already exists"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return None

    def generate_email_verification_code(self, request):
        """
        Generate and send a magic code to the new email address for verification, and another one to
        the current address. An account whose address was never verified confirms with its password
        instead; confirm_with in the response tells which one the change needs.
        Rate limited to 3 requests per hour per user (enforced by EmailVerificationThrottle).
        Additional per-email cooldown of 60 seconds prevents rapid repeated requests.
        """
        user = self.get_object()
        new_email = request.data.get("email", "").strip().lower()

        # Validate the new email
        validation_error = self._validate_new_email(user, new_email)
        if validation_error:
            return validation_error

        # Count the code for the current address first, per account: a refused account never uses up
        # the new address's count, which other accounts share.
        needs_password = self._confirms_with_password(user)
        if not needs_password:
            issued = self._count(f"email_update_current_issued:{user.id}", EMAIL_UPDATE_CODES_WINDOW)
            if issued > EMAIL_UPDATE_CURRENT_CODES_PER_USER:
                self.throttled(request, None)

        # Atomically count codes issued to this address; refuse past the cap.
        issued = self._count(f"email_update_issued:{new_email}", EMAIL_UPDATE_CODES_WINDOW)
        if issued > EMAIL_UPDATE_CODES_PER_TARGET:
            self.throttled(request, None)

        try:
            new_key, current_key = email_change_code_keys(user, new_email)

            # Send magic code to the new email
            send_email_update_magic_code.delay(new_email, self._issue_code(new_key))

            # Send another one to the current email, unless the password confirms the change
            if not needs_password:
                send_email_update_magic_code.delay(user.email, self._issue_code(current_key), new_email)

            return Response(
                {
                    "message": "Verification code sent to email",
                    "confirm_with": "password" if needs_password else "code",
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            logger.error("Failed to generate verification code: %s", str(e), exc_info=True)
            return Response(
                {"error": "Failed to generate verification code. Please try again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @staticmethod
    def _confirms_with_password(user):
        """
        Whether the account confirms an email change with its password instead of a code sent to its
        current address: only when that address was never verified, so it may not receive mail.
        """
        return not user.is_email_verified and not user.is_password_autoset

    @staticmethod
    def _count(key, window):
        """Atomically count one more use of the key and return the total for its window."""
        cache.add(key, 0, timeout=window)
        return cache.incr(key)

    @staticmethod
    def _issue_code(cache_key):
        """Store a new code with 10 minute expiration and return it."""
        ## Generate a random token
        token = str(secrets.randbelow(90000000) + 10000000)
        cache.set(cache_key, json.dumps({"token": token}), timeout=600)
        # Each newly issued code starts with a fresh verify-attempt budget.
        cache.delete(f"{cache_key}:verify_attempts")
        return token

    @staticmethod
    def _confirmation_error(field, reason, message, status_code=status.HTTP_400_BAD_REQUEST):
        """Refuse an email change, naming the request field that has to be corrected and why."""
        return Response({"error": message, "field": field, "reason": reason}, status=status_code)

    def _spend_guess(self, field, guesses_key):
        """Count a guess; returns an error response once the account's budget for the key is spent."""
        if self._count(guesses_key, EMAIL_UPDATE_GUESSES_WINDOW) > EMAIL_UPDATE_GUESSES_PER_USER:
            return self._confirmation_error(
                field,
                "too_many_attempts",
                "Too many verification attempts. Please try again later.",
                status.HTTP_429_TOO_MANY_REQUESTS,
            )
        return None

    def _check_code(self, field, cache_key, guesses_key, code):
        """
        Compare a code with the one stored under the key, counting the attempt.

        Returns:
            Response object with error if the code is refused, None if it is correct
        """
        try:
            # Count every attempt before reading the code so concurrent requests share one
            # budget and a code invalidated in the meantime is never compared. The code and
            # its counter are deleted together once the cap is reached.
            attempts_key = f"{cache_key}:verify_attempts"
            attempts = self._count(attempts_key, 600)
            cached_data = cache.get(cache_key)

            if not cached_data:
                # The cache key holds email addresses, so name the field and the account instead
                logger.warning("No live email change code: field=%s user=%s", field, self.request.user.id)
                return self._confirmation_error(field, "expired", "Verification code has expired or is invalid")

            # Only a comparison against a live code spends the budget. It belongs to the account, so
            # one account's guesses never count against another's.
            budget_error = self._spend_guess(field, guesses_key)
            if budget_error:
                return budget_error

            stored_token = json.loads(cached_data).get("token")

            if attempts > MagicCodeProvider.MAX_VERIFY_ATTEMPTS or not secrets.compare_digest(
                str(stored_token).encode(), str(code).encode()
            ):
                if attempts >= MagicCodeProvider.MAX_VERIFY_ATTEMPTS:
                    cache.delete_many([cache_key, attempts_key])
                return self._confirmation_error(field, "invalid", "Invalid verification code")

        except Exception:
            return Response(
                {"error": "Failed to verify code. Please try again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return None

    def _check_password(self, user, password, guesses_key):
        """
        Compare the account's current password, counting the attempt.

        Returns:
            Response object with error if the password is refused, None if it is correct
        """
        budget_error = self._spend_guess("current_password", guesses_key)
        if budget_error:
            return budget_error
        if not user.check_password(password):
            return self._confirmation_error("current_password", "invalid", "Current password is not correct")
        return None

    def update_email(self, request):
        """
        Verify the change from the new address and from the account as it is today, then update the
        user's email address.
        This endpoint updates the existing user record without creating a new user, ensuring the
        user ID remains unchanged.
        """
        user = self.get_object()
        new_email = request.data.get("email", "").strip().lower()
        code = request.data.get("code", "").strip()
        current_email_code = str(request.data.get("current_email_code") or "").strip()
        current_password = str(request.data.get("current_password") or "")

        # Validate the new email
        validation_error = self._validate_new_email(user, new_email)
        if validation_error:
            return validation_error

        if not code:
            return self._confirmation_error("code", "required", "Verification code is required")

        needs_password = self._confirms_with_password(user)
        if needs_password and not current_password:
            return self._confirmation_error("current_password", "required", "Current password is required")
        if not needs_password and not current_email_code:
            return self._confirmation_error(
                "current_email_code", "required", "The code sent to your current email is required"
            )

        # Verify the magic code sent to the new email, then the confirmation from the current account
        new_key, current_key = email_change_code_keys(user, new_email)
        current_guesses_key = f"email_update_current_guesses:{user.id}"
        error = self._check_code("code", new_key, f"email_update_guesses:{user.id}", code)
        if not error and needs_password:
            error = self._check_password(user, current_password, current_guesses_key)
        elif not error:
            error = self._check_code("current_email_code", current_key, current_guesses_key, current_email_code)
        if error:
            return error

        # Final check: ensure email is still available (might have been taken between code generation and update)
        if User.objects.filter(email=new_email).exclude(id=user.id).exists():
            return Response(
                {"error": "An account with this email already exists"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        old_email = user.email
        # Update the email - this updates the existing user record without creating a new user. The
        # new address was confirmed with the code mailed to it
        if not change_account_email(user, new_email, is_email_verified=True):
            return self._confirmation_error("code", "expired", "Verification code has expired or is invalid")

        # delete the codes once the change has committed
        cache.delete_many([new_key, current_key])
        logout(request)

        # Send confirmation email to the new email address
        send_email_update_confirmation.delay(new_email)
        # send the email to the old email address
        send_email_update_confirmation.delay(old_email)

        # Return updated user data
        serialized_data = UserMeSerializer(user).data
        return Response(serialized_data, status=status.HTTP_200_OK)

    def deactivate(self, request):
        # Check all workspace user is active
        user = self.get_object()

        # Instance admin check
        if InstanceAdmin.objects.filter(user=user).exists():
            return Response(
                {"error": "You cannot deactivate your account since you are an instance admin"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        projects_to_deactivate = []
        workspaces_to_deactivate = []

        projects = ProjectMember.objects.filter(member=request.user, is_active=True).annotate(
            other_admin_exists=Count(
                Case(
                    When(Q(role=20, is_active=True) & ~Q(member=request.user), then=1),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
            total_members=Count("id"),
        )

        for project in projects:
            if project.other_admin_exists > 0 or (project.total_members == 1):
                project.is_active = False
                projects_to_deactivate.append(project)
            else:
                return Response(
                    {"error": "You cannot deactivate account as you are the only admin in some projects."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        workspaces = WorkspaceMember.objects.filter(member=request.user, is_active=True).annotate(
            other_admin_exists=Count(
                Case(
                    When(Q(role=20, is_active=True) & ~Q(member=request.user), then=1),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
            total_members=Count("id"),
        )

        for workspace in workspaces:
            if workspace.other_admin_exists > 0 or (workspace.total_members == 1):
                workspace.is_active = False
                workspaces_to_deactivate.append(workspace)
            else:
                return Response(
                    {"error": "You cannot deactivate account as you are the only admin in some workspaces."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        ProjectMember.objects.bulk_update(projects_to_deactivate, ["is_active"], batch_size=100)

        WorkspaceMember.objects.bulk_update(workspaces_to_deactivate, ["is_active"], batch_size=100)

        # Delete all workspace invites
        WorkspaceMemberInvite.objects.filter(email=user.email).delete()

        # Delete all sessions
        Session.objects.filter(user_id=request.user.id).delete()

        # Profile updates
        profile = Profile.objects.get(user=user)

        # Reset onboarding
        profile.last_workspace_id = None
        profile.is_tour_completed = False
        profile.is_onboarded = False
        profile.onboarding_step = {
            "workspace_join": False,
            "profile_complete": False,
            "workspace_create": False,
            "workspace_invite": False,
        }
        profile.save()

        # Reset password
        user.is_password_autoset = True
        user.set_password(uuid.uuid4().hex)

        # Deactivate the user
        user.is_active = False
        user.last_logout_ip = user_ip(request=request)
        user.last_logout_time = timezone.now()
        user.save()

        # Send an email to the user
        user_deactivation_email.delay(base_host(request=request, is_app=True), user.id)

        # Logout the user
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserSessionEndpoint(BaseAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if request.user.is_authenticated:
            user = User.objects.get(pk=request.user.id)
            serializer = UserMeSerializer(user)
            data = {"is_authenticated": True}
            data["user"] = serializer.data
            return Response(data, status=status.HTTP_200_OK)
        else:
            return Response({"is_authenticated": False}, status=status.HTTP_200_OK)


class UpdateUserOnBoardedEndpoint(BaseAPIView):
    def patch(self, request):
        with transaction.atomic():
            profile = Profile.objects.select_for_update().get(user_id=request.user.id)
            profile.is_onboarded = request.data.get("is_onboarded", False)
            profile.save()
            return Response({"message": "Updated successfully"}, status=status.HTTP_200_OK)


class UpdateUserTourCompletedEndpoint(BaseAPIView):
    def patch(self, request):
        profile = Profile.objects.get(user_id=request.user.id)
        profile.is_tour_completed = request.data.get("is_tour_completed", False)
        profile.save(update_fields=["is_tour_completed", "updated_at"])
        return Response({"message": "Updated successfully"}, status=status.HTTP_200_OK)


class UserActivityEndpoint(BaseAPIView, BasePaginator):
    def get(self, request):
        # The serializer embeds the live issue, so only issues the user can still see
        queryset = IssueActivity.objects.filter(
            _visible_issues_q(request.user, prefix="issue__"), actor=request.user
        ).select_related("actor", "workspace", "issue", "project")

        return self.paginate(
            order_by=sanitize_order_by(
                request.GET.get("order_by", "-created_at"),
                ACTIVITY_ORDER_BY_ALLOWLIST,
                "-created_at",
            ),
            request=request,
            queryset=queryset,
            on_results=lambda issue_activities: IssueActivitySerializer(issue_activities, many=True).data,
        )


class AccountEndpoint(BaseAPIView):
    def get(self, request, pk=None):
        if pk:
            account = Account.objects.get(pk=pk, user=request.user)
            serializer = AccountSerializer(account)
            return Response(serializer.data, status=status.HTTP_200_OK)

        account = Account.objects.filter(user=request.user)
        serializer = AccountSerializer(account, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        account = Account.objects.get(pk=pk, user=request.user)
        account.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfileEndpoint(BaseAPIView):
    @method_decorator(cache_control(private=True, max_age=0))
    @method_decorator(vary_on_cookie)
    def get(self, request):
        profile = Profile.objects.get(user=request.user)
        serializer = ProfileSerializer(profile)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request):
        with transaction.atomic():
            profile = Profile.objects.select_for_update().get(user=request.user)
            serializer = ProfileSerializer(profile, data=request.data, partial=True)
            if serializer.is_valid():
                stored_step = profile.onboarding_step if isinstance(profile.onboarding_step, dict) else {}
                if "onboarding_step" in serializer.validated_data and stored_step.get("workspace_join") is True:
                    incoming_step = serializer.validated_data["onboarding_step"]
                    merged_step = dict(incoming_step) if isinstance(incoming_step, dict) else {}
                    merged_step["workspace_join"] = True
                    serializer.validated_data["onboarding_step"] = merged_step
                serializer.save()
                return Response(serializer.data, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
