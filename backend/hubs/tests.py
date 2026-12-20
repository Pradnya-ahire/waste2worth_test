"""Modules 3-5 tests.  Run:  python manage.py test hubs collectors adminpanel   (or just: python manage.py test)"""
import io
import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import CollectionHub, Customer, HubCollector, ScrapCollector, User
from catalog.models import MaterialRate, ScrapMaterial
from collectors import services as col
from collectors.models import Payment
from customers.models import PickupRequest
from customers.services import create_pickup_request
from . import services
from .models import CollectorAssignment, HubInventory
from .services import WorkflowError

TEMP_MEDIA = tempfile.mkdtemp()
PASSWORD = 'Str0ng#Pass2026'
S = PickupRequest.Status
_n = [0]


def photo():
    buf = io.BytesIO()
    Image.new('RGB', (8, 8), 'green').save(buf, 'PNG')
    return SimpleUploadedFile('s.png', buf.getvalue(), content_type='image/png')


def make_user(role, status, prefix='u'):
    _n[0] += 1
    return User.objects.create_user(f'{prefix}{_n[0]}@test.com', f'{prefix.title()} {_n[0]}', '9876543210', PASSWORD,
                                    role=role, account_status=status)


def make_hub(name='Test Hub', approved=True):
    user = make_user(User.Role.COLLECTION_HUB, User.AccountStatus.APPROVED if approved else User.AccountStatus.PENDING, 'hub')
    return CollectionHub.objects.create(
        user=user, hub_name=name, address='1 Rd', area='Kothrud', pin_code='411038',
        approval_status='APPROVED' if approved else 'PENDING')


def make_collector(hub, available=True, assoc='APPROVED'):
    user = make_user(User.Role.SCRAP_COLLECTOR,
                     User.AccountStatus.APPROVED if assoc == 'APPROVED' else User.AccountStatus.PENDING, 'col')
    profile = ScrapCollector.objects.create(user=user, vehicle_no=f'MH12-{_n[0]}',
                                            availability_status='AVAILABLE' if available else 'UNAVAILABLE')
    HubCollector.objects.create(collector=profile, hub=hub, association_status=assoc)
    return profile


def make_customer():
    user = make_user(User.Role.CUSTOMER, User.AccountStatus.ACTIVE, 'cust')
    return Customer.objects.create(user=user, address='5 FC Road', city='Pune', pin_code='411004')


def make_material(name='Paper', buying='10.00', market='12.00'):
    m = ScrapMaterial.objects.create(material_name=name)
    rate = MaterialRate.objects.create(material=m, market_rate=Decimal(market), company_buying_rate=Decimal(buying),
                                       effective_from=timezone.localdate())
    return m, rate


def make_request(customer, hub, material_rate, kind='SELL', qty='5'):
    m, rate = material_rate
    return create_pickup_request(
        customer=customer, hub=hub, request_type=kind, pickup_address='5 FC Road',
        preferred_datetime=timezone.now() + timedelta(days=1),
        items=[{'material': m, 'quantity': Decimal(qty), 'photo': photo(), 'rate': rate}])


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class HubWorkflowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.hub = make_hub()
        self.customer = make_customer()
        self.mr = make_material()

    def req(self, **kw):
        return make_request(self.customer, self.hub, self.mr, **kw)

    # ---- approve / reject
    def test_approve_assigns_a_collector_and_logs_it(self):
        c = make_collector(self.hub)
        pickup = self.req()
        assignment = services.approve_request(pickup)
        pickup.refresh_from_db()
        self.assertEqual(pickup.request_status, S.APPROVED)
        self.assertEqual(assignment.collector, c)
        self.assertEqual(assignment.round_robin_seq, 1)
        self.assertTrue(pickup.status_logs.filter(remarks__icontains='Assigned to collector').exists())

    def test_approve_without_available_collector_keeps_request_approved_unassigned(self):
        make_collector(self.hub, available=False)
        pickup = self.req()
        self.assertIsNone(services.approve_request(pickup))
        pickup.refresh_from_db()
        self.assertEqual(pickup.request_status, S.APPROVED)
        self.assertIsNone(services.current_assignment(pickup))

    def test_reject_needs_a_reason(self):
        pickup = self.req()
        with self.assertRaises(WorkflowError):
            services.reject_request(pickup, '   ')
        services.reject_request(pickup, 'Too far')
        pickup.refresh_from_db()
        self.assertEqual(pickup.request_status, S.REJECTED)
        self.assertTrue(pickup.status_logs.filter(new_status='REJECTED', remarks='Too far').exists())

    def test_cannot_approve_twice(self):
        make_collector(self.hub)
        pickup = self.req()
        services.approve_request(pickup)
        with self.assertRaises(WorkflowError):
            services.approve_request(pickup)

    # ---- Round-Robin
    def test_round_robin_cycles_in_order_and_wraps(self):
        a, b, c = (make_collector(self.hub) for _ in range(3))
        got = [services.approve_request(self.req()).collector for _ in range(5)]
        self.assertEqual(got, [a, b, c, a, b])

    def test_round_robin_skips_unavailable_collectors(self):
        a, b, c = (make_collector(self.hub) for _ in range(3))
        b.availability_status = 'UNAVAILABLE'
        b.save()
        got = [services.approve_request(self.req()).collector for _ in range(4)]
        self.assertEqual(got, [a, c, a, c])

    def test_round_robin_ignores_pending_collectors_and_other_hubs(self):
        other = make_hub('Other')
        make_collector(other)
        make_collector(self.hub, assoc='PENDING')
        ok = make_collector(self.hub)
        self.assertEqual(services.approve_request(self.req()).collector, ok)

    def test_round_robin_sequence_is_per_hub_and_increasing(self):
        make_collector(self.hub)
        seqs = [services.approve_request(self.req()).round_robin_seq for _ in range(3)]
        self.assertEqual(seqs, [1, 2, 3])
        other = make_hub('Other')
        make_collector(other)
        o = make_request(self.customer, other, self.mr)
        self.assertEqual(services.approve_request(o).round_robin_seq, 1)

    def test_assign_later_after_collector_becomes_available(self):
        c = make_collector(self.hub, available=False)
        pickup = self.req()
        services.approve_request(pickup)
        services.set_availability(self.hub, c, True)
        self.assertEqual(services.assign_round_robin(pickup).collector, c)

    # ---- reassign
    def test_reassign_keeps_history(self):
        a, b = make_collector(self.hub), make_collector(self.hub)
        pickup = self.req()
        services.approve_request(pickup)
        services.reassign_request(pickup, b)
        statuses = list(pickup.assignments.values_list('assignment_status', flat=True))
        self.assertEqual(statuses, ['REASSIGNED', 'ASSIGNED'])
        self.assertEqual(services.current_assignment(pickup).collector, b)

    def test_cannot_reassign_to_unavailable_or_same_or_foreign_collector(self):
        a, b = make_collector(self.hub), make_collector(self.hub, available=False)
        stranger = make_collector(make_hub('Other'))
        pickup = self.req()
        services.approve_request(pickup)
        for target in (a, b, stranger):
            with self.assertRaises(WorkflowError):
                services.reassign_request(pickup, target)

    def test_cannot_reassign_after_pickup_started(self):
        a, b = make_collector(self.hub), make_collector(self.hub)
        pickup = self.req()
        services.approve_request(pickup)
        col.start_pickup(pickup, a)
        with self.assertRaises(WorkflowError):
            services.reassign_request(pickup, b)

    # ---- verify
    def test_verify_adds_actual_weight_to_inventory_and_completes(self):
        c = make_collector(self.hub)
        pickup = self.req(qty='5')
        services.approve_request(pickup)
        col.start_pickup(pickup, c)
        col.record_collection(pickup, c, {pickup.items.first().request_item_id: Decimal('4.50')})
        col.complete_payment(pickup, c)
        col.submit_to_hub(pickup, c)
        services.verify_and_complete(pickup, 'looks good')
        pickup.refresh_from_db()
        self.assertEqual(pickup.request_status, S.COMPLETED)
        self.assertEqual(HubInventory.objects.get(hub=self.hub, material=self.mr[0]).quantity, Decimal('4.50'))
        self.assertEqual(pickup.assignments.first().assignment_status, 'COMPLETED')

    def test_inventory_accumulates_across_requests(self):
        c = make_collector(self.hub)
        for qty in ('3', '2'):
            p = self.req(kind='DONATE', qty=qty)
            services.approve_request(p)
            col.start_pickup(p, c)
            col.record_collection(p, c, {p.items.first().request_item_id: Decimal(qty)})
            col.submit_to_hub(p, c)
            services.verify_and_complete(p)
        self.assertEqual(HubInventory.objects.get(hub=self.hub).quantity, Decimal('5.00'))

    def test_cannot_verify_before_submission(self):
        pickup = self.req()
        with self.assertRaises(WorkflowError):
            services.verify_and_complete(pickup)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class HubViewTests(TestCase):
    def setUp(self):
        self.hub = make_hub()
        self.other_hub = make_hub('Other Hub')
        self.customer = make_customer()
        self.mr = make_material()
        self.pickup = make_request(self.customer, self.hub, self.mr)
        self.foreign = make_request(self.customer, self.other_hub, self.mr)

    def login(self, user):
        self.client.login(username=user.email, password=PASSWORD)

    def test_pages_open_for_the_hub(self):
        self.login(self.hub.user)
        for name in ('accounts:hub_dashboard', 'hubs:requests', 'hubs:collectors', 'hubs:associations', 'hubs:inventory'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertContains(self.client.get(reverse('hubs:request_detail', args=[self.pickup.pk])), 'Approve request')

    def test_hub_cannot_see_or_change_another_hubs_request(self):
        self.login(self.hub.user)
        self.assertEqual(self.client.get(reverse('hubs:request_detail', args=[self.foreign.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('hubs:request_approve', args=[self.foreign.pk])).status_code, 404)
        self.foreign.refresh_from_db()
        self.assertEqual(self.foreign.request_status, S.REQUESTED)

    def test_other_roles_are_blocked(self):
        for user in (self.customer.user, make_collector(self.hub).user):
            self.client.logout()
            self.login(user)
            self.assertEqual(self.client.get(reverse('hubs:requests')).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('hubs:requests')).status_code, 302)   # sent to login

    def test_approve_via_site(self):
        make_collector(self.hub)
        self.login(self.hub.user)
        response = self.client.post(reverse('hubs:request_approve', args=[self.pickup.pk]), follow=True)
        self.assertContains(response, 'assigned to')
        self.pickup.refresh_from_db()
        self.assertEqual(self.pickup.request_status, S.APPROVED)

    def test_get_does_not_change_anything(self):
        self.login(self.hub.user)
        self.assertEqual(self.client.get(reverse('hubs:request_approve', args=[self.pickup.pk])).status_code, 405)

    def test_collector_join_request_approval(self):
        pending = make_collector(self.hub, assoc='PENDING')
        assoc = pending.hub_associations.get()
        self.login(self.hub.user)
        self.client.post(reverse('hubs:association_respond', args=[assoc.pk, 'approve']))
        pending.user.refresh_from_db()
        self.assertEqual(pending.user.account_status, User.AccountStatus.APPROVED)
        self.assertEqual(self.client.post(reverse('hubs:association_respond', args=[assoc.pk, 'bogus'])).status_code, 404)

    def test_hub_cannot_toggle_availability_of_another_hubs_collector(self):
        foreign = make_collector(self.other_hub)
        self.login(self.hub.user)
        response = self.client.post(reverse('hubs:collector_availability', args=[foreign.pk]), {'available': '0'})
        self.assertEqual(response.status_code, 404)
