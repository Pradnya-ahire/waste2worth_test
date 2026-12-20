"""Module 4 tests."""
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from customers.models import PickupRequest
from hubs import services as hub_services
from hubs.services import WorkflowError
from hubs.tests import (PASSWORD, TEMP_MEDIA, make_collector, make_customer, make_hub, make_material,
                        make_request)
from . import services
from .models import Payment

S = PickupRequest.Status


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class CollectorFlowTests(TestCase):
    def setUp(self):
        self.hub = make_hub()
        self.c1 = make_collector(self.hub)
        self.c2 = make_collector(self.hub)
        self.customer = make_customer()
        self.mr = make_material(buying='10.00')

    def sell(self, qty='5'):
        pickup = make_request(self.customer, self.hub, self.mr, 'SELL', qty)
        hub_services.approve_request(pickup)
        return pickup

    def weight(self, pickup, kg):
        return {pickup.items.first().request_item_id: Decimal(kg)}

    def test_full_sell_flow_and_amount_uses_actual_weight(self):
        pickup = self.sell('5')                       # estimate 5 kg x 10 = 50
        owner = hub_services.current_assignment(pickup).collector
        services.start_pickup(pickup, owner)
        services.record_collection(pickup, owner, self.weight(pickup, '4.25'))
        pickup.refresh_from_db()
        self.assertEqual(pickup.request_status, S.COLLECTED)
        self.assertEqual(pickup.final_total, Decimal('42.50'))      # 4.25 x 10
        self.assertEqual(pickup.estimated_total, Decimal('50.00'))
        payment = Payment.objects.get(request=pickup)
        self.assertEqual((payment.amount, payment.payment_status, payment.payment_mode),
                         (Decimal('42.50'), 'PENDING', 'CASH'))
        services.complete_payment(pickup, owner)
        payment.refresh_from_db()
        self.assertEqual(payment.payment_status, 'PAYMENT_COMPLETED')
        self.assertIsNotNone(payment.paid_at)
        services.submit_to_hub(pickup, owner)
        pickup.refresh_from_db()
        self.assertEqual(pickup.request_status, S.SUBMITTED_TO_HUB)

    def test_rate_change_after_request_does_not_change_amount(self):
        pickup = self.sell('5')
        rate = self.mr[1]
        rate.company_buying_rate = Decimal('99.00')
        rate.save()
        owner = hub_services.current_assignment(pickup).collector
        services.start_pickup(pickup, owner)
        services.record_collection(pickup, owner, self.weight(pickup, '2'))
        self.assertEqual(pickup.final_total, Decimal('20.00'))

    def test_cannot_submit_sell_before_payment(self):
        pickup = self.sell()
        owner = hub_services.current_assignment(pickup).collector
        services.start_pickup(pickup, owner)
        services.record_collection(pickup, owner, self.weight(pickup, '5'))
        with self.assertRaises(WorkflowError):
            services.submit_to_hub(pickup, owner)

    def test_donate_has_no_payment(self):
        pickup = make_request(self.customer, self.hub, self.mr, 'DONATE', '3')
        hub_services.approve_request(pickup)
        owner = hub_services.current_assignment(pickup).collector
        services.start_pickup(pickup, owner)
        services.record_collection(pickup, owner, self.weight(pickup, '3'))
        self.assertFalse(Payment.objects.filter(request=pickup).exists())
        self.assertIsNone(pickup.final_total)
        with self.assertRaises(WorkflowError):
            services.complete_payment(pickup, owner)
        services.submit_to_hub(pickup, owner)            # allowed without payment

    def test_steps_must_follow_the_order(self):
        pickup = self.sell()
        owner = hub_services.current_assignment(pickup).collector
        with self.assertRaises(WorkflowError):
            services.record_collection(pickup, owner, self.weight(pickup, '1'))    # not on the way yet
        services.start_pickup(pickup, owner)
        with self.assertRaises(WorkflowError):
            services.start_pickup(pickup, owner)
        with self.assertRaises(WorkflowError):
            services.complete_payment(pickup, owner)

    def test_only_the_assigned_collector_can_act(self):
        pickup = self.sell()
        owner = hub_services.current_assignment(pickup).collector
        other = self.c2 if owner == self.c1 else self.c1
        with self.assertRaises(WorkflowError):
            services.start_pickup(pickup, other)

    def test_reassigned_collector_loses_access(self):
        pickup = self.sell()
        old = hub_services.current_assignment(pickup).collector
        new = self.c2 if old == self.c1 else self.c1
        hub_services.reassign_request(pickup, new)
        with self.assertRaises(WorkflowError):
            services.start_pickup(pickup, old)
        services.start_pickup(pickup, new)

    def test_weight_validation(self):
        pickup = self.sell()
        item = pickup.items.first()
        for bad in ('', 'abc', '0', '-2'):
            with self.assertRaises(WorkflowError):
                services.parse_weights(pickup, {f'weight_{item.request_item_id}': bad})
        self.assertEqual(services.parse_weights(pickup, {f'weight_{item.request_item_id}': '2.345'}),
                         {item.request_item_id: Decimal('2.35')})

    def test_customer_sees_the_whole_journey_and_final_amount(self):
        pickup = self.sell('5')
        owner = hub_services.current_assignment(pickup).collector
        services.start_pickup(pickup, owner)
        services.record_collection(pickup, owner, self.weight(pickup, '4'))
        services.complete_payment(pickup, owner)
        self.client.login(username=self.customer.user.email, password=PASSWORD)
        page = self.client.get(reverse('customers:request_detail', args=[pickup.pk]))
        self.assertContains(page, '40.00')
        self.assertContains(page, 'Cash payment of Rs 40.00 completed')


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class CollectorViewTests(TestCase):
    def setUp(self):
        self.hub = make_hub()
        self.collector = make_collector(self.hub)
        self.customer = make_customer()
        self.mr = make_material()
        self.pickup = make_request(self.customer, self.hub, self.mr)
        hub_services.approve_request(self.pickup)

    def login(self, user):
        self.client.login(username=user.email, password=PASSWORD)

    def test_pages_and_full_flow_through_the_site(self):
        self.login(self.collector.user)
        for name in ('accounts:collector_dashboard', 'collectors:pickups'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        pk = self.pickup.pk
        self.assertContains(self.client.get(reverse('collectors:pickup_detail', args=[pk])), 'I am on the way')
        self.client.post(reverse('collectors:start', args=[pk]))
        item = self.pickup.items.first()
        self.client.post(reverse('collectors:collect', args=[pk]), {f'weight_{item.request_item_id}': '4'})
        self.assertContains(self.client.get(reverse('collectors:pickup_detail', args=[pk])), 'Payment completed')
        self.client.post(reverse('collectors:pay', args=[pk]))
        self.client.post(reverse('collectors:submit', args=[pk]))
        self.pickup.refresh_from_db()
        self.assertEqual(self.pickup.request_status, S.SUBMITTED_TO_HUB)

    def test_bad_weight_shows_error_and_changes_nothing(self):
        self.login(self.collector.user)
        pk = self.pickup.pk
        self.client.post(reverse('collectors:start', args=[pk]))
        response = self.client.post(reverse('collectors:collect', args=[pk]), {}, follow=True)
        self.assertContains(response, 'Enter a weight')
        self.pickup.refresh_from_db()
        self.assertEqual(self.pickup.request_status, S.ON_THE_WAY)

    def test_collector_cannot_open_someone_elses_pickup(self):
        other = make_collector(self.hub)
        self.login(other.user)
        self.assertEqual(self.client.get(reverse('collectors:pickup_detail', args=[self.pickup.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('collectors:start', args=[self.pickup.pk])).status_code, 404)

    def test_hub_and_customer_cannot_use_collector_pages(self):
        for user in (self.hub.user, self.customer.user):
            self.client.logout()
            self.login(user)
            self.assertEqual(self.client.get(reverse('collectors:pickups')).status_code, 403)
