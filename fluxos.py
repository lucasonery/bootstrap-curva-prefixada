from datetime import date, datetime
from typing import Any

from dateutil.relativedelta import relativedelta


VALOR_NOMINAL = 1000.0
TAXA_CUPOM_NTNF_AA = 0.10
Titulo = dict[str, Any]
Fluxos = dict[str, float]


def calcular_cupom_ntnf(
    valor_nominal: float = VALOR_NOMINAL,
    taxa_cupom_anual: float = TAXA_CUPOM_NTNF_AA,
) -> float:
    """Calcula o cupom semestral da NTN-F a partir da taxa anual de 10%."""
    fator_semestral = (1 + taxa_cupom_anual) ** 0.5 - 1
    cupom = valor_nominal * fator_semestral
    return cupom


def str_para_data(data_str: str) -> date:
    data = datetime.strptime(data_str, "%Y-%m-%d").date()
    return data


def data_para_str(data: date) -> str:
    data_formatada = data.strftime("%Y-%m-%d")
    return data_formatada


def gerar_fluxos_ltn(titulo: Titulo) -> Fluxos:
    """LTN e zero-cupom: existe apenas um fluxo de 1000 no vencimento."""
    data_vencimento = str(titulo["data_vencimento"])
    fluxos = {data_vencimento: VALOR_NOMINAL}
    return fluxos


def gerar_datas_cupom_ntnf(data_base: str, data_vencimento: str) -> list[date]:
    """Gera datas semestrais de cupom da NTN-F, sempre olhando para frente."""
    base = str_para_data(data_base)
    vencimento = str_para_data(data_vencimento)

    datas: list[date] = []
    data_atual = vencimento

    while data_atual > base:
        datas.append(data_atual)
        data_atual = data_atual - relativedelta(months=6)

    datas_ordenadas = sorted(datas)
    return datas_ordenadas


def gerar_fluxos_ntnf(titulo: Titulo) -> Fluxos:
    """Gera os cupons semestrais e adiciona principal no vencimento."""
    cupom = calcular_cupom_ntnf()
    datas_cupom = gerar_datas_cupom_ntnf(
        titulo["data_referencia"],
        titulo["data_vencimento"],
    )
    fluxos: Fluxos = {}

    for data in datas_cupom:
        valor = cupom

        if data == str_para_data(titulo["data_vencimento"]):
            valor += VALOR_NOMINAL

        fluxos[data_para_str(data)] = valor

    fluxos_ordenados = dict(sorted(fluxos.items()))
    return fluxos_ordenados


def gerar_fluxos(titulo: Titulo) -> Fluxos:
    """Escolhe a regra de fluxo correta para cada tipo de titulo."""
    if titulo["titulo"] == "LTN":
        return gerar_fluxos_ltn(titulo)

    if titulo["titulo"] == "NTN-F":
        return gerar_fluxos_ntnf(titulo)

    raise ValueError(f"Titulo nao suportado: {titulo['titulo']}")


if __name__ == "__main__":
    ltn = {
        "titulo": "LTN",
        "data_referencia": "2026-06-15",
        "data_vencimento": "2026-07-01",
        "pu": 993.641672,
    }

    ntnf = {
        "titulo": "NTN-F",
        "data_referencia": "2026-06-15",
        "data_vencimento": "2027-01-01",
        "pu": 1023.599986,
    }

    print("LTN:")
    print(gerar_fluxos(ltn))

    print("\nNTN-F:")
    print(gerar_fluxos(ntnf))
