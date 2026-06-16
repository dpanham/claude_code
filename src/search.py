import logging
import re
import time
from typing import Optional, Union

from playwright.sync_api import Frame, FrameLocator, Page, TimeoutError as PWTimeout

from config import (
    BRADESCO_SEGUROS_URL,
    BRADESCO_SAUDE_URL,
    PORTAL_BENEFICIARIO_URL,
    RESULTS_TIMEOUT,
    REDE_REFERENCIADA_URL,
    SGSD_PRESTADOR_URL,
    SELECTORS,
)
from src.models import SearchFilters

logger = logging.getLogger("bradesco_scraper")

PageOrFrame = Union[Page, Frame]

# URLs testadas em ordem — confirmadas via inspeção do HTML do portal autenticado
# AJUSTE AQUI se a Bradesco mudar de endereço
_URLS_DIRETAS = [
    # Vanity URL da Rede Referenciada — encontrada no HTML do portal autenticado
    "https://wwws.bradescosaude.com.br/wps/vanityurl/novo_buscareferenciado",
    # Caminhos alternativos caso a vanity URL redirecione de forma diferente
    "https://wwws.bradescosaude.com.br/wps/myportal/beneficiariosaude/s/inicio/buscaderede/buscareferenciado_1/",
    "https://wwws.bradescosaude.com.br/wps/myportal/beneficiariosaude/s/inicio/buscaderede/",
    PORTAL_BENEFICIARIO_URL,
]

# Textos de links para navegação por clique quando URLs diretas não funcionam
_LINK_HINTS = [
    "Buscar médico e clínicas",
    "Pesquise a rede",
    "Consulta rede referenciada",
    "Busca de rede",
    "rede referenciada",
    "rede credenciada",
]

_BASES_HOMEPAGE = [
    PORTAL_BENEFICIARIO_URL,
    BRADESCO_SAUDE_URL,
    BRADESCO_SEGUROS_URL,
]


# ---------------------------------------------------------------------------
# Navegação até a rede credenciada
# ---------------------------------------------------------------------------

_VANITY_URL = "https://wwws.bradescosaude.com.br/wps/vanityurl/novo_buscareferenciado"


def navegar_para_rede_credenciada(page: Page) -> bool:
    """
    Navega até o formulário de busca de rede credenciada.

    Estratégia rápida (evita 70s de rotas que nunca funcionam):
    1. Tenta goto direto para a vanity URL (cookies do storage_state auth automaticamente).
    2. Se redirecionar para login/home, carrega o portal e faz JS navigate.
    """
    def _aguardar_formulario() -> bool:
        try:
            page.wait_for_selector(
                "[placeholder='Selecione o tipo de estabelecimento']",
                timeout=20_000,
            )
            return True
        except Exception:
            return _tem_formulario_de_busca(page)

    # Tentativa 1: goto direto (mais rápido — ~5-10s no total)
    logger.info(f"Navegando para: {_VANITY_URL}")
    try:
        page.goto(_VANITY_URL, wait_until="domcontentloaded", timeout=30_000)
    except Exception as e:
        logger.warning(f"Goto direto falhou: {e}")

    if _aguardar_formulario():
        logger.info(f"Formulário pronto em: {page.url}")
        _fechar_info_popup(page)
        return True

    # Tentativa 2: carrega portal e usa window.location.href (fallback)
    logger.info("Fallback: carregando portal e navegando via JS...")
    try:
        page.goto(PORTAL_BENEFICIARIO_URL, wait_until="domcontentloaded", timeout=30_000)
    except Exception as e:
        logger.warning(f"Erro ao carregar portal: {e}")

    try:
        page.wait_for_load_state("networkidle", timeout=10_000)
    except Exception:
        pass
    page.wait_for_timeout(2_000)

    try:
        page.evaluate(f"window.location.href = '{_VANITY_URL}'")
        try:
            page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:
            pass
    except Exception as e:
        logger.warning(f"JS navigate falhou: {e}")

    if _aguardar_formulario():
        logger.info(f"Formulário pronto via fallback em: {page.url}")
        _fechar_info_popup(page)
        return True

    logger.error(
        "Não foi possível navegar até o formulário de busca de rede.\n"
        "Execute: python setup_auth.py  para renovar a sessão."
    )
    return False


def _tem_formulario_de_busca(page: Page) -> bool:
    """
    Verifica se a página é o formulário de busca de rede credenciada do beneficiário.
    NOTA: SGSD é o portal de prestadores (login) — não confundir.
    """
    try:
        url = page.url.lower()

        if "sgsd-siteprestador" in url or "sgsd" in url:
            return False

        # Se a URL confirma que estamos na página de busca, retorna True diretamente
        # sem verificar form elements (Angular pode não ter renderizado ainda)
        if "buscareferenciado" in url or "novo_buscareferenciado" in url:
            return True

        # Para outras URLs do portal, verifica presença de elementos do formulário
        if "buscaderede" in url or "beneficiariosaude" in url:
            # Aguarda Angular renderizar (pode estar carregando)
            try:
                page.wait_for_selector(
                    "[placeholder], input, select",
                    timeout=5_000
                )
            except Exception:
                pass
            count = page.locator("input, select, [placeholder]").count()
            return count > 0
    except Exception:
        pass

    return False


# ---------------------------------------------------------------------------
# Gestão de modais
# ---------------------------------------------------------------------------

def _fechar_info_popup(target: PageOrFrame) -> None:
    """
    Fecha SOMENTE o info popup da Bradesco ("O que mudou na Busca").
    Identificado pela presença de .icon-nav-fechar dentro de .bs-modal-js-info-popup.
    NÃO fecha modais de seleção de tipo/especialidade (que usam a mesma classe base).
    """
    try:
        # .icon-nav-fechar é exclusivo do info popup — modais de seleção não têm
        info_btn = target.locator(".bs-modal-js-info-popup .icon-nav-fechar")
        if info_btn.count() == 0:
            return
        modal = target.locator(".bs-modal-js-info-popup").first
        if not modal.is_visible():
            return
        logger.debug("Info popup detectado — chamando fecharModalInfoPopup().")
        target.evaluate(
            "() => { "
            "if (typeof fecharModalInfoPopup === 'function') fecharModalInfoPopup(); "
            "if (typeof atualizaInfoPopupVersion === 'function') atualizaInfoPopupVersion(); "
            "}"
        )
        time.sleep(0.5)
    except Exception:
        pass


def _fechar_modal_ativo(target: PageOrFrame) -> None:
    """
    Fecha SweetAlert2 que aparecem após erros de validação.
    Também fecha o info popup se ainda estiver aberto.
    NÃO fecha modais de seleção de tipo/especialidade.
    """
    _fechar_info_popup(target)

    # SweetAlert2 (aparece após erros de validação do portal)
    try:
        swal = target.locator(".swal2-container")
        if swal.count() > 0 and swal.first.is_visible():
            logger.debug("SweetAlert2 detectado — fechando via botão OK.")
            btn_ok = target.locator(".swal2-confirm").first
            if btn_ok.count() > 0 and btn_ok.is_visible():
                btn_ok.click(timeout=2_000)
            else:
                target.locator("body").press("Enter")
            time.sleep(0.5)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Detecção de iframe
# ---------------------------------------------------------------------------

def detect_iframe_with_search_form(page: Page) -> Optional[FrameLocator]:
    """
    Detecta se o formulário está dentro de um iframe.
    AJUSTE AQUI: adicione o seletor do iframe específico se necessário.
    """
    for sel in ["iframe[src*='sgsd']", "iframe[src*='rede']", "iframe[src*='prestador']"]:
        try:
            if page.locator(sel).count() == 0:
                continue
            frame = page.frame_locator(sel)
            frame.locator("input, select, [placeholder]").first.wait_for(timeout=3_000)
            logger.info(f"Formulário dentro de iframe: {sel}")
            return frame
        except Exception:
            continue

    logger.debug("Formulário não está em iframe — usando página principal.")
    return None


# ---------------------------------------------------------------------------
# Preenchimento de dropdowns customizados (SGSD)
# ---------------------------------------------------------------------------

def fill_custom_dropdown(
    target: PageOrFrame,
    placeholder: str,
    value: str,
    timeout_opcao: int = 8_000,
) -> bool:
    """
    Preenche um dropdown customizado (não-nativo) do SGSD:
    1. Clica no campo pelo placeholder.
    2. Digita o valor para filtrar opções.
    3. Aguarda as opções aparecerem.
    4. Clica na primeira opção que contém o texto.

    AJUSTE AQUI: se as opções usarem seletor CSS diferente de li/[role='option'],
    atualize os seletores de opção abaixo.
    """
    if not value:
        return True

    logger.debug(f"Dropdown '{placeholder}' → '{value}'")

    try:
        campo = target.get_by_placeholder(placeholder).first
        if campo.count() == 0:
            logger.warning(f"Campo '{placeholder}' não encontrado na página.")
            return False

        campo.click(timeout=5_000)
        time.sleep(0.5)
        campo.fill(value, timeout=3_000)
        time.sleep(1)

        # Seletores de opção mais comuns em dropdowns customizados
        # AJUSTE AQUI se o SGSD usar estrutura diferente
        opcao_sels = [
            f"li:has-text('{value}')",
            f"[role='option']:has-text('{value}')",
            f".option:has-text('{value}')",
            f"span:has-text('{value}')",
            f"div.dropdown-item:has-text('{value}')",
        ]

        for sel in opcao_sels:
            try:
                opcao = target.locator(sel).first
                opcao.wait_for(state="visible", timeout=timeout_opcao)
                opcao.click(timeout=5_000)
                logger.debug(f"Opção '{value}' selecionada via '{sel}'")
                return True
            except Exception:
                continue

        # Fallback: tenta clicar na primeira opção visível após digitar
        try:
            primeira = target.locator("li, [role='option'], .dropdown-item").first
            primeira.wait_for(state="visible", timeout=5_000)
            texto = primeira.inner_text()
            primeira.click(timeout=3_000)
            logger.debug(f"Primeira opção selecionada: '{texto}'")
            return True
        except Exception:
            pass

        logger.warning(
            f"Opção '{value}' não encontrada no dropdown '{placeholder}'.\n"
            "  → Rode com --headless false para ver as opções disponíveis\n"
            "  → Ajuste o valor exato do filtro para corresponder a uma opção do menu"
        )
        return False

    except Exception as e:
        logger.warning(f"Erro ao preencher dropdown '{placeholder}': {e}")
        return False


def fill_text_input(target: PageOrFrame, placeholder: str, value: str) -> bool:
    """
    Preenche campo de texto e tenta selecionar a primeira sugestão do autocomplete.
    O campo 'Digite o endereço' exibe endereços salvos ao ser ativado.
    """
    if not value:
        return True

    try:
        # Garante que nenhum modal está bloqueando o campo de texto
        _fechar_modal_ativo(target)

        campo = target.get_by_placeholder(placeholder).first
        if campo.count() == 0:
            logger.warning(f"Campo de texto '{placeholder}' não encontrado.")
            return False

        campo.click(timeout=5_000)
        time.sleep(0.5)
        campo.fill(value, timeout=5_000)
        time.sleep(1.5)

        # Tenta selecionar a primeira sugestão do dropdown de autocomplete
        sugestao_sels = [
            "li.pac-item",                    # Google Places
            "[role='option']",
            "li.autocomplete-item",
            ".dropdown-item",
            "li:not([role]):not([class=''])",  # genérico
        ]
        for sel in sugestao_sels:
            try:
                sug = target.locator(sel).first
                if sug.count() > 0 and sug.is_visible():
                    sug.click(timeout=2_000)
                    logger.debug(f"Sugestão de endereço selecionada via '{sel}'")
                    return True
            except Exception:
                continue

        # Nenhuma sugestão — aceita o texto digitado pressionando Tab
        campo.press("Tab")
        logger.debug(f"Campo '{placeholder}' preenchido com '{value}' (sem sugestão)")
        return True

    except Exception as e:
        logger.warning(f"Erro ao preencher '{placeholder}': {e}")
        return False


# ---------------------------------------------------------------------------
# Preenchimento de filtros do SGSD
# ---------------------------------------------------------------------------

def preencher_filtros(target: PageOrFrame, filtros: SearchFilters) -> dict:
    """
    Preenche os filtros do formulário de busca de rede (portal Angular Bradesco).

    Fluxo observado nas imagens do portal:
    1. Tipo de Estabelecimento → clica no campo → dropdown de cards → clica no card desejado
    2. Especialidade           → clica no campo → clica em "Busque a partir de uma Especialidade"
                                 → modal abre → digita no campo do modal → seleciona → confirma
    3. Localização             → input de texto livre

    AJUSTE AQUI: se os textos dos cards ou do modal mudarem.
    """
    resultados = {}

    if filtros.tipo_estabelecimento:
        ok = _preencher_tipo_estabelecimento(target, filtros.tipo_estabelecimento)
        resultados["Tipo de Estabelecimento"] = "ok" if ok else "falhou"
        _fechar_modal_ativo(target)  # limpa qualquer alerta de validação

    if filtros.especialidade:
        ok = _preencher_especialidade_modal(target, filtros.especialidade)
        resultados["Especialidade"] = "ok" if ok else "falhou"
        _fechar_modal_ativo(target)

    if filtros.endereco:
        ok = fill_text_input(target, "Digite o endereço", filtros.endereco)
        resultados["Localização"] = "ok" if ok else "falhou"

    return resultados


def _preencher_tipo_estabelecimento(target: PageOrFrame, valor: str) -> bool:
    """
    Campo 1: Tipo de Estabelecimento.
    Clica no campo → modal de seleção abre → clica no card com o texto desejado.
    Valores observados: 'Atendimento Ambulatorial', 'Terapia Eletiva'.
    """
    try:
        campo = target.get_by_placeholder("Selecione o tipo de estabelecimento").first
        if campo.count() == 0:
            logger.warning("Campo 'Tipo de Estabelecimento' não encontrado.")
            return False

        campo.click(timeout=5_000)
        time.sleep(0.5)

        # O modal de tipo abre cards com classe .bs-media-ref
        # NÃO usamos .bs-modal-js-info-popup porque o info popup (hidden) reutiliza
        # a mesma classe e confunde o locator. .bs-media-ref é exclusivo dos cards de seleção.
        opcao = target.locator(".bs-media-ref").filter(
            has_text=re.compile(re.escape(valor), re.IGNORECASE)
        ).first
        opcao.wait_for(state="visible", timeout=8_000)
        opcao.click(force=True, timeout=5_000)

        time.sleep(0.5)
        logger.debug(f"Tipo de Estabelecimento selecionado: '{valor}'")
        return True

    except Exception as e:
        logger.warning(
            f"Falha ao selecionar 'Tipo de Estabelecimento' = '{valor}': {e}\n"
            "Valores observados: 'Atendimento Ambulatorial', 'Terapia Eletiva'"
        )
        return False


def _preencher_especialidade_modal(target: PageOrFrame, valor: str) -> bool:
    """
    Campo 2: Especialidade — fluxo com modal.
    1. Clica em 'Selecione a especialidade ou procedimento'
    2. Clica em 'Busque a partir de uma Especialidade'
    3. Modal abre com campo de busca (placeholder 'Ex. Dermatologia')
    4. Digita o valor (mínimo 3 caracteres)
    5. Aguarda opções e clica na primeira que bater
    6. Clica em 'Selecionar Especialidades'
    """
    try:
        # Garante que nenhum modal anterior está bloqueando (ex: tipo não selecionado)
        _fechar_modal_ativo(target)

        # Passo 1: abre o dropdown de especialidade
        campo = target.get_by_placeholder("Selecione a especialidade ou procedimento").first
        if campo.count() == 0:
            logger.warning("Campo 'Especialidade' não encontrado na página.")
            return False

        campo.click(timeout=5_000)
        time.sleep(1)

        # Passo 2: clica em "Busque a partir de uma Especialidade"
        try:
            btn_busque = target.get_by_text("Busque a partir de uma Especialidade", exact=False).first
            btn_busque.wait_for(state="visible", timeout=5_000)
            btn_busque.click(timeout=5_000)
            time.sleep(1)
        except Exception:
            # Em alguns casos o modal já pode abrir direto
            pass

        # Passo 3: digita no campo de busca do modal
        # IMPORTANTE: usa press_sequentially (não fill) para disparar onkeyup="startTimer()"
        # que ativa o filtro da lista. fill() define o valor sem eventos de teclado.
        campo_modal = target.get_by_placeholder("Ex. Dermatologia").first
        campo_modal.wait_for(state="visible", timeout=8_000)
        campo_modal.click()
        time.sleep(0.2)
        campo_modal.press_sequentially(valor.upper(), delay=80)
        time.sleep(2)  # aguarda o filtro retornar resultados

        # Passo 4: marca a caixinha (checkbox) do item filtrado
        # A lista mostra <li> com <input type="checkbox"> + <label> para cada especialidade
        # Não buscamos por `text=` genérico pois o input do campo também tem o texto digitado
        padrao = re.escape(valor)
        selecionou = False

        # Estratégia principal: encontra o <li> pelo texto e clica no checkbox dentro dele
        try:
            linha = target.locator("li").filter(
                has_text=re.compile(padrao, re.IGNORECASE)
            ).first
            linha.wait_for(state="visible", timeout=5_000)
            checkbox = linha.locator("input[type='checkbox']").first
            if checkbox.count() > 0:
                checkbox.click(force=True, timeout=3_000)
            else:
                linha.click(force=True, timeout=3_000)
            selecionou = True
            logger.debug(f"Especialidade '{valor}' selecionada via checkbox no li.")
        except Exception:
            pass

        # Fallback: clica direto no label com o texto
        if not selecionou:
            try:
                label = target.locator("label").filter(
                    has_text=re.compile(padrao, re.IGNORECASE)
                ).first
                label.wait_for(state="visible", timeout=3_000)
                label.click(force=True, timeout=3_000)
                selecionou = True
                logger.debug(f"Especialidade '{valor}' selecionada via label.")
            except Exception:
                pass

        if not selecionou:
            logger.warning(
                f"'{valor}' não encontrado na lista de especialidades.\n"
                "  → Verifique se o nome está correto (mínimo 3 letras)\n"
                "  → A lista exibe em MAIÚSCULAS (ex: 'ENDOCRINOLOGIA E METABOLOGIA')"
            )
            return False

        # Passo 5: confirma no modal
        time.sleep(0.5)
        try:
            btn_confirmar = target.get_by_role("button", name="Selecionar Especialidades").first
            if btn_confirmar.count() == 0:
                btn_confirmar = target.get_by_text("Selecionar Especialidades", exact=False).first
            btn_confirmar.click(timeout=5_000)
            logger.debug("Especialidades confirmadas no modal.")
        except Exception as e:
            logger.warning(f"Não encontrou botão 'Selecionar Especialidades': {e}")

        return True

    except Exception as e:
        logger.warning(f"Falha ao preencher Especialidade via modal: {e}")
        return False


# ---------------------------------------------------------------------------
# Ação de busca
# ---------------------------------------------------------------------------

def click_search_button(target: PageOrFrame) -> bool:
    """Clica no botão Buscar — o seletor correto é #idBtnPreExecutaBusca."""
    # Garante que não há modal/alerta bloqueando o botão
    _fechar_modal_ativo(target)

    textos_botao = ["Buscar", "Pesquisar", "Consultar", "Search"]

    for texto in textos_botao:
        try:
            btn = target.get_by_role("button", name=texto).first
            if btn.count() > 0 and btn.is_visible():
                btn.click(timeout=5_000)
                logger.info(f"Botão '{texto}' clicado.")
                return True
        except Exception:
            pass

    try:
        btn = target.locator(SELECTORS["botao_buscar"]).first
        if btn.count() > 0:
            btn.click(timeout=5_000)
            logger.info("Botão de busca clicado via CSS fallback.")
            return True
    except Exception as e:
        logger.error(
            f"Botão de busca não encontrado: {e}\n"
            "  → Rode com --headless false e inspecione o botão\n"
            "  → Ajuste SELECTORS['botao_buscar'] em config.py"
        )

    return False


# wait_for_results foi movida para src/extract.py (usa seletor específico do portal)
