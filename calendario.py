from datetime import date, datetime
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


def normalizar_data(valor: object) -> date:
    if isinstance(valor, date) and not isinstance(valor, datetime):
        data_normalizada = valor
        return data_normalizada

    if isinstance(valor, datetime):
        data_normalizada = valor.date()
        return data_normalizada

    if isinstance(valor, np.datetime64):
        data_normalizada = pd.Timestamp(valor).date()
        return data_normalizada

    if isinstance(valor, str):
        texto = valor.strip()
        for formato in ("%Y-%m-%d", "%d/%m/%Y", "%Y%m%d"):
            try:
                data_normalizada = datetime.strptime(texto, formato).date()
                return data_normalizada
            except ValueError:
                pass

    raise ValueError(f"Data invalida: {valor!r}")


def _datas_da_primeira_coluna(dataframe: pd.DataFrame) -> set[date]:
    datas: set[date] = set()

    if dataframe.empty:
        datas_extraidas = datas
        return datas_extraidas

    primeira_coluna = dataframe.iloc[:, 0]

    for valor in primeira_coluna:
        if pd.isna(valor):
            continue
        try:
            datas.add(normalizar_data(valor))
        except ValueError:
            continue

    datas_extraidas = datas
    return datas_extraidas


def _ler_com_pandas(caminho: Path) -> set[date]:
    sufixo = caminho.suffix.lower()

    if sufixo in {".csv", ".txt"}:
        dataframe = pd.read_csv(caminho, sep=None, engine="python")
        datas = _datas_da_primeira_coluna(dataframe)
        return datas

    dataframe = pd.read_excel(caminho)
    datas = _datas_da_primeira_coluna(dataframe)
    return datas


def ler_feriados_anbima(caminho_arquivo: str | Path) -> list[date]:
    """Le o calendario de feriados nacionais usado na contagem DU.

    O arquivo oficial da ANBIMA esta em formato .xls. O pandas usa o pacote
    xlrd para esse formato, por isso ele aparece em requirements.txt.
    """
    caminho = Path(caminho_arquivo).resolve()

    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de feriados nao encontrado: {caminho}")

    try:
        feriados = sorted(_ler_com_pandas(caminho))
        return feriados
    except ImportError as exc:
        raise ImportError(
            "Para ler feriados em .xls, instale as dependencias com "
            "`python -m pip install -r requirements.txt`. "
            "O pandas precisa do pacote xlrd para esse formato."
        ) from exc


def preparar_feriados(feriados: Iterable[date] | np.ndarray) -> np.ndarray:
    """Normaliza feriados uma vez para uso repetido em np.busday_count."""
    if isinstance(feriados, np.ndarray) and feriados.dtype == "datetime64[D]":
        feriados_preparados = feriados
        return feriados_preparados

    feriados_preparados = np.array(sorted(feriados), dtype="datetime64[D]")
    return feriados_preparados


def localizar_arquivo_feriados() -> Path:
    """Localiza o arquivo de feriados dentro da pasta data/ do projeto."""
    candidatos = [
        Path("data") / "feriados_nacionais.xls",
        Path("data") / "feriados nacionais.xls",
    ]

    for caminho in candidatos:
        if caminho.exists():
            caminho_encontrado = caminho
            return caminho_encontrado

    raise FileNotFoundError(
        "Arquivo de feriados nao encontrado. Informe o caminho no argumento "
        "--feriados ou coloque feriados_nacionais.xls em data/."
    )


def dias_uteis(
    data_inicio: str | date,
    data_fim: str | date,
    feriados: Iterable[date] | np.ndarray,
) -> int:
    """Conta dias uteis no intervalo [data_inicio, data_fim).

    Essa convencao bate com o exemplo do case: conta os dias uteis entre a
    data-base e a data de pagamento, excluindo a data-base.
    """
    inicio = normalizar_data(data_inicio)
    fim = normalizar_data(data_fim)

    if fim < inicio:
        raise ValueError(f"Data final anterior a inicial: {inicio} -> {fim}")

    feriados_np = preparar_feriados(feriados)
    quantidade_dias_uteis = int(np.busday_count(inicio, fim, holidays=feriados_np))
    return quantidade_dias_uteis
