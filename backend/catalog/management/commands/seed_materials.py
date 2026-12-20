"""
python manage.py seed_materials

Adds sample scrap materials and today's rates (Rs per kg) so the Customer module has data to show.
Safe to run many times. DEMO DATA ONLY - the Admin manages the real rates.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from catalog.models import MaterialRate, ScrapMaterial

# name, description, market rate, company buying rate
SAMPLE = [
    ('Paper', 'Newspapers, magazines, office paper', '14.00', '12.00'),
    ('Cardboard', 'Boxes and corrugated sheets', '10.00', '8.00'),
    ('Plastic', 'Bottles, containers, hard plastic', '20.00', '17.00'),
    ('Iron', 'Iron and steel scrap', '36.00', '32.00'),
    ('Aluminium', 'Cans, utensils, window frames', '125.00', '110.00'),
    ('Copper', 'Wires, pipes, utensils', '650.00', '600.00'),
    ('E-waste', 'Old phones, chargers, small electronics', '30.00', '25.00'),
]


class Command(BaseCommand):
    help = 'Create sample scrap materials and current rates.'

    def handle(self, *args, **options):
        today = timezone.localdate()
        created = 0
        for name, description, market, buying in SAMPLE:
            material, new = ScrapMaterial.objects.get_or_create(
                material_name=name, defaults={'description': description})
            if not material.rates.exists():
                MaterialRate.objects.create(
                    material=material, market_rate=Decimal(market),
                    company_buying_rate=Decimal(buying), effective_from=today)
                created += 1
        self.stdout.write(self.style.SUCCESS(f'Materials ready ({len(SAMPLE)} total, {created} new rates added).'))
