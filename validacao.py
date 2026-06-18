from typing import Any

import numpy as np

from fluxos import gerar_fluxos


Titulo = dict[str, Any]
Fatores = dict[str, float]


def montar_linha_fluxos(titulo: Titulo, vertices: list[str]) -> np.ndarray:
    fluxos = gerar_fluxos(titulo)
    linha_fluxos = np.array([fluxos.get(data, 0.0) for data in vertices], dtype=float)
    return linha_fluxos


def reprecificar_titulo(titulo: Titulo, vertices: list[str], fatores: Fatores) -> float:
    """Calcula o PU modelado usando apenas os fluxos existentes do titulo."""
    fluxos = gerar_fluxos(titulo)
    preco_modelado = 0.0

    for data_fluxo, valor_fluxo in fluxos.items():
        if data_fluxo not in fatores:
            raise ValueError(
                "Fluxo sem fator de desconto na validacao: "
                f"{titulo['titulo']} {titulo['data_vencimento']} fluxo {data_fluxo}"
            )

        preco_modelado += valor_fluxo * fatores[data_fluxo]

    return preco_modelado


def _detalhar_erros(
    titulos: list[Titulo],
    vertices: list[str],
    fatores: Fatores,
) -> list[dict[str, Any]]:
    detalhes: list[dict[str, Any]] = []

    for titulo in titulos:
        preco_modelado = reprecificar_titulo(titulo, vertices, fatores)
        erro = preco_modelado - titulo["pu"]
        detalhes.append(
            {
                "titulo": titulo["titulo"],
                "data_vencimento": titulo["data_vencimento"],
                "pu_mercado": titulo["pu"],
                "pu_modelado": preco_modelado,
                "erro": erro,
            }
        )

    detalhes_erros = detalhes
    return detalhes_erros


def validar_reprecificacao(
    instrumentos_usados: list[Titulo],
    instrumentos_excluidos: list[Titulo],
    vertices: list[str],
    fatores: Fatores,
    tolerancia: float = 1e-4,
) -> dict[str, Any]:
    """Compara PU de mercado contra PU modelado pela curva.

    A validacao principal olha somente os instrumentos usados no bootstrap.
    Instrumentos excluidos por duplicidade aparecem como diagnostico, porque
    eles nao foram usados para determinar os fatores.
    """
    detalhes_usados = _detalhar_erros(instrumentos_usados, vertices, fatores)
    detalhes_excluidos = _detalhar_erros(instrumentos_excluidos, vertices, fatores)

    erro_maximo_usados = (
        max(abs(item["erro"]) for item in detalhes_usados) if detalhes_usados else 0.0
    )

    resultado_validacao = {
        "resumo": {
            "erro_maximo_instrumentos_usados": erro_maximo_usados,
            "tolerancia": tolerancia,
            "passou": erro_maximo_usados <= tolerancia,
            "total_excluidos_diagnostico": len(detalhes_excluidos),
        },
        "instrumentos_usados": detalhes_usados,
        "instrumentos_excluidos_diagnostico": detalhes_excluidos,
    }
    return resultado_validacao
