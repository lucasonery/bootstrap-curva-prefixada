import argparse
import json
from pathlib import Path
from typing import Any

from bootstrap import construir_curva
from calendario import ler_feriados_anbima, localizar_arquivo_feriados
from parser_anbima import ler_titulos_anbima
from validacao import validar_reprecificacao


def _float_curto(valor: float, casas: int = 10) -> float:
    valor_arredondado = round(float(valor), casas)
    return valor_arredondado


def _serializar_curva(curva: list[dict[str, Any]]) -> list[dict[str, Any]]:
    curva_serializada = [
        {
            "data": item["data"],
            "du": item["du"],
            "prazo_anos": _float_curto(item["prazo_anos"], 6),
            "fator_desconto": _float_curto(item["fator_desconto"], 10),
            "taxa_spot": _float_curto(item["taxa_spot"], 10),
            "origem": item["origem"],
        }
        for item in curva
    ]
    return curva_serializada


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Constroi curva zero-cupom prefixada com LTN e NTN-F."
    )
    parser.add_argument("--txt", default=str(Path("data") / "ms260615.txt"))
    parser.add_argument("--feriados", default=None)
    argumentos = parser.parse_args()
    return argumentos


def main() -> None:
    args = parse_args()
    caminho_feriados = Path(args.feriados) if args.feriados else localizar_arquivo_feriados()

    titulos = ler_titulos_anbima(args.txt)
    feriados = ler_feriados_anbima(caminho_feriados)
    resultado = construir_curva(titulos, feriados)
    validacao = validar_reprecificacao(
        resultado["instrumentos_usados"],
        resultado["instrumentos_excluidos"],
        resultado["vertices"],
        resultado["fatores"],
    )

    saida = {
        "data_base": resultado["data_base"],
        "arquivo_txt": args.txt,
        "arquivo_feriados": str(caminho_feriados),
        "diagnostico": {
            **resultado["diagnostico"],
            "vertices_orfaos": resultado["vertices_orfaos"],
            "instrumentos_excluidos": [
                {
                    "titulo": titulo["titulo"],
                    "data_vencimento": titulo["data_vencimento"],
                    "motivo": "duplicado por vencimento; prioridade LTN > NTN-F",
                }
                for titulo in resultado["instrumentos_excluidos"]
            ],
            "validacao": validacao["resumo"],
        },
        "curva": _serializar_curva(resultado["curva"]),
        "diagnostico_excluidos": validacao["instrumentos_excluidos_diagnostico"],
    }

    print(json.dumps(saida, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
