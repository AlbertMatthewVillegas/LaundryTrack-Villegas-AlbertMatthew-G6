from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

from .models import UserProfile


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ('username', 'email')

    def clean_email(self):
        email = self.cleaned_data['email']
        user_model = get_user_model()
        if user_model.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email address already exists.')
        return email


class OptionalUniqueEmailMixin:
    def clean_email(self):
        email = self.cleaned_data['email']
        others = get_user_model().objects.exclude(pk=self.instance.pk)
        if email and others.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email address already exists.')
        return email


class ProfileUserForm(OptionalUniqueEmailMixin, forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ('first_name', 'last_name', 'email')
        labels = {
            'first_name': 'First name',
            'last_name': 'Last name',
        }


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ('contact_number',)
        labels = {'contact_number': 'Contact number'}
        widgets = {
            'contact_number': forms.TextInput(attrs={'autocomplete': 'tel', 'type': 'tel'}),
        }


class StaffAccountFormMixin(OptionalUniqueEmailMixin):
    """Fields shared by the add and edit account forms, including the profile's number."""

    def set_up_fields(self):
        self.fields['role'].required = True
        self.fields['role'].choices = [('', 'Choose a role'), *get_user_model().Role.choices]
        self.fields['contact_number'] = UserProfile._meta.get_field('contact_number').formfield()

    def save_contact_number(self, user):
        UserProfile.objects.update_or_create(
            user=user, defaults={'contact_number': self.cleaned_data['contact_number']}
        )


class StaffAccountCreateForm(StaffAccountFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ('username', 'first_name', 'last_name', 'email', 'role')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_up_fields()
        self.order_fields((*self.Meta.fields, 'contact_number', 'password1', 'password2'))

    def save(self, commit=True):
        user = super().save(commit)
        self.save_contact_number(user)
        return user


class StaffAccountUpdateForm(StaffAccountFormMixin, forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ('username', 'first_name', 'last_name', 'email', 'role')

    def __init__(self, *args, lock_role=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_up_fields()
        profile = UserProfile.objects.filter(user=self.instance).first()
        self.fields['contact_number'].initial = profile.contact_number if profile else ''
        if lock_role:
            del self.fields['role']

    def save(self, commit=True):
        user = super().save(commit)
        self.save_contact_number(user)
        return user
