"""Module 5 tests."""
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import CollectionHub, User
from catalog.models import MaterialRate, ScrapMaterial
from catalog.services import get_current_rate
from hubs.services import WorkflowError
from hubs.tests import (PASSWORD, TEMP_MEDIA, make_collector, make_customer, make_hub, make_material,
                        make_request, make_user)
from . import services


class AdminBase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss@test.com', 'Boss', '9000000000', PASSWORD)
        self.client.login(username='boss@test.com', password=PASSWORD)


class HubApprovalTests(AdminBase):
    def test_approve_and_reject_hub(self):
        a, b = make_hub('A', approved=False), make_hub('B', approved=False)
        self.client.post(reverse('adminpanel:hub_decide', args=[a.hub_id, 'approve']))
        self.client.post(reverse('adminpanel:hub_decide', args=[b.hub_id, 'reject']))
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual(a.approval_status, 'APPROVED')
        self.assertEqual(a.user.account_status, User.AccountStatus.APPROVED)
        self.assertEqual(a.approved_by_admin.user, self.admin)
        self.assertEqual(b.approval_status, 'REJECTED')
        self.assertFalse(b.user.can_login)

    def test_unknown_decision_is_404_and_decided_hub_cannot_be_decided_again(self):
        hub = make_hub('A', approved=False)
        self.assertEqual(self.client.post(reverse('adminpanel:hub_decide', args=[hub.hub_id, 'x'])).status_code, 404)
        self.client.post(reverse('adminpanel:hub_decide', args=[hub.hub_id, 'approve']))
        self.assertEqual(self.client.post(reverse('adminpanel:hub_decide', args=[hub.hub_id, 'reject'])).status_code, 404)

    def test_approved_hub_can_then_log_in(self):
        hub = make_hub('A', approved=False)
        self.client.logout()
        self.assertFalse(self.client.login(username=hub.user.email, password=PASSWORD) and hub.user.can_login)
        self.client.login(username='boss@test.com', password=PASSWORD)
        self.client.post(reverse('adminpanel:hub_decide', args=[hub.hub_id, 'approve']))
        self.client.logout()
        self.assertTrue(self.client.login(username=hub.user.email, password=PASSWORD))
        self.assertEqual(self.client.get(reverse('accounts:hub_dashboard')).status_code, 200)


class UserManagementTests(AdminBase):
    def test_deactivate_blocks_login_and_activate_restores(self):
        customer = make_customer()
        self.client.post(reverse('adminpanel:user_toggle', args=[customer.user.pk]))
        customer.user.refresh_from_db()
        self.assertEqual(customer.user.account_status, 'INACTIVE')
        other = self.client_class()
        other.login(username=customer.user.email, password=PASSWORD)
        self.assertEqual(other.get(reverse('customers:dashboard')).status_code, 302)   # kicked out to login
        self.client.post(reverse('adminpanel:user_toggle', args=[customer.user.pk]))
        customer.user.refresh_from_db()
        self.assertEqual(customer.user.account_status, 'ACTIVE')

    def test_collector_reactivation_restores_approved_or_pending(self):
        hub = make_hub()
        approved = make_collector(hub)
        pending = make_collector(hub, assoc='PENDING')
        for c in (approved, pending):
            services.deactivate_user(c.user)
            services.activate_user(c.user)
            c.user.refresh_from_db()
        self.assertEqual(approved.user.account_status, 'APPROVED')
        self.assertEqual(pending.user.account_status, 'PENDING')

    def test_admins_and_hubs_cannot_be_toggled_here(self):
        hub = make_hub()
        self.assertEqual(self.client.post(reverse('adminpanel:user_toggle', args=[hub.user.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('adminpanel:user_toggle', args=[self.admin.pk])).status_code, 404)

    def test_list_and_search(self):
        make_customer()
        page = self.client.get(reverse('adminpanel:users'), {'role': 'CUSTOMER', 'q': 'cust'})
        self.assertContains(page, 'Deactivate')


class MaterialTests(AdminBase):
    def post_material(self, **data):
        base = {'material_name': 'Steel', 'description': 'Scrap steel', 'market_rate': '40', 'company_buying_rate': '35'}
        base.update(data)
        return self.client.post(reverse('adminpanel:material_new'), base, follow=True)

    def test_add_material_with_current_rate(self):
        self.post_material()
        material = ScrapMaterial.objects.get(material_name='Steel')
        rate = get_current_rate(material)
        self.assertEqual((rate.market_rate, rate.company_buying_rate), (Decimal('40.00'), Decimal('35.00')))

    def test_validation(self):
        self.assertContains(self.post_material(company_buying_rate='45'), 'cannot be higher')
        self.assertContains(self.post_material(market_rate='abc'), 'must be a number')
        self.assertContains(self.post_material(material_name='  '), 'name is required')
        self.assertFalse(ScrapMaterial.objects.exists())
        self.post_material()
        self.assertContains(self.post_material(material_name='steel'), 'already exists')

    def test_rate_change_keeps_history_and_old_requests_keep_old_rate(self):
        hub = make_hub()
        customer = make_customer()
        m, rate = make_material('Paper', '10.00', '12.00')
        with override_settings(MEDIA_ROOT=TEMP_MEDIA):
            pickup = make_request(customer, hub, (m, rate))
        rate.effective_from = timezone.localdate() - timezone.timedelta(days=5)
        rate.save()
        services.set_rates(m, Decimal('20.00'), Decimal('18.00'))
        self.assertEqual(MaterialRate.objects.filter(material=m).count(), 2)
        self.assertEqual(get_current_rate(m).company_buying_rate, Decimal('18.00'))
        self.assertEqual(MaterialRate.objects.get(pk=rate.pk).effective_to, timezone.localdate() - timezone.timedelta(days=1))
        self.assertEqual(pickup.items.first().applied_buying_rate, Decimal('10.00'))

    def test_same_day_edit_updates_in_place(self):
        m, rate = make_material('Paper', '10.00', '12.00')
        services.set_rates(m, Decimal('13.00'), Decimal('11.00'))
        self.assertEqual(MaterialRate.objects.filter(material=m).count(), 1)

    def test_cannot_delete_material_in_use(self):
        hub, customer = make_hub(), make_customer()
        m, rate = make_material()
        with override_settings(MEDIA_ROOT=TEMP_MEDIA):
            make_request(customer, hub, (m, rate))
        self.client.post(reverse('adminpanel:material_delete', args=[m.pk]))
        self.assertTrue(ScrapMaterial.objects.filter(pk=m.pk).exists())
        unused, _ = make_material('Glass', '3.00', '5.00')
        self.client.post(reverse('adminpanel:material_delete', args=[unused.pk]))
        self.assertFalse(ScrapMaterial.objects.filter(pk=unused.pk).exists())

    def test_customers_see_new_rate_immediately(self):
        customer = make_customer()
        m, _ = make_material('Paper', '10.00', '12.00')
        services.set_rates(m, Decimal('20.00'), Decimal('17.00'))
        self.client.logout()
        self.client.login(username=customer.user.email, password=PASSWORD)
        self.assertContains(self.client.get(reverse('customers:rates')), '17.00')


class MonitoringAndAccessTests(AdminBase):
    @override_settings(MEDIA_ROOT=TEMP_MEDIA)
    def test_pages_open_and_filters_work(self):
        h1, h2 = make_hub('One'), make_hub('Two')
        customer = make_customer()
        mr = make_material()
        make_request(customer, h1, mr, 'SELL')
        make_request(customer, h2, mr, 'DONATE')
        for name in ('accounts:admin_dashboard', 'adminpanel:hubs', 'adminpanel:users', 'adminpanel:materials',
                     'adminpanel:material_new', 'adminpanel:requests', 'adminpanel:inventory'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        page = self.client.get(reverse('adminpanel:requests'), {'hub': h1.hub_id})
        self.assertEqual(len(page.context['requests']), 1)
        page = self.client.get(reverse('adminpanel:requests'), {'type': 'DONATE'})
        self.assertEqual(page.context['requests'][0].hub, h2)
        self.assertEqual(self.client.get(reverse('adminpanel:request_detail', args=[page.context['requests'][0].pk])).status_code, 200)

    def test_non_admins_are_blocked_everywhere(self):
        hub, customer = make_hub(), make_customer()
        urls = [reverse(n) for n in ('adminpanel:hubs', 'adminpanel:users', 'adminpanel:materials',
                                     'adminpanel:requests', 'adminpanel:inventory')]
        for user in (hub.user, customer.user, make_collector(hub).user):
            self.client.logout()
            self.client.login(username=user.email, password=PASSWORD)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 403, url)
