"""
Automated tests for Module 1.  Run with:   python manage.py test accounts -v 2

They act like a user clicking through the site and check the rules from the scope
proposal: role-based registration, approval workflow, login checks, dashboard
redirects and access control.
"""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from . import services
from .models import (
    AdminProfile, CollectionHub, Customer, HubCollector, ScrapCollector, User,
)

STRONG_PASSWORD = 'Sunrise#2026x'


# ------------------------------------------------------------------ helpers
def make_user(email, role, status, password=STRONG_PASSWORD, **extra):
    return User.objects.create_user(
        email=email, full_name='Test Person', phone='9876543210',
        password=password, role=role, account_status=status, **extra)


def make_approved_hub(email='hub@test.com', name='Test Hub'):
    user = make_user(email, User.Role.COLLECTION_HUB, User.AccountStatus.APPROVED)
    return CollectionHub.objects.create(
        user=user, hub_name=name, address='1 Main Rd', area='Kothrud', pin_code='411038',
        approval_status=CollectionHub.ApprovalStatus.APPROVED)


def make_customer(email='cust@test.com'):
    user = make_user(email, User.Role.CUSTOMER, User.AccountStatus.ACTIVE)
    Customer.objects.create(user=user, address='5 FC Road', city='Pune', pin_code='411004')
    return user


def base_data(email='new@test.com'):
    return {
        'full_name': 'Rhea Kapoor', 'email': email, 'phone': '9876543210',
        'password': STRONG_PASSWORD,
    }


# ------------------------------------------------------------- registration
class RegistrationTests(TestCase):

    def test_register_page_opens_on_customer_tab_with_all_three_tabs(self):
        response = self.client.get(reverse('accounts:register'), follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse('accounts:register_customer'))
        for tab in ('Customer', 'Collector', 'Hub Manager'):
            self.assertContains(response, tab)
        self.assertContains(response, 'Create your account')

    def test_each_role_tab_shows_its_own_fields(self):
        hub_page = self.client.get(reverse('accounts:register_hub'))
        self.assertContains(hub_page, 'Hub name')
        collector_page = self.client.get(reverse('accounts:register_collector'))
        self.assertContains(collector_page, 'Vehicle number')
        self.assertContains(collector_page, 'Select hub')

    def test_phone_with_country_code_and_spaces_is_accepted_and_stored_as_10_digits(self):
        data = {**base_data(), 'phone': '+91 98765 43210',
                'address': '5 FC Road', 'city': 'Pune', 'pin_code': '411004'}
        self.client.post(reverse('accounts:register_customer'), data)
        self.assertEqual(User.objects.get(email='new@test.com').phone, '9876543210')

    def test_customer_registration_creates_active_account_and_profile(self):
        data = {**base_data(), 'address': '5 FC Road', 'city': 'Pune', 'pin_code': '411004'}
        response = self.client.post(reverse('accounts:register_customer'), data)
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(email='new@test.com')
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertEqual(user.account_status, User.AccountStatus.ACTIVE)
        self.assertEqual(user.customer_profile.city, 'Pune')

    def test_password_is_stored_hashed(self):
        data = {**base_data(), 'address': 'x', 'city': 'Pune', 'pin_code': '411004'}
        self.client.post(reverse('accounts:register_customer'), data)
        user = User.objects.get(email='new@test.com')
        self.assertNotEqual(user.password, STRONG_PASSWORD)
        self.assertTrue(user.password.startswith('pbkdf2_'))
        self.assertTrue(user.check_password(STRONG_PASSWORD))

    def test_collector_registration_is_pending_with_hub_request(self):
        hub = make_approved_hub()
        data = {**base_data('col@test.com'), 'hub': hub.pk, 'vehicle_no': 'mh 12-ab 1234'}
        response = self.client.post(reverse('accounts:register_collector'), data)
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(email='col@test.com')
        self.assertEqual(user.account_status, User.AccountStatus.PENDING)
        self.assertEqual(user.collector_profile.vehicle_no, 'MH12AB1234')   # cleaned up
        association = HubCollector.objects.get(collector__user=user)
        self.assertEqual(association.hub, hub)
        self.assertEqual(association.association_status, HubCollector.AssociationStatus.PENDING)

    def test_collector_cannot_pick_unapproved_hub(self):
        pending_user = make_user('p@test.com', User.Role.COLLECTION_HUB, User.AccountStatus.PENDING)
        pending_hub = CollectionHub.objects.create(
            user=pending_user, hub_name='Pending Hub', address='a', area='b', pin_code='411001')
        data = {**base_data('col@test.com'), 'hub': pending_hub.pk, 'vehicle_no': 'MH12AB1234'}
        response = self.client.post(reverse('accounts:register_collector'), data)
        self.assertEqual(response.status_code, 200)            # form re-shown with error
        self.assertFalse(User.objects.filter(email='col@test.com').exists())

    def test_hub_registration_is_pending(self):
        data = {**base_data('hub2@test.com'), 'hub_name': 'Baner Hub', 'address': '9 Baner Rd',
                'area': 'Baner', 'pin_code': '411045'}
        self.client.post(reverse('accounts:register_hub'), data)
        user = User.objects.get(email='hub2@test.com')
        self.assertEqual(user.role, User.Role.COLLECTION_HUB)
        self.assertEqual(user.account_status, User.AccountStatus.PENDING)
        self.assertEqual(user.hub_profile.approval_status, CollectionHub.ApprovalStatus.PENDING)

    def test_duplicate_email_rejected_case_insensitive(self):
        make_customer('dup@test.com')
        data = {**base_data('DUP@Test.com'), 'address': 'x', 'city': 'Pune', 'pin_code': '411004'}
        response = self.client.post(reverse('accounts:register_customer'), data)
        self.assertContains(response, 'already exists')
        self.assertEqual(User.objects.filter(email__iexact='dup@test.com').count(), 1)

    def test_weak_password_rejected(self):
        extra = {'address': 'x', 'city': 'Pune', 'pin_code': '411004'}
        weak = {**base_data(), **extra, 'password': '12345678'}
        response = self.client.post(reverse('accounts:register_customer'), weak)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='new@test.com').exists())

    def test_invalid_phone_and_pin_rejected(self):
        data = {**base_data(), 'phone': '12345', 'address': 'x', 'city': 'Pune', 'pin_code': '41100'}
        response = self.client.post(reverse('accounts:register_customer'), data)
        self.assertContains(response, 'valid 10-digit')
        self.assertContains(response, 'valid 6-digit')
        self.assertFalse(User.objects.filter(email='new@test.com').exists())

    def test_duplicate_vehicle_number_rejected(self):
        hub = make_approved_hub()
        col = make_user('c1@test.com', User.Role.SCRAP_COLLECTOR, User.AccountStatus.PENDING)
        ScrapCollector.objects.create(user=col, vehicle_no='MH12AB1234')
        data = {**base_data('c2@test.com'), 'hub': hub.pk, 'vehicle_no': 'MH12AB1234'}
        response = self.client.post(reverse('accounts:register_collector'), data)
        self.assertContains(response, 'already registered')

    def test_no_public_admin_registration(self):
        self.assertEqual(self.client.get('/register/admin/').status_code, 404)
        # Even forging a role field cannot create an admin through the customer form.
        data = {**base_data(), 'address': 'x', 'city': 'Pune', 'pin_code': '411004', 'role': 'ADMIN'}
        self.client.post(reverse('accounts:register_customer'), data)
        self.assertEqual(User.objects.get(email='new@test.com').role, User.Role.CUSTOMER)


# -------------------------------------------------------------------- login
class LoginTests(TestCase):

    def login(self, email, password=STRONG_PASSWORD, **kw):
        return self.client.post(reverse('accounts:login'), {'username': email, 'password': password}, **kw)

    def test_each_role_lands_on_its_own_dashboard(self):
        make_customer('c@test.com')
        hub = make_approved_hub('h@test.com')
        col = make_user('col@test.com', User.Role.SCRAP_COLLECTOR, User.AccountStatus.APPROVED)
        ScrapCollector.objects.create(user=col, vehicle_no='MH12AB1111')
        HubCollector.objects.create(collector=col.collector_profile, hub=hub,
                                    association_status=HubCollector.AssociationStatus.APPROVED)
        admin = User.objects.create_superuser('a@test.com', 'Admin', '9000000009', STRONG_PASSWORD)

        expected = {
            'c@test.com': 'accounts:customer_dashboard',
            'h@test.com': 'accounts:hub_dashboard',
            'col@test.com': 'accounts:collector_dashboard',
            'a@test.com': 'accounts:admin_dashboard',
        }
        for email, url_name in expected.items():
            self.client.logout()
            response = self.login(email, follow=True)
            self.assertEqual(response.redirect_chain[-1][0], reverse(url_name), email)
            self.assertEqual(response.status_code, 200)

    def test_login_is_case_insensitive_for_email(self):
        make_customer('c@test.com')
        self.assertRedirects(self.login('C@Test.COM'), reverse('accounts:dashboard'),
                             fetch_redirect_response=False)

    def test_wrong_password_shows_generic_error(self):
        make_customer('c@test.com')
        response = self.login('c@test.com', 'WrongPass#1')
        self.assertContains(response, 'Incorrect email or password')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_pending_collector_and_hub_blocked_with_clear_message(self):
        make_user('col@test.com', User.Role.SCRAP_COLLECTOR, User.AccountStatus.PENDING)
        make_user('hub@test.com', User.Role.COLLECTION_HUB, User.AccountStatus.PENDING)
        self.assertContains(self.login('col@test.com'), 'awaiting approval from your hub')
        self.assertContains(self.login('hub@test.com'), 'awaiting approval from the admin')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_rejected_and_inactive_blocked(self):
        make_user('r@test.com', User.Role.COLLECTION_HUB, User.AccountStatus.REJECTED)
        make_user('i@test.com', User.Role.CUSTOMER, User.AccountStatus.INACTIVE)
        self.assertContains(self.login('r@test.com'), 'not approved')
        self.assertContains(self.login('i@test.com'), 'deactivated')

    def test_logout_requires_post_and_ends_session(self):
        make_customer('c@test.com')
        self.login('c@test.com')
        self.assertEqual(self.client.get(reverse('accounts:logout')).status_code, 405)
        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(response, reverse('accounts:home'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logged_in_user_skips_login_and_register_pages(self):
        make_customer('c@test.com')
        self.login('c@test.com')
        self.assertEqual(self.client.get(reverse('accounts:login')).status_code, 302)
        self.assertEqual(self.client.get(reverse('accounts:register_customer')).status_code, 302)


# ------------------------------------------------------------ access control
class AccessControlTests(TestCase):
    DASHBOARDS = ['customer_dashboard', 'collector_dashboard', 'hub_dashboard', 'admin_dashboard']

    def test_anonymous_users_are_sent_to_login(self):
        for name in self.DASHBOARDS + ['dashboard']:
            url = reverse(f'accounts:{name}')
            response = self.client.get(url)
            self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}",
                                 msg_prefix=name)

    def test_customer_cannot_open_other_roles_dashboards(self):
        make_customer('c@test.com')
        self.client.login(username='c@test.com', password=STRONG_PASSWORD)
        for name in ['collector_dashboard', 'hub_dashboard', 'admin_dashboard']:
            self.assertEqual(self.client.get(reverse(f'accounts:{name}')).status_code, 403, name)
        self.assertEqual(self.client.get(reverse('accounts:customer_dashboard')).status_code, 200)

    def test_hub_cannot_open_customer_or_admin_dashboard(self):
        make_approved_hub('h@test.com')
        self.client.login(username='h@test.com', password=STRONG_PASSWORD)
        self.assertEqual(self.client.get(reverse('accounts:customer_dashboard')).status_code, 403)
        self.assertEqual(self.client.get(reverse('accounts:admin_dashboard')).status_code, 403)
        self.assertEqual(self.client.get(reverse('accounts:hub_dashboard')).status_code, 200)

    def test_account_deactivated_while_logged_in_is_logged_out(self):
        user = make_customer('c@test.com')
        self.client.login(username='c@test.com', password=STRONG_PASSWORD)
        user.account_status = User.AccountStatus.INACTIVE
        user.save()
        response = self.client.get(reverse('accounts:customer_dashboard'))
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertNotIn('_auth_user_id', self.client.session)


# ------------------------------------------------------- approval workflows
class ApprovalWorkflowTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('a@test.com', 'Admin', '9000000009', STRONG_PASSWORD)

    def _pending_hub(self):
        user = make_user('hub@test.com', User.Role.COLLECTION_HUB, User.AccountStatus.PENDING)
        return CollectionHub.objects.create(user=user, hub_name='H', address='a', area='b', pin_code='411001')

    def test_superuser_gets_admin_role_and_admin_row(self):
        self.assertEqual(self.admin.role, User.Role.ADMIN)
        self.assertTrue(AdminProfile.objects.filter(user=self.admin).exists())

    def test_admin_approving_hub_lets_hub_log_in(self):
        hub = self._pending_hub()
        services.approve_hub(hub, self.admin)
        hub.refresh_from_db(); hub.user.refresh_from_db()
        self.assertEqual(hub.approval_status, CollectionHub.ApprovalStatus.APPROVED)
        self.assertEqual(hub.approved_by_admin.user, self.admin)
        self.assertTrue(hub.user.can_login)

    def test_admin_rejecting_hub_blocks_login(self):
        hub = self._pending_hub()
        services.reject_hub(hub)
        hub.user.refresh_from_db()
        self.assertEqual(hub.user.account_status, User.AccountStatus.REJECTED)
        self.assertFalse(hub.user.can_login)

    def test_hub_approving_collector_lets_collector_log_in(self):
        hub = make_approved_hub()
        col = make_user('col@test.com', User.Role.SCRAP_COLLECTOR, User.AccountStatus.PENDING)
        sc = ScrapCollector.objects.create(user=col, vehicle_no='MH12AB2222')
        assoc = HubCollector.objects.create(collector=sc, hub=hub)
        services.approve_collector_request(assoc)
        assoc.refresh_from_db(); col.refresh_from_db()
        self.assertEqual(assoc.association_status, HubCollector.AssociationStatus.APPROVED)
        self.assertIsNotNone(assoc.responded_at)
        self.assertTrue(col.can_login)

    def test_hub_rejecting_collector_blocks_login(self):
        hub = make_approved_hub()
        col = make_user('col@test.com', User.Role.SCRAP_COLLECTOR, User.AccountStatus.PENDING)
        assoc = HubCollector.objects.create(
            collector=ScrapCollector.objects.create(user=col, vehicle_no='MH12AB3333'), hub=hub)
        services.reject_collector_request(assoc)
        col.refresh_from_db()
        self.assertFalse(col.can_login)

    def test_hub_dashboard_counts_pending_collectors(self):
        hub = make_approved_hub('h@test.com')
        col = make_user('col@test.com', User.Role.SCRAP_COLLECTOR, User.AccountStatus.PENDING)
        HubCollector.objects.create(
            collector=ScrapCollector.objects.create(user=col, vehicle_no='MH12AB4444'), hub=hub)
        self.client.login(username='h@test.com', password=STRONG_PASSWORD)
        response = self.client.get(reverse('accounts:hub_dashboard'))
        self.assertEqual(response.context['pending_collectors'], 1)


# --------------------------------------------------- Django admin + seed data
class AdminSiteTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('a@test.com', 'Admin', '9000000009', STRONG_PASSWORD)
        self.client.force_login(self.admin)

    def test_admin_pages_load(self):
        for name in ['accounts_user_changelist', 'accounts_user_add', 'accounts_collectionhub_changelist',
                     'accounts_hubcollector_changelist', 'accounts_customer_changelist']:
            self.assertEqual(self.client.get(reverse(f'admin:{name}')).status_code, 200, name)
        self.assertEqual(self.client.get(reverse('admin:accounts_user_change', args=[self.admin.pk])).status_code, 200)

    def test_approve_action_in_admin_site(self):
        user = make_user('hub@test.com', User.Role.COLLECTION_HUB, User.AccountStatus.PENDING)
        hub = CollectionHub.objects.create(user=user, hub_name='H', address='a', area='b', pin_code='411001')
        self.client.post(reverse('admin:accounts_collectionhub_changelist'),
                         {'action': 'approve_selected', '_selected_action': [hub.pk]})
        hub.refresh_from_db()
        self.assertEqual(hub.approval_status, CollectionHub.ApprovalStatus.APPROVED)

    def test_admin_dashboard_shows_counts(self):
        make_customer('c@test.com')
        response = self.client.get(reverse('accounts:admin_dashboard'))
        self.assertEqual(response.context['total_customers'], 1)

    def test_deactivate_action(self):
        customer = make_customer('c@test.com')
        self.client.post(reverse('admin:accounts_user_changelist'),
                         {'action': 'deactivate', '_selected_action': [customer.pk]})
        customer.refresh_from_db()
        self.assertEqual(customer.account_status, User.AccountStatus.INACTIVE)


class SeedCommandTests(TestCase):
    def test_seed_demo_is_idempotent(self):
        for _ in range(2):
            call_command('seed_demo', stdout=StringIO())
        self.assertEqual(User.objects.count(), 5)        # admin, 2 hubs, collector, customer
        self.assertTrue(User.objects.get(email='hub@waste2worth.com').can_login)
        self.assertTrue(User.objects.get(email='hub2@waste2worth.com').can_login)
        self.assertTrue(self.client.login(username='customer@waste2worth.com', password='Customer@12345'))


class HomePageTests(TestCase):
    def test_home_page_has_working_links(self):
        response = self.client.get(reverse('accounts:home'))
        self.assertContains(response, reverse('accounts:login'))
        self.assertContains(response, reverse('accounts:register'))
