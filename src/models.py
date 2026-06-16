from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class SearchFilters:
    # Campos do formulário SGSD (wwws.bradescoseguros.com.br/SGSD-SitePrestador)
    tipo_estabelecimento: str = ""   # "Tipo de Estabelecimento"
    especialidade: str = ""          # "Especialidade ou procedimento"
    endereco: str = ""               # "Localização / Digite o endereço"

    def as_dict(self) -> dict:
        return {
            "filtro_tipo": self.tipo_estabelecimento,
            "filtro_especialidade": self.especialidade,
            "filtro_endereco": self.endereco,
        }

    def descricao(self) -> str:
        parts = []
        if self.tipo_estabelecimento:
            parts.append(f"tipo={self.tipo_estabelecimento}")
        if self.especialidade:
            parts.append(f"especialidade={self.especialidade}")
        if self.endereco:
            parts.append(f"endereco={self.endereco}")
        return " | ".join(parts) if parts else "sem filtros"


@dataclass
class ProviderResult:
    texto_bruto: str
    data_coleta: str = field(default_factory=lambda: datetime.now().isoformat())
    url_origem: str = ""

    # Campos estruturados
    nome: Optional[str] = None
    razao_social: Optional[str] = None
    especialidade: Optional[str] = None
    endereco: Optional[str] = None
    bairro: Optional[str] = None
    cidade: Optional[str] = None
    estado: Optional[str] = None
    cep: Optional[str] = None
    telefone: Optional[str] = None
    distancia: Optional[str] = None

    # Filtros usados na busca
    filtro_tipo: str = ""
    filtro_especialidade: str = ""
    filtro_endereco: str = ""

    def as_dict(self) -> dict:
        return {
            "nome": self.nome,
            "razao_social": self.razao_social,
            "especialidade": self.especialidade,
            "endereco": self.endereco,
            "bairro": self.bairro,
            "cidade": self.cidade,
            "estado": self.estado,
            "cep": self.cep,
            "telefone": self.telefone,
            "distancia": self.distancia,
            "filtro_tipo": self.filtro_tipo,
            "filtro_especialidade": self.filtro_especialidade,
            "filtro_endereco": self.filtro_endereco,
            "data_coleta": self.data_coleta,
            "url_origem": self.url_origem,
        }
