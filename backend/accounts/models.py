"""
Module 1 data models.

Each class maps to a table in the project Data Dictionary:

    User          -> USER             (one row for every person on the platform)
    Customer      -> CUSTOMER         (extra details, 1-to-1 with User)
    ScrapCollector-> SCRAP_COLLECTOR  (extra details, 1-to-1 with User)
    CollectionHub -> COLLECTION_HUB   (extra details, 1-to-1 with User)
    AdminProfile  -> ADMIN            (marks a User as a platform admin)
    HubCollector  -> HUB_COLLECTOR    (collector <-> hub association + approval)

Design idea: ONE User table handles login for everybody. The `role` column says
who the person is, and the matching profile table stores role-specific details.
"""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


# --------------------------------------------------------------------- User
class UserManager(BaseUserManager):
    """Creates users. Emails are stored lower-case so they are unique regardless of case."""

    def create_user(self, email, full_name, phone, password=None, **extra_fields):
        if not email:
            raise ValueError('Email address is required.')
        if not full_name:
            raise ValueError('Full name is required.')
        if not phone:
            raise ValueError('Phone number is required.')

        user = self.model(
            email=self.normalize_email(email).strip().lower(),
            full_name=full_name.strip(),
            phone=phone.strip(),
            **extra_fields,
        )
        user.set_password(password)   # stores a salted hash, never the plain password
        user.save(using=self._db)
        return user

    def create_superuser(self, email, full_name, phone, password=None, **extra_fields):
        """Admins are created manually (no public registration), e.g. with `createsuperuser`."""
        extra_fields.setdefault('role', User.Role.ADMIN)
        extra_fields.setdefault('account_status', User.AccountStatus.ACTIVE)
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        user = self.create_user(email, full_name, phone, password, **extra_fields)
        AdminProfile.objects.get_or_create(user=user)   # fill the ADMIN table too
        return user


class User(AbstractBaseUser, PermissionsMixin):
    """USER table. Logs in with email + password."""

    class Role(models.TextChoices):
        CUSTOMER = 'CUSTOMER', 'Customer'
        SCRAP_COLLECTOR = 'SCRAP_COLLECTOR', 'Scrap Collector'
        COLLECTION_HUB = 'COLLECTION_HUB', 'Collection Hub'
        ADMIN = 'ADMIN', 'Admin'

    class AccountStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        ACTIVE = 'ACTIVE', 'Active'
        INACTIVE = 'INACTIVE', 'Inactive'

    # Only these statuses may log in. PENDING / REJECTED / INACTIVE are blocked.
    LOGIN_ALLOWED_STATUSES = (AccountStatus.ACTIVE, AccountStatus.APPROVED)

    # Where each role lands after login (names come from accounts/urls.py).
    DASHBOARD_URL_NAMES = {
        Role.CUSTOMER: 'accounts:customer_dashboard',
        Role.SCRAP_COLLECTOR: 'accounts:collector_dashboard',
        Role.COLLECTION_HUB: 'accounts:hub_dashboard',
        Role.ADMIN: 'accounts:admin_dashboard',
    }

    user_id = models.AutoField(primary_key=True)
    full_name = models.CharField(max_length=100)
    email = models.EmailField(max_length=100, unique=True)
    phone = models.CharField(max_length=15)
    # Overrides Django's default 128 so the column matches the dictionary (VARCHAR 255).
    password = models.CharField(max_length=255)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    account_status = models.CharField(
        max_length=20,
        choices=AccountStatus.choices,
        default=AccountStatus.PENDING,   # fail-safe: approval must be given explicitly
    )
    created_at = models.DateTimeField(auto_now_add=True)

    # Required internally by Django (login, admin site)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name', 'phone']

    class Meta:
        db_table = 'user'

    def __str__(self):
        return f'{self.full_name} ({self.email})'

    @property
    def can_login(self):
        """True only for active accounts whose status is ACTIVE or APPROVED."""
        return self.is_active and self.account_status in self.LOGIN_ALLOWED_STATUSES

    @property
    def dashboard_url_name(self):
        return self.DASHBOARD_URL_NAMES[self.role]

    @property
    def first_name(self):
        """'Rhea Kapoor' -> 'Rhea' (used in the welcome heading)."""
        parts = self.full_name.split()
        return parts[0] if parts else ''

    @property
    def initials(self):
        """Letters shown in the round avatar, e.g. 'Rhea Kapoor' -> 'RK'."""
        parts = self.full_name.split()
        return ''.join(p[0] for p in parts[:2]).upper() or '?'


# ------------------------------------------------------------ Role profiles
class AdminProfile(models.Model):
    """ADMIN table: a row here marks the user as a platform administrator."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, related_name='admin_profile'
    )

    class Meta:
        db_table = 'admin'

    def __str__(self):
        return f'Admin: {self.user.full_name}'


class Customer(models.Model):
    """CUSTOMER table."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, related_name='customer_profile'
    )
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    pin_code = models.CharField(max_length=10)

    class Meta:
        db_table = 'customer'

    def __str__(self):
        return f'Customer: {self.user.full_name}'


class CollectionHub(models.Model):
    """COLLECTION_HUB table.

    NOTE: the dictionary lists user_id as PK and hub_id as UNIQUE. Django allows
    only one auto-number column per table, and every other table points at
    hub_id, so hub_id is the primary key here and user_id is a unique 1-to-1 link.
    """

    class ApprovalStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    hub_id = models.AutoField(primary_key=True)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='hub_profile')
    hub_name = models.CharField(max_length=150)
    address = models.CharField(max_length=255)
    area = models.CharField(max_length=100)
    pin_code = models.CharField(max_length=10)
    approval_status = models.CharField(
        max_length=20, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING
    )
    registered_at = models.DateTimeField(auto_now_add=True)
    approved_by_admin = models.ForeignKey(
        AdminProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_column='approved_by_admin_id',
        related_name='approved_hubs',
    )

    class Meta:
        db_table = 'collection_hub'

    def __str__(self):
        return f'{self.hub_name} ({self.area})'


class ScrapCollector(models.Model):
    """SCRAP_COLLECTOR table."""

    class Availability(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        UNAVAILABLE = 'UNAVAILABLE', 'Unavailable'

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, related_name='collector_profile'
    )
    vehicle_no = models.CharField(max_length=20, unique=True)
    availability_status = models.CharField(
        max_length=20, choices=Availability.choices, default=Availability.AVAILABLE
    )

    class Meta:
        db_table = 'scrap_collector'

    def __str__(self):
        return f'Collector: {self.user.full_name} ({self.vehicle_no})'


class HubCollector(models.Model):
    """HUB_COLLECTOR table: a collector's request to work with a hub, and the hub's answer."""

    class AssociationStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    association_id = models.AutoField(primary_key=True)
    collector = models.ForeignKey(
        ScrapCollector,
        on_delete=models.CASCADE,
        db_column='collector_user_id',
        related_name='hub_associations',
    )
    hub = models.ForeignKey(
        CollectionHub,
        on_delete=models.CASCADE,
        db_column='hub_id',
        related_name='collector_associations',
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    association_status = models.CharField(
        max_length=20, choices=AssociationStatus.choices, default=AssociationStatus.PENDING
    )
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'hub_collector'
        constraints = [
            models.UniqueConstraint(fields=['collector', 'hub'], name='unique_collector_per_hub'),
        ]

    def __str__(self):
        return f'{self.collector.user.full_name} -> {self.hub.hub_name} [{self.association_status}]'
