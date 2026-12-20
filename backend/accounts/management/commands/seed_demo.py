"""
python manage.py seed_demo

Creates one demo account per role so the demo starts with something to log in to.
Safe to run many times (it skips accounts that already exist). DEMO ONLY.
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import (
    AdminProfile, CollectionHub, Customer, HubCollector, ScrapCollector, User,
)

DEMO_ACCOUNTS = [
    ('Admin',     'admin@waste2worth.com',     'Admin@12345'),
    ('Hub',       'hub@waste2worth.com',       'Hub@12345'),
    ('Hub 2',     'hub2@waste2worth.com',      'Hub2@12345'),
    ('Collector', 'collector@waste2worth.com', 'Collector@12345'),
    ('Customer',  'customer@waste2worth.com',  'Customer@12345'),
]


class Command(BaseCommand):
    help = 'Create demo Admin, Hub, Collector and Customer accounts.'

    @transaction.atomic
    def handle(self, *args, **options):
        # Admin (admins are never created through the public site)
        if not User.objects.filter(email='admin@waste2worth.com').exists():
            User.objects.create_superuser('admin@waste2worth.com', 'Platform Admin', '9000000001', 'Admin@12345')

        admin_profile = AdminProfile.objects.get(user__email='admin@waste2worth.com')

        # Approved hub
        if not User.objects.filter(email='hub@waste2worth.com').exists():
            hub_user = User.objects.create_user(
                'hub@waste2worth.com', 'Kothrud Hub Manager', '9000000002', 'Hub@12345',
                role=User.Role.COLLECTION_HUB, account_status=User.AccountStatus.APPROVED)
            CollectionHub.objects.create(
                user=hub_user, hub_name='Kothrud Scrap Hub', address='12 Paud Road',
                area='Kothrud', pin_code='411038',
                approval_status=CollectionHub.ApprovalStatus.APPROVED, approved_by_admin=admin_profile)
        hub = CollectionHub.objects.get(user__email='hub@waste2worth.com')

        # A second approved hub in the customer's own PIN code (so hub search shows a choice)
        if not User.objects.filter(email='hub2@waste2worth.com').exists():
            hub2_user = User.objects.create_user(
                'hub2@waste2worth.com', 'Deccan Hub Manager', '9000000005', 'Hub2@12345',
                role=User.Role.COLLECTION_HUB, account_status=User.AccountStatus.APPROVED)
            CollectionHub.objects.create(
                user=hub2_user, hub_name='Deccan Eco Hub', address='8 FC Road',
                area='Deccan', pin_code='411004',
                approval_status=CollectionHub.ApprovalStatus.APPROVED, approved_by_admin=admin_profile)

        # Approved collector linked to that hub
        if not User.objects.filter(email='collector@waste2worth.com').exists():
            col_user = User.objects.create_user(
                'collector@waste2worth.com', 'Ravi Patil', '9000000003', 'Collector@12345',
                role=User.Role.SCRAP_COLLECTOR, account_status=User.AccountStatus.APPROVED)
            collector = ScrapCollector.objects.create(user=col_user, vehicle_no='MH12AB1234')
            HubCollector.objects.create(
                collector=collector, hub=hub,
                association_status=HubCollector.AssociationStatus.APPROVED)

        # Customer
        if not User.objects.filter(email='customer@waste2worth.com').exists():
            cust_user = User.objects.create_user(
                'customer@waste2worth.com', 'Rhea Kapoor', '9000000004', 'Customer@12345',
                role=User.Role.CUSTOMER, account_status=User.AccountStatus.ACTIVE)
            Customer.objects.create(user=cust_user, address='5 FC Road', city='Pune', pin_code='411004')

        # Sample scrap materials and rates for the Customer module
        call_command('seed_materials', stdout=self.stdout)

        self.stdout.write(self.style.SUCCESS('Demo accounts ready:'))
        for role, email, password in DEMO_ACCOUNTS:
            self.stdout.write(f'  {role:<10} {email:<28} {password}')
