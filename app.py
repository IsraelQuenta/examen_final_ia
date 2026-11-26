import streamlit as st

from src.agent import responder
from src.rules import nuevo_checklist
from src.ui.chat import render_chat
from src.ui.checklist import render_checklist
from src.vision import tipo_desde_etiqueta, validar_documento

st.set_page_config(page_title="Guía SEGIP · Licencia P y M", layout="wide")


def inicializar_estado() -> None:
    if "checklist" not in st.session_state:
        st.session_state.checklist = nuevo_checklist()
    if "mensajes" not in st.session_state:
        st.session_state.mensajes = [
            {
                "role": "assistant",
                "content": (
                    "¡Hola! Te ayudo a preparar tu primera licencia de conducir en SEGIP. "
                    "¿Solicitarás la categoría P (particular) o M (motociclista)?"
                ),
            }
        ]
    if "siguiente_paso" not in st.session_state:
        st.session_state.siguiente_paso = ""
    if "necesita_imagen" not in st.session_state:
        st.session_state.necesita_imagen = False
    if "documento_solicitado" not in st.session_state:
        st.session_state.documento_solicitado = None
    st.session_state.setdefault("uploader_key", 0)


def reiniciar_estado() -> None:
    for clave in (
        "checklist",
        "mensajes",
        "siguiente_paso",
        "necesita_imagen",
        "documento_solicitado",
        "tipo_documento",
    ):
        st.session_state.pop(clave, None)
    inicializar_estado()


def procesar_entrada(texto: str | None, imagen: tuple[bytes, str, str] | None) -> bool:
    if not texto and imagen is None:
        return False

    historial = list(st.session_state.mensajes)
    evidencia = None
    etiqueta = ""

    if imagen is not None:
        datos, mime, etiqueta = imagen
        tipo = tipo_desde_etiqueta(etiqueta)
        try:
            evidencia = validar_documento(datos, mime, tipo)
            st.session_state.mensajes.append(
                {
                    "role": "assistant",
                    "content": f"Revisión de imagen: {evidencia.accion}",
                }
            )
        except ValueError as exc:
            st.session_state.mensajes.append({"role": "assistant", "content": str(exc)})
            return True

    mensaje = (texto or "").strip()
    if not mensaje:
        mensaje = f"Subí una foto para revisar {etiqueta.lower()}."

    st.session_state.mensajes.append({"role": "user", "content": mensaje})
    turno = responder(
        mensaje,
        st.session_state.checklist,
        historial,
        evidencia,
    )

    st.session_state.checklist = turno.checklist
    st.session_state.siguiente_paso = turno.siguiente_paso
    st.session_state.necesita_imagen = bool(turno.necesita_imagen)
    st.session_state.documento_solicitado = turno.documento_solicitado
    st.session_state.mensajes.append({"role": "assistant", "content": turno.respuesta})
    return True


inicializar_estado()

st.title("Guía SEGIP: primera licencia P y M")
st.caption(
    "Orientación para ciudadanos bolivianos. La verificación final corresponde al personal de SEGIP."
)

columna_chat, columna_checklist = st.columns([3, 2], gap="large")

with columna_chat:
    texto, imagen = render_chat(
        st.session_state.mensajes,
        st.session_state.necesita_imagen,
        st.session_state.documento_solicitado,
    )

hubo_cambio = procesar_entrada(texto, imagen)

with columna_checklist:
    reiniciar = render_checklist(
        st.session_state.checklist,
        st.session_state.siguiente_paso,
    )

if reiniciar:
    reiniciar_estado()
    st.session_state["uploader_key"] += 1
    st.rerun()

if hubo_cambio:
    st.session_state["uploader_key"] += 1
    st.rerun()
