"""Formularios web del Dashboard."""

from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import ConfiguracionSistema, DecisionCorrectiva, FuenteCamara, NombreTurno, Rol, UsuarioRoles


class AperturaTurnoForm(forms.Form):
    nombre_turno = forms.ChoiceField(
        label="Turno",
        choices=NombreTurno.choices,
        widget=forms.RadioSelect,
    )
    calibracion_verificada = forms.BooleanField(
        label="Confirmo la verificación óptica: cámara GigE limpia y campana LED operativa",
        required=True,
    )


class CamaraForm(forms.Form):
    fuente_camara = forms.ChoiceField(label="Cámara", choices=FuenteCamara.choices, widget=forms.RadioSelect)
    telefono_direccion = forms.CharField(label="IP del teléfono (DroidCam)", max_length=200, required=False)


class UmbralesForm(forms.ModelForm):
    class Meta:
        model = ConfiguracionSistema
        fields = ["umbral_confianza", "umbral_merma", "min_filetes_merma"]
        labels = {
            "umbral_confianza": "Sensibilidad YOLOv8 (confianza mínima 0-1)",
            "umbral_merma": "Umbral de merma crítica (%)",
            "min_filetes_merma": "Filetes mínimos para evaluar merma",
        }
        widgets = {
            "umbral_confianza": forms.NumberInput(attrs={"step": "0.01", "min": "0.05", "max": "0.99"}),
            "umbral_merma": forms.NumberInput(attrs={"step": "0.1", "min": "0.1", "max": "50"}),
        }


class MedidaCorrectivaForm(forms.Form):
    decision = forms.ChoiceField(label="Resultado de la intervención", choices=DecisionCorrectiva.choices)
    descripcion = forms.CharField(
        label="Medida correctiva aplicada",
        max_length=1000,
        widget=forms.Textarea(
            attrs={"rows": 3, "placeholder": "Ej.: Se ajustó la cuchilla de la fileteadora 2"}
        ),
    )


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
        model = UsuarioRoles
        fields = ["username", "rol", "activo"]
        labels = {"username": "Nombre de usuario", "rol": "Perfil", "activo": "Cuenta habilitada"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rol"].choices = Rol.choices
        if not self.instance.pk:
            self.fields["password1"].required = True
            self.fields["password2"].required = True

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
