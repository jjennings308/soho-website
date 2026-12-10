from django import forms

from .models import Interest


class InterestPreferencesForm(forms.Form):
    """
    What a confirmed member wants to hear about. Only active interests can be chosen. Interests hidden since the
    member ticked them are kept on save, so hiding an interest never silently drops anyone from it.
    Ticking nothing is allowed and means "send me everything".
    """

    interests = forms.ModelMultipleChoiceField(
        queryset=Interest.objects.none(),
        required=False,
        error_messages={
            'invalid_choice': 'Please choose from the list.',
            'invalid_pk_value': 'Please choose from the list.',
        },
    )

    def __init__(self, *args, member, **kwargs):
        super().__init__(*args, **kwargs)
        self.member = member
        self.fields['interests'].queryset = Interest.objects.filter(is_active=True)

    def save(self):
        hidden = self.member.interests.filter(is_active=False)
        self.member.interests.set([*self.cleaned_data['interests'], *hidden])
