from types import SimpleNamespace

import pytest

from src.agent import (
    construir_instrucciones,
    historial_a_contents,
    responder,
    resumir_evidencia,
)
from src.rules import merge_checklist, nuevo_checklist
from src.schemas import CampoDetectado, Requisito, RespuestaTurno, ValidacionDoc

import src.agent as agente


class _FakeModels:
    def __init__(self, resultado=None, error=None):
        self.resultado = resultado
        self.error = error
        self.llamadas = []

    def generate_content(self, **kwargs):
        self.llamadas.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(parsed=self.resultado)


class _FakeClient:
    def __init__(self, resultado=None, error=None):
        self.models = _FakeModels(resultado, error)


def _evidencia() -> ValidacionDoc:
    return ValidacionDoc(
        tipo="ci",
        legible=True,
        vigente=True,
        campos_detectados=[CampoDetectado(clave="numero", valor="1234567")],
        problemas=[],
        accion="La cédula se lee con claridad.",
    )


def _turno(checklist, **estados) -> RespuestaTurno:
    salida = checklist.model_copy(deep=True)
    for requisito in salida.requisitos:
        if requisito.id in estados:
            requisito.estado = estados[requisito.id]
    return RespuestaTurno(
        respuesta="¡Listo! Tu CI está en orden. Siguiente: el certificado médico.",
        checklist=salida,
        siguiente_paso="Sube la foto de tu certificado médico.",
        necesita_imagen=True,
        documento_solicitado="certificado_medico",
        reglas_usadas=["CI-01", "MED-01"],
    )


def test_instrucciones_incluyen_reglas_estado_y_evidencia():
    checklist = nuevo_checklist()
    checklist.categoria = "P"

    instrucciones = construir_instrucciones(checklist, _evidencia())

    assert "EDAD-01" in instrucciones
    assert "Banco Unión" in instrucciones
    assert "No marques un requisito como validado sin evidencia legible" in instrucciones
    assert '"categoria": "P"' in instrucciones
    assert "numero: 1234567" in instrucciones


def test_resumen_evidencia_incluye_campos_y_problemas():
    resumen = resumir_evidencia(_evidencia())

    assert "legible=true" in resumen
    assert "numero: 1234567" in resumen
    assert "problemas=[ninguno]" in resumen


def test_historial_respeta_ultimos_8_turnos():
    historial = [
        {
            "role": "user" if indice % 2 == 0 else "assistant",
            "content": f"mensaje {indice}",
        }
        for indice in range(12)
    ]

    contents = historial_a_contents(historial)

    assert len(contents) == 8
    assert contents[0].parts[0].text == "mensaje 4"
    assert contents[-1].role == "model"


def test_responder_mergea_estado_y_aplica_guardarrailes(monkeypatch):
    checklist = nuevo_checklist()
    checklist.categoria = "P"
    propuesta = _turno(checklist, **{"CI-01": "validado", "PAG-01": "validado"})
    propuesta.checklist.requisitos[1].evidencia = _evidencia()
    cliente = _FakeClient(resultado=propuesta)
    monkeypatch.setattr(agente, "get_client", lambda: cliente)

    resultado = responder("Mi CI está legible", checklist, [])

    estados = {requisito.id: requisito.estado for requisito in resultado.checklist.requisitos}
    assert resultado.respuesta.startswith("¡Listo!")
    assert estados["CI-01"] == "validado"
    assert estados["PAG-01"] == "observado"
    assert resultado.checklist.progreso == 17
    assert len(cliente.models.llamadas) == 1
    config = cliente.models.llamadas[0]["config"]
    assert config.response_schema is RespuestaTurno
    assert config.temperature == 0.2
    assert config.response_mime_type == "application/json"


def test_responder_acepta_respuesta_parsed_como_dict(monkeypatch):
    checklist = nuevo_checklist()
    propuesta = _turno(checklist, **{"MED-01": "en_proceso"})
    cliente = _FakeClient(resultado=propuesta.model_dump(mode="json"))
    monkeypatch.setattr(agente, "get_client", lambda: cliente)

    resultado = responder("Ya tengo el certificado médico", checklist, [])

    assert isinstance(resultado, RespuestaTurno)
    assert resultado.checklist.requisitos[2].estado == "en_proceso"


def test_responder_devuelve_fallback_en_error_api(monkeypatch):
    checklist = nuevo_checklist()
    cliente = _FakeClient(error=RuntimeError("API caída"))
    monkeypatch.setattr(agente, "get_client", lambda: cliente)

    resultado = responder("Hola", checklist, [])

    assert "Lo siento" in resultado.respuesta
    assert resultado.checklist is not checklist
    assert {requisito.estado for requisito in resultado.checklist.requisitos} == {"pendiente"}
    assert resultado.siguiente_paso


@pytest.mark.parametrize("parsed", [None, {"respuesta": "incompleto"}])
def test_responder_devuelve_fallback_si_respuesta_es_invalida(monkeypatch, parsed):
    checklist = nuevo_checklist()
    cliente = _FakeClient(resultado=parsed)
    monkeypatch.setattr(agente, "get_client", lambda: cliente)

    resultado = responder("Hola", checklist, [])

    assert "Lo siento" in resultado.respuesta


@pytest.mark.parametrize(("categoria_actual", "categoria_nueva"), [("P", "M"), ("M", "P")])
def test_merge_checklist_acepta_cambio_de_categoria(categoria_actual, categoria_nueva):
    actual = nuevo_checklist()
    actual.categoria = categoria_actual
    propuesta = actual.model_copy(deep=True)
    propuesta.categoria = categoria_nueva
    propuesta.requisitos[0].estado = "validado"
    propuesta.requisitos[4].estado = "validado"

    resultado = merge_checklist(actual, propuesta)

    assert resultado.categoria == categoria_nueva
    assert [requisito.id for requisito in resultado.requisitos] == [
        requisito.id for requisito in actual.requisitos
    ]
    assert resultado.requisitos[0].estado == "validado"
    assert resultado.requisitos[4].estado == "validado"
    assert resultado.progreso == 33


def test_merge_checklist_descarta_requisito_alucinado():
    actual = nuevo_checklist()
    actual.categoria = "P"
    propuesta = actual.model_copy(deep=True)
    propuesta.categoria = "M"
    propuesta.requisitos.append(
        Requisito(
            id="FOTO-99",
            nombre="Foto tipo pasaporte",
            aplica="comun",
            descripcion="No requerido por SEGIP",
            estado="validado",
        )
    )

    resultado = merge_checklist(actual, propuesta)

    assert resultado.categoria == "M"
    assert [requisito.id for requisito in resultado.requisitos] == [
        requisito.id for requisito in actual.requisitos
    ]
    assert "FOTO-99" not in [requisito.id for requisito in resultado.requisitos]
    assert {requisito.estado for requisito in resultado.requisitos} == {"pendiente"}
    assert resultado.progreso == 0
