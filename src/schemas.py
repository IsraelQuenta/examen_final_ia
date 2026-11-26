from typing import Literal

from pydantic import BaseModel, Field

Estado = Literal["pendiente", "en_proceso", "validado", "observado"]
Categoria = Literal["P", "M"]
Aplica = Literal["P", "M", "comun"]
TipoDoc = Literal[
    "ci",
    "certificado_medico",
    "certificado_escuela",
    "deposito_banco",
    "otro",
]


class CampoDetectado(BaseModel):
    clave: str
    valor: str


class ValidacionDoc(BaseModel):
    tipo: TipoDoc
    legible: bool
    vigente: bool | None = None
    campos_detectados: list[CampoDetectado] = Field(default_factory=list)
    problemas: list[str] = Field(default_factory=list)
    accion: str


class Requisito(BaseModel):
    id: str
    nombre: str
    aplica: Aplica
    descripcion: str
    estado: Estado = "pendiente"
    es_automatico: bool = False
    evidencia: ValidacionDoc | None = None
    nota: str | None = None


class ChecklistState(BaseModel):
    categoria: Categoria | None = None
    etapa: str = "inicio"
    requisitos: list[Requisito] = Field(default_factory=list)
    progreso: int = Field(default=0, ge=0, le=100)


class RespuestaTurno(BaseModel):
    respuesta: str
    checklist: ChecklistState
    siguiente_paso: str
    necesita_imagen: bool = False
    documento_solicitado: TipoDoc | None = None
    reglas_usadas: list[str] = Field(default_factory=list)
