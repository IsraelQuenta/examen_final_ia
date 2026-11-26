import streamlit as st

from ..schemas import ChecklistState

ICONOS = {
    "pendiente": "○",
    "en_proceso": "◐",
    "validado": "✓",
    "observado": "!",
}


def _mostrar_evidencia(evidencia) -> None:
    with st.expander("Detalles de la imagen revisada"):
        st.write(f"Legible: {'sí' if evidencia.legible else 'no'}")
        if evidencia.vigente is None:
            st.write("Vigencia: no se pudo determinar en la imagen")
        else:
            st.write(f"Vigente: {'sí' if evidencia.vigente else 'no'}")

        if evidencia.campos_detectados:
            st.markdown("**Campos detectados**")
            for campo in evidencia.campos_detectados:
                st.markdown(f"- **{campo.clave}:** {campo.valor}")

        if evidencia.problemas:
            st.markdown("**Problemas detectados**")
            for problema in evidencia.problemas:
                st.markdown(f"- {problema}")

        st.markdown(f"**Acción sugerida:** {evidencia.accion}")


def render_checklist(
    checklist: ChecklistState, siguiente_paso: str = ""
) -> bool:
    st.subheader("Checklist de requisitos")
    categoria = checklist.categoria or "Sin definir"
    st.markdown(f"**Categoría:** `{categoria}`")
    st.progress(checklist.progreso / 100, text=f"{checklist.progreso}% completado")

    for requisito in checklist.requisitos:
        if requisito.aplica not in ("comun", checklist.categoria):
            continue
        icono = ICONOS.get(requisito.estado, "○")
        with st.container(border=True):
            st.markdown(
                f"{icono} **{requisito.nombre}** · `{requisito.estado.upper()}`"
            )
            st.caption(requisito.descripcion)
            if requisito.nota:
                st.write(requisito.nota)
            if requisito.evidencia is not None:
                _mostrar_evidencia(requisito.evidencia)

    if siguiente_paso:
        st.info(f"**Siguiente paso:** {siguiente_paso}")

    return st.button("Reiniciar conversación", use_container_width=True)
