from functools import lru_cache

from .config import RULES_FILE
from .schemas import ChecklistState, Requisito, ValidacionDoc

SEED_REQUISITOS: tuple[Requisito, ...] = (
    Requisito(
        id="EDAD-01",
        nombre="Edad mínima (18 años cumplidos)",
        aplica="comun",
        descripcion="Se verifica desde la fecha de nacimiento de la CI; no requiere carga de archivo.",
        es_automatico=True,
    ),
    Requisito(
        id="CI-01",
        nombre="Cédula de Identidad vigente",
        aplica="comun",
        descripcion="CI original vigente, legible y sin tachaduras.",
    ),
    Requisito(
        id="MED-01",
        nombre="Certificado médico autorizado por SEGIP",
        aplica="comun",
        descripcion="Certificado médico vigente de centro autorizado por SEGIP.",
    ),
    Requisito(
        id="ESC-01",
        nombre="Certificado de escuela de conducción autorizada",
        aplica="comun",
        descripcion="Certificado de formación teórica y práctica para la categoría P o M.",
    ),
    Requisito(
        id="ANT-01",
        nombre="Antecedentes FELCC / FELCN / Tránsito",
        aplica="comun",
        descripcion="Verificación por interoperabilidad de sistemas; no se entrega documento físico.",
        es_automatico=True,
    ),
    Requisito(
        id="PAG-01",
        nombre="Depósito en Banco Unión",
        aplica="comun",
        descripcion="Comprobante de depósito en Banco Unión por el derecho de tramitación.",
    ),
)

TIPO_ESPERADO: dict[str, str] = {
    "CI-01": "ci",
    "MED-01": "certificado_medico",
    "ESC-01": "certificado_escuela",
    "PAG-01": "deposito_banco",
}

TRANSICIONES: dict[str, frozenset[str]] = {
    "pendiente": frozenset({"pendiente", "en_proceso", "validado", "observado"}),
    "en_proceso": frozenset({"pendiente", "en_proceso", "validado", "observado"}),
    "observado": frozenset({"observado", "en_proceso", "validado"}),
    "validado": frozenset({"validado", "observado"}),
}


@lru_cache(maxsize=1)
def load_reglas() -> str:
    return RULES_FILE.read_text(encoding="utf-8")


def contexto_reglas() -> str:
    return load_reglas()


def nuevo_checklist() -> ChecklistState:
    return ChecklistState(
        categoria=None,
        etapa="inicio",
        requisitos=[requisito.model_copy(deep=True) for requisito in SEED_REQUISITOS],
        progreso=0,
    )


def calcular_progreso(requisitos: list[Requisito]) -> int:
    if not requisitos:
        return 0
    validados = sum(1 for requisito in requisitos if requisito.estado == "validado")
    return round(100 * validados / len(requisitos))


def puede_validarse(
    requisito: Requisito,
    candidato: Requisito,
    categoria: str | None,
    evidencia: ValidacionDoc | None = None,
) -> bool:
    if requisito.es_automatico:
        return categoria in ("P", "M")
    evidencia = candidato.evidencia if evidencia is None else evidencia
    if evidencia is None or not evidencia.legible:
        return False
    tipo_esperado = TIPO_ESPERADO.get(requisito.id)
    return tipo_esperado is None or evidencia.tipo == tipo_esperado


def merge_checklist(
    actual: ChecklistState, propuesto: ChecklistState
) -> ChecklistState:
    categoria = propuesto.categoria if propuesto.categoria in ("P", "M") else actual.categoria
    semilla = {requisito.id: requisito for requisito in SEED_REQUISITOS}
    candidatos = {requisito.id: requisito for requisito in propuesto.requisitos}

    requisitos: list[Requisito] = []
    for requisito in actual.requisitos:
        base = semilla.get(requisito.id)
        if base is None:
            continue
        fusionado = requisito.model_copy(deep=True)
        fusionado.nombre = base.nombre
        fusionado.aplica = base.aplica
        fusionado.descripcion = base.descripcion
        fusionado.es_automatico = base.es_automatico

        candidato = candidatos.get(requisito.id)
        if candidato is not None:
            estado = candidato.estado
            if estado not in TRANSICIONES[fusionado.estado]:
                estado = fusionado.estado
            evidencia = candidato.evidencia or fusionado.evidencia
            if estado == "validado" and not puede_validarse(
                fusionado, candidato, categoria, evidencia
            ):
                estado = "observado"
            fusionado.estado = estado
            fusionado.nota = candidato.nota
            fusionado.evidencia = _evidencia_segura(fusionado, candidato.evidencia)
        requisitos.append(fusionado)

    etapa = propuesto.etapa.strip() or actual.etapa
    return ChecklistState(
        categoria=categoria,
        etapa=etapa,
        requisitos=requisitos,
        progreso=calcular_progreso(requisitos),
    )


def _evidencia_segura(
    requisito: Requisito, evidencia: ValidacionDoc | None
) -> ValidacionDoc | None:
    if requisito.es_automatico:
        return None
    if evidencia is not None:
        return evidencia.model_copy(deep=True)
    if requisito.evidencia is not None and requisito.estado != "observado":
        return requisito.evidencia
    return None
