import os

from coletor.ambiente import carregar_ambiente


def test_env_carrega_chaves_sem_expandir_segredos(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    path = tmp_path / ".env"
    path.write_text(
        'GEMINI_API_KEY="teste#literal${OUTRA_VARIAVEL}"\n', encoding="utf-8-sig"
    )
    assert carregar_ambiente(path)
    assert os.environ["GEMINI_API_KEY"] == "teste#literal${OUTRA_VARIAVEL}"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert capsys.readouterr().out == ""


def test_ambiente_do_processo_tem_precedencia(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "chave-do-processo")
    path = tmp_path / ".env"
    path.write_text("GEMINI_API_KEY=chave-do-arquivo\n", encoding="utf8")
    carregar_ambiente(path)
    assert os.environ["GEMINI_API_KEY"] == "chave-do-processo"


def test_env_ausente_e_cwd_nao_alteram_o_caminho(tmp_path, monkeypatch):
    from coletor.ambiente import ENV_PROJETO

    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.chdir(tmp_path)
    assert (
        ENV_PROJETO.name == ".env"
        and ENV_PROJETO.parent.name == "simetrio-teste-tecnico"
    )
    assert carregar_ambiente(tmp_path / "inexistente.env") is False
