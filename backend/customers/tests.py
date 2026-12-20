"""Module 2 tests: run with  python manage.py test customers catalog"""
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

from accounts.models import AdminProfile, CollectionHub, Customer, User
from catalog.models import MaterialRate, ScrapMaterial
from .models import PickupRequest, RequestItem, RequestPhoto
from .services import calculate_final_values, change_request_status, find_hubs

TEMP_MEDIA = tempfile.mkdtemp()
PASSWORD = 'Str0ng#Pass2026'


def image_file(name='scrap.png'):
    """A real (tiny) PNG, so Django's image validation accepts it."""
    buffer = io.BytesIO()
    Image.new('RGB', (8, 8), 'green').save(buffer, 'PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


def make_customer(email='c@test.com', pin='411004'):
    user = User.objects.create_user(email, 'Test Customer', '9876543210', PASSWORD,
                                    role=User.Role.CUSTOMER, account_status=User.AccountStatus.ACTIVE)
    return Customer.objects.create(user=user, address='5 FC Road', city='Pune', pin_code=pin)


def make_hub(name='Kothrud Hub', area='Kothrud', pin='411038', status=CollectionHub.ApprovalStatus.APPROVED, n=[0]):
    n[0] += 1
    user = User.objects.create_user(f'hub{n[0]}@test.com', name + ' Manager', '9876500000', PASSWORD,
                                    role=User.Role.COLLECTION_HUB, account_status=User.AccountStatus.ACTIVE)
    return CollectionHub.objects.create(user=user, hub_name=name, address='1 Test Rd', area=area,
                                        pin_code=pin, approval_status=status)


def make_material(name, buying=None, market=None, **rate_kwargs):
    material = ScrapMaterial.objects.create(material_name=name)
    if buying is not None:
        MaterialRate.objects.create(
            material=material, market_rate=Decimal(market or buying), company_buying_rate=Decimal(buying),
            effective_from=rate_kwargs.pop('effective_from', timezone.localdate()), **rate_kwargs)
    return material


def future(hours=24):
    return (timezone.localtime() + timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M')


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class CustomerModuleBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.customer = make_customer()
        self.hub = make_hub()
        self.paper = make_material('Paper', buying='12.00', market='14.00')
        self.iron = make_material('Iron', buying='32.00', market='36.00')
        self.client.login(username='c@test.com', password=PASSWORD)

    def post_request(self, hub=None, request_type='SELL', **overrides):
        data = {
            'request_type': request_type,
            'pickup_address': '5 FC Road, Pune',
            'preferred_datetime': future(),
            f'use_{self.paper.pk}': 'on', f'qty_{self.paper.pk}': '10',
            f'photo_{self.paper.pk}': image_file('paper.png'),
        }
        data.update(overrides)
        hub = hub or self.hub
        return self.client.post(reverse('customers:create_request', args=[hub.hub_id]), data)


class AccessControlTests(CustomerModuleBase):
    URL_NAMES = ['customers:rates', 'customers:find_hubs', 'customers:request_history']

    def test_anonymous_users_are_sent_to_login(self):
        self.client.logout()
        for name in self.URL_NAMES:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn('/login/', response['Location'])

    def test_other_roles_get_403(self):
        self.client.logout()
        self.client.login(username=self.hub.user.email, password=PASSWORD)
        for name in self.URL_NAMES:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_customer_can_open_every_page(self):
        for name in self.URL_NAMES + ['customers:dashboard']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_login_redirect_lands_on_the_real_customer_dashboard(self):
        response = self.client.get(reverse('accounts:customer_dashboard'))
        self.assertContains(response, 'Total earned')


class RatesPageTests(CustomerModuleBase):
    def test_lists_materials_with_market_and_buying_rates(self):
        response = self.client.get(reverse('customers:rates'))
        self.assertContains(response, 'Paper')
        self.assertContains(response, '12.00')      # buying rate
        self.assertContains(response, '14.00')      # market rate

    def test_expired_and_future_rates_are_not_shown_as_current(self):
        glass = make_material('Glass')
        today = timezone.localdate()
        MaterialRate.objects.create(material=glass, market_rate=5, company_buying_rate=1,
                                    effective_from=today - timedelta(days=30), effective_to=today - timedelta(days=1))
        MaterialRate.objects.create(material=glass, market_rate=9, company_buying_rate=7,
                                    effective_from=today + timedelta(days=5))
        response = self.client.get(reverse('customers:rates'))
        self.assertContains(response, 'Rate not set yet')

    def test_newest_rate_wins_when_two_start_the_same_day(self):
        MaterialRate.objects.create(material=self.paper, market_rate=15, company_buying_rate=13,
                                    effective_from=timezone.localdate())      # added after the 12.00 one
        response = self.client.get(reverse('customers:rates'))
        self.assertContains(response, '13.00/kg')
        self.assertNotContains(response, '12.00/kg')

    def test_older_rate_does_not_replace_a_newer_one(self):
        MaterialRate.objects.create(material=self.paper, market_rate=99, company_buying_rate=88,
                                    effective_from=timezone.localdate() - timedelta(days=30))
        self.assertContains(self.client.get(reverse('customers:rates')), '12.00/kg')


class HubSearchTests(CustomerModuleBase):
    def setUp(self):
        super().setUp()
        self.deccan = make_hub('Deccan Hub', area='Deccan', pin='411004')
        self.pending = make_hub('Pending Hub', area='Deccan', pin='411004',
                                status=CollectionHub.ApprovalStatus.PENDING)

    def test_exact_pin_ranks_before_nearby(self):
        names = [hub.hub_name for hub, _ in find_hubs('411004')]
        self.assertEqual(names[0], 'Deccan Hub')
        self.assertIn('Kothrud Hub', names)           # same PIN region (411...)

    def test_area_search_is_case_insensitive(self):
        self.assertEqual([h.hub_name for h, _ in find_hubs('kothrud')], ['Kothrud Hub'])

    def test_unapproved_hubs_never_appear(self):
        names = [hub.hub_name for hub, _ in find_hubs('411004')] + [hub.hub_name for hub, _ in find_hubs('Deccan')]
        self.assertNotIn('Pending Hub', names)

    def test_other_region_is_not_nearby(self):
        make_hub('Mumbai Hub', area='Andheri', pin='400053')
        self.assertNotIn('Mumbai Hub', [h.hub_name for h, _ in find_hubs('411004')])

    def test_page_starts_with_customers_own_pin_and_can_be_changed(self):
        response = self.client.get(reverse('customers:find_hubs'))
        self.assertContains(response, 'Deccan Hub')
        response = self.client.get(reverse('customers:find_hubs'), {'q': 'zzzz'})
        self.assertContains(response, 'No approved hubs found')


class CreateRequestTests(CustomerModuleBase):
    def test_form_page_shows_hub_and_materials(self):
        response = self.client.get(reverse('customers:create_request', args=[self.hub.hub_id]))
        self.assertContains(response, 'Kothrud Hub')
        self.assertContains(response, 'Paper')
        self.assertContains(response, 'Iron')

    def test_unapproved_hub_cannot_be_selected(self):
        pending = make_hub('Pending Hub', status=CollectionHub.ApprovalStatus.PENDING)
        response = self.client.get(reverse('customers:create_request', args=[pending.hub_id]))
        self.assertEqual(response.status_code, 404)

    def test_sell_request_saves_estimate_rate_photo_and_first_log(self):
        response = self.post_request()
        pickup = PickupRequest.objects.get()
        self.assertRedirects(response, reverse('customers:request_detail', args=[pickup.request_id]))
        self.assertEqual(pickup.customer, self.customer)
        self.assertEqual(pickup.hub, self.hub)
        self.assertEqual(pickup.request_status, 'REQUESTED')
        item = pickup.items.get()
        self.assertEqual(item.approx_quantity, Decimal('10.00'))
        self.assertEqual(item.applied_buying_rate, Decimal('12.00'))
        self.assertEqual(item.estimated_value, Decimal('120.00'))       # 10 kg x Rs 12
        self.assertIsNone(item.actual_weight)
        self.assertEqual(item.photos.count(), 1)
        log = pickup.status_logs.get()
        self.assertEqual((log.old_status, log.new_status), (None, 'REQUESTED'))

    def test_multiple_materials_each_with_own_photo(self):
        self.post_request(**{
            f'use_{self.iron.pk}': 'on', f'qty_{self.iron.pk}': '2.5',
            f'photo_{self.iron.pk}': image_file('iron.png'),
        })
        pickup = PickupRequest.objects.get()
        self.assertEqual(pickup.items.count(), 2)
        self.assertEqual(RequestPhoto.objects.count(), 2)
        self.assertEqual(pickup.estimated_total, Decimal('200.00'))    # 120 + 2.5 x 32

    def test_estimate_is_rounded_half_up(self):
        material = make_material('Wire', buying='0.35')
        self.post_request(**{f'use_{self.paper.pk}': '', f'use_{material.pk}': 'on',
                             f'qty_{material.pk}': '1.5', f'photo_{material.pk}': image_file()})
        self.assertEqual(RequestItem.objects.get().estimated_value, Decimal('0.53'))   # 0.525 -> 0.53

    def test_donate_request_has_no_money_fields(self):
        self.post_request(request_type='DONATE')
        item = RequestItem.objects.get()
        self.assertIsNone(item.estimated_value)
        self.assertIsNone(item.applied_buying_rate)
        self.assertIsNone(PickupRequest.objects.get().estimated_total)

    def test_donate_works_for_material_without_a_rate(self):
        nobuy = make_material('Wood')
        self.post_request(request_type='DONATE', **{
            f'use_{self.paper.pk}': '', f'use_{nobuy.pk}': 'on', f'qty_{nobuy.pk}': '3',
            f'photo_{nobuy.pk}': image_file()})
        self.assertEqual(PickupRequest.objects.count(), 1)

    def test_sell_is_blocked_for_material_without_a_rate(self):
        nobuy = make_material('Wood')
        response = self.post_request(**{
            f'use_{self.paper.pk}': '', f'use_{nobuy.pk}': 'on', f'qty_{nobuy.pk}': '3',
            f'photo_{nobuy.pk}': image_file()})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No buying rate is set for Wood')
        self.assertEqual(PickupRequest.objects.count(), 0)

    def test_validation_errors_save_nothing(self):
        cases = {
            'no material': {f'use_{self.paper.pk}': ''},
            'zero quantity': {f'qty_{self.paper.pk}': '0'},
            'missing quantity': {f'qty_{self.paper.pk}': ''},
            'negative quantity': {f'qty_{self.paper.pk}': '-4'},
            'missing photo': {f'photo_{self.paper.pk}': ''},
            'not an image': {f'photo_{self.paper.pk}': SimpleUploadedFile('a.png', b'not really an image')},
            'past time': {'preferred_datetime': (timezone.localtime() - timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M')},
            'blank address': {'pickup_address': ''},
            'bad type': {'request_type': 'GIFT'},
        }
        for label, override in cases.items():
            response = self.post_request(**override)
            self.assertEqual(response.status_code, 200, label)
            self.assertEqual(PickupRequest.objects.count(), 0, label)

    def test_oversized_photo_is_rejected(self):
        big = SimpleUploadedFile('big.png', image_file().read() + b'0' * (5 * 1024 * 1024 + 10), content_type='image/png')
        response = self.post_request(**{f'photo_{self.paper.pk}': big})
        self.assertContains(response, 'smaller than 5 MB')
        self.assertEqual(PickupRequest.objects.count(), 0)


class HistoryAndDetailTests(CustomerModuleBase):
    def setUp(self):
        super().setUp()
        self.post_request()
        self.pickup = PickupRequest.objects.get()

    def test_history_lists_own_requests_with_filters(self):
        response = self.client.get(reverse('customers:request_history'))
        self.assertContains(response, f'#{self.pickup.request_id}')
        self.assertContains(self.client.get(reverse('customers:request_history'), {'filter': 'active'}),
                            f'#{self.pickup.request_id}')
        self.assertNotContains(self.client.get(reverse('customers:request_history'), {'filter': 'completed'}),
                               f'#{self.pickup.request_id}')

    def test_history_shows_only_my_requests(self):
        other = make_customer('other@test.com')
        change_request_status(self.pickup, 'APPROVED')
        PickupRequest.objects.create(customer=other, hub=self.hub, request_type='DONATE',
                                     preferred_datetime=timezone.now(), pickup_address='Elsewhere')
        response = self.client.get(reverse('customers:request_history'))
        self.assertNotContains(response, 'Elsewhere')

    def test_cannot_open_another_customers_request(self):
        self.client.logout()
        make_customer('other@test.com')
        self.client.login(username='other@test.com', password=PASSWORD)
        for name in ('customers:request_detail', 'customers:request_status'):
            self.assertEqual(self.client.get(reverse(name, args=[self.pickup.request_id])).status_code, 404, name)

    def test_detail_shows_estimate_and_waiting_note_before_weighing(self):
        response = self.client.get(reverse('customers:request_detail', args=[self.pickup.request_id]))
        self.assertContains(response, '120.00')
        self.assertContains(response, 'Not weighed yet')
        self.assertContains(response, 'final amount is calculated')

    def test_tracker_reflects_latest_status(self):
        change_request_status(self.pickup, 'APPROVED', 'Hub accepted')
        change_request_status(self.pickup, 'ON_THE_WAY')
        response = self.client.get(reverse('customers:request_detail', args=[self.pickup.request_id]))
        self.assertContains(response, 'Collector on the way')
        self.assertContains(response, 'Hub accepted')
        steps = {code: state for code, _, state in response.context['steps']}
        self.assertEqual(steps['REQUESTED'], 'done')
        self.assertEqual(steps['ON_THE_WAY'], 'current')
        self.assertEqual(steps['COMPLETED'], 'todo')

    def test_status_json_endpoint(self):
        change_request_status(self.pickup, 'APPROVED')
        data = self.client.get(reverse('customers:request_status', args=[self.pickup.request_id])).json()
        self.assertEqual(data['status'], 'APPROVED')
        self.assertEqual(data['log_count'], 2)

    def test_rejected_request_shows_reason_and_no_tracker(self):
        change_request_status(self.pickup, 'REJECTED', 'Too far from this hub')
        response = self.client.get(reverse('customers:request_detail', args=[self.pickup.request_id]))
        self.assertIsNone(response.context['steps'])
        self.assertContains(response, 'rejected by the hub')
        self.assertContains(response, 'Too far from this hub')

    def test_actual_weight_and_final_amount_are_shown_after_collection(self):
        item = self.pickup.items.get()
        item.actual_weight = Decimal('9.50')
        item.save()
        self.assertEqual(calculate_final_values(self.pickup), 1)
        change_request_status(self.pickup, 'COMPLETED')
        response = self.client.get(reverse('customers:request_detail', args=[self.pickup.request_id]))
        self.assertContains(response, '9.50 kg')
        self.assertContains(response, '114.00')                       # 9.5 x 12 (rate saved at request time)
        self.assertNotContains(response, 'final amount is calculated')

    def test_final_amount_uses_the_rate_saved_at_request_time(self):
        MaterialRate.objects.create(material=self.paper, market_rate=50, company_buying_rate=40,
                                    effective_from=timezone.localdate() + timedelta(days=1))
        item = self.pickup.items.get()
        item.actual_weight = Decimal('10')
        item.save()
        calculate_final_values(self.pickup)
        item.refresh_from_db()
        self.assertEqual(item.final_value, Decimal('120.00'))


class DashboardTests(CustomerModuleBase):
    def test_dashboard_counts_and_earnings(self):
        self.post_request()
        self.post_request(request_type='DONATE')
        sell = PickupRequest.objects.get(request_type='SELL')
        item = sell.items.get()
        item.actual_weight = Decimal('10')
        item.save()
        calculate_final_values(sell)
        change_request_status(sell, 'COMPLETED')
        response = self.client.get(reverse('customers:dashboard'))
        self.assertEqual(response.context['total_requests'], 2)
        self.assertEqual(response.context['active_requests'], 1)        # the donate is still open
        self.assertEqual(response.context['completed_requests'], 1)
        self.assertEqual(response.context['total_earned'], Decimal('120.00'))


class ServiceTests(CustomerModuleBase):
    def test_change_status_writes_log_and_ignores_repeats(self):
        self.post_request()
        pickup = PickupRequest.objects.get()
        change_request_status(pickup, 'APPROVED', 'ok')
        change_request_status(pickup, 'APPROVED')                       # same status again: no new log
        self.assertEqual(pickup.status_logs.count(), 2)
        self.assertEqual(pickup.status_logs.last().remarks, 'ok')

    def test_unknown_status_is_refused(self):
        self.post_request()
        with self.assertRaises(ValueError):
            change_request_status(PickupRequest.objects.get(), 'FLYING')

    def test_status_values_match_the_data_dictionary(self):
        self.assertEqual(
            set(PickupRequest.Status.values),
            {'REQUESTED', 'APPROVED', 'REJECTED', 'ON_THE_WAY', 'COLLECTED', 'SUBMITTED_TO_HUB', 'COMPLETED'})
