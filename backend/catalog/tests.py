from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .models import MaterialRate, ScrapMaterial
from .services import get_current_rate


class CurrentRateTests(TestCase):
    def setUp(self):
        self.material = ScrapMaterial.objects.create(material_name='Paper')
        self.today = timezone.localdate()

    def rate(self, buying, start, end=None):
        return MaterialRate.objects.create(material=self.material, market_rate=buying + 2,
                                           company_buying_rate=buying, effective_from=start, effective_to=end)

    def test_no_rate_returns_none(self):
        self.assertIsNone(get_current_rate(self.material))

    def test_future_and_expired_rates_are_ignored(self):
        self.rate(Decimal('9'), self.today + timedelta(days=3))
        self.rate(Decimal('8'), self.today - timedelta(days=9), self.today - timedelta(days=1))
        self.assertIsNone(get_current_rate(self.material))

    def test_rate_that_ends_today_still_applies(self):
        self.rate(Decimal('7'), self.today - timedelta(days=2), self.today)
        self.assertEqual(get_current_rate(self.material).company_buying_rate, Decimal('7'))

    def test_latest_effective_rate_wins(self):
        self.rate(Decimal('10'), self.today - timedelta(days=10))
        self.rate(Decimal('12'), self.today - timedelta(days=1))
        self.assertEqual(get_current_rate(self.material).company_buying_rate, Decimal('12'))


class SeedMaterialsTests(TestCase):
    def test_seed_is_safe_to_run_twice(self):
        call_command('seed_materials', verbosity=0)
        call_command('seed_materials', verbosity=0)
        self.assertEqual(ScrapMaterial.objects.count(), 7)
        self.assertEqual(MaterialRate.objects.count(), 7)
        for material in ScrapMaterial.objects.all():
            rate = get_current_rate(material)
            self.assertLess(rate.company_buying_rate, rate.market_rate)
