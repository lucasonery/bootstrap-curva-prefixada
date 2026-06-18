from pathlib import Path
from typing import Any

from bootstrap import construir_curva
from calendario import ler_feriados_anbima
from parser_anbima import ler_titulos_anbima
from validacao import validar_reprecificacao


CAMINHO_TXT = Path("data") / "ms260615.txt"
CAMINHO_FERIADOS = Path("data") / "feriados_nacionais.xls"

# Evita reler o Excel e reconstruir a curva em todos os testes.
_CACHE_RESULTADO = None


def carregar_resultado() -> tuple[list[dict[str, Any]], list[Any], dict[str, Any]]:
    """Monta a curva uma unica vez para a bateria de testes.

    Os testes nao chamam main.py. Eles exercitam diretamente as funcoes do
    projeto, o que deixa as falhas mais faceis de localizar.
    """
    global _CACHE_RESULTADO

    if _CACHE_RESULTADO is not None:
        return _CACHE_RESULTADO

    assert CAMINHO_TXT.exists(), f"Arquivo TXT nao encontrado: {CAMINHO_TXT}"
    assert CAMINHO_FERIADOS.exists(), f"Arquivo de feriados nao encontrado: {CAMINHO_FERIADOS}"

    titulos = ler_titulos_anbima(str(CAMINHO_TXT))
    feriados = ler_feriados_anbima(str(CAMINHO_FERIADOS))
    resultado = construir_curva(titulos, feriados)

    _CACHE_RESULTADO = titulos, feriados, resultado
    return _CACHE_RESULTADO


def test_parser_carrega_titulos_ltn_e_ntnf() -> None:
    titulos = ler_titulos_anbima(str(CAMINHO_TXT))

    assert len(titulos) > 0
    assert all(titulo["titulo"] in {"LTN", "NTN-F"} for titulo in titulos)

    tipos = {titulo["titulo"] for titulo in titulos}

    assert "LTN" in tipos
    assert "NTN-F" in tipos


def test_construir_curva_retorna_estrutura_esperada() -> None:
    _, _, resultado = carregar_resultado()

    assert "data_base" in resultado
    assert "curva" in resultado
    assert "fatores" in resultado
    assert "diagnostico" in resultado
    assert "instrumentos_usados" in resultado
    assert "instrumentos_excluidos" in resultado
    assert "vertices_orfaos" in resultado

    assert len(resultado["curva"]) == len(resultado["vertices"])
    assert len(resultado["fatores"]) == len(resultado["vertices"])


def test_diagnostico_matriz_pilares_tem_posto_completo() -> None:
    _, _, resultado = carregar_resultado()

    diagnostico = resultado["diagnostico"]
    shape = diagnostico["shape_submatriz_pilares"]
    shape_precos = diagnostico["shape_vetor_precos_pilares"]
    posto = diagnostico["posto_submatriz_pilares"]

    assert shape[0] == shape[1]
    assert shape_precos[0] == shape[0]
    assert posto == shape[0]


def test_reprecificacao_instrumentos_usados_passa_tolerancia() -> None:
    _, _, resultado = carregar_resultado()

    validacao = validar_reprecificacao(
        resultado["instrumentos_usados"],
        resultado["instrumentos_excluidos"],
        resultado["vertices"],
        resultado["fatores"],
    )

    assert validacao["resumo"]["passou"] is True
    assert validacao["resumo"]["erro_maximo_instrumentos_usados"] <= 1e-4


def test_fatores_de_desconto_sao_positivos() -> None:
    _, _, resultado = carregar_resultado()

    for data, fator in resultado["fatores"].items():
        assert fator > 0, f"Fator nao positivo em {data}: {fator}"


def test_curva_tem_origem_real_ou_interpolado() -> None:
    _, _, resultado = carregar_resultado()

    origens_validas = {"real", "interpolado"}

    for ponto in resultado["curva"]:
        assert ponto["origem"] in origens_validas


def test_ltns_usadas_batem_taxa_indicativa() -> None:
    """Para LTN zero-cupom, a spot deve bater com a taxa indicativa."""
    _, _, resultado = carregar_resultado()

    curva_por_data = {ponto["data"]: ponto for ponto in resultado["curva"]}
    ltns_usadas = [
        titulo
        for titulo in resultado["instrumentos_usados"]
        if titulo["titulo"] == "LTN"
    ]

    assert len(ltns_usadas) > 0

    for titulo in ltns_usadas:
        data_vencimento = titulo["data_vencimento"]
        ponto_curva = curva_por_data[data_vencimento]

        taxa_spot = ponto_curva["taxa_spot"]
        taxa_indicativa = titulo["taxa_indicativa"]

        assert abs(taxa_spot - taxa_indicativa) < 1e-5


def test_titulos_excluidos_ficam_apenas_como_diagnostico() -> None:
    _, _, resultado = carregar_resultado()

    usados = {
        (titulo["titulo"], titulo["data_vencimento"])
        for titulo in resultado["instrumentos_usados"]
    }
    excluidos = {
        (titulo["titulo"], titulo["data_vencimento"])
        for titulo in resultado["instrumentos_excluidos"]
    }

    assert usados.isdisjoint(excluidos)


def test_vertices_orfaos_sao_interpolados() -> None:
    _, _, resultado = carregar_resultado()

    vertices_orfaos = set(resultado["vertices_orfaos"])
    curva_por_data = {ponto["data"]: ponto for ponto in resultado["curva"]}

    for data in vertices_orfaos:
        assert curva_por_data[data]["origem"] == "interpolado"
