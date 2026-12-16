"""Generate the human installation manual from the shared Markdown source."""

import gerar_guia_pdf as guia

guia.SOURCE = guia.ROOT / "docs" / "INSTALACAO_LOCAL.md"
guia.OUTPUT = guia.ROOT / "docs" / "INSTALACAO_LOCAL.pdf"
guia.SUBTITLE = "Manual de instalação e operação local | Windows"

if __name__ == "__main__":
    guia.main()
