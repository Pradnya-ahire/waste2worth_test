"""
python manage.py seed_sample_requests

Adds extra demo people and a handful of pickup requests at different stages, created through the real
services (so status logs, Round-Robin and payments are exactly what the live site would produce).
Called by `seed_demo`. Safe to run again: it does nothing if sample requests already exist. DEMO ONLY.
"""
import io
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import CollectionHub, Customer, HubCollector, ScrapCollector, User
from catalog.models import ScrapMaterial
from catalog.services import get_current_rate
from collectors import services as col
from customers.models import PickupRequest
from customers.services import create_pickup_request
from hubs import services as hub_services

PASSWORD = 'Demo@12345'


def _photo(name):
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (64, 64), (60, 140, 80)).save(buf, 'PNG')
    return ContentFile(buf.getvalue(), name=name)


class Command(BaseCommand):
    help = 'Create extra demo collectors/customers and sample pickup requests at every stage.'

    @transaction.atomic
    def handle(self, *args, **options):
        if PickupRequest.objects.exists():
            self.stdout.write('Sample requests skipped (requests already exist).')
            return
        hub = CollectionHub.objects.get(user__email='hub@waste2worth.com')
        hub.refresh_from_db()

        # more collectors for Round-Robin: Ravi (from seed_demo) + Sunil + Meena, Imran waits for approval
        def collector(email, name, phone, vehicle, assoc, available=True):
            user = User.objects.create_user(
                email, name, phone, PASSWORD, role=User.Role.SCRAP_COLLECTOR,
                account_status=(User.AccountStatus.APPROVED if assoc == 'APPROVED' else User.AccountStatus.PENDING))
            profile = ScrapCollector.objects.create(
                user=user, vehicle_no=vehicle,
                availability_status='AVAILABLE' if available else 'UNAVAILABLE')
            HubCollector.objects.create(collector=profile, hub=hub, association_status=assoc)
            return profile
        collector('sunil@waste2worth.com', 'Sunil Gaikwad', '9000000011', 'MH12CD5678', 'APPROVED')
        collector('meena@waste2worth.com', 'Meena Jadhav', '9000000012', 'MH14EF9012', 'APPROVED', available=False)
        collector('imran@waste2worth.com', 'Imran Khan', '9000000013', 'MH12GH3456', 'PENDING')

        # a hub still waiting for the Admin
        pending_user = User.objects.create_user(
            'wakad@waste2worth.com', 'Sana Shaikh', '9000000014', PASSWORD,
            role=User.Role.COLLECTION_HUB, account_status=User.AccountStatus.PENDING)
        CollectionHub.objects.create(user=pending_user, hub_name='Wakad ReCycle Point', address='21 Datta Mandir Road',
                                     area='Wakad', pin_code='411057')

        # more customers
        def customer(email, name, phone, address, pin):
            user = User.objects.create_user(email, name, phone, PASSWORD, role=User.Role.CUSTOMER,
                                            account_status=User.AccountStatus.ACTIVE)
            return Customer.objects.create(user=user, address=address, city='Pune', pin_code=pin)
        rhea = Customer.objects.get(user__email='customer@waste2worth.com')
        karan = customer('karan@waste2worth.com', 'Karan Mehta', '9000000021', '14 Paud Road', '411038')
        pooja = customer('pooja@waste2worth.com', 'Pooja Nair', '9000000022', '7 Mayur Colony', '411038')

        mats = {m.material_name: m for m in ScrapMaterial.objects.all()}
        now = timezone.now()

        def make(cust, kind, items, days=1, hours=10):
            rows = [{'material': mats[n], 'quantity': Decimal(q), 'photo': _photo(f'{n}.png'),
                     'rate': get_current_rate(mats[n])} for n, q in items]
            return create_pickup_request(
                customer=cust, hub=hub, request_type=kind, pickup_address=f'{cust.address}, Pune {cust.pin_code}',
                preferred_datetime=now + timedelta(days=days, hours=hours - now.hour), items=rows)

        def weigh(pickup, factor):
            return {f'weight_{i.request_item_id}': str((i.approx_quantity * Decimal(factor)).quantize(Decimal('0.01')))
                    for i in pickup.items.all()}

        def run_to(pickup, stage):
            """Push a request through the real workflow up to `stage`."""
            if stage == 'new':
                return
            hub_services.approve_request(pickup)
            if stage == 'approved':
                return
            assignment = hub_services.current_assignment(pickup)
            c = assignment.collector
            col.start_pickup(pickup, c)
            if stage == 'on_the_way':
                return
            col.record_collection(pickup, c, col.parse_weights(pickup, weigh(pickup, '0.95')))
            if stage == 'collected':
                return
            if pickup.is_sell:
                col.complete_payment(pickup, c)
            col.submit_to_hub(pickup, c)
            if stage == 'submitted':
                return
            hub_services.verify_and_complete(pickup)

        run_to(make(rhea, 'SELL', [('Paper', '10'), ('Plastic', '4.5')], days=-3), 'done')
        run_to(make(karan, 'DONATE', [('Cardboard', '6')], days=-2), 'done')
        run_to(make(pooja, 'SELL', [('Iron', '12')], days=-1), 'submitted')
        run_to(make(rhea, 'SELL', [('E-waste', '3')], days=0, hours=15), 'collected')
        run_to(make(karan, 'SELL', [('Aluminium', '2.5'), ('Copper', '1')], days=0, hours=17), 'on_the_way')
        run_to(make(pooja, 'DONATE', [('Paper', '8')], days=1), 'approved')
        run_to(make(rhea, 'SELL', [('Plastic', '7')], days=1, hours=12), 'new')
        run_to(make(karan, 'DONATE', [('Iron', '20')], days=2), 'new')
        rejected = make(pooja, 'SELL', [('Cardboard', '2')], days=2)
        hub_services.reject_request(rejected, 'Quantity too small for a pickup')

        self.stdout.write(self.style.SUCCESS('Sample requests created at every stage.'))
