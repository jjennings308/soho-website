from django import forms

from .models import SocialPost
from .post_links import parse_post_url


class SocialPostForm(forms.ModelForm):
    """One pasted post link: checked and cleaned by parse_post_url, which also fills platform, post_id and kind."""

    class Meta:
        model = SocialPost
        fields = ['url']
        labels = {'url': 'Paste a post link'}
        widgets = {
            'url': forms.TextInput(
                attrs={'class': 'sp-input', 'placeholder': 'https://www.instagram.com/p/…', 'autocomplete': 'off'}
            )
        }

    def clean_url(self):
        parsed = parse_post_url(self.cleaned_data.get('url'))
        if SocialPost.objects.filter(url=parsed.url).exists():
            raise forms.ValidationError('That post is already in the list.')
        self.parsed = parsed
        return parsed.url

    def save(self, commit=True):
        post = super().save(commit=False)
        post.platform = self.parsed.platform
        post.post_id = self.parsed.post_id
        post.kind = self.parsed.kind
        if commit:
            post.save()
        return post
