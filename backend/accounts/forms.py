"""
Forms = validation. Every rule that decides "is this input acceptable?" lives here,
so the views stay short and the rules are easy to find and explain.
"""
import re

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.validators import RegexValidator
from django.db import transaction

from .models import (
    CollectionHub, Customer, HubCollector, ScrapCollector, User,
)

phone_validator = RegexValidator(r'^[6-9]\d{9}$', 'Enter a valid 10-digit Indian mobile number.')
pin_validator = RegexValidator(r'^[1-9]\d{5}$', 'Enter a valid 6-digit PIN code.')
vehicle_validator = RegexValidator(
    r'^[A-Z]{2}\d{1,2}[A-Z]{1,3}\d{4}$',
    'Enter a valid vehicle number, e.g. MH12AB1234.',
)


# ------------------------------------------------------------- Registration
class BaseRegistrationForm(forms.Form):
    """Fields every role needs. Role-specific forms below add their own fields."""

    ROLE = None              # set by subclasses
    INITIAL_STATUS = None    # account_status given right after registration

    full_name = forms.CharField(
        max_length=100, label='Full name',
        widget=forms.TextInput(attrs={'placeholder': 'Your full name', 'autocomplete': 'name'}),
    )
    email = forms.EmailField(
        max_length=100, label='Email address',
        widget=forms.EmailInput(attrs={'placeholder': 'eg. you@email.com', 'autocomplete': 'email'}),
    )
    phone = forms.CharField(
        max_length=20, label='Phone number',        # validated in clean_phone()
        widget=forms.TextInput(attrs={'placeholder': 'Enter your 10 digit mobile number', 'inputmode': 'tel',
                                      'autocomplete': 'tel'}),
    )
    password = forms.CharField(
        label='Password', strip=False,
        widget=forms.PasswordInput(attrs={'placeholder': 'Minimum 8 characters',
                                          'autocomplete': 'new-password'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean_phone(self):
        """Accept '+91 98765 43210', '98765-43210' etc. and store just the 10 digits."""
        raw = re.sub(r'[\s\-()]', '', self.cleaned_data['phone'])
        if raw.startswith('+91'):
            raw = raw[3:]
        elif len(raw) == 12 and raw.startswith('91'):
            raw = raw[2:]
        phone_validator(raw)
        return raw

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get('password')
        if password:
            # Runs Django's validators (length, common, numeric, similarity to name/email)
            candidate = User(email=cleaned.get('email', ''), full_name=cleaned.get('full_name', ''))
            try:
                password_validation.validate_password(password, candidate)
            except forms.ValidationError as exc:
                self.add_error('password', exc)
        return cleaned

    def _create_user(self):
        d = self.cleaned_data
        return User.objects.create_user(
            email=d['email'], full_name=d['full_name'], phone=d['phone'], password=d['password'],
            role=self.ROLE, account_status=self.INITIAL_STATUS,
        )

    def save(self):
        raise NotImplementedError


class CustomerRegistrationForm(BaseRegistrationForm):
    ROLE = User.Role.CUSTOMER
    INITIAL_STATUS = User.AccountStatus.ACTIVE      # customers can log in immediately

    address = forms.CharField(max_length=255, label='Address',
                              widget=forms.TextInput(attrs={'placeholder': 'House no., street'}))
    city = forms.CharField(max_length=100, label='City',
                           widget=forms.TextInput(attrs={'placeholder': 'eg. Pune'}))
    pin_code = forms.CharField(max_length=6, label='Pin code', validators=[pin_validator],
                               widget=forms.TextInput(attrs={'placeholder': 'Enter your city pincode', 'inputmode': 'numeric'}))

    @transaction.atomic   # either BOTH rows are saved or neither
    def save(self):
        user = self._create_user()
        d = self.cleaned_data
        Customer.objects.create(user=user, address=d['address'], city=d['city'], pin_code=d['pin_code'])
        return user


class CollectorRegistrationForm(BaseRegistrationForm):
    ROLE = User.Role.SCRAP_COLLECTOR
    INITIAL_STATUS = User.AccountStatus.PENDING     # waits for the hub's approval

    hub = forms.ModelChoiceField(
        queryset=CollectionHub.objects.none(), label='Select hub',
        empty_label='Select a hub',
    )
    vehicle_no = forms.CharField(max_length=20, label='Vehicle number',
                                 widget=forms.TextInput(attrs={'placeholder': 'MH 12 AB 1234'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only hubs already approved by the Admin can be chosen.
        self.fields['hub'].queryset = CollectionHub.objects.filter(
            approval_status=CollectionHub.ApprovalStatus.APPROVED
        ).order_by('hub_name')

    def clean_vehicle_no(self):
        value = re.sub(r'[\s-]', '', self.cleaned_data['vehicle_no']).upper()
        vehicle_validator(value)
        if ScrapCollector.objects.filter(vehicle_no=value).exists():
            raise forms.ValidationError('This vehicle number is already registered.')
        return value

    @transaction.atomic
    def save(self):
        user = self._create_user()
        d = self.cleaned_data
        collector = ScrapCollector.objects.create(user=user, vehicle_no=d['vehicle_no'])
        HubCollector.objects.create(collector=collector, hub=d['hub'])   # status defaults to PENDING
        return user


class HubRegistrationForm(BaseRegistrationForm):
    ROLE = User.Role.COLLECTION_HUB
    INITIAL_STATUS = User.AccountStatus.PENDING     # waits for the Admin's approval

    hub_name = forms.CharField(max_length=150, label='Hub name',
                               widget=forms.TextInput(attrs={'placeholder': 'Your recycling hub'}))
    address = forms.CharField(max_length=255, label='Address',
                              widget=forms.TextInput(attrs={'placeholder': 'Full hub address'}))
    area = forms.CharField(max_length=100, label='Area',
                           widget=forms.TextInput(attrs={'placeholder': 'Kothrud'}))
    pin_code = forms.CharField(max_length=6, label='Pin code', validators=[pin_validator],
                               widget=forms.TextInput(attrs={'placeholder': '411038', 'inputmode': 'numeric'}))

    @transaction.atomic
    def save(self):
        user = self._create_user()
        d = self.cleaned_data
        CollectionHub.objects.create(
            user=user, hub_name=d['hub_name'], address=d['address'], area=d['area'], pin_code=d['pin_code'],
        )
        return user


# -------------------------------------------------------------------- Login
class LoginForm(AuthenticationForm):
    """Email + password login that also checks the account status."""

    username = forms.EmailField(
        label='Email address',
        widget=forms.EmailInput(attrs={'autofocus': True, 'placeholder': 'you@example.com',
                                       'class': 'form-control', 'autocomplete': 'email'}),
    )
    password = forms.CharField(
        label='Password', strip=False,
        widget=forms.PasswordInput(attrs={'placeholder': 'Your password', 'class': 'form-control',
                                          'autocomplete': 'current-password'}),
    )

    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'Incorrect email or password. Please try again.',
    }

    def clean_username(self):
        return self.cleaned_data['username'].strip().lower()

    def confirm_login_allowed(self, user):
        """Called after the password is correct: now check the account status."""
        super().confirm_login_allowed(user)
        status = user.account_status
        if user.can_login:
            return
        if status == User.AccountStatus.PENDING:
            who = {
                User.Role.SCRAP_COLLECTOR: 'your hub',
                User.Role.COLLECTION_HUB: 'the admin',
            }.get(user.role, 'the admin')
            raise forms.ValidationError(
                f'Your account is awaiting approval from {who}. You can log in once it is approved.',
                code='pending',
            )
        if status == User.AccountStatus.REJECTED:
            raise forms.ValidationError('Your registration was not approved. Please contact support.', code='rejected')
        raise forms.ValidationError('Your account has been deactivated. Please contact the admin.', code='inactive')
