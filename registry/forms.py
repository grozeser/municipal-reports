import re

from django import forms

from .models import Municipality
from .workbook import MAX_UPLOAD


class MonthField(forms.DateField):
    def __init__(self, **kwargs):
        super().__init__(
            input_formats=["%Y-%m"],
            widget=forms.DateInput(format="%Y-%m", attrs={"type": "month"}),
            error_messages={"invalid": "Укажите месяц в формате ГГГГ-ММ."},
            **kwargs,
        )

    def to_python(self, value):
        if value and not re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
            raise forms.ValidationError(self.error_messages["invalid"], code="invalid")
        return super().to_python(value)


class RegistryFilters(forms.Form):
    municipality = forms.ModelChoiceField(
        queryset=Municipality.objects.order_by("name"), label="Муниципалитет",
        empty_label="Все муниципалитеты", required=False,
    )
    period = MonthField(label="Отчётный месяц", required=False)
    status = forms.ChoiceField(
        label="Статус загрузки", required=False,
        choices=[("", "Все статусы"), ("current", "Актуальные"),
                 ("rejected", "С ошибками"), ("archived", "Архивные")],
    )


class UploadForm(forms.Form):
    municipality = forms.ModelChoiceField(
        queryset=Municipality.objects.order_by("name"), label="Муниципалитет",
        empty_label="Выберите муниципалитет",
    )
    period = MonthField(label="Отчётный месяц")
    file = forms.FileField(
        label="Файл Excel", widget=forms.ClearableFileInput(attrs={"accept": ".xlsx"}),
    )

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if not uploaded.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Загрузите файл в формате .xlsx.")
        if uploaded.size > MAX_UPLOAD:
            raise forms.ValidationError("Размер файла превышает 2 МБ.")
        return uploaded
