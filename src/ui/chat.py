import streamlit as st

from ..vision import TIPOS_DOCUMENTO


def render_chat(
    mensajes: list[dict],
    necesita_imagen: bool = False,
    documento_solicitado: str | None = None,
) -> tuple[str | None, tuple[bytes, str, str] | None]:
    for mensaje in mensajes:
        with st.chat_message(mensaje.get("role", "assistant")):
            st.markdown(mensaje.get("content", ""))

    etiquetas = [nombre for _, nombre in TIPOS_DOCUMENTO]
    indice = 0
    if documento_solicitado:
        for posicion, (tipo, _) in enumerate(TIPOS_DOCUMENTO):
            if tipo == documento_solicitado:
                indice = posicion
                break

    etiqueta = st.selectbox(
        "Tipo de documento a revisar",
        etiquetas,
        index=indice,
        key="tipo_documento",
    )
    archivo = st.file_uploader(
        "Sube una foto legible del documento",
        type=["png", "jpg", "jpeg", "webp"],
        key=f"uploader_documento_{st.session_state['uploader_key']}",
        help="Se revisa legibilidad y coherencia visible. La validez final la determina SEGIP.",
    )

    if necesita_imagen:
        st.info(
            "El siguiente paso necesita una imagen. Toma una foto con buena luz, sin reflejos "
            "y que incluya todo el documento."
        )

    texto = st.chat_input("Escribe tu consulta sobre el trámite...")

    imagen = None
    if archivo is not None:
        imagen = (archivo.getvalue(), archivo.type or "image/jpeg", etiqueta)
    return texto, imagen
