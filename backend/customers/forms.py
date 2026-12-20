"""
The Sell / Donate request form.

Besides the 3 normal fields (type, address, time) it creates THREE extra fields for every
scrap material in the database:  use_<id> (tick box), qty_<id> (approx kg), photo_<id>.
That is how "select materials, enter quantity, upload a separate photo for each" works.
"""
from django import forms
from django.utils import timezone

from catalog.services import materials_with_rates
from .models import PickupRequest

MAX_PHOTO_MB = 5


class PickupRequestForm(forms.Form):
    request_type = forms.ChoiceField(
        label='I want to', choices=PickupRequest.RequestType.choices,
        initial=PickupRequest.RequestType.SELL, widget=forms.RadioSelect,
    )
    pickup_address = forms.CharField(
        label='Pickup address', max_length=255,
        widget=forms.TextInput(attrs={'placeholder': 'House no., street, area'}),
    )
    preferred_datetime = forms.DateTimeField(
        label='Preferred pickup date and time',
        input_formats=['%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S'],
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.material_rows = []          # what the template loops over
        for material, rate in materials_with_rates():
            pk = material.pk
            self.fields[f'use_{pk}'] = forms.BooleanField(required=False, label=material.material_name)
            self.fields[f'qty_{pk}'] = forms.DecimalField(
                required=False, min_value=0, max_digits=10, decimal_places=2,
                label='Approx. quantity (kg)',
                widget=forms.NumberInput(attrs={'placeholder': 'kg', 'step': '0.01', 'min': '0.01'}),
            )
            self.fields[f'photo_{pk}'] = forms.ImageField(
                required=False, label='Photo', widget=forms.ClearableFileInput(attrs={'accept': 'image/*'}))
            self.material_rows.append({
                'material': material, 'rate': rate,
                'use': self[f'use_{pk}'], 'qty': self[f'qty_{pk}'], 'photo': self[f'photo_{pk}'],
            })

    def clean_preferred_datetime(self):
        when = self.cleaned_data['preferred_datetime']
        if when <= timezone.now():
            raise forms.ValidationError('Please choose a pickup time in the future.')
        return when

    def clean(self):
        cleaned = super().clean()
        is_sell = cleaned.get('request_type') == PickupRequest.RequestType.SELL
        items = []
        for row in self.material_rows:
            material = row['material']
            pk = material.pk
            if not cleaned.get(f'use_{pk}'):
                continue                                   # not ticked -> ignore
            quantity = cleaned.get(f'qty_{pk}')
            photo = cleaned.get(f'photo_{pk}')
            row_ok = True

            if not quantity or quantity <= 0:
                self.add_error(f'qty_{pk}', 'Enter the approximate quantity in kg (more than 0).')
                row_ok = False
            elif quantity > 100000:
                self.add_error(f'qty_{pk}', 'That quantity looks too large. Please check it.')
                row_ok = False

            if f'photo_{pk}' not in self.errors:           # no "not an image" error already
                if not photo:
                    self.add_error(f'photo_{pk}', 'Upload a photo of this scrap.')
                    row_ok = False
                elif photo.size > MAX_PHOTO_MB * 1024 * 1024:
                    self.add_error(f'photo_{pk}', f'Photo must be smaller than {MAX_PHOTO_MB} MB.')
                    row_ok = False
            else:
                row_ok = False

            if is_sell and row['rate'] is None:
                self.add_error(f'use_{pk}', f'No buying rate is set for {material.material_name} yet. '
                                            'Untick it or choose Donate.')
                row_ok = False

            if row_ok:
                items.append({'material': material, 'quantity': quantity, 'photo': photo, 'rate': row['rate']})

        selected_any = any(cleaned.get(f'use_{row["material"].pk}') for row in self.material_rows)
        if not selected_any:
            raise forms.ValidationError('Select at least one scrap material.')
        cleaned['items'] = items
        return cleaned
