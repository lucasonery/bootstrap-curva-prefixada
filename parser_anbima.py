from datetime import datetime
from pathlib import Path
from typing import Any


TITULOS_SUPORTADOS = {"LTN", "NTN-F"}
Titulo = dict[str, Any]


def converter_data(data_str: str) -> str:
    data = datetime.strptime(data_str.strip(), "%Y%m%d")
    data_formatada = data.strftime("%Y-%m-%d")
    return data_formatada


def converter_numero(numero_str: str) -> float:
    numero_formatado = numero_str.strip().replace(",", ".")
    numero = float(numero_formatado)
    return numero


def ler_titulos_anbima(caminho_arquivo: str | Path) -> list[Titulo]:
    """Le o TXT da ANBIMA e retorna apenas os titulos usados na curva.

    O TXT contem varias familias de titulos publicos. Para este case, a curva
    prefixada e construida somente com LTN e NTN-F. Cada linha relevante vira
    um dicionario simples, que sera usado depois para gerar fluxos e precos.
    """
    titulos: list[Titulo] = []

    with open(caminho_arquivo, "r", encoding="ISO-8859-1") as arquivo:
        linhas = arquivo.read().splitlines()

    for linha in linhas:
        colunas = linha.split("@")

        if not colunas or colunas[0] not in TITULOS_SUPORTADOS:
            continue

        titulo = {
            "titulo": colunas[0],
            "data_referencia": converter_data(colunas[1]),
            "codigo_selic": colunas[2].strip(),
            "data_base_emissao": converter_data(colunas[3]),
            "data_vencimento": converter_data(colunas[4]),
            "taxa_indicativa": converter_numero(colunas[7]) / 100.0,
            "pu": converter_numero(colunas[8]),
        }

        titulos.append(titulo)

    return titulos


if __name__ == "__main__":
    titulos = ler_titulos_anbima("data/ms260615.txt")

    print(f"Total de titulos encontrados: {len(titulos)}")
    print()

    for titulo in titulos:
        print(titulo)
