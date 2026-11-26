import pytest

from src.rules import calcular_progreso, merge_checklist, nuevo_checklist
from src.schemas import CampoDetectado, ChecklistState, Requisito, ValidacionDoc


def _evidencia(tipo: str = "ci", legible: bool = True) -> ValidacionDoc:
    return ValidacionDoc(
        tipo=tipo,
        legible=legible,
        campos_detectados=[CampoDetectado(clave="numero", valor="1234567")],
        problemas=[],
        accion="Continuar con el siguiente requisito.",
    )


def _propuesta(**cambios) -> ChecklistState:
    propuesta = nuevo_checklist()
    for requisito in propuesta.requisitos:
        if requisito.id in cambios:
            requisito.estado = cambios[requisito.id]
    return propuesta


def test_campos_detectados_es_lista_y_no_dict():
    evidencia = _evidencia()
    volcado = evidencia.model_dump()

    assert isinstance(volcado["campos_detectados"], list)
    assert volcado["campos_detectados"][0] == {"clave": "numero", "valor": "1234567"}


def test_modelos_aceptan_claves_extra():
    datos = Requisito(
        id="CI-01",
        nombre="CI",
        aplica="comun",
        descripcion="Cedula vigente",
    ).model_dump()
    datos["campo_inexperto"] = "ignore"

    requisito = Requisito.model_validate(datos)

    assert requisito.id == "CI-01"
    assert not hasattr(requisito, "campo_inexperto")


def test_nuevo_checklist_tiene_semilla_correcta():
    checklist = nuevo_checklist()

    assert [requisito.id for requisito in checklist.requisitos] == [
        "EDAD-01",
        "CI-01",
        "MED-01",
        "ESC-01",
        "ANT-01",
        "PAG-01",
    ]
    assert checklist.progreso == 0
    automaticos = {r.id for r in checklist.requisitos if r.es_automatico}
    assert automaticos == {"EDAD-01", "ANT-01"}


def test_merge_ignora_ids_desconocidos_y_restaura_campos_inmutables():
    actual = nuevo_checklist()
    propuesta = _propuesta(**{"CI-01": "en_proceso"})
    propuesta.requisitos[1].nombre = "Nombre inventado"
    propuesta.requisitos.append(
        Requisito(
            id="FOTO-99",
            nombre="Foto pasaporte",
            aplica="comun",
            descripcion="No requerido",
            estado="pendiente",
        )
    )

    resultado = merge_checklist(actual, propuesta)
    ids = [requisito.id for requisito in resultado.requisitos]

    assert "FOTO-99" not in ids
    assert resultado.requisitos[1].nombre == "Cédula de Identidad vigente"
    assert resultado.requisitos[1].estado == "en_proceso"


def test_merge_no_valida_documento_sin_evidencia_legible():
    actual = nuevo_checklist()
    propuesta = _propuesta(**{"CI-01": "validado", "PAG-01": "validado"})
    propuesta.requisitos[5].evidencia = _evidencia("deposito_banco", legible=False)

    resultado = merge_checklist(actual, propuesta)
    estados = {requisito.id: requisito.estado for requisito in resultado.requisitos}

    assert estados["CI-01"] == "observado"
    assert estados["PAG-01"] == "observado"


def test_merge_valida_documento_con_evidencia_correcta():
    actual = nuevo_checklist()
    propuesta = _propuesta(**{"CI-01": "validado"})
    propuesta.categoria = "P"
    propuesta.requisitos[1].evidencia = _evidencia("ci")

    resultado = merge_checklist(actual, propuesta)
    ci = next(requisito for requisito in resultado.requisitos if requisito.id == "CI-01")

    assert ci.estado == "validado"
    assert ci.evidencia is not None


def test_merge_rechaza_evidencia_de_tipo_incorrecto():
    actual = nuevo_checklist()
    propuesta = _propuesta(**{"CI-01": "validado"})
    propuesta.categoria = "M"
    propuesta.requisitos[1].evidencia = _evidencia("certificado_medico")

    resultado = merge_checklist(actual, propuesta)

    assert resultado.requisitos[1].estado == "observado"


def test_merge_requiere_categoria_para_requisitos_automaticos():
    actual = nuevo_checklist()
    propuesta = _propuesta(**{"EDAD-01": "validado", "ANT-01": "validado"})

    sin_categoria = merge_checklist(actual, propuesta)
    propuesta.categoria = "P"
    con_categoria = merge_checklist(actual, propuesta)

    assert sin_categoria.requisitos[0].estado == "observado"
    assert con_categoria.requisitos[0].estado == "validado"
    assert con_categoria.requisitos[4].estado == "validado"
    assert con_categoria.requisitos[0].evidencia is None
    assert con_categoria.requisitos[4].evidencia is None


def test_merge_recalcula_progreso():
    actual = nuevo_checklist()
    propuesta = _propuesta(
        **{"EDAD-01": "validado", "CI-01": "validado", "ANT-01": "validado"}
    )
    propuesta.categoria = "P"
    propuesta.requisitos[1].evidencia = _evidencia("ci")

    resultado = merge_checklist(actual, propuesta)

    assert resultado.progreso == calcular_progreso(resultado.requisitos)
    assert resultado.progreso == 50


def test_etapa_y_categoria_invalidas_se_ignoran():
    actual = nuevo_checklist()
    propuesta = _propuesta()
    propuesta.categoria = "Z"
    propuesta.etapa = "   "

    resultado = merge_checklist(actual, propuesta)

    assert resultado.categoria is None
    assert resultado.etapa == "inicio"


@pytest.mark.parametrize("estado_actual", ["pendiente", "en_proceso", "observado", "validado"])
def test_transiciones_no_retroceden_desde_validado(estado_actual):
    actual = nuevo_checklist()
    actual.requisitos[1].estado = estado_actual
    if estado_actual == "validado":
        actual.requisitos[1].evidencia = _evidencia("ci")
    propuesta = _propuesta(**{"CI-01": "pendiente"})

    resultado = merge_checklist(actual, propuesta)

    estados_esperados = {
        "pendiente": "pendiente",
        "en_proceso": "pendiente",
        "observado": "observado",
        "validado": "validado",
    }
    assert resultado.requisitos[1].estado == estados_esperados[estado_actual]
