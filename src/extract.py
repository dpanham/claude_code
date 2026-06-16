import logging
import re
import time
from datetime import datetime
from typing import List, Optional, Union

from playwright.sync_api import Frame, Page

from src.models import ProviderResult, SearchFilters

logger = logging.getLogger("bradesco_scraper")

PageOrFrame = Union[Page, Frame]

# Seletor dos cards de resultado (div com ID no formato "NOME|COD")
_CARD_SEL = "div.bs-ref-info__card.bs-ref-info__card--pall[id*='|']"


# ---------------------------------------------------------------------------
# Aguarda resultados
# ---------------------------------------------------------------------------

def wait_for_results(target: PageOrFrame) -> bool:
    """Aguarda os cards de resultado da Bradesco Saúde aparecerem."""
    logger.info("Aguardando resultados...")
    try:
        target.locator(_CARD_SEL).first.wait_for(state="visible", timeout=30_000)
        count = target.locator(_CARD_SEL).count()
        logger.info(f"Resultados carregados: {count} cards na página 1.")
        return True
    except Exception:
        logger.warning(
            "Timeout ao aguardar resultados.\n"
            "Rode com --debug para salvar o HTML e identificar o seletor correto."
        )
        return False


# ---------------------------------------------------------------------------
# Extração com paginação
# ---------------------------------------------------------------------------

def extract_result_cards(
    target: PageOrFrame,
    filtros: SearchFilters,
    url_origem: str = "",
) -> List[ProviderResult]:
    """
    Extrai todos os cards de resultado incluindo todas as páginas.

    Estrutura dos cards (confirmada via debug HTML):
      - Container : div.bs-ref-info__card.bs-ref-info__card--pall[id*='|']
      - Nome      : h3.bs-ref-header__local
      - Distância : span.spanDistancia
      - Razão social : div.bs-ref-list__item (texto contém "Razão social:")
      - Especialidade: ul.bs-ref-list-adress li:first-child span
      - Endereço  : input.endereco_todo (value)
      - CEP       : regex no texto da li de endereço
      - Bairro/UF : div.agrupar_bairro_estado (hidden)
      - Telefone  : regex no inner_text() completo do card

    Paginação:
      - Botão página atual : input.botao-paginacao.botao-paginacao-atual
      - Outros botões      : input.botao-paginacao (sem botao-paginacao-atual)
    """
    todos: List[ProviderResult] = []
    pagina_atual = 1

    while True:
        cards = target.locator(_CARD_SEL)
        count = cards.count()
        logger.info(f"Página {pagina_atual}: {count} card(s) encontrado(s).")

        for i in range(count):
            try:
                resultado = _parsear_card(cards.nth(i), filtros, url_origem)
                if resultado:
                    todos.append(resultado)
            except Exception as e:
                logger.debug(f"Erro ao parsear card {i} da página {pagina_atual}: {e}")

        # Verifica se existe botão para a próxima página (pagina_atual + 1)
        prox_pagina = pagina_atual + 1
        prox_btn = target.locator(
            f"input.botao-paginacao[value='{prox_pagina}']:not(.botao-paginacao-atual)"
        ).first
        if prox_btn.count() == 0 or not prox_btn.is_visible():
            logger.info(f"Sem mais páginas após a página {pagina_atual}.")
            break

        logger.info(f"Navegando para página {prox_pagina}...")
        try:
            prox_btn.click()
            # Aguarda AJAX recarregar os cards (JSF render assíncrono)
            time.sleep(2)
            target.locator(_CARD_SEL).first.wait_for(state="visible", timeout=15_000)
            pagina_atual = prox_pagina
        except Exception as e:
            logger.warning(f"Erro ao navegar para página {prox_pagina}: {e}")
            break

    logger.info(f"Total extraído: {len(todos)} resultado(s) em {pagina_atual} página(s).")
    return todos


# ---------------------------------------------------------------------------
# Parsing de um card individual
# ---------------------------------------------------------------------------

def _parsear_card(
    card,
    filtros: SearchFilters,
    url_origem: str,
) -> Optional[ProviderResult]:
    """Extrai campos estruturados de um div.bs-ref-info__card."""
    nome = _texto(card, "h3.bs-ref-header__local")
    distancia = _texto(card, "span.spanDistancia")

    # Razão social: primeiro div.bs-ref-list__item que contém "Razão social"
    razao_social = ""
    for div in card.locator("div.bs-ref-list__item").all():
        t = div.inner_text().strip()
        if re.search(r"raz[aã]o\s+social", t, re.IGNORECASE):
            razao_social = re.sub(r"(?i)raz[aã]o\s+social\s*:\s*", "", t).strip()
            break

    # Especialidade: primeiro span dentro da ul.bs-ref-list-adress
    especialidade = _texto(card, "ul.bs-ref-list-adress li:first-child span")

    # Endereço: valor do input hidden .endereco_todo
    endereco = ""
    inp = card.locator("input.endereco_todo").first
    if inp.count() > 0:
        endereco = (inp.get_attribute("value") or "").strip()

    # CEP: regex no texto da li de endereço
    cep = ""
    try:
        addr_li = card.locator("li.bs-ref-list__item").nth(1)
        m = re.search(r"CEP[:\s]+(\d[\d\-]{4,8})", addr_li.inner_text())
        if m:
            cep = m.group(1).strip()
    except Exception:
        pass

    # Bairro e estado: div.agrupar_bairro_estado (ex: "LAPA - SP")
    bairro, estado = "", ""
    div_bs = card.locator("div.agrupar_bairro_estado").first
    if div_bs.count() > 0:
        partes = div_bs.inner_text().strip().split(" - ")
        bairro = partes[0].strip() if partes else ""
        estado = partes[-1].strip() if len(partes) > 1 else ""

    # Cidade: do endereço (padrão "BAIRRO/CIDADE/SP/ SP" ou "BAIRRO, CIDADE/SP")
    cidade = ""
    if endereco:
        m = re.search(r"/([A-ZÁÉÍÓÚÀÂÃÊÔÇÜÑ ]+)/SP", endereco, re.IGNORECASE)
        if m:
            cidade = m.group(1).strip()

    # Telefone: todos os números (XX) XXXX-XXXX no texto do card
    telefone = ""
    try:
        texto_card = card.inner_text()
        tels = re.findall(r"\(\d{2}\)\s*\d{4,5}[-.\s]?\d{4}", texto_card)
        if tels:
            telefone = " | ".join(dict.fromkeys(tels))  # preserva ordem, sem duplicatas
    except Exception:
        pass

    texto_bruto = " | ".join(filter(None, [nome, razao_social, especialidade, endereco, cep]))

    return ProviderResult(
        texto_bruto=texto_bruto,
        nome=nome or None,
        razao_social=razao_social or None,
        especialidade=especialidade or None,
        endereco=endereco or None,
        bairro=bairro or None,
        cidade=cidade or None,
        estado=estado or None,
        cep=cep or None,
        telefone=telefone or None,
        distancia=distancia or None,
        filtro_tipo=filtros.tipo_estabelecimento,
        filtro_especialidade=filtros.especialidade,
        filtro_endereco=filtros.endereco,
        url_origem=url_origem,
        data_coleta=datetime.now().isoformat(),
    )


def _texto(locator, sel: str) -> str:
    """Extrai inner_text de um seletor, retorna '' se não encontrar."""
    try:
        el = locator.locator(sel).first
        if el.count() > 0:
            return el.inner_text().strip()
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------------
# Verifica ausência de resultados
# ---------------------------------------------------------------------------

def verificar_sem_resultados(target: PageOrFrame) -> bool:
    """Detecta mensagens de 'nenhum resultado encontrado'."""
    mensagens = [
        "nenhum resultado",
        "nenhum prestador",
        "não encontrado",
        "sem resultados",
        "nenhuma clínica",
        "não há referenciado",
    ]
    try:
        conteudo = target.locator("body").inner_text().lower()
        return any(m in conteudo for m in mensagens)
    except Exception:
        return False
