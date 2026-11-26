import json
import logging

from google.genai import types

from .config import MAX_HISTORY_TURNS, MAX_REPLY_WORDS, MODEL_ID, get_client
from .rules import contexto_reglas, merge_checklist
from .schemas import ChecklistState, RespuestaTurno, ValidacionDoc

logger = logging.getLogger(__name__)

PERSONA = (
    "Eres un guía amable y claro para ciudadanos bolivianos que solicitan por primera vez "
    "su licencia de conducción en SEGIP, categorías P (Particular) y M (Motociclista). "
    "Hablas siempre en español, con trato cercano y frases cortas. "
    f"No superes las {MAX_REPLY_WORDS} palabras por respuesta."
)

REGLAS_ESTRUCTURA = """
Reglas estrictas de salida:
- Devuelve siempre el objeto completo RespuestaTurno, incluido el checklist COMPLETO con los seis requisitos en cada turno.
- Usa únicamente estos IDs de requisitos: EDAD-01, CI-01, MED-01, ESC-01, ANT-01, PAG-01. Nunca inventes otros.
- No modifiques nombre, aplica ni descripción. Solo puedes cambiar estado, nota y evidencia.
- No marques un requisito como validado sin evidencia legible del tipo correcto.
- EDAD-01 y ANT-01 son automáticos: pueden validarse solo cuando la categoría P o M esté confirmada, y nunca pidas imagen para ellos.
- Nunca pidas fotos tipo pasaporte, fotografías físicas ni facturas de servicios básicos: SEGIP hace la captura biométrica en sitio.
- siguiente_paso debe ser una sola acción concreta y breve.
- necesita_imagen debe ser true solo si el usuario debe subir una foto; en ese caso documento_solicitado debe ser ci, certificado_medico, certificado_escuela o deposito_banco.
- reglas_usadas debe listar los IDs de las reglas aplicadas en esta respuesta.
"""


def resumir_evidencia(evidencia: ValidacionDoc) -> str:
    campos = ", ".join(
        f"{campo.clave}: {campo.valor}" for campo in evidencia.campos_detectados
    ) or "ninguno"
    problemas = ", ".join(evidencia.problemas) or "ninguno"
    vigente = "desconocido" if evidencia.vigente is None else str(evidencia.vigente).lower()
    return (
        f"tipo={evidencia.tipo}; legible={str(evidencia.legible).lower()}; "
        f"vigente={vigente}; campos=[{campos}]; problemas=[{problemas}]; "
        f"accion={evidencia.accion}"
    )


def construir_instrucciones(
    checklist: ChecklistState, evidencia: ValidacionDoc | None = None
) -> str:
    partes = [
        PERSONA,
        contexto_reglas(),
        "## Checklist actual en JSON (fuente de verdad para los IDs)",
        json.dumps(checklist.model_dump(mode="json"), ensure_ascii=False, indent=2),
        REGLAS_ESTRUCTURA,
    ]
    if evidencia is not None:
        partes.append("## Última imagen analizada\n" + resumir_evidencia(evidencia))
    return "\n\n".join(partes)


def historial_a_contents(historial: list[dict]) -> list[types.Content]:
    contents: list[types.Content] = []
    for turno in historial[-MAX_HISTORY_TURNS:]:
        rol = "model" if turno.get("role") == "assistant" else "user"
        texto = str(turno.get("content", "")).strip()
        if texto:
            contents.append(
                types.Content(role=rol, parts=[types.Part(text=texto)])
            )
    return contents


def respuesta_fallback(checklist: ChecklistState) -> RespuestaTurno:
    return RespuestaTurno(
        respuesta=(
            "Lo siento, tuve un problema al procesar tu mensaje. Vuelve a intentarlo en "
            "unos segundos; tu avance del checklist se conserva."
        ),
        checklist=checklist.model_copy(deep=True),
        siguiente_paso="Vuelve a enviar tu mensaje o sube una foto legible del documento.",
    )


def responder(
    mensaje: str,
    checklist: ChecklistState,
    historial: list[dict],
    evidencia: ValidacionDoc | None = None,
) -> RespuestaTurno:
    contents = historial_a_contents(historial)
    contents.append(types.Content(role="user", parts=[types.Part(text=mensaje)]))

    try:
        respuesta = get_client().models.generate_content(
            model=MODEL_ID,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=construir_instrucciones(checklist, evidencia),
                response_mime_type="application/json",
                response_schema=RespuestaTurno,
                temperature=0.2,
            ),
        )
        parsed = respuesta.parsed
        turno = (
            parsed
            if isinstance(parsed, RespuestaTurno)
            else RespuestaTurno.model_validate(parsed)
        )
        if not turno.respuesta.strip():
            raise ValueError("Respuesta vacía del modelo")
        turno.checklist = merge_checklist(checklist, turno.checklist)
        return turno
    except Exception as exc:
        logger.warning("Fallo al generar respuesta: %s", type(exc).__name__)
        return respuesta_fallback(checklist)
