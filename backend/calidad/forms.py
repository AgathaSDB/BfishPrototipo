"""Formularios web del Dashboard."""

from decimal import Decimal

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from .models import (
    FuenteCamara,
    NombreTurno,
    ResultadoMedida,
    Rol,
    Usuario,
    validar_codigo_lote,
)


def codigo_lote_sugerido() -> str:
    """Sugerencia editable: L + fecha (la planta puede usar su propio código)."""
    return f"L{timezone.localdate():%Y%m%d}"


class AperturaTurnoForm(forms.Form):
    nombre_turno = forms.ChoiceField(
        label="Turno",
        choices=NombreTurno.choices,
        widget=forms.RadioSelect,
    )
    codigo_lote = forms.CharField(
        label="Código del lote",
        max_length=20,
        validators=[validar_codigo_lote],
        initial=codigo_lote_sugerido,
    )
    calibracion_verificada = forms.BooleanField(
        label="Confirmo la verificación óptica: cámara GigE limpia y campana LED operativa",
        required=True,
    )


class CamaraForm(forms.Form):
    fuente_camara = forms.ChoiceField(label="Cámara", choices=FuenteCamara.choices, widget=forms.RadioSelect)
    telefono_direccion = forms.CharField(label="IP del teléfono (DroidCam)", max_length=200, required=False)


class CierreTurnoForm(forms.Form):
    merma_balanza_kg = forms.DecimalField(
        label="Merma pesada en balanza (kg)",
        required=False,
        min_value=Decimal("0"),
        max_digits=8,
        decimal_places=2,
    )


class UmbralesForm(forms.Form):
    """Umbrales de Configuracion_Umbral y el mínimo de filetes de ParametroOperacion."""

    umbral_confianza = forms.DecimalField(
        label="Sensibilidad YOLOv8 (confianza mínima 0-1)",
        min_value=Decimal("0.05"),
        max_value=Decimal("0.99"),
        max_digits=4,
        decimal_places=3,
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.05", "max": "0.99"}),
    )
    umbral_merma_pct = forms.DecimalField(
        label="Umbral de merma crítica (%)",
        min_value=Decimal("0.1"),
        max_value=Decimal("50"),
        max_digits=4,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "0.1", "min": "0.1", "max": "50"}),
    )
    min_filetes_merma = forms.IntegerField(
        label="Filetes mínimos para evaluar merma", min_value=1, max_value=10000
    )


class MedidaCorrectivaForm(forms.Form):
    causa = forms.CharField(
        label="Causa probable",
        max_length=200,
        widget=forms.TextInput(attrs={"placeholder": "Ej.: Cuchilla desafilada en la fileteadora 2"}),
    )
    accion_aplicada = forms.CharField(
        label="Acción aplicada",
        max_length=250,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Ej.: Se cambió la cuchilla y se recalibró"}),
    )
    resultado = forms.ChoiceField(label="Resultado", choices=ResultadoMedida.choices)


class FiltroReporteForm(forms.Form):
    desde = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            raise forms.ValidationError("La fecha 'desde' no puede ser posterior a 'hasta'.")
        return datos


class UsuarioForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput,
        required=False,
        help_text="Mínimo 8 caracteres. Déjela vacía para conservar la actual.",
    )
    password2 = forms.CharField(label="Repetir contraseña", widget=forms.PasswordInput, required=False)

    class Meta:
        model = Usuario
        fields = ["username", "nombre_completo", "id_rol", "activo"]
        labels = {
            "username": "Nombre de usuario",
            "nombre_completo": "Nombre completo",
            "id_rol": "Perfil",
            "activo": "Cuenta habilitada",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["id_rol"].queryset = Rol.objects.order_by("id_rol")
        self.fields["id_rol"].empty_label = None
        self.fields["username"].help_text = "Minúsculas, sin espacios (máximo 30 caracteres)."
        if not self.instance.pk:
            self.fields["password1"].required = True
            self.fields["password2"].required = True

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def clean(self):
        datos = super().clean()
        p1, p2 = datos.get("password1"), datos.get("password2")
        if p1 or p2:
            if p1 != p2:
                self.add_error("password2", "Las contraseñas no coinciden.")
            else:
                try:
                    validate_password(p1, self.instance)
                except forms.ValidationError as exc:
                    self.add_error("password1", exc)
        return datos

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("password1"):
            usuario.set_password(self.cleaned_data["password1"])
        if commit:
            usuario.save()
        return usuario
