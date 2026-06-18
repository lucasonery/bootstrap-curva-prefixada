# Bootstrap da Curva Zero-Cupom Prefixada

Este projeto constrói uma curva zero-cupom prefixada a partir de títulos
públicos brasileiros divulgados pela ANBIMA. A entrada principal é o TXT de
preços com LTN e NTN-F, e o calendário de feriados nacionais é usado para
calcular prazos em dias úteis.

O objetivo é obter, para cada data relevante de fluxo:

- a data do vértice;
- o prazo em dias úteis;
- o fator de desconto;
- a taxa spot anual em base 252.

## Como Modelei O Problema

Cada título é transformado em fluxos de caixa futuros.

A LTN é tratada como um título zero-cupom:

```text
fluxo no vencimento = 1000
```

Como ela só tem um pagamento, o fator de desconto do vencimento vem
diretamente do PU:

```text
d = PU / 1000
```

A NTN-F paga cupom semestral de 10% ao ano. O cupom usado é:

```text
cupom = 1000 * ((1 + 0.10) ** 0.5 - 1)
cupom = 48.808848...
```

Nas datas intermediárias, a NTN-F paga o cupom. No vencimento, paga:

```text
1000 + cupom
```

Com os fluxos montados, o problema pode ser visto como:

```text
C * d = P
```

onde `C` é a matriz de fluxos de caixa, `d` é o vetor de fatores de desconto e
`P` é o vetor de preços de mercado.

Os prazos são contados em dias úteis, excluindo fins de semana e feriados
nacionais. A taxa spot é calculada por:

```text
spot = fator_desconto ** (-252 / DU) - 1
```

## Método Escolhido

O método principal é um bootstrap sequencial. A ideia é ordenar os instrumentos
por vencimento e resolver a curva de forma encadeada: cada novo título usado na
calibração adiciona um novo pilar real da curva.

O fluxo é:

1. Ler o TXT da ANBIMA e manter apenas LTN e NTN-F.
2. Gerar os fluxos de caixa de cada título.
3. Identificar todas as datas de fluxo da curva.
4. Selecionar os instrumentos reais usados no bootstrap.
5. Resolver os fatores dos pilares reais em ordem crescente.
6. Interpolar datas sem instrumento real usando Flat Forward em base 252.
7. Reprecificar os instrumentos usados para validar a calibração.

Quando existe LTN e NTN-F com o mesmo vencimento, a LTN tem prioridade. Essa
escolha é intencional: como a LTN é zero-cupom, ela identifica diretamente o
fator de desconto daquele vencimento. A NTN-F duplicada fica como diagnóstico.

No arquivo `data/ms260615.txt`, por exemplo, existe duplicidade em
`2029-01-01`: há uma LTN e uma NTN-F vencendo nessa data. As duas não adicionam
dois novos fatores; elas competem pelo mesmo pilar da curva. Por isso, apenas
uma delas entra na calibração.

## Vértices Sem Instrumento Real

As NTN-Fs longas têm cupons semestrais. Algumas datas de cupom não têm uma LTN
ou NTN-F vencendo exatamente nelas. Essas datas são tratadas como vértices
interpolados, não como novos títulos artificiais.

Esse ponto é importante porque um vértice sem título real não tem PU observado.
Se eu criasse uma linha nova na matriz para esse vértice, teria que inventar um
preço para ele. Isso deixaria o sistema circular: o preço sintético dependeria
da própria curva que estou tentando encontrar.

O fator desses vértices é calculado por Flat Forward:

```text
d_t = d_0 * (d_1 / d_0) ** (DU(T0, t) / DU(T0, T1))
```

Essa fórmula segue a lógica da **Interpolação Flat Forward 252** descrita no
Manual de Curvas da B3, mas escrita diretamente em fatores de desconto. No
manual, as fórmulas costumam aparecer em taxa; aqui a conta é feita em fator
porque o bootstrap resolve primeiro `d`, não a taxa.

A relação entre taxa e fator é:

```text
d(T) = 1 / (1 + spot(T)) ** (DU(T) / 252)
```

Na forma em taxa, a fórmula da B3 calcula primeiro o fator acumulado
intermediário entre a taxa anterior e a posterior, e depois transforma esse
fator novamente em taxa anual:

```text
acc_t = acc_0 * (acc_1 / acc_0) ** ((DU_t - DU_0) / (DU_1 - DU_0))
spot_t = acc_t ** (252 / DU_t) - 1
```

Como `d = 1 / acc`, a mesma ideia pode ser escrita em fator de desconto:

```text
d_t = d_0 * (d_1 / d_0) ** ((DU_t - DU_0) / (DU_1 - DU_0))
```

No código, `DU(T0, t) / DU(T0, T1)` representa exatamente esse peso entre o
pilar anterior e o pilar posterior.

Usei Flat Forward porque ele é uma forma simples e defensável de preencher o
intervalo entre dois pilares reais: em vez de interpolar apenas as taxas spot
diretamente, ele mantém constante a taxa forward implícita entre `T0` e `T1`.
Isso costuma ser mais coerente com a lógica de fatores de desconto, porque a
interpolação acontece sobre a relação entre os fatores.

Também usei a base 252 na interpolação, porque os prazos da curva são medidos em
dias úteis. Assim, o peso do vértice intermediário considera o número de dias
úteis entre as datas, já excluindo fins de semana e feriados nacionais.

Com isso, o vértice interpolado entra na curva como fator conhecido, usado nas
equações dos títulos reais. Ele não entra como uma nova equação independente e
não exige um preço inventado.

Observação: a B3 também apresenta a **Interpolação Exponencial 252**, que é a
fórmula em taxa com `i_anterior`, `i_posterior` e peso por DU. Ela é parecida na
ideia de interpolar em base 252, mas não é exatamente a mesma forma usada aqui.
Neste projeto, a escolha foi a Flat Forward 252 por trabalhar melhor com os
fatores de desconto que saem do bootstrap.

## Por Que Não Usei Mínimos Quadrados Como Método Principal

Uma alternativa seria usar mínimos quadrados, por exemplo com
`np.linalg.lstsq`, para encontrar uma curva que minimize o erro entre preços
modelados e preços de mercado.

Essa abordagem pode ser útil quando os dados reais são incompatíveis entre si,
pois ela distribui os erros entre os instrumentos. O problema é que ela deixa de
ser um bootstrap exato: a curva passa a ser uma curva ajustada, não uma curva
extraída de forma encadeada a partir de instrumentos que identificam cada
pilar.

Por isso, escolhi manter o bootstrap como método principal. Ele é mais aderente
ao enunciado e deixa claro quais instrumentos calibram a curva. Os títulos que
não entram na calibração são reportados como diagnóstico.

## Validação

A validação reprecifica os instrumentos usados no bootstrap:

```text
PU_modelado = soma(fluxo_i * fator_i)
```

Para o arquivo atual, os instrumentos usados na calibração reprecificam com
erro próximo de zero. A NTN-F excluída por duplicidade é exibida separadamente
como diagnóstico, porque ela não foi usada para determinar os fatores da curva.

Também existe um teste de sanidade para LTN: como ela é zero-cupom, a taxa spot
calculada deve coincidir aproximadamente com a taxa indicativa do TXT.

## Estrutura Do Projeto

```text
parser_anbima.py   Lê o TXT da ANBIMA e filtra LTN/NTN-F.
fluxos.py          Gera os fluxos de caixa de LTN e NTN-F.
calendario.py      Lê feriados e calcula dias úteis.
bootstrap.py       Constrói a curva e resolve os fatores.
validacao.py       Reprecifica títulos e calcula erros.
main.py            Executa o fluxo completo via linha de comando.
tests/             Testes automatizados com pytest.
data/              Arquivos de entrada do case.
```

## Como Rodar

Instale as dependências:

```powershell
python -m pip install -r requirements.txt
```

Execute o projeto:

```powershell
python -B main.py
```

Por padrão, são usados:

```text
data/ms260615.txt
data/feriados_nacionais.xls
```

Também é possível informar os caminhos manualmente:

```powershell
python -B main.py --txt data/ms260615.txt --feriados data/feriados_nacionais.xls
```

## Testes

```powershell
python -m pytest -q
```

Os testes verificam leitura dos dados, geração da curva, posto da matriz dos
pilares reais, reprecificação dos instrumentos usados, fatores positivos,
vértices interpolados e consistência entre LTN e taxa spot.

## Complexidade

Definindo `n` como o tamanho efetivo dos dados processados pelo programa
títulos, feriados, fluxos de caixa e vértices da curva, a complexidade dominante
da solução é:

```text
Tempo:  O(n log n)
Espaço: O(n)
```

O `n` resume o tamanho do problema: quantidade de linhas relevantes no TXT,
quantidade de feriados, quantidade de fluxos gerados e quantidade de datas da
curva. Na prática, todos esses elementos crescem com o tamanho do arquivo de
entrada e com a quantidade de vencimentos disponíveis.

O termo dominante de tempo vem das ordenações feitas para preparar feriados,
vértices e pilares. Por isso, a ordem final fica `O(n log n)`.

As demais etapas principais são lineares:

- leitura do TXT: percorre as linhas uma vez;
- geração de fluxos: gera os pagamentos de cada título;
- seleção dos instrumentos reais: agrupa os títulos por vencimento;
- bootstrap sequencial: percorre os pilares em ordem;
- interpolação dos vértices órfãos: calcula os pontos intermediários;
- validação por reprecificação: soma os fluxos de cada título.

Essas etapas entram como `O(n)` e, portanto, não passam a dominar a ordenação
`O(n log n)`.

Nas etapas com bisseção, o número máximo de iterações é fixo no código. Por
isso, para análise assintótica, esse custo entra como constante multiplicando a
quantidade de fluxos avaliados, sem mudar a ordem dominante.

No caminho principal, a implementação não monta uma matriz densa `k x k` apenas
para calcular posto numérico. Como os instrumentos são ordenados por vencimento,
a submatriz dos pilares reais deve ser triangular inferior: cada linha pode ter
fluxos em pilares anteriores e no próprio vencimento, mas não em pilares futuros.
Se a diagonal é positiva, o posto completo fica garantido por estrutura. Essa
checagem evita o custo aproximado `O(k³)` de `np.linalg.matrix_rank` e reduz o
uso de memória de `O(k²)` para `O(n)`.

O espaço também é linear porque o programa guarda apenas estruturas
proporcionais ao tamanho dos dados: feriados, títulos, fluxos pré-calculados,
vértices, fatores de desconto e a curva final. Como a matriz densa não é
necessária no caminho principal, o consumo de memória não cresce de forma
quadrática.

Para o tamanho típico dos arquivos da ANBIMA usados neste case, o custo é
baixo. A parte mais importante da solução é manter a modelagem financeira
explícita: pilares reais são calibrados por preços observados, e vértices sem
instrumento real são interpolados, não tratados como títulos com preço
inventado.
