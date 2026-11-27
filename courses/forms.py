"""Forms for the `courses` app: the discussion comment form."""

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Comment


class CommentForm(forms.ModelForm):
    """Used for both top-level comments and replies (``parent`` comes from a hidden field)."""

    parent = forms.IntegerField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Comment
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(
                attrs={"rows": 3, "maxlength": 2000, "placeholder": _("Share a thought or ask a question…")}
            )
        }
        labels = {"body": ""}

    def clean_body(self):
        """Trim whitespace and refuse comments that are blank after trimming."""
        body = self.cleaned_data["body"].strip()
        if not body:
            raise forms.ValidationError(_("Write something first."))
        return body
