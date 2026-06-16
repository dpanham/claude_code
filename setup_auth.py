"""
setup_auth.py — Salva a sessão autenticada do portal Bradesco Saúde.

Uso:
    python setup_auth.py

Fluxo:
    1. O navegador abre em modo visível.
    2. Você faz login manualmente no portal.
    3. Volta ao terminal e pressiona ENTER.
    4. A sessão é salva em auth_state.json (fora do Git).
    5. O navegador fecha.
"""

import sys
from pathlib import Path

# Garante que o pacote src seja encontrado
sys.path.insert(0, str(Path(__file__).parent))

from playwright.sync_api import sync_playwright

from config import AUTH_STATE_PATH, BRADESCO_SAUDE_URL
from src.browser import criar_browser, criar_context_novo, nova_page
from src.utils import garantir_pastas, setup_logging

logger = setup_logging(debug=False)

# Abre o site público — o usuário faz login clicando no botão da página
URL_INICIO = BRADESCO_SAUDE_URL


def main():
    garantir_pastas()

    print("\n" + "=" * 60)
    print("  BRADESCO SAÚDE — Configuração de Autenticação")
    print("=" * 60)
    print()
    print("O navegador será aberto agora no site da Bradesco Saúde.")
    print()
    print("Instruções:")
    print("  1. Clique em 'Login' ou 'Área do beneficiário' na página.")
    print("  2. Faça login com seu CPF e senha normalmente.")
    print("  3. Complete qualquer verificação que aparecer (ex: SMS).")
    print("  4. Quando estiver logado no portal, volte aqui.")
    print("  5. Pressione ENTER para salvar a sessão.")
    print()
    print("AVISO: Não feche o navegador antes de pressionar ENTER.")
    print("=" * 60 + "\n")

    with sync_playwright() as p:
        browser = criar_browser(p, headless=False, slow_mo=100)
        context = criar_context_novo(browser)
        page = nova_page(context)

        try:
            page.goto(URL_INICIO, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass

        input(">>> Pressione ENTER depois de fazer login no navegador: ")

        context.storage_state(path=str(AUTH_STATE_PATH))
        print(f"\nSessão salva com sucesso em: {AUTH_STATE_PATH}")
        print("Agora você pode rodar: python scraper_rede.py --help\n")

        context.close()
        browser.close()


if __name__ == "__main__":
    main()
