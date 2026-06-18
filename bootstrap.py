from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

import numpy as np

from calendario import dias_uteis, preparar_feriados
from fluxos import gerar_fluxos
from parser_anbima import ler_titulos_anbima


TOLERANCIA_PRECO = 1e-10
Titulo = dict[str, Any]
Fluxos = dict[str, float]
Fatores = dict[str, float]
FluxosPorTitulo = dict[int, Fluxos]
ContadorDU = Callable[[str, str], int]


def _precalcular_fluxos(titulos: list[Titulo]) -> FluxosPorTitulo:
    """Evita regerar fluxos das mesmas NTN-Fs durante todo o bootstrap."""
    fluxos_por_titulo = {id(titulo): gerar_fluxos(titulo) for titulo in titulos}
    return fluxos_por_titulo


def _fluxos_do_titulo(titulo: Titulo, fluxos_por_titulo: FluxosPorTitulo) -> Fluxos:
    fluxos = fluxos_por_titulo[id(titulo)]
    return fluxos


def _criar_contador_du(feriados: Iterable[date] | np.ndarray) -> ContadorDU:
    """Cria um contador DU com cache para pares de datas repetidos."""
    cache: dict[tuple[str, str], int] = {}

    def contar(data_inicio: str, data_fim: str) -> int:
        chave = (data_inicio, data_fim)
        if chave not in cache:
            cache[chave] = dias_uteis(data_inicio, data_fim, feriados)
        quantidade_dias_uteis = cache[chave]
        return quantidade_dias_uteis

    return contar


def obter_vertices(
    titulos: list[Titulo],
    fluxos_por_titulo: FluxosPorTitulo | None = None,
) -> list[str]:
    """Coleta todas as datas de fluxo geradas pelos titulos de entrada."""
    fluxos_por_titulo = fluxos_por_titulo or _precalcular_fluxos(titulos)
    vertices = set()

    for titulo in titulos:
        vertices.update(_fluxos_do_titulo(titulo, fluxos_por_titulo).keys())

    vertices_ordenados = sorted(vertices)
    return vertices_ordenados


def selecionar_instrumentos_reais(titulos: list[Titulo]) -> tuple[list[Titulo], list[Titulo]]:
    """Seleciona um instrumento real por vencimento, com prioridade LTN > NTN-F.

    Quando LTN e NTN-F vencem na mesma data, a LTN e preferida porque e
    zero-cupom e fornece diretamente o fator desse vencimento. A NTN-F
    duplicada nao some: ela fica separada para diagnostico de reprecificacao.
    """
    por_vencimento: defaultdict[str, list[Titulo]] = defaultdict(list)

    for titulo in titulos:
        por_vencimento[titulo["data_vencimento"]].append(titulo)

    selecionados: list[Titulo] = []
    excluidos: list[Titulo] = []

    for vencimento in sorted(por_vencimento):
        candidatos = por_vencimento[vencimento]
        ltns = [titulo for titulo in candidatos if titulo["titulo"] == "LTN"]
        ntnfs = [titulo for titulo in candidatos if titulo["titulo"] == "NTN-F"]

        if ltns:
            selecionados.append(ltns[0])
            excluidos.extend(ltns[1:])
            excluidos.extend(ntnfs)
        elif ntnfs:
            selecionados.append(ntnfs[0])
            excluidos.extend(ntnfs[1:])

    resultado = selecionados, excluidos
    return resultado


def montar_submatriz_pilares(
    instrumentos: list[Titulo],
    pilares: list[str],
    fluxos_por_titulo: FluxosPorTitulo | None = None,
) -> np.ndarray:
    """Matriz apenas dos pilares reais, usada para diagnosticar identificacao.

    Vertices orfaos/interpolados nao entram aqui. O posto dessa submatriz
    responde se os instrumentos reais selecionados conseguem identificar seus
    proprios pilares.
    """
    fluxos_por_titulo = fluxos_por_titulo or _precalcular_fluxos(instrumentos)
    matriz: list[list[float]] = []

    for titulo in instrumentos:
        fluxos = _fluxos_do_titulo(titulo, fluxos_por_titulo)
        matriz.append([fluxos.get(pilar, 0.0) for pilar in pilares])

    matriz_pilares = np.array(matriz, dtype=float)
    return matriz_pilares


def montar_vetor_precos_pilares(instrumentos: list[Titulo]) -> np.ndarray:
    """Monta o vetor P com os PUs dos instrumentos reais selecionados."""
    precos = [titulo["pu"] for titulo in instrumentos]
    vetor_precos = np.array(precos, dtype=float)
    return vetor_precos


def montar_sistema_pilares(
    instrumentos: list[Titulo],
    pilares: list[str],
    fluxos_por_titulo: FluxosPorTitulo | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Monta explicitamente C e P para os pilares reais.

    Esta matriz nao inclui vertices orfaos como novas equacoes. Ela representa
    apenas os instrumentos com preco real de mercado, que sao os instrumentos
    efetivamente usados para identificar os pilares da curva.
    """
    matriz_fluxos = montar_submatriz_pilares(
        instrumentos,
        pilares,
        fluxos_por_titulo,
    )
    vetor_precos = montar_vetor_precos_pilares(instrumentos)
    sistema = matriz_fluxos, vetor_precos
    return sistema


def diagnosticar_estrutura_pilares(
    instrumentos: list[Titulo],
    pilares: list[str],
    fluxos_por_titulo: FluxosPorTitulo | None = None,
) -> dict[str, Any]:
    """Valida posto completo sem montar matriz densa nem chamar rank numerico.

    Como os instrumentos sao ordenados por vencimento, a submatriz dos pilares
    reais deve ser triangular inferior: cada titulo pode ter fluxos em pilares
    anteriores e no proprio vencimento, mas nao em pilares futuros. Se a
    diagonal e positiva, essa estrutura ja garante posto completo.
    """
    quantidade_instrumentos = len(instrumentos)
    quantidade_pilares = len(pilares)

    if quantidade_instrumentos != quantidade_pilares:
        raise ValueError(
            "Quantidade de instrumentos reais difere da quantidade de pilares: "
            f"instrumentos={quantidade_instrumentos}, pilares={quantidade_pilares}"
        )

    fluxos_por_titulo = fluxos_por_titulo or _precalcular_fluxos(instrumentos)
    indice_por_pilar = {pilar: indice for indice, pilar in enumerate(pilares)}

    for indice_linha, titulo in enumerate(instrumentos):
        vencimento = titulo["data_vencimento"]

        if vencimento != pilares[indice_linha]:
            raise ValueError(
                "Instrumentos e pilares fora da mesma ordem de vencimento: "
                f"linha={indice_linha}, titulo={vencimento}, pilar={pilares[indice_linha]}"
            )

        fluxos = _fluxos_do_titulo(titulo, fluxos_por_titulo)
        fluxo_diagonal = fluxos.get(vencimento, 0.0)

        if fluxo_diagonal <= 0.0:
            raise ValueError(
                "Diagonal nula ou negativa na submatriz dos pilares reais: "
                f"{titulo['titulo']} {vencimento}"
            )

        for data_fluxo, valor_fluxo in fluxos.items():
            if valor_fluxo == 0.0 or data_fluxo not in indice_por_pilar:
                continue

            indice_coluna = indice_por_pilar[data_fluxo]
            if indice_coluna > indice_linha:
                raise ValueError(
                    "Fluxo em pilar futuro quebra a estrutura triangular: "
                    f"{titulo['titulo']} {vencimento} fluxo {data_fluxo}"
                )

    diagnostico = {
        "shape_submatriz_pilares": (quantidade_instrumentos, quantidade_pilares),
        "shape_vetor_precos_pilares": (quantidade_instrumentos,),
        "posto_submatriz_pilares": quantidade_pilares,
        "checagem_posto": "estrutural_triangular",
    }
    return diagnostico


def interpolar_flat_forward(
    data_0: str,
    fator_0: float,
    data_1: str,
    fator_1: float,
    data_t: str,
    feriados: Iterable[date] | np.ndarray,
    contar_du: ContadorDU | None = None,
) -> float:
    """Interpola fator de desconto por Flat Forward em base DU/252.

    A interpolacao acontece entre dois pilares reais ja definidos no intervalo:
    um pilar anterior conhecido e um pilar atual que acabou de ser resolvido.
    """
    contar_du = contar_du or (lambda inicio, fim: dias_uteis(inicio, fim, feriados))
    du_total = contar_du(data_0, data_1)
    du_parcial = contar_du(data_0, data_t)

    if du_total <= 0:
        raise ValueError(f"Intervalo invalido para interpolacao: {data_0} -> {data_1}")

    peso = du_parcial / du_total
    fator_interpolado = fator_0 * ((fator_1 / fator_0) ** peso)
    return fator_interpolado


def _preco_modelado_com_fator(
    titulo: Titulo,
    fator_atual: float,
    fatores_conhecidos: Fatores,
    orfaos_intervalo: set[str],
    pilar_anterior: str | None,
    fator_anterior: float | None,
    feriados: Iterable[date] | np.ndarray,
    fluxos: Fluxos,
    contar_du: ContadorDU,
) -> float:
    """Preco do titulo assumindo um candidato para o fator do pilar atual.

    Essa funcao e usada quando existem vertices orfaos no intervalo. O preco
    passa a depender do fator candidato, pois os orfaos sao interpolados entre
    o pilar anterior e esse candidato.
    """
    vencimento = titulo["data_vencimento"]
    preco = 0.0

    for data_fluxo, valor_fluxo in fluxos.items():
        if data_fluxo in fatores_conhecidos:
            fator = fatores_conhecidos[data_fluxo]
        elif data_fluxo == vencimento:
            fator = fator_atual
        elif data_fluxo in orfaos_intervalo and pilar_anterior is not None:
            if fator_anterior is None:
                raise ValueError("Fator anterior ausente para interpolar orfao.")
            fator = interpolar_flat_forward(
                pilar_anterior,
                fator_anterior,
                vencimento,
                fator_atual,
                data_fluxo,
                feriados,
                contar_du,
            )
        else:
            raise ValueError(
                "Fluxo sem fator conhecido/interpolavel: "
                f"{titulo['titulo']} {vencimento} fluxo {data_fluxo}"
            )

        preco += valor_fluxo * fator

    preco_modelado = preco
    return preco_modelado


def _resolver_bissecao(
    funcao_erro: Callable[[float], float],
    minimo: float = 1e-12,
    maximo: float = 2.0,
) -> float:
    """Resolve uma equacao escalar por bissecao.

    No bootstrap, a variavel escalar e o fator de desconto do pilar atual.
    A raiz e o ponto em que PU modelado - PU de mercado = 0.
    """
    erro_min = funcao_erro(minimo)

    if abs(erro_min) <= TOLERANCIA_PRECO:
        raiz = minimo
        return raiz

    if erro_min > 0:
        raise ValueError("Nao ha raiz positiva: preco modelado minimo ja excede o PU.")

    limite_superior = maximo
    erro_max = funcao_erro(limite_superior)

    while erro_max < 0 and limite_superior < 100.0:
        limite_superior *= 2.0
        erro_max = funcao_erro(limite_superior)

    if erro_max < 0:
        raise ValueError("Nao foi possivel encontrar bracket para o fator de desconto.")

    for _ in range(120):
        meio = (minimo + limite_superior) / 2.0
        erro_meio = funcao_erro(meio)

        if abs(erro_meio) <= TOLERANCIA_PRECO:
            raiz = meio
            return raiz

        if erro_meio < 0:
            minimo = meio
        else:
            limite_superior = meio

    raiz = (minimo + limite_superior) / 2.0
    return raiz


def resolver_fator_pilar(
    titulo: Titulo,
    fatores_conhecidos: Fatores,
    orfaos_intervalo: list[str],
    pilar_anterior: str | None,
    fator_anterior: float | None,
    feriados: Iterable[date] | np.ndarray,
    fluxos: Fluxos | None = None,
    contar_du: ContadorDU | None = None,
) -> float:
    """Resolve o fator de desconto de um pilar real.

    Existem dois casos:
    1. Sem vertices orfaos no intervalo: resolve diretamente por algebra.
    2. Com vertices orfaos: resolve por bissecao, pois os orfaos dependem do
       fator atual via Flat Forward.

    Em nenhum caso um vertice orfao vira uma nova equacao com preco inventado.
    """
    vencimento = titulo["data_vencimento"]
    fluxos = fluxos or gerar_fluxos(titulo)
    contar_du = contar_du or (lambda inicio, fim: dias_uteis(inicio, fim, feriados))
    orfaos_usados = [data for data in orfaos_intervalo if data in fluxos]
    orfaos_usados_set = set(orfaos_usados)

    if not orfaos_usados:
        soma_conhecida = 0.0

        for data_fluxo, valor_fluxo in fluxos.items():
            if data_fluxo == vencimento:
                continue
            if data_fluxo not in fatores_conhecidos:
                raise ValueError(
                    "Fluxo anterior sem fator conhecido: "
                    f"{titulo['titulo']} {vencimento} fluxo {data_fluxo}"
                )
            soma_conhecida += valor_fluxo * fatores_conhecidos[data_fluxo]

        fluxo_vencimento = fluxos.get(vencimento, 0.0)
        if fluxo_vencimento <= 0:
            raise ValueError(f"Titulo sem fluxo no vencimento: {titulo}")

        fator = (titulo["pu"] - soma_conhecida) / fluxo_vencimento
    else:
        if pilar_anterior is None:
            raise ValueError(
                "Nao ha ancora anterior para interpolar vertices orfaos "
                f"antes de {vencimento}."
            )

        def erro(fator_candidato: float) -> float:
            preco = _preco_modelado_com_fator(
                titulo,
                fator_candidato,
                fatores_conhecidos,
                orfaos_usados_set,
                pilar_anterior,
                fator_anterior,
                feriados,
                fluxos,
                contar_du,
            )
            erro_preco = preco - titulo["pu"]
            return erro_preco

        fator = _resolver_bissecao(erro)

    if fator <= 0:
        raise ValueError(f"Fator de desconto nao positivo em {vencimento}: {fator}")

    fator_resolvido = fator
    return fator_resolvido


def _calcular_taxa_spot(fator_desconto: float, du: int) -> float:
    if du <= 0:
        raise ValueError("DU deve ser positivo para calcular taxa spot.")

    taxa_spot = fator_desconto ** (-252.0 / du) - 1.0
    return taxa_spot


def construir_curva(titulos: list[Titulo], feriados: Iterable[date] | np.ndarray) -> dict[str, Any]:
    """Orquestra o bootstrap completo.

    Ordem conceitual:
    1. encontra todos os vertices de fluxo;
    2. escolhe instrumentos reais, respeitando prioridade LTN > NTN-F;
    3. separa vertices orfaos;
    4. percorre os pilares reais em ordem crescente;
    5. resolve fatores reais e interpola orfaos entre pilares;
    6. converte fatores em taxas spot base 252.
    """
    if not titulos:
        raise ValueError("Nenhum titulo LTN ou NTN-F encontrado.")

    datas_base = {titulo["data_referencia"] for titulo in titulos}
    if len(datas_base) != 1:
        raise ValueError(f"Arquivo com multiplas datas de referencia: {sorted(datas_base)}")

    data_base = datas_base.pop()
    feriados = preparar_feriados(feriados)
    contar_du = _criar_contador_du(feriados)
    fluxos_por_titulo = _precalcular_fluxos(titulos)
    vertices = obter_vertices(titulos, fluxos_por_titulo)
    selecionados, excluidos = selecionar_instrumentos_reais(titulos)
    pilares = [titulo["data_vencimento"] for titulo in selecionados]
    pilares_set = set(pilares)
    vertices_orfaos = [data for data in vertices if data not in pilares_set]
    diagnostico_pilares = diagnosticar_estrutura_pilares(
        selecionados,
        pilares,
        fluxos_por_titulo,
    )

    fatores = {}
    origem_fator = {}
    pilar_anterior = None
    fator_anterior = None
    indice_orfao = 0

    for titulo in selecionados:
        vencimento = titulo["data_vencimento"]
        # Orfaos do intervalo atual: datas de fluxo entre o pilar anterior e
        # o vencimento do titulo que esta sendo usado agora.
        while (
            indice_orfao < len(vertices_orfaos)
            and pilar_anterior is not None
            and vertices_orfaos[indice_orfao] <= pilar_anterior
        ):
            indice_orfao += 1

        inicio_intervalo = indice_orfao
        while (
            indice_orfao < len(vertices_orfaos)
            and vertices_orfaos[indice_orfao] < vencimento
        ):
            indice_orfao += 1

        orfaos_intervalo = vertices_orfaos[inicio_intervalo:indice_orfao]

        fator_atual = resolver_fator_pilar(
            titulo,
            fatores,
            orfaos_intervalo,
            pilar_anterior,
            fator_anterior,
            feriados,
            _fluxos_do_titulo(titulo, fluxos_por_titulo),
            contar_du,
        )

        fatores[vencimento] = fator_atual
        origem_fator[vencimento] = "real"

        if orfaos_intervalo:
            if pilar_anterior is None:
                raise ValueError(
                    "Nao ha pilar anterior para interpolar os primeiros vertices orfaos."
                )

            for data_orfa in orfaos_intervalo:
                # Depois que o fator do pilar atual foi encontrado, os orfaos
                # do intervalo deixam de ser desconhecidos e entram na curva.
                fatores[data_orfa] = interpolar_flat_forward(
                    pilar_anterior,
                    fator_anterior,
                    vencimento,
                    fator_atual,
                    data_orfa,
                    feriados,
                    contar_du,
                )
                origem_fator[data_orfa] = "interpolado"

        pilar_anterior = vencimento
        fator_anterior = fator_atual

    vertices_sem_fator = [data for data in vertices if data not in fatores]
    if vertices_sem_fator:
        raise ValueError(
            "Existem vertices sem fator de desconto. Verifique ancoras reais: "
            f"{vertices_sem_fator}"
        )

    curva: list[dict[str, Any]] = []
    for data in vertices:
        du = contar_du(data_base, data)
        fator = fatores[data]
        curva.append(
            {
                "data": data,
                "du": du,
                "prazo_anos": du / 252.0,
                "fator_desconto": fator,
                "taxa_spot": _calcular_taxa_spot(fator, du),
                "origem": origem_fator[data],
            }
        )

    resultado = {
        "data_base": data_base,
        "vertices": vertices,
        "curva": curva,
        "fatores": fatores,
        "instrumentos_usados": selecionados,
        "instrumentos_excluidos": excluidos,
        "vertices_orfaos": vertices_orfaos,
        "diagnostico": {
            "total_titulos_reais": len(titulos),
            "total_vertices": len(vertices),
            "total_instrumentos_usados": len(selecionados),
            "total_instrumentos_excluidos": len(excluidos),
            "total_vertices_orfaos": len(vertices_orfaos),
            **diagnostico_pilares,
        },
    }
    return resultado


if __name__ == "__main__":
    from calendario import ler_feriados_anbima, localizar_arquivo_feriados
    from validacao import validar_reprecificacao

    titulos = ler_titulos_anbima("data/ms260615.txt")
    feriados = ler_feriados_anbima(localizar_arquivo_feriados())
    resultado = construir_curva(titulos, feriados)
    validacao = validar_reprecificacao(
        resultado["instrumentos_usados"],
        resultado["instrumentos_excluidos"],
        resultado["vertices"],
        resultado["fatores"],
    )

    print(resultado["diagnostico"])
    print(validacao["resumo"])
