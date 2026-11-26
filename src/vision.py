import logging

from google.genai import types

from .config import ALLOWED_IMAGE_MIMES, MAX_IMAGE_BYTES, MODEL_ID, get_client
from .schemas import CampoDetectado, ValidacionDoc

logger = logging.getLogger(__name__)

TIPOS_DOCUMENTO: tuple[tuple[str, str], ...] = (
    ("ci", "Cédula de Identidad (CI-01)"),
    ("certificado_medico", "Certificado médico (MED-01)"),
    ("certificado_escuela", "Certificado de escuela de conducción (ESC-01)"),
    ("deposito_banco", "Depósito en Banco Unión (PAG-01)"),
    ("otro", "Otro documento"),
)

CAMPOS_POR_TIPO: dict[str, tuple[str, ...]] = {
    "ci": (
        "número de CI",
        "nombres y apellidos",
        "fecha de nacimiento",
        "fecha de emisión y vencimiento",
    ),
    "certificado_medico": (
        "nombres del titular",
        "número de CI",
        "fecha de emisión y vencimiento",
        "firma y sello del médico",
        "nombre del centro autorizado",
        "conclusión de aptitud",
    ),
    "certificado_escuela": (
        "nombres del titular",
        "número de CI",
        "categoría P o M",
        "fecha de emisión",
        "número de certificado",
        "firma y sello de la escuela",
        "mención de formación teórica y práctica",
    ),
    "deposito_banco": (
        "número de comprobante",
        "fecha",
        "monto",
        "nombre del titular",
        "código de referencia o transacción",
    ),
    "otro": ("nombres", "número de CI", "fecha", "firma y sello"),
}

INSTRUCCIONES_IMAGEN = (
    "Eres un revisor de documentos para un trámite de licencia de conducir en Bolivia. "
    "Analiza solo lo que se ve en la imagen. No inventes datos, no asumas información "
    "oculta y no afirmes validez definitiva: solo evalúa legibilidad y coherencia visible. "
    "Devuelve siempre la respuesta en español con campos_detectados como una lista de "
    "objetos {clave, valor}. Si un campo no se puede leer, omítelo y descríbelo en problemas. "
    "En accion indica una instrucción concreta y amable para el ciudadano."
)


def tipo_desde_etiqueta(etiqueta: str) -> str:
    for tipo, nombre in TIPOS_DOCUMENTO:
        if nombre == etiqueta:
            return tipo
    return "otro"


def preparar_imagen(datos: bytes, mime_type: str) -> tuple[bytes, str]:
    mime = (mime_type or "").split(";")[0].strip().lower()
    if not datos:
        raise ValueError("La imagen está vacía. Toma la foto nuevamente.")
    if mime not in ALLOWED_IMAGE_MIMES:
        raise ValueError(
            "Formato de imagen no admitido. Usa una foto en PNG, JPG o WEBP."
        )
    if len(datos) > MAX_IMAGE_BYTES:
        raise ValueError(
            "La imagen es demasiado grande. Usa una foto de menos de 5 MB."
        )
    return datos, mime


def _prompt_para(tipo: str) -> str:
    campos = ", ".join(CAMPOS_POR_TIPO.get(tipo, CAMPOS_POR_TIPO["otro"]))
    return (
        f"Documento esperado: {tipo}. "
        f"Campos que deben revisarse si aparecen: {campos}. "
        "Indica legible=false si la imagen está borrosa, cortada, oscura, con reflejos "
        "o si el documento no corresponde al tipo esperado. "
        "Indica vigente=true solo si se ve una fecha de vencimiento futura; "
        "si no se ve, deja vigente=null. "
        "En problemas enumera cada dificultad encontrada."
    )


def _normalizar(validacion: ValidacionDoc, tipo: str) -> ValidacionDoc:
    campos = [
        CampoDetectado(clave=str(campo.clave).strip(), valor=str(campo.valor).strip())
        for campo in validacion.campos_detectados
        if str(campo.clave).strip() and str(campo.valor).strip()
    ]
    problemas = [
        str(problema).strip()
        for problema in validacion.problemas
        if str(problema).strip()
    ]
    accion = str(validacion.accion).strip() or (
        "Revisa que el documento sea legible y vuelve a subir la foto."
    )
    return ValidacionDoc(
        tipo=tipo if tipo != "otro" else validacion.tipo,
        legible=bool(validacion.legible),
        vigente=validacion.vigente,
        campos_detectados=campos,
        problemas=problemas,
        accion=accion,
    )


def validar_documento(datos: bytes, mime_type: str, tipo: str = "otro") -> ValidacionDoc:
    datos, mime = preparar_imagen(datos, mime_type)

    for intento in range(2):
        try:
            respuesta = get_client().models.generate_content(
                model=MODEL_ID,
                contents=[
                    types.Part(text=_prompt_para(tipo)),
                    types.Part.from_bytes(data=datos, mime_type=mime),
                ],
                config=types.GenerateContentConfig(
                    system_instruction=INSTRUCCIONES_IMAGEN,
                    response_mime_type="application/json",
                    response_schema=ValidacionDoc,
                    temperature=0.1,
                ),
            )
            parsed = respuesta.parsed
            validacion = (
                parsed
                if isinstance(parsed, ValidacionDoc)
                else ValidacionDoc.model_validate(parsed)
            )
            return _normalizar(validacion, tipo)
        except Exception as exc:
            logger.warning("Fallo al validar imagen (intento %s): %s", intento + 1, type(exc).__name__)

    return ValidacionDoc(
        tipo=tipo,
        legible=False,
        problemas=[
            "No se pudo analizar la imagen. Puede estar muy borrosa o el servicio no respondió."
        ],
        accion=(
            "Toma una foto bien iluminada, sin reflejos y que incluya todo el documento; "
            "luego vuelve a subirla."
        ),
    )
