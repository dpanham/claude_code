"""
scraper_rede.py — Consulta a rede credenciada Bradesco Saúde e salva em CSV.

Formulário SGSD (wwws.bradescoseguros.com.br/SGSD-SitePrestador/index.do):
  - Tipo de Estabelecimento  → --tipo
  - Especialidade            → --especialidade
  - Localização              → --endereco

Uso:
    python scraper_rede.py --especialidade "Dermatologia" --endereco "São Paulo, SP"
    python scraper_rede.py --tipo "Clínica" --especialidade "Cardiologia" --endereco "Rio de Janeiro"
    python scraper_rede.py --especialidade "Dermatologia" --endereco "São Paulo" --headless false --debug

Execute python setup_auth.py antes da primeira vez.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config import AUTH_STATE_PATH
from src.auth import detectar_login_na_pagina, sessao_existe
from src.browser import BrowserSession
from src.extract import extract_result_cards, verificar_sem_resultados, wait_for_results
from src.models import SearchFilters
from src.search import (
    click_search_button,
    detect_iframe_with_search_form,
    navegar_para_rede_credenciada,
    preencher_filtros,
)
from src.utils import garantir_pastas, gerar_nome_csv, salvar_csv, salvar_html, salvar_screenshot, setup_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scraper da rede credenciada Bradesco Saúde (SGSD)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Campos do formulário SGSD:
  --tipo          Tipo de Estabelecimento  (ex: "Clínica", "Hospital", "Laboratório")
  --especialidade Especialidade ou procedimento  (ex: "Dermatologia", "Cardiologia")
  --endereco      Localização / endereço  (ex: "São Paulo, SP", "Pinheiros, São Paulo")

Exemplos:
  python scraper_rede.py --especialidade "Dermatologia" --endereco "São Paulo, SP"
  python scraper_rede.py --tipo "Hospital" --especialidade "Cardiologia" --endereco "Rio de Janeiro"
  python scraper_rede.py --especialidade "Oftalmologia" --endereco "Campinas, SP" --output data/oftalmo.csv
  python scraper_rede.py --especialidade "Dermatologia" --endereco "São Paulo" --headless false --debug
        """,
    )

    # Filtros do formulário SGSD
    parser.add_argument("--tipo", default="", help="Tipo de Estabelecimento (ex: 'Clínica', 'Hospital')")
    parser.add_argument("--especialidade", default="", help="Especialidade ou procedimento (ex: 'Dermatologia')")
    parser.add_argument("--endereco", default="", help="Localização/endereço (ex: 'São Paulo, SP')")

    # Saída
    parser.add_argument("--output", default="", help="Caminho do CSV de saída (padrão: gerado em data/)")

    # Opções de browser
    parser.add_argument("--headless", default="true", choices=["true", "false"], help="Modo headless (padrão: true)")
    parser.add_argument("--slowmo", type=int, default=200, help="Delay em ms entre ações (padrão: 200)")
    parser.add_argument("--debug", action="store_true", help="Ativa screenshots, HTML e logs detalhados")
    parser.add_argument("--inspect", action="store_true", help="Pausa o browser para inspeção manual antes de preencher filtros")

    return parser.parse_args()


def main():
    args = parse_args()

    logger = setup_logging(debug=args.debug)
    garantir_pastas()

    if not sessao_existe(AUTH_STATE_PATH):
        logger.error(
            "auth_state.json não encontrado.\n"
            "Execute primeiro: python setup_auth.py"
        )
        sys.exit(1)

    filtros = SearchFilters(
        tipo_estabelecimento=args.tipo,
        especialidade=args.especialidade,
        endereco=args.endereco,
    )

    headless = args.headless.lower() == "true"
    logger.info(f"Iniciando scraper | filtros: {filtros.descricao()} | headless={headless}")

    with BrowserSession(
        headless=headless,
        slow_mo=args.slowmo,
        autenticado=True,
        auth_state=AUTH_STATE_PATH,
    ) as session:
        page = session.page

        logger.info("Navegando para a rede credenciada...")
        chegou = navegar_para_rede_credenciada(page)

        if not chegou or args.debug or args.inspect:
            salvar_screenshot(page, "estado_atual")
            salvar_html(page, "debug_pagina_atual")
            logger.info(f"URL atual: {page.url}")

        if not chegou:
            logger.error(
                "Não foi possível navegar até o formulário de busca.\n"
                "Veja data/estado_atual.png e data/debug_pagina_atual.html.\n"
                "Ajuste _URLS_DIRETAS em src/search.py com a URL correta."
            )
            if args.inspect:
                input("\n>>> Modo inspect: navegue no browser e pressione ENTER para sair: ")
            sys.exit(1)

        if detectar_login_na_pagina(page):
            logger.error(
                "Sessão expirada — página de login detectada.\n"
                "Execute: python setup_auth.py"
            )
            sys.exit(1)

        if args.inspect:
            print(f"\nURL atual: {page.url}")
            print("Browser aberto para inspeção. Pressione ENTER para continuar.")
            input(">>> ENTER para continuar (Ctrl+C para abortar): ")

        # Detecta iframe (o SGSD às vezes embute o formulário em iframe)
        frame_alvo = detect_iframe_with_search_form(page)
        alvo = frame_alvo or page

        if args.debug:
            salvar_screenshot(page, "antes_da_busca")

        # Preenche filtros
        logger.info("Preenchendo filtros...")
        status_filtros = preencher_filtros(alvo, filtros)
        logger.debug(f"Status dos filtros: {status_filtros}")

        falhos = [k for k, v in status_filtros.items() if v == "falhou"]
        if falhos:
            logger.warning(
                f"Filtros não preenchidos: {falhos}\n"
                "Rode com --headless false --debug para inspecionar."
            )

        # Clica em buscar
        logger.info("Clicando em Buscar...")
        if not click_search_button(alvo):
            if args.debug:
                salvar_screenshot(page, "erro_botao")
                salvar_html(page, "debug_erro_botao")
            logger.error("Botão de busca não encontrado. Abortando.")
            sys.exit(1)

        # Aguarda resultados
        carregou = wait_for_results(alvo)

        if args.debug:
            salvar_screenshot(page, "depois_da_busca")
            salvar_html(page, "debug_result_page")
            logger.debug("Screenshots e HTML de resultados salvos em data/")

        if verificar_sem_resultados(alvo):
            logger.warning("Nenhum resultado encontrado. Tente com filtros diferentes.")
            sys.exit(0)

        # Extrai dados
        logger.info("Extraindo resultados...")
        resultados = extract_result_cards(alvo, filtros, url_origem=page.url)

        if not resultados:
            logger.warning("Nenhum dado extraído. Use --debug para salvar o HTML e inspecionar.")
            sys.exit(0)

        logger.info(f"{len(resultados)} resultado(s) extraídos.")

        caminho_csv = Path(args.output) if args.output else gerar_nome_csv(filtros.descricao())
        try:
            salvo_em = salvar_csv([r.as_dict() for r in resultados], caminho_csv)
            logger.info(f"CSV salvo em: {salvo_em}")
            print(f"\nPronto! {len(resultados)} resultado(s) → {salvo_em}")
        except Exception as e:
            logger.error(f"Erro ao salvar CSV: {e}")
            sys.exit(1)


if __name__ == "__main__":
    main()
