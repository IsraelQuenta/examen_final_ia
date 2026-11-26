# Guía SEGIP — Agente inteligente para la primera licencia de conducir (P y M)

Agente conversacional en español que orienta a ciudadanos bolivianos en la obtención de su **primera licencia de conducción en SEGIP**, para las categorías **P (Particular)** y **M (Motociclista)**.

El agente mantiene una conversación por chat, revisa documentos a partir de imágenes y lleva un checklist dinámico de los seis requisitos del trámite. **Es una guía informativa: no sustituye la evaluación presencial del funcionario de SEGIP.** Ante cualquier duda, prevalece lo indicado en la oficina SEGIP.

## Funcionalidades principales

- **Verificación multimodal de documentos con Vision:** el usuario sube una foto de su cédula de identidad, certificado médico, certificado de escuela o depósito en Banco Unión. El modelo evalúa únicamente lo que se ve en la imagen: legibilidad, campos detectados, problemas visibles y vigencia aparente. Nunca afirma validez definitiva.
- **Checklist dinámico en tiempo real:** seis requisitos (`EDAD-01`, `CI-01`, `MED-01`, `ESC-01`, `ANT-01`, `PAG-01`) con estados `pendiente`, `en_proceso`, `validado` u `observado`, progreso porcentual y sugerencia de siguiente paso.
- **Guardarrailes deterministas del estado:** `merge_checklist()` conserva los campos inmutables de la semilla, descarta IDs inventados, respeta las transiciones de estado permitidas, exige evidencia legible y del tipo correcto para validar, y recalcula el progreso. No se pueden pedir fotos tipo pasaporte, comprobantes de domicilio ni papel de antecedentes.
- **Cambio de categoría P ↔ M:** la categoría se infiere de la conversación y puede cambiar en cualquier momento; los requisitos automáticos (`EDAD-01` y `ANT-01`) solo se validan cuando la categoría está confirmada y nunca solicitan imagen.
- **Interfaz Streamlit:** chat, selector de tipo de documento, carga de imagen, panel del checklist y botón de reinicio. El uploader usa una clave dinámica (`uploader_key`) para poder limpiarlo al reiniciar sin reutilizar el estado de un widget ya instanciado.
- **Resiliencia:** si falla la llamada al modelo o la respuesta no es válida, se devuelve una respuesta de contingencia que conserva el avance del checklist; la validación de imágenes reintenta una vez antes de entregar una acción de contingencia en español.

## Stack tecnológico y arquitectura

| Capa | Tecnología | Responsabilidad |
| --- | --- | --- |
| Interfaz | **Streamlit** (`streamlit>=1.37,<2`) | Chat, carga de imágenes, checklist y reinicio de sesión (`app.py`, `src/ui/`). |
| Modelo | **Google Gen AI SDK** (`google-genai>=1.0,<2`) con `gemini-3.5-flash-lite` | Generación de respuestas y análisis de imágenes mediante `models.generate_content`. |
| Contratos de datos | **Pydantic v2** (`pydantic>=2.7,<3`) | *Structured Outputs*: `RespuestaTurno` y `ValidacionDoc` como `response_schema` con `response_mime_type="application/json"`. |
| Configuración | **python-dotenv** (`python-dotenv>=1.0,<2`) | Carga `.env` con `override=True` y entrega la clave `GOOGLE_API_KEY` limpia al cliente. |
| Reglas | **Context Stuffing** desde `reglas_segip.md` | El contenido íntegro del procedimiento SEGIP se inyecta en el `system_instruction` del modelo en cada turno. |
| Pruebas | **pytest** (`pytest>=8,<9`) | Pruebas unitarias de agentes, esquemas, reglas y guardarrailes. |

Flujo de una interacción:

1. `app.py` inicializa el estado de la sesión y renderiza la interfaz.
2. `src/ui/chat.py` recoge el texto y, si hay una imagen, `src/vision.py` valida el documento y produce un `ValidacionDoc`.
3. `src/agent.py` construye las instrucciones del sistema con `reglas_segip.md`, el checklist actual en JSON y, si existe, el resumen de la imagen analizada.
4. El modelo devuelve un `RespuestaTurno` estructurado; `src/rules.py` fusiona el checklist propuesto con el estado real aplicando los guardarrailes.
5. `src/ui/checklist.py` muestra el estado resultante y el siguiente paso.

## Estructura exacta del proyecto

```text
examen_final_ia/
├── .env                      # clave local, ignorada por Git (no versionar)
├── .env.example              # plantilla de configuración
├── .gitignore
├── README.md
├── app.py                    # aplicación Streamlit y estado de sesión
├── reglas_segip.md           # fuente de verdad del procedimiento SEGIP
├── requirements.txt
├── src/
│   ├── __init__.py
│   ├── agent.py              # instrucciones, llamada al modelo y respuesta de contingencia
│   ├── config.py             # MODEL_ID, límites, cliente de Gemini y carga de .env
│   ├── rules.py              # semilla del checklist, transiciones y merge_checklist()
│   ├── schemas.py            # modelos Pydantic
│   ├── vision.py             # preparación de imagen y ValidacionDoc
│   └── ui/
│       ├── __init__.py
│       ├── chat.py           # chat, selector y file_uploader
│       └── checklist.py      # panel de requisitos y botón de reinicio
└── tests/
    ├── __init__.py
    ├── test_agent.py
    └── test_schemas.py
```

Los directorios `.venv/`, `__pycache__/` y `.pytest_cache/` se generan localmente y están excluidos por `.gitignore`.

## Instalación y ejecución

1. **Requisitos previos:** Python 3.10 o superior (probado con 3.11) y una clave de API de **Google AI Studio** con acceso al modelo `gemini-3.5-flash-lite`.

2. **Crear y activar el entorno virtual:**

   ```bash
   python -m venv .venv
   ```

   Windows (PowerShell):

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

   macOS / Linux:

   ```bash
   source .venv/bin/activate
   ```

3. **Instalar dependencias:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Configurar la clave de API:** copiar `.env.example` a `.env` y reemplazar el marcador por la clave real:

   ```bash
   cp .env.example .env
   ```

   En Windows (PowerShell):

   ```powershell
   Copy-Item .env.example .env
   ```

   Contenido de `.env`:

   ```text
   GOOGLE_API_KEY=tu-clave-real-de-google-ai-studio
   ```

   No compartir ni versionar `.env`: ya está incluido en `.gitignore`. Si hay una variable `GOOGLE_API_KEY` definida en el terminal, `load_dotenv(..., override=True)` hace que el valor de `.env` tenga prioridad.

5. **Ejecutar la aplicación:**

   ```bash
   streamlit run app.py
   ```

   Streamlit abre la interfaz en `http://localhost:8501`. Alternativamente: `python -m streamlit run app.py`.

6. **Ejecutar las pruebas:**

   ```bash
   python -m pytest -q
   ```

   También se puede verificar la sintaxis de todo el código con:

   ```bash
   python -m compileall src app.py
   ```

## Notas de uso

- El trámite es **presencial** en una oficina SEGIP; la herramienta solo prepara y revisa documentos.
- Los requisitos automáticos se resuelven por interoperabilidad o por la edad declarada: **no se debe subir imagen** para `EDAD-01` ni `ANT-01`.
- La validación de imágenes acepta PNG, JPG/JPEG y WEBP de hasta 5 MB; el agente evalúa legibilidad y coherencia visible, no autenticidad.
- Si una imagen está borrosa, cortada, oscura o no corresponde al tipo solicitado, el requisito pasa a `observado` y se indica una acción concreta para corregirla.
