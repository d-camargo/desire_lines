# Métodos de Alocação e Escopo Operacional

Esta página detalha os métodos de alocação de tráfego disponíveis no **Desire Lines**, as funções de atraso volume-tempo (VDF), as diferenças conceituais entre as abordagens de rede sintética e rede real, a classificação aproximada de Nível de Serviço (LOS), o escopo operacional rodoviário e urbano macroscópico, a modelagem de conversões e interseções, a capacidade por classe funcional urbana, o envelope de desempenho do motor de alocação e o procedimento de calibração da macrossimulação com contagens pelo GEH.

---

## 1. Métodos de Alocação de Tráfego

O plugin disponibiliza seis métodos principais de alocação de tráfego sobre redes viárias (definidos nos módulos [`traffic/assignment.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/assignment.py) e [`traffic/sue.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/sue.py)): **All-or-Nothing (AoN)**, **Equilíbrio por Médias Sucessivas (MSA)**, **Equilíbrio de Frank-Wolfe (FW)** e suas variantes **conjugada (CFW)** e **biconjugada (BFW)** (método padrão do painel), além do **Equilíbrio Estocástico do Usuário (SUE — logit de Dial)**. Todos os métodos iterativos avaliam o tempo de viagem pela função de atraso configurada por arco ([seção 11](#11-funcoes-de-atraso-vdf) — BPR no padrão, com cônica e Akçelik também disponíveis).

### 1.1 All-or-Nothing (AoN / Tudo-ou-Nada)

O método **All-or-Nothing (AoN)** aloca 100% da demanda de cada par Origem/Destino (OD) sobre o caminho mínimo de tempo em fluxo livre (`t0`), calculado via algoritmo de Dijkstra.

* **Mecanismo**: Passada única (1 iteração). Não considera a degradação de velocidade ou o aumento de tempo decorrentes do congestionamento.
* **Custo Computacional**: **Baixo** (uma única passada de Dijkstra por origem; os métodos de equilíbrio repetem essa passada a cada iteração — 500 no padrão do painel).
* **Interpretação da razão `v/c`**: Como os tempos de viagem não são atualizados no AoN, a capacidade calculada serve apenas para avaliação posterior. Se a razão volume/capacidade resultar maior que 1.0 (`v/c > 1`), **isso representa um diagnóstico direto de sobrecarga/déficit de capacidade física** no segmento viário, e **não** um estado de equilíbrio do sistema.

#### Quando usar o AoN:
* **Diagnóstico rápido de demanda potencial**: Para identificar corredores principais de desejo de viagem antes de aplicar restrições de capacidade.
* **Malhas com pouca concorrência de rotas**: Quando a topologia da rede viária oferece poucas ou nenhuma rota alternativa relevante entre as origens e destinos.
* **Demanda muito abaixo da capacidade**: Em redes rurais com baixo volume de tráfego, onde o congestionamento é insignificante e `v/c` fica bem abaixo de 1.
* **Linha de base (Baseline)**: Como cenário de referência para comparar contra o equilíbrio saturado do FW ou MSA.

---

### 1.2 Equilíbrio MSA + BPR (Method of Successive Averages)

O método de **Equilíbrio MSA** distribui iterativamente o tráfego considerando o efeito do congestionamento sobre os tempos de viagem, utilizando a equação de impedância do *Bureau of Public Roads* (BPR).

* **Mecanismo Iterativo**: A cada iteração `k` (`k` = 1, 2, ..., N):
    1. Os tempos de viagem `t_a` de cada arco `a` são recalculados pela curva BPR:
       `t_a = t0_a * [1 + alfa * (v_a / C_a) ^ beta]`
       em que `t0_a` é o tempo em fluxo livre, `v_a` é o volume corrente, `C_a` é a capacidade por sentido, e `alfa` e `beta` são os parâmetros BPR (por link ou globais, padrão: `alfa = 0,15`, `beta = 4,0`).
    2. Realiza-se um carregamento AoN completo sobre os novos tempos `t_a`, gerando volumes auxiliares `y_a^(k)`.
    3. Atualiza-se o fluxo acumulado combinando o resultado anterior com o auxiliar via média sucessiva com passo rígido $1/k$:
       `v_a^(k) = v_a^(k-1) + (1 / k) * (y_a^(k) - v_a^(k-1))`
* **Convergência**: O progresso da alocação é monitorado pelo **gap relativo de iteração**:

    $$\text{gap} = \frac{|\sum_a t_a v_a - \sum_a t_a y_a|}{\sum_a t_a v_a}$$

* **Custo Computacional**: **Moderado**, mas com convergência assintótica lenta devido ao passo fixo $1/k$, necessitando de centenas a milhares de iterações para gaps inferiores a 0,001.

---

### 1.3 Equilíbrio Frank-Wolfe + BPR

O método de **Frank-Wolfe (FW)** é o algoritmo clássico e consagrado para a resolução do problema de Equilíbrio do Usuário de Wardrop sob a formulação matemática de Beckmann. Foi o método padrão do painel até a introdução do BFW (seção 1.4), que passou a ser o padrão.

* **Mecanismo Iterativo**:
    1. **Inicialização**: Executa carregamento AoN inicial nos tempos de fluxo livre `t0`, definindo a base $v^{(1)}$.
    2. A cada iteração `k` (`k` = 2, ..., N):
        - Recalcula os tempos BPR correntes $t_a(v_a)$.
        - Executa carregamento AoN auxiliar com $t_a$, obtendo a direção de descida $y_a$.
        - Avalia o **gap relativo**. Se $0 \le \text{gap} \le \text{gap\_tol}$, interrompe por convergência antecipada.
        - **Busca linear ótima**: Determina o tamanho de passo $\lambda \in [0, 1]$ que minimiza a função objetivo de Beckmann ao longo da direção $(y - v)$, resolvendo por **bisseção** (30 avaliações) a derivada:

            $$\frac{d}{d\lambda} \sum_a \int_0^{v_a + \lambda(y_a - v_a)} t_a(w)\,dw = \sum_a t_a(v_a + \lambda(y_a - v_a)) \cdot (y_a - v_a) = 0$$

        - Atualiza os volumes pelo passo ótimo:

            $$v_a^{(k)} = v_a^{(k-1)} + \lambda \cdot (y_a - v_a^{(k-1)})$$

* **Parâmetros de convergência do painel** (valem para FW, CFW e BFW):
    - **Iterações máximas**: **500** no padrão (configurável até 5000).
    - **Tolerância do gap relativo**: **0,0001** (1e-4) no padrão (mínimo 0,000001).
    - **Método padrão do painel**: **BFW** (antes: FW, 100 iterações, gap 0,001).
* **Custo Computacional**: **Excelente**. Cada iteração exige a mesma passada Dijkstra do MSA, mas o cálculo de $\lambda$ ótimo acelera a aproximação ao equilíbrio: em Sioux Falls, o mesmo gap relativo é atingido com cerca de 6 a 7× menos iterações (FW 50 it: gap 0,0031; o MSA só chega a esse gap na iteração 297, e o gap do FW 100 it, 0,0014, não é alcançado pelo MSA em 300 iterações; e gap < 0,001 na iteração 132 do FW contra 915 do MSA).

---

### 1.4 Frank-Wolfe conjugado e biconjugado (CFW/BFW)

O FW puro "ziguezagueia" perto do equilíbrio: a direção $y - v$ aponta quase sempre para um vértice extremo e o gap cai devagar. As variantes **conjugada (CFW)** e **biconjugada (BFW)** de Mitradjieva e Lindberg (2013) trocam a direção-alvo $y$ por uma combinação de $y$ com as direções-alvo anteriores, ponderada pela curvatura (a derivada $H_a$ do BPR). O passo segue sendo o $\lambda$ da busca linear por bisseção do FW, agora sobre a direção $(s - x)$, onde $s$ é a direção-alvo escolhida. O custo por iteração é o do FW (um AoN) mais alguns produtos internos sobre os arcos.

**Notação** (por arco $a$): $x$ é o fluxo corrente; $y$, o AoN nos tempos $t(x)$; $s$, a direção-alvo mais recente; $s_{prev}$, a anterior; $H_a = t'_a(x_a)$ é a derivada da função de atraso do arco ([seção 11](#11-funcoes-de-atraso-vdf) — na BPR, $t_0\,\alpha\,\beta\,x_a^{\beta-1}/c^{\beta}$, ou 0 se $x_a \le 0$ ou $\beta = 0$); e $\langle u, w\rangle_H = \sum_a H_a u_a w_a$.

* **FW:** $s = y$.
* **CFW:**

    $$\text{num} = \langle s_{prev} - x,\; y - x\rangle_H, \qquad \text{den} = \langle s_{prev} - x,\; y - s_{prev}\rangle_H$$

    $$\alpha = \begin{cases} 0 & \text{se } \text{den} = 0 \\ \min\big(\max(\text{num}/\text{den},\,0),\,0.99999\big) & \text{caso contrário} \end{cases} \qquad s = \alpha\, s_{prev} + (1-\alpha)\, y$$

* **BFW**, com $\lambda$ o passo da iteração anterior e $s$, $s_{prev}$ as duas direções-alvo anteriores:

    $$d_x = \lambda s + (1-\lambda) s_{prev} - x,\quad d_y = y - x,\quad d_z = s - x,\quad d_w = s_{prev} - s$$

    $$\mu = \max\Big(0,\; -\tfrac{\langle d_x, d_y\rangle_H}{\langle d_x, d_w\rangle_H}\Big), \qquad \nu = \max\Big(0,\; -\tfrac{\langle d_z, d_y\rangle_H}{\langle d_z, d_z\rangle_H} + \mu\,\tfrac{\lambda}{1-\lambda}\Big)$$

    ($\mu$ e $\nu$ valem 0 quando o respectivo denominador é 0.)

    $$\beta_0 = \frac{1}{1+\mu+\nu},\quad \beta_1 = \nu\beta_0,\quad \beta_2 = \mu\beta_0,\qquad s_{new} = \beta_0\, y + \beta_1\, s + \beta_2\, s_{prev}$$

    Depois do passo, $s_{prev} \leftarrow s$ e $s \leftarrow s_{new}$.

**Sequência.** A iteração 2 (a primeira depois do AoN inicial) é FW. No CFW e no BFW a iteração 3 é CFW; no BFW, da iteração 4 em diante, a direção é BFW (o CFW segue CFW).

**Reinício.** (a) Se a busca linear devolve $\lambda = 0$ numa direção conjugada, a iteração é refeita com a direção FW ($s = y$) e a seguinte volta a ser CFW. (b) No BFW, se o $\lambda$ anterior é $\ge 1 - 10^{-6}$ (o termo $\lambda/(1-\lambda)$ explodiria), a iteração usa CFW no lugar do BFW.

O gap relativo e o critério de parada são os mesmos do FW. Cada entrada do histórico traz o passo (`passo`) e a direção usada (`direcao`: `fw`, `cfw` ou `bfw`). Os números de convergência em Sioux Falls estão na seção 6.

**Referência:** Mitradjieva, M.; Lindberg, P. O. (2013). *The Stiff Is Moving — Conjugate Direction Frank-Wolfe Methods with Applications to Traffic Assignment*. Transportation Science 47(2):280-293.

---

### 1.5 Equilíbrio Estocástico do Usuário (SUE — logit de Dial)

O método **SUE (*Stochastic User Equilibrium*)** relaxa a hipótese determinística de Wardrop de que todos os motoristas conhecem perfeitamente os tempos de viagem e escolhem apenas a rota de menor custo. Implementado em [`traffic/sue.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/sue.py) (`dial_load` e `assign_sue`), ele combina o **carregamento estocástico logit de Dial (1971)** com o fechamento iterativo por **MSA (Sheffi e Powell, 1982)** sobre a função de atraso de cada arco ([seção 11](#11-funcoes-de-atraso-vdf)).

* **Carregamento de Dial (por origem, sem enumerar rotas)**:
    1. Executa um Dijkstra a partir da origem $u$, obtendo as distâncias mínimas $d(\cdot)$ e a **ordem de fechamento** $\text{rank}[\cdot]$.
    2. Define como **eficientes** os arcos $a = (i, j)$ tais que $\text{rank}[i] < \text{rank}[j]$. Quando os custos são estritamente positivos esse critério coincide com o clássico $d(i) < d(j)$ de Dial, e além disso garante um grafo acíclico dirigido (DAG) em ordem topológica mesmo com arcos de custo zero (conectores de centróide ou movimentos de penalidade nula), sem travar o fluxo.
    3. **Passada para frente** (ordem crescente de fechamento): para cada arco eficiente $a = (i, j)$, calcula a verossimilhança $l(a) = \exp\big(-\theta\,(d(i) + c_a - d(j))\big)$ e acumula os pesos nodais $W(j) = \sum_{a=(i,j)\text{ ef.}} W(i)\,l(a)$ em espaço logarítmico (*log-sum-exp*), evitando *overflow*/*underflow* para qualquer $\theta \ge 0$, com probabilidades de transição $p_{ij} = W(i)\,l(a) / W(j)$.
    4. **Passada para trás** (ordem decrescente de fechamento): distribui simultaneamente todos os destinos alcançáveis da origem $u$, enviando $f_a = y_j\,p_{ij}$ para cada arco eficiente e somando ao nó $i$.

* **Parâmetro de dispersão $\theta$ (`theta`)**:
    - Informado em **$1/\text{min}$** (mesma base dos tempos de arco em minutos), estritamente positivo ($\theta > 0$; padrão no painel: **$\theta = 1{,}0\text{ min}^{-1}$**).
    - Quanto **maior $\theta$**, maior a sensibilidade a pequenas diferenças de tempo e mais o fluxo se concentra na rota mínima (no limite $\theta \to \infty$, tende ao AoN / UE determinístico). Quanto **menor $\theta$**, mais a demanda se espalha entre rotas eficientes alternativas (no limite $\theta \to 0^+$, divisão uniforme entre rotas eficientes). Uma diferença $\Delta t$ (em minutos) entre duas rotas implica razão de probabilidade $e^{-\theta\,\Delta t}$.
    - O valor de $\theta$ efetivamente usado e sua origem são gravados em `<tabela>_resumo` (`theta` e `theta_origem`: `padrao` quando se usa o padrão do painel; `usuario` quando informado explicitamente).

* **Equilíbrio (Dial + MSA) e gap relativo de fluxo**:
    - A iteração 1 é o carregamento de Dial nos tempos livres $t_0$.
    - A cada iteração $k = 2, \dots, N$: recalculam-se os custos $t_a(x_a^{(k-1)})$ pela VDF de cada arco, calcula-se a carga auxiliar $y^{(k)} = \text{dial\_load}(t, \theta)$ e atualizam-se os fluxos por MSA:

        $$x_a^{(k)} = x_a^{(k-1)} + \frac{1}{k}\big(y_a^{(k)} - x_a^{(k-1)}\big)$$

    - O critério de parada usa o **gap relativo de fluxo**:

        $$\text{gap}_{\text{SUE}} = \frac{\sum_a \big|y_a^{(k)} - x_a^{(k-1)}\big|}{\sum_a x_a^{(k-1)}}$$

        (0 se $\sum_a x_a^{(k-1)} = 0$), interrompendo quando $0 \le \text{gap}_{\text{SUE}} \le \text{gap\_tol}$.
    - **Atenção — diferença para o gap de Wardrop**: nos métodos determinísticos (MSA/FW/CFW/BFW), o gap mede a diferença relativa de **tempo total** $|\sum t_a x_a - \sum t_a y_a| / \sum t_a x_a$; no SUE, o gap mede a distância relativa de **fluxo** entre a carga estocástica corrente e a média acumulada. As duas métricas não são diretamente comparáveis: para **$\theta$ grande**, o Dial alterna abruptamente entre rotas quase-ótimas e o gap de fluxo pode permanecer acima de zero mesmo próximo ao equilíbrio estocástico.

* **Limitações**:
    - **Classe única**: não suporta alocação multiclasse (`assign_multiclasse` e o painel recusam `sue` quando há classes configuradas; agregue a demanda para usar SUE).
    - **Sem ODME e sem select-link**: `assign_sue` não gera o `registro` de pesos por carga AoN; os botões de ODME e análise *select-link* recusam o método SUE com aviso. (Skims e o modelo gravitacional funcionam normalmente com SUE.)
    - **$\theta$ não calibrado**: o parâmetro de dispersão precisa ser escolhido pelo analista (padrão $1{,}0\text{ min}^{-1}$).
    - **Sobreposição de rotas (IIA)**: como todo modelo logit multinomial, rotas alternativas que compartilham longos trechos em comum podem receber parcela inflada de fluxo (extensões como C-Logit, Path-Size Logit ou Probit não estão implementadas).
    - **Restrição às rotas eficientes de Dial**: mesmo no limite $\theta \to 0^+$, o fluxo se espalha apenas entre as rotas **eficientes** de Dial ($\text{rank}[i] < \text{rank}[j]$), e não entre todas as rotas fisicamente alcançáveis do grafo.
    - **Convergência de MSA**: o passo $1/k$ converge mais lentamente que FW/CFW/BFW.

**Referências:** Dial, R. B. (1971). *A probabilistic multipath traffic assignment model which obviates path enumeration*. Transportation Research 5(2):83-111. Sheffi, Y.; Powell, W. B. (1982). *An algorithm for the equilibrium assignment problem with random link times*. Networks 12(2):191-207.

---

### 1.6 Quando usar Frank-Wolfe × MSA × SUE

| Critério | FW / CFW / BFW (Recomendado para UE) | MSA | SUE (logit, Dial) |
|---|---|---|---|
| **Modelo de escolha** | Equilíbrio determinístico de Wardrop (UE) | Equilíbrio determinístico de Wardrop (UE) | Equilíbrio estocástico (SUE logit, dispersão $\theta$) |
| **Velocidade de convergência** | **Rápida**: em Sioux Falls, gap $\le 10^{-4}$ em 99 it (BFW), 193 it (CFW) e 1093 it (FW) | **Lenta**: passo $1/k$; em Sioux Falls o gap só cai abaixo de $10^{-3}$ na iteração 915 | **Lenta**: MSA com passo $1/k$ e gap de fluxo (mais sensível quando $\theta$ é alto) |
| **Passo de atualização** | Ótimo ($\lambda$ via busca linear na função de Beckmann) | Pré-determinado ($1/k$) | Pré-determinado ($1/k$) sobre carga estocástica de Dial |
| **Recomendação de uso** | **Primeira escolha** para planejamento rodoviário/urbano, multiclasse, ODME e *select-link* | Uso didático, comparações históricas ou baseline sem busca linear | Malhas densas (ex.: urbanas) onde se deseja repartição estocástica entre rotas eficientes de custo próximo (classe única, sem ODME/*select-link*) |

---

## 2. Comparativo de Métodos no Desire Lines

| Característica | AoN Sintético (Delaunay — Aba 3) | AoN Rodoviário (Painel Rodovias) | MSA (Painel Rodovias) | Frank-Wolfe (Painel Rodovias) | CFW (Painel Rodovias) | BFW (Painel Rodovias) | SUE — logit de Dial (Painel Rodovias) |
|---|---|---|---|---|---|---|---|
| **Tipo de Rede** | **Sintética** (Triangulação de Delaunay entre centroides) | **Real** (SNV/DER, OSM ou rede viária própria) | **Real** (SNV/DER, OSM ou rede viária própria) | **Real** (SNV/DER, OSM ou rede viária própria) | **Real** (SNV/DER, OSM ou rede viária própria) | **Real** (SNV/DER, OSM ou rede viária própria) | **Real** (SNV/DER, OSM ou rede viária própria) |
| **Passadas / Iterações** | Passada única (1-shot) | Passada única (1-shot) | Iterativo (passo $1/k$) | Iterativo (passo ótimo $\lambda$) | Iterativo (direção conjugada, passo ótimo $\lambda$) | **Padrão do painel** — iterativo (duas direções anteriores, passo ótimo $\lambda$), 500 it, gap $10^{-4}$ | Iterativo (Dial + MSA, passo $1/k$, parâmetro $\theta$) |
| **Considera Capacidade?** | Não (rede abstrata sem atributos físicos) | Sim (calcula capacidade, mas não realimenta tempo) | Sim (realimenta tempos via VDF; BPR padrão) | Sim (realimenta tempos via VDF; BPR padrão) | Sim (realimenta tempos via VDF; BPR padrão) | Sim (realimenta tempos via VDF; BPR padrão) | Sim (realimenta tempos via VDF; BPR padrão) |
| **Redistribuição de Rotas?** | Não | Não | Sim (determinística, passo $1/k$) | Sim (determinística, passo ótimo) | Sim (determinística, direção conjugada) | Sim (determinística, duas direções anteriores) | Sim (estocástica logit entre rotas eficientes, passo $1/k$) |
| **Multiclasse / ODME / Select-link?** | Não | Sim | Sim | Sim | Sim | Sim | Não (classe única; sem ODME nem *select-link*) |
| **Interpretação do `v/c > 1`** | N/A | Diagnóstico de sobrecarga local | Tendência ao equilíbrio | Tendência ao equilíbrio rigoroso | Tendência ao equilíbrio rigoroso | Tendência ao equilíbrio rigoroso | Equilíbrio estocástico (gap de fluxo) |
| **Desempenho / Convergência** | Instantâneo | Uma passada (equilíbrio: uma por iteração) | Moderado (convergência assintótica lenta) | Rápido e preciso (convergência acelerada) | Mais rápido que o FW em iterações (seção 6) | Em gaps rigorosos ($\le 10^{-4}$), menos iterações que o CFW (seção 6) | ~2× o tempo por iteração do BFW (Dijkstra + duas passadas Dial); convergência lenta do MSA |

---

## 3. Classificação de Nível de Serviço (LOS) Aproximado

O **Nível de Serviço (LOS — *Level of Service*)** do HCM varia formalmente de **A** (melhor condição operacional) a **F** (colapso/congestionamento severo).

### Aproximação por Faixas de `v/c` (Decisão D3)

No HCM 6ª Edição, a determinação rigorosa do LOS exige densidade de tráfego (veq/km/faixa) ou porcentagem do tempo gasto em fila (*PTSF*), parâmetros que necessitam de contagens contínuas e medições de campo indisponíveis no cadastro nacional do SNV.

Em cumprimento à **Decisão D3**, o Desire Lines reporta o LOS baseado estritamente em **faixas da razão Volume/Capacidade (`v/c`)**, conforme a tabela abaixo:

| Nível de Serviço (LOS) | Intervalo de `v/c` | Condição Operacional Identificada |
|:---:|:---:|---|
| **A** | `v/c <= 0,35` | **Fluxo Livre**: Veículos trafegam sem restrições de velocidade; manobras são completamente livres. |
| **B** | `0,35 < v/c <= 0,55` | **Fluxo Estável**: Pequenas restrições de velocidade e manobrabilidade. |
| **C** | `0,55 < v/c <= 0,75` | **Fluxo Estável Controlado**: Velocidade afetada pelo volume de tráfego; retenções pontuais. |
| **D** | `0,75 < v/c <= 0,90` | **Próximo à Saturação**: Restrições severas de manobra; pequenas flutuações de demanda causam filas. |
| **E** | `0,90 < v/c <= 1,00` | **Capacidade Máxima**: Operação no limite de capacidade da via; fluxo instável. |
| **F** | `v/c > 1,00` | **Sobrecarga / Colapso**: Demanda excede a capacidade; formação de gargalos e filas extensas. |

!!! warning "Nota de aproximação"
    O LOS calculado por faixas de `v/c` é um indicador de diagnóstico visual rápido para destacar gargalos na malha rodoviária. Ele não substitui os procedimentos microscópicos de campo do HCM quando há dados detalhados disponíveis.

---

## 4. Escopo Operacional (Rodoviário e Urbano)

O **Desire Lines** atende tanto a **macrossimulação rodoviária** (seu escopo original, baseado no HCM 6ª Edição) quanto a **macrossimulação urbana em nível de planejamento estratégico**, mantendo transparência total sobre o que é modelado de forma aproximada e o que permanece fora de escopo (Regra D7).

### 4.1 Escopo Rodoviário (HCM 6ª Edição)

Para rodovias rurais e interurbanas — arcos sem `classe_funcional` urbana reconhecida — o cálculo de capacidade segue integralmente o **HCM 6ª Edição**:

* **Pistas Simples / Duas Faixas**: Procedimento completo segundo o **HCM 6ª Edição, Capítulo 15**.
* **Pistas Duplas / Multilane e Freeways**: Procedimento completo segundo o **HCM 6ª Edição, Capítulo 12**.

Esses arcos recebem `escopo = 'rodoviario'` (exceto quando marcados como travessia urbana; ver seção 4.3).

### 4.2 Escopo Urbano Macroscópico

Para redes urbanas (como malhas extraídas do OpenStreetMap ou cadastros municipais), o motor combina mecanismos macroscópicos opcionais e composáveis, sobre a malha OSM baixada via GISBR ou sobre uma malha própria (camada existente ou GMNS):

1. **Capacidade e velocidade livre por classe funcional urbana** ([seção 13](#13-capacidade-por-classe-funcional-urbana)): quando o arco possui `classe_funcional` reconhecida na hierarquia OSM (`motorway` a `service`, incluindo `*_link`), a capacidade padrão é calculada por $C_{\text{faixa}} \times \text{lanes}$ (em vez do HCM rodoviário) e o arco recebe `escopo = 'urbano'`. Valores da tabela entram com proveniência `padrao` e cedem lugar a `capacidade`, `lanes` ou `vel_livre` informados na camada, no complemento, pelo usuário ou pela **tabela de classes em CSV** (proveniência `usuario`).
2. **Funções de atraso para redes urbanas e saturadas** ([seção 11](#11-funcoes-de-atraso-vdf)): além da BPR, cada arco pode usar a função **cônica** (Spiess, 1990) ou a função de **Akçelik** (1991, com atraso aditivo dependente do período de análise $T$).
3. **Alocação estocástica — SUE logit de Dial** ([seção 1.5](#15-equilibrio-estocastico-do-usuario-sue-logit-de-dial)): distribui fluxos entre rotas eficientes concorrentes em malhas densas.
4. **Conversões e controle de interseções** ([seção 12](#12-conversoes-e-intersecoes)): expansão seletiva de nós com proibições de conversão (`de_link` → `para_link` ou importação direta de `type=restriction` do OSM), penalidades fixas por tipo de controle (`semaforo`, `pare`, `rotatoria`, `preferencial`) e atraso dependente do fluxo opcional e macroscópico por aproximação (Akçelik), publicando volumes e atrasos por movimento em `<tabela>_movimentos`.

Além desses quatro mecanismos, a escala urbana e metropolitana apoia-se em quatro recursos de malha e de montagem do grafo:

* **Malha OSM via GISBR** (decisão D17): o painel baixa a malha viária do OpenStreetMap (Overpass) por limite — Região Metropolitana, micro, meso, UF ou extensão dos centroides — e a grava em `malha_osm_<recorte>`. A malha OSM é **exclusiva**: não se soma à SNV/DER, que o OSM já cobre. As interseções complexas (por exemplo, duas pistas de uma avenida cruzando outra) são **consolidadas em um nó** dentro de 20 m, e o relatório informa nós e arcos antes e depois. `lanes` e `maxspeed` vêm das tags do OSM (proveniência `oficial`); quando ausentes, vale o padrão da classe (`padrao`), e a contagem de vias sem esses atributos aparece na mensagem final.
* **Conectores urbanos** (decisão D19): o controle *Conectores por zona* liga cada centroide a até *k* pontos distintos da malha, com a demanda **dividida igualmente** entre eles; *Classes proibidas para conector* impede que o centroide ancore em, por exemplo, uma via expressa (recomendado para redes urbanas: `motorway,trunk,motorway_link,trunk_link`). **A ODME exige 1 conector por zona**: com *k* > 1 o painel avisa e não executa.
* **Contração de nós de grau 2** (decisão D18): cadeias de nós intermediários são fundidas num único arco antes da alocação e os fluxos são devolvidos aos arcos originais. A contração é **exata por construção**: só funde arcos de mesma capacidade, com BPR ou cônica de mesmos parâmetros; a função de **Akçelik nunca é contraída**. Vale **só para a alocação** (AoN, MSA, FW, CFW e BFW, classe única e multiclasse) e para o modelo gravitacional. **SUE, ODME, calibração, *select link* e skims rodam na malha original** (o SUE, com aviso no log).
* **GMNS** (decisão D20): importação e exportação do formato `node.csv`/`link.csv` (e `movement.csv`). A capacidade GMNS é em veíc/h **por faixa**; os parâmetros importados entram com proveniência `usuario`.

Os tempos de execução em rede metropolitana estão na [seção 5](#5-envelope-de-desempenho-decisao-d4), e a calibração GEH contra contagens urbanas, na [seção 7](#7-calibracao-da-macrossimulacao-pelo-geh); ver §5 e §7 para o estado atual de cada uma.

### 4.3 Travessias Urbanas em Malhas Rodoviárias (Decisão D11)

Em trechos de travessia urbana integrados a uma malha rodoviária (ex.: SNV/DNIT ou DER-SP) que **não** possuem `classe_funcional` urbana nem `capacidade` informada, a fórmula rodoviária do HCM **superestima a capacidade real da via urbana**, governada por semáforos e cruzamentos. Para tratar esse caso sem assumir dados em silêncio:

1. **Conectividade mantida**: o plugin **não remove** as travessias urbanas do grafo, preservando a integridade dos caminhos mínimos.
2. **Marcação de escopo**: cada arco urbano recebe `escopo = 'urbano'` (enquanto os demais recebem `escopo = 'rodoviario'`).
3. **Alerta no log**: ao finalizar o cálculo de capacidade e a alocação, o log reporta explicitamente a quantidade de trechos urbanos processados.
4. **Tratamento pelo analista**: o analista pode filtrar por `escopo` em relatórios, ou enriquecer esses trechos com `classe_funcional` (seção 13), `capacidade` medida ou camada de controles de interseção — com penalidades fixas e, opcionalmente, atraso de interseção macroscópico dependente do fluxo por aproximação Akçelik ([seção 12](#12-conversoes-e-intersecoes)).

### 4.4 Fora de Escopo

Mesmo com a extensão urbana macroscópica, continuam **explicitamente fora de escopo**:

* **HCM urbano operacional / analítico (Capítulos 16 a 22)**: programação semafórica (tempos de ciclo, verde efetivo $g/C$, faseamento, coordenação de onda verde), capacidade analítica por movimento ou conflito com fluxo oposto em interseções semaforizadas ou não semaforizadas, capacidade analítica de rotatórias, rampas de acesso e trechos de *weaving*. O **atraso dependente do fluxo em interseções** disponível na [seção 12](#12-conversoes-e-intersecoes) é **opcional e macroscópico** (um arco Akçelik por aproximação), não uma análise operacional do HCM.
* **Dinâmica de filas e alocação dinâmica (DTA)**: formação temporal de filas, propagação de bloqueio entre cruzamentos a montante (*queue spillback*) e perfis de demanda sub-horários.
* **Transporte coletivo e divisão modal**: o modelo é exclusivamente viário (sem linhas de ônibus/trilhos, frequência, transbordo ou escolha modal).
* **Microssimulação veicular**: comportamento individual de motoristas, mudança de faixa e conflitos com pedestres ou ciclistas.
* **LOS microscópico**: o Nível de Serviço continua sendo a aproximação por faixas de `v/c` da [seção 3](#3-classificacao-de-nivel-de-servico-los-aproximado), não o atraso por controle de interseção ou densidade do HCM.

---

## 5. Envelope de Desempenho (Decisão D4)

Para contornar as limitações de desempenho do motor de redes C++ nativo do QGIS — que não permite atualizar custos de arcos *in-place* sem recriar todo o grafo a cada iteração de equilíbrio —, o Desire Lines mantém um **motor de grafo próprio em Python** ([`traffic/graph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/graph.py)). Na carga All-or-Nothing (AoN) — usada diretamente e a cada iteração dos métodos de equilíbrio (MSA, FW, CFW e BFW) —, o caminho mínimo utiliza por padrão o **Dijkstra compilado do SciPy** ([`traffic/aon_csgraph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/aon_csgraph.py), `scipy.sparse.csgraph.dijkstra`) quando `numpy` e `SciPy` estão instalados no Python do QGIS; na ausência deles, o motor volta automaticamente para o Dijkstra em Python puro (`heapq`) de `traffic/graph.py` e registra um aviso no log do QGIS.

### Capacidades e Limites de Processamento

* **Tamanho de Malha Recomendado**: Confortável para redes contendo até **~50.000 arcos** direcionados.
* **Iterações de Equilíbrio**: Excelente desempenho com o padrão de **500 iterações** do BFW (ou com Frank-Wolfe/MSA) em áreas de estudo estaduais e regionais.
* **Dijkstra por Origem**: A busca de menor caminho é executada **uma vez por origem única** (e não por par OD individual), reduzindo drasticamente o tempo total de processamento.
* **Ganho do AoN**: Como a alocação All-or-Nothing realiza apenas uma passada de Dijkstra, sua execução é proporcionalmente mais rápida que os métodos de equilíbrio, que repetem essa passada a cada iteração (até **500** no padrão), permitindo processar malhas maiores em poucos segundos.

### Desempenho da expansão de interseções (benchmark)

Medido por `scripts/bench_movimentos.py` sobre uma grade bidirecional sintética de **112×112 nós** (12.544 interseções, 49.728 arcos reais direcionados — tamanho do envelope de ~50.000 arcos), com 16 zonas (32 conectores, 240 pares OD com demanda de 200 veíc/h por par) e controle `semaforo` aplicado a **todos os nós** (pior caso da expansão seletiva), nos dois modos: apenas penalidades fixas (`atraso_fluxo=False`) e com aproximações Akçelik dependentes do fluxo (`atraso_fluxo=True`).

* **Data da medição**: 2026-12-07.
* **Máquina**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7,8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3.

| Grandeza | Sem expansão | Com expansão (`semaforo` em 100% dos nós) | Com expansão + aproximações Akçelik | Fator vs. base (fixa / Akçelik) |
|---|---|---|---|---|
| Arcos totais (reais + conectores + movimentos + aproximações) | 49.760 (49.728 + 32 + 0 + 0) | 247.464 (49.728 + 32 + 197.704 + 0) | 297.192 (49.728 + 32 + 197.704 + 49.728) | 4,97× / 5,97× |
| Nós no grafo | 12.560 | 99.504 | 149.232 | 7,92× / 11,88× |
| `movimentos.expandir` | — | 1,93 s | 2,29 s | — (1,19× vs. fixa) |
| `build_graph` | 0,04 s | 0,63 s | 0,40 s | 16,61× / 10,59× |
| 1 iteração BFW (it. 4, direção `bfw`) | 1,16 s | 8,57 s | 12,76 s | 7,38× / 10,97× |
| 1 iteração SUE (it. 2, $\theta = 1{,}0$) | 2,59 s | 18,33 s | 26,47 s | 7,07× / 10,20× |

Expandir 100% dos nós de uma grade de 4 ramos multiplica o número de arcos por ~5× (~6× com aproximações Akçelik) e o de nós por ~8× (~12× com aproximações Akçelik), elevando o custo por iteração em ~7× no BFW e no SUE com penalidade fixa — e ~10–11× com aproximações Akçelik (enquanto `expandir` leva ~1,9–2,3 s). Na prática, a expansão é **seletiva**: apenas os nós com controle ou regra explícita são divididos, mantendo o custo proporcional à fração de interseções modeladas.

### Desempenho em rede grande — perfil OSM (benchmark)

Medido por `scripts/bench_rede_grande.py` (sem internet e sem QGIS) sobre uma grade bidirecional sintética com cadeias de nós de grau 2 entre interseções (perfil OSM urbano), comparando a linha de base **"antes"** com a etapa **"depois do grafo"** (`traffic/graph.py` com nós mapeados para inteiros, adjacência em listas planas CSR e buffers reutilizados no Dijkstra, somado ao índice em grade espacial em `anchor_centroids`). O tempo de parede é medido sem `tracemalloc` (evitando distorção por instrumentação) e o pico de memória é medido via `tracemalloc` em passe dedicado por etapa (no BFW, com `reset_peak` antes da iteração 4).

* **Data da medição**: 2026-12-07.
* **Máquina**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7,8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3.
* **Tamanho da rede**: grade **123×123 interseções** (15.129 interseções), **5 segmentos por corredor** (4 nós intermediários de grau 2 entre interseções adjacentes; **120.048 nós de grau 2**, ou 88,8% dos 135.177 nós da grade), **150.060 feições** (`secondary` a cada 4 corredores e `tertiary` nos demais, mão dupla) → **300.120 arcos dirigidos** brutos; **16 zonas** em grade 4×4 (240 pares OD a 200 veíc/h por par), resultando após `anchor_centroids` em **300.184 arcos** (300.152 reais + 32 conectores) e **135.209 nós** no grafo.

| Etapa | Tempo — antes (s) | Tempo — depois do grafo (s) | Tempo — com contração (s) | Pico de memória — antes (`tracemalloc`, MiB) | Pico de memória — depois do grafo (`tracemalloc`, MiB) | Pico de memória — com contração (`tracemalloc`, MiB) |
|---|---:|---:|---:|---:|---:|---:|
| `build_network` | 15,43 | 15,49 | = | 381,4 | 381,4 | = |
| `anchor_centroids` | 4,72 | 1,48 | = | 107,7 | 38,4 | = |
| `contrair` (nós de grau 2) | — | — | 4,41 | — | — | 274,6 |
| `build_graph` | 0,46 | 0,41 | 0,55 | 39,1 | 41,5 | 7,8 |
| 1 Dijkstra (`shortest_paths`) | 0,55 | 0,27 | 0,06 | 18,5 | 15,6 | 1,8 |
| 1 iteração BFW (it. 4, direção `bfw`) | 10,65 | 8,06 | 1,29 | 93,7 | 97,0 | 18,9 |

Na passagem **"depois do grafo"**, 1 Dijkstra completo cai para metade do tempo (**0,55 s → 0,27 s**, −16% de pico de memória), `anchor_centroids` com índice em grade espacial fica **3,2× mais rápido** (**4,72 s → 1,48 s**) e usa **64% menos memória** (**107,7 → 38,4 MiB**), e 1 iteração BFW cai de **10,65 s para 8,06 s** (−24%).

**Com contração de nós de grau 2** (decisão 8; `traffic/contracao.py`): na mesma rede, a contração leva o grafo de **300.184 para 60.084 arcos** e de **135.209 para 15.159 nós** (120.050 nós removidos). A coluna "com contração" mede, **em outra execução** (2026-12-08, mesma máquina e versão do Python; nela a iteração BFW sem contração levou 6,94 s e o Dijkstra 0,28 s), `contrair` + `build_graph` + 1 Dijkstra + 1 iteração BFW sobre a malha contraída: 1 iteração BFW cai para **1,29 s** (≈ 5,4× menos que os 6,94 s da mesma execução) com pico de **18,9 MiB**, e 1 Dijkstra para **0,06 s**. A contração é feita **uma vez** por alocação (4,41 s e pico de 274,6 MiB nesta rede) e se paga em poucas iterações; `=` indica etapa anterior à contração, inalterada. Os fluxos expandidos para os arcos originais são idênticos aos da malha sem contração (testes em `test/test_contracao.py` e `test/test_traffic_panel.py`).

**Escopo da contração.** O painel contrai só onde o resultado passa por `assignment.assign`/`multiclass.assign_multiclasse` e depois vira saída por arco: a **alocação** (classe única e multiclasse; AoN, MSA, FW, CFW e BFW) e o **modelo gravitacional** (a alocação e o laço de realimentação). **SUE**, **ODME**, **calibração**, **select link** e **skims** usam o grafo por índice de arco e rodam na malha original, sem contração (o SUE com aviso no log). O checkbox *Contrair nós de grau 2* (ligado por padrão) controla a contração, e o resumo `<tabela>_resumo` registra `arcos_antes` e `arcos_depois`.

### Desempenho na RMBH sobre malha OSM real (benchmark)

Medido por `scripts/bench_rm_osm.py` com QGIS headless e GISBR (download Overpass, consolidação e camada reais), seguido de `build_network`, `anchor_centroids`, contração, `build_graph` e BFW com o padrão do painel.

* **Data da medição**: 2026-12-08.
* **Máquina e versões**: AMD EPYC 9354P 32-Core Processor (VM, 2 CPUs, 7,8 GiB RAM); Python 3.12.3, QGIS 3.34.4-Prizren, GISBR 1.4.1.
* **Recorte**: bbox declarado da RMBH `(-44,50; -20,35; -43,45; -19,20)` em EPSG:4674. O polígono da RM via GISBR falhou em modo headless (`Erro ao obter camada para recorte tipo='rm', id='04501': No module named 'processing'`); por isso não há filtro por polígono, e os números valem para esse retângulo (que inclui áreas fora dos municípios da RM).
* **Overpass**: consulta única com **1.237.355 nós** OSM e **149.555 ways**; consolidação com raio de 20 m.
* **Zonas e demanda (sintéticas, declaradas)**: **200 zonas** em grade 13×16 (1 sem conector a até 5.000 m de via elegível); demanda gravitacional 1/max(d; 1 km)², massas iguais, total declarado de **150.000 veíc/h** (148.994 alocáveis) em **39.402 pares OD**. Classes proibidas para conectores: `motorway`, `trunk`, `motorway_link`, `trunk_link`.

| Etapa | Tempo (s) | Pico RSS (MiB) | Pico `tracemalloc` (MiB) | Observação |
|---|---:|---:|---:|---|
| download sem cache | 367,7 | 2.618 | n/m | 3 tentativas falhas (servidor Overpass), espera total de 210 s; sem as esperas, 157,7 s |
| download com cache | 40,9 | 2.643 | 1.894 | rede não tocada (origem `cache`); `tracemalloc` em passe separado |
| leitura da camada | 0,5 | 3.040 | n/m | 251.258 feições |
| `build_network` | 135,1 | 3.356 | 787 | 457.579 arcos dirigidos |
| `anchor_centroids` | 7,6 | 3.570 | 241 | 457.895 arcos reais + 398 conectores |
| contração | 6,7 | 3.545 | 389 | 458.293 → 425.558 arcos (18.230 nós removidos) |
| `build_graph` | 0,8 | 3.545 | 62 | 425.558 arcos, 162.823 nós |
| BFW (orçamento de tempo esgotado) | 1.014,8 | 3.545 | 101 | **8 iterações**; ~126,8 s/iter; gap final não registrado |

Os tempos de etapa são medidos sem `tracemalloc`; o pico `tracemalloc` vem de passe separado (no BFW, sobre 3 iterações). O pico RSS do processo (VmHWM, **3.545 MiB**) inclui a camada QGIS e objetos de etapas anteriores ainda vivos; não houve OOM na máquina de 7 GiB.

**Consolidação.** Nós: **215.988 → 180.697**; arcos: **289.050 → 251.258**. **Contração**: **458.293 → 425.558 arcos (−7,1%)**.

**BFW com o padrão do painel (500 iterações, gap 1e-4) não cabe em 60 min nesta máquina.** Foram **8 iterações em 1.014,8 s**, ou **126,8 s/iter** (constante entre 122,3 e 135,1 s). O script interrompeu no orçamento de 900 s, checado ao fim de cada iteração (daí os 1.014,8 s), e o gap da última iteração não foi registrado na interrupção. A extrapolação linear de 500 iterações, **~17,6 h**, **não foi medida**.

**Overpass.** `overpass-api.de` respondeu "at capacity"; `overpass.kumi.systems` e `overpass.private.coffee` responderam, de forma intermitente, com `runtime error` e **HTTP 200**. O GISBR 1.4.1 não troca para o mirror seguinte quando o erro vem com HTTP 200; por isso o script repete a chamada (até 6 vezes, espera de 30 s × 2ⁿ, máx. 300 s). Na RMBH foram 3 tentativas falhas e sucesso na 4ª.

**Atributos OSM.** Dos 251.258 arcos consolidados, **223.569 (89%)** não têm `lanes` e **231.056 (92%)** não têm `maxspeed`; quase tudo cai na tabela por classe (proveniência `padrao`).

**Recorte de Belo Horizonte (execução parcial).** Medido em execução anterior do mesmo script (`--recorte bh --zonas 50`), antes de corrigir um `UnboundLocalError` no fim do BFW interrompido; por isso só há log, sem o bloco BFW no JSON.

| Item | Valor |
|---|---|
| bbox | `(-44,06; -20,06; -43,85; -19,77)` |
| download sem cache | 819,2 s com 5 tentativas falhas (espera total de 750 s); consulta bem-sucedida: 59,6 s |
| download com cache | 18,0 s (`tracemalloc` 514 MiB) |
| consolidação | nós 77.313 → 60.977; arcos 106.772 → 89.259 |
| `build_network` | 91,9 s; 155.395 arcos (`tracemalloc` 257 MiB) |
| `anchor_centroids` | 9,5 s; 50 zonas, 0 sem conector, 100 conectores (`tracemalloc` 73 MiB) |
| contração | 2,8 s; 155.562 → 144.995 arcos (6.384 nós removidos; `tracemalloc` 126 MiB) |
| `build_graph` | 0,9 s; 54.677 nós (`tracemalloc` 20 MiB) |
| BFW (orçamento de 60 s) | 4 iterações em 69,9 s (~17,5 s/iter, do log) |

**Comparação com a grade sintética.** Na grade sintética com cadeias de grau 2 a contração remove ~80% dos arcos; na malha real da RMBH ela rende pouco (**−7,1%**), porque a consolidação já quebra a rede nas interseções e há heterogeneidade de atributos entre os trechos. Os gargalos antes do equilíbrio são `build_network` (**135,1 s**) e, sobretudo, o BFW (**~127 s por iteração**), que decide a viabilidade do padrão de 500 iterações nesta escala.

### Motor AoN com SciPy (benchmark)

Medido por `scripts/bench_aon.py` (com `assignment.AON_MOTOR = 'python'` fixado na linha de base do AoN, já que o padrão passou a ser `'scipy'`; no AoN do SciPy o tempo é medido após aquecer o cache da topologia; em Sioux Falls, melhor de 20 repetições, e nas grades sintéticas, 1 repetição), comparando o Dijkstra em Python puro (`heapq`) com o Dijkstra compilado do SciPy (`scipy.sparse.csgraph.dijkstra` + acumulação vetorizada em `numpy`, [`traffic/aon_csgraph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/aon_csgraph.py)). As grades sintéticas incluem arcos paralelos, arcos de custo zero e um nó ilhado para exercitar as estatísticas de pares inalcançáveis e ignorados.

* **Data da medição**: 2026-12-13.
* **Máquina e versões**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7,8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3, numpy 1.26.4, SciPy 1.17.1.

| Cenário | Nós | Arcos | Pares OD | Tempo Python (`heapq`) | Tempo SciPy | Fator |
|---|---:|---:|---:|---:|---:|---:|
| Sioux Falls (AoN) | 24 | 76 | 528 | 0,001 s | 0,001 s | 1,2× |
| grade 30×30, 100 zonas (AoN) | 901 | 3.518 | 9.903 | 0,189 s | 0,039 s | 4,8× |
| grade 70×70, 300 zonas (AoN) | 4.901 | 19.408 | 89.703 | 4,976 s | 0,768 s | 6,5× |
| grade 120×120, 600 zonas (AoN) | 14.401 | 57.271 | 359.403 | 35,099 s | 5,264 s | 6,7× |
| Sioux Falls (FW×50) | 24 | 76 | 528 | 0,11 s | 0,09 s | 1,2× |
| grade 70×70, 300 zonas (MSA×10) | 4.901 | 19.408 | 89.703 | 61,55 s | 8,11 s | 7,6× |

Nas redes maiores (envelope de ~50.000 arcos), o motor SciPy acelera a carga AoN em **6,5× a 6,7×** (de 35,099 s para 5,264 s na grade 120×120 com 600 zonas). Nos métodos iterativos (MSA, FW, CFW e BFW), a preparação dos pares OD (`ODPreparado`) roda uma única vez antes do laço, ampliando o ganho na grade 70×70 de **6,5×** (AoN avulso) para **7,6×** no `MSA×10` (de 61,55 s para 8,11 s).

**Empates de caminho mínimo (Sioux Falls).** Nas grades sintéticas com custos contínuos (sem empates), os fluxos por arco entre `heapq` e SciPy coincidem até ruído de ponto flutuante (diferença absoluta máxima `≤ 2,85e-09` no AoN e diferença relativa máxima `3,0e-15` no `MSA×10`). Na rede **Sioux Falls**, cujos tempos livres `t0` são inteiros e geram caminhos mínimos empatados, `scipy.sparse.csgraph.dijkstra` e `heapq` desempatam de forma distinta: no **AoN a fluxo livre**, as estatísticas de alocação são idênticas (528/528 pares alocados) e o custo total do sistema é idêntico ($\sum f_a\,t_{0,a} = 3.176.000$), mas o fluxo por arco difere em **27 dos 76 arcos** (máx. $|\Delta\text{fluxo}| = 2.400$ por arco). No equilíbrio (validado em `test/test_aon_csgraph.py`), os dois motores convergem de forma equivalente: em 25 iterações, `FW×25` atinge gap `1,11e-02` (Python) vs. `1,22e-02` (SciPy) com TSTT `7.512.744` vs. `7.515.205` (diferença `< 0,04%`), e `BFW×25` atinge gap `4,81e-03` vs. `5,54e-03` com TSTT `7.417.085` vs. `7.427.339` (`< 0,14%`); no `FW×50` da tabela, o gap fica em `3,08e-03` vs. `4,65e-03` (diferença relativa máxima por arco de `9,1e-03`).

**Como instalar o SciPy no Python do QGIS.** O motor compilado é ativado automaticamente sempre que `numpy` e `SciPy` estiverem disponíveis no ambiente Python do QGIS; caso contrário, o plugin recua para o `heapq` e registra um aviso no log (`Desire Lines`) ao executar alocação, *select link*, modelo gravitacional ou ODME. Se o aviso aparecer, instale o SciPy conforme o ambiente e **reinicie o QGIS**:

* **Windows (OSGeo4W / instalador oficial do QGIS)**: abra o *OSGeo4W Shell* (no Menu Iniciar, pasta QGIS) e execute:

    ```powershell
    python -m pip install scipy
    ```

    (ou selecione o pacote `python3-scipy` no instalador *OSGeo4W Setup*).

* **Linux (Flatpak)**:

    ```bash
    flatpak run --command=python3 org.qgis.qgis -m pip install --user scipy "numpy==X.Y.Z"
    ```

    Troque `X.Y.Z` pela versão do numpy que já vem no Flatpak (`flatpak run --command=python3 org.qgis.qgis -c "import numpy; print(numpy.__version__)"`), para o pip não substituí-lo. No Flatpak não existe `pip3`, só `python3 -m pip`.

* **Demais Linux e macOS**: em instalações nativas no Linux, instale o pacote da distribuição (ex.: `sudo apt install python3-scipy` ou `sudo dnf install python3-scipy`) ou use `python3 -m pip install scipy` no interpretador Python usado pelo QGIS; no macOS (instalador oficial do QGIS), execute `/Applications/QGIS.app/Contents/MacOS/bin/python3 -m pip install scipy` (ajustando o caminho do aplicativo, se necessário).

### Carga AoN em 2 núcleos (benchmark)

Medido por `scripts/bench_aon.py` (`--trabalhadores 1` e `--trabalhadores 2`, cada modo em processo dedicado; em 2 trabalhadores o executor é pré-aquecido antes da cronometragem; em Sioux Falls, melhor de 20 repetições, e nas grades sintéticas, 1 repetição), avaliando a execução paralela do motor SciPy ([`traffic/aon_csgraph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/aon_csgraph.py)) nos mesmos seis cenários da subseção anterior.

* **Data da medição**: 2026-12-13.
* **Máquina e versões**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7,8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3, numpy 1.26.4, SciPy 1.17.1.
* **Medição do GIL (D1)**: em 2026-12-13 (SciPy 1.17.1, grafo de $n = 5.000$ nós e 400 origens em 2 vCPU), `scipy.sparse.csgraph.dijkstra` **não liberou o GIL** — a execução com *threads* atingiu apenas **1,01×** sobre o modo serial. Por isso o paralelismo usa processos separados (`ProcessPoolExecutor` com contexto `spawn`) e o módulo trabalhador isolado `traffic/_paralelo/dl_aon_trabalhador.py` (fora da árvore de pacotes `desire_lines`, carregando apenas `numpy` e `SciPy`, sem disparar `desire_lines/__init__.py` nem o QGIS).

| Cenário | Tempo SciPy (1 trab.) | Tempo SciPy (2 trab.) | Fator (2t vs. 1t) | Máx. dif. de fluxo |
|---|---:|---:|---:|---:|
| Sioux Falls (AoN)¹ | 0,001 s | 0,001 s | 1,00× | `0,00e+00` |
| grade 30×30, 100 zonas (AoN)¹ | 0,038 s | 0,036 s | 1,06× | `5,46e-12` |
| grade 70×70, 300 zonas (AoN) | 0,674 s | 0,409 s | 1,65× | `7,28e-11` |
| grade 120×120, 600 zonas (AoN) | 4,826 s | 2,503 s | 1,93× | `2,33e-10` |
| Sioux Falls (FW×50)¹ | 0,10 s | 0,11 s | 0,91× | `0,00e+00` |
| grade 70×70, 300 zonas (MSA×10) | 7,79 s | 4,34 s | 1,79× | `2,91e-11` |
| **Pico de memória da execução** (`getrusage`, pai / filhos / total)² | **321,4 / 38,9 / 360,3 MiB** | **323,5 / 134,5 / 458,0 MiB** | **1,27× (+97,7 MiB)** | — |

¹ *Sioux Falls* ($24 \times 24 = 576$ células) e *grade 30×30, 100 zonas* ($100 \times 901 = 90.100$ células) ficam abaixo de `_MIN_CELULAS_PARALELO` (`1.000.000`) e rodam em serial nos dois modos. Em todos os 6 cenários, `np.allclose` entre os fluxos de 1 e 2 trabalhadores é `True`.
² Medido via `resource.getrusage` no fim de cada processo (`RUSAGE_SELF` do pai + `RUSAGE_CHILDREN` após `encerrar_trabalhadores()`, em MiB). Em `--trabalhadores 1`, os `38,9 MiB` de filhos vêm do subprocesso auxiliar disparado pelo `import scipy`; em `--trabalhadores 2`, os `134,5 MiB` refletem o pico de RSS de um processo trabalhador.

Nas redes acima do limiar paralelo, o modo em 2 núcleos acelera o motor SciPy em **1,65×** na grade 70×70 (0,674 s → 0,409 s), **1,79×** no `MSA×10` sobre a mesma grade (7,79 s → 4,34 s, reaproveitando o pool persistente entre iterações) e **1,93×** na grade 120×120 com 600 zonas (4,826 s → 2,503 s, próximo do teto de 2× em 2 vCPU).

**Limite de memória, ciclo de vida e fallback.**

* **Configuração e limiar**: `aon_csgraph.AON_TRABALHADORES` vale **2** por padrão (sem opção na interface gráfica; definir `1` força o modo serial). O pool só é acionado quando `AON_TRABALHADORES > 1`, há pelo menos 2 origens e `origens × nós ≥ _MIN_CELULAS_PARALELO` (`1.000.000`), evitando custo de IPC em redes pequenas.
* **Orçamento de memória dividido por trabalhador**: o teto global `_MAX_CELULAS = 20.000.000` células `(origens × nós)` das matrizes `dist` (8 B) + `pred` (4 B) (~240 MB no pico) é dividido por `AON_TRABALHADORES` (`_MAX_CELULAS // trab // n`, limitado também por `ceil(origens / trab)`). Cada trabalhador recebe sublotes menores, mantendo o pico somado de `dist`/`pred` em torno de ~240 MB em vez de multiplicá-lo pelo número de núcleos.
* **Ciclo de vida dos trabalhadores**: o pool `spawn` é criado sob demanda (dentro do QGIS, `_python_executavel()` localiza o interpretador Python correspondente quando `sys.executable` é o executável do QGIS), reaproveitado entre as iterações do equilíbrio e encerrado por `encerrar_trabalhadores()` ao fim de cada execução do painel, em `DesireLines.unload()` e via `atexit`, para não reter RAM entre execuções.
* **Fallback automático**: se o modo paralelo falhar por qualquer exceção (por exemplo, falha ao localizar o executável Python ou erro de `spawn`/IPC), o plugin encerra os trabalhadores, desativa o paralelismo pelo restante da sessão do QGIS (`_PARALELO_DESATIVADO = True`), registra um único aviso no log (`Desire Lines`) e reexecuta a carga imediatamente em 1 núcleo, sem interromper a alocação.

---

## 6. Validação com Sioux Falls

A precisão do motor de alocação de tráfego do Desire Lines foi validada utilizando o clássico benchmark de **Sioux Falls** ([bstabler/TransportationNetworks](https://github.com/bstabler/TransportationNetworks)), composto por 24 zonas, 76 links direcionados, 528 pares OD com demanda positiva (total de 360.600 viagens) e Tempo Total de Viagem no Sistema (TSTT — *Total System Travel Time*) de referência de **7.480.225** (sob função BPR com $\alpha = 0,15$ e $\beta = 4,0$).

O erro é medido por link em relação aos fluxos de equilíbrio de referência (`SiouxFalls_flow.tntp`):

$$\text{erro} = \frac{|v - v_{\text{ref}}|}{v_{\text{ref}}}$$

| Cenário | erro máx. | erro médio | TSTT |
|---|---|---|---|
| Entradas TNTP (cap/fft, 1 sentido), MSA 10 it / gap 0,01 (**padrão anterior do painel**) | 69,6 % | 13,7 % | 9 342 350 |
| idem, MSA 50 it | 16,9 % | 3,0 % | 7 770 932 |
| idem, MSA 500 it (gap 1,8e-3) | 1,7 % | 0,30 % | 7 507 334 |
| idem, MSA 2000 it (gap 4,7e-4) | 0,4 % | 0,07 % | 7 487 138 |
| idem, **Frank-Wolfe** 50 / 100 / 300 it | 5,3 / 2,3 / 0,7 % | 0,96 / 0,46 / 0,14 % | 7 484 340 / 7 476 227 / 7 478 543 |
| Cap/fft TNTP, mas **cada feição vira mão dupla** | 73,6 % | 19,4 % | 3 743 234 |
| **O que o plugin fazia antes** (cap HCM, t0 = geometria ÷ 80 km/h, mão dupla, 10 it) | 177 % | 64,9 % | 714 504 749 |

### Convergência de FW, CFW e BFW (benchmark)

Medido por `scripts/bench_sioux_falls.py` (mesma rede, mesma matriz, BPR $\alpha = 0,15$, $\beta = 4$, teto de 5000 iterações; o tempo é de uma máquina de desenvolvimento e serve só para comparar linhas). Erro por link contra a referência no ponto de gap 1e-4; onde o método não chegou a 1e-4 em 5000 iterações, a linha mostra o ponto final (gap > 1e-4).

| Método | Iterações até gap ≤ 1e-3 | ≤ 1e-4 | ≤ 1e-5 | Tempo até 1e-4 (s) | Erro médio / máx. no ponto 1e-4 | TSTT no ponto 1e-4 |
|---|---|---|---|---|---|---|
| MSA | 915 | >5000 | >5000 | 6,37 (5000 it) | 0,030 % / 0,173 % | 7 482 921 |
| FW | 132 | 1093 | >5000 | 2,35 | 0,041 % / 0,190 % | 7 479 620 |
| CFW | 41 | 193 | 1914 | 0,40 | 0,113 % / 0,418 % | 7 475 663 |
| BFW | 44 | 99 | 259 | 0,21 | 0,103 % / 0,597 % | 7 474 908 |

TSTT de referência: 7 480 225.

* Em iterações para o mesmo gap, o BFW e o CFW chegam muito antes que o FW: a 1e-4, 99 e 193 iterações contra 1093 (cerca de 11× e 6× menos), e só o CFW e o BFW alcançam 1e-5 dentro do teto (1914 e 259 iterações). O CFW e o BFW foram mais rápidos que o FW também em tempo de parede, o que mostra que o custo extra por iteração é pequeno diante do AoN.
* Os testes de regressão (`test_sioux_falls_ue.py`) fixam apenas o que foi medido: BFW com gap ≤ 1e-4 em até 130 iterações e CFW em até 255.

**Erro × gap.** O gap é um critério de parada e o erro por link contra a referência depende de onde cada método parou. Mesma rede, mesmos dados:

| Método | Iterações | Gap final | Erro médio / máx. vs referência |
|---|---|---|---|
| BFW | 99 | 8,8e-5 | 0,103 % / 0,597 % |
| BFW | 259 | 8,9e-6 | 0,015 % / 0,069 % |
| BFW | 915 | 9,1e-7 | 0,002 % / 0,007 % |
| FW | 1093 | 1,0e-4 | 0,041 % / 0,190 % |
| FW | 3000 | 4,4e-5 | 0,013 % / 0,069 % |

Com o gap → 0, o BFW converge para a referência (0,002 % de erro médio a 9e-7) e para a mesma solução do FW. A diferença de erro no ponto 1e-4 é de trajetória (onde cada método parou), não um viés do método. Para chegar a 0,015 % de erro médio o BFW precisa de 259 iterações; o FW não chega lá nem com 3000. A tabela é reproduzida por `scripts/bench_sioux_falls.py` (segunda tabela).

### Conclusões da Validação

1. **Convergência Superior do Frank-Wolfe**: Com **Frank-Wolfe a 300 iterações**, o motor alcança erro médio de apenas **0,14%** (máximo de 0,7%) e TSTT de 7.478.543, praticamente indistinguível da referência analítica (< 0,03% de desvio). O padrão anterior de **100 iterações e gap 0,001** (FW) oferece um equilíbrio excelente entre velocidade e precisão (erro médio de 0,46%).
2. **Desempenho do MSA**: O MSA confirma convergência assintótica correta (erro médio de 0,07% em 2000 iterações), mas requer cerca de 6 a 7× mais iterações que o Frank-Wolfe para o mesmo gap relativo (medido em Sioux Falls: FW 50 it ≈ MSA 297 it; gap < 0,001 em 132 it no FW e 915 it no MSA).
3. **Importância dos Parâmetros Informados e Mão Única**: As causas principais de divergência em redes calibradas não estão nos algoritmos de caminho mínimo, mas sim em impor mão dupla onde a via é de mão única (`mao_unica`) ou calcular capacidade/tempo livre por fórmulas genéricas quando os valores reais já são conhecidos (`capacidade` e `tempo_livre`).

---

## 7. Calibração da Macrossimulação pelo GEH

A etapa de **calibração da macrossimulação** consiste em confrontar os volumes de tráfego alocados na rede viária contra contagens empíricas observadas em postos de monitoramento (como as séries históricas e contagens contínuas do PNCT/DNIT).

### 7.1 Estatística GEH

A estatística **GEH** (desenvolvida por Geoffrey E. Havers na década de 1970) é uma métrica de concordância empírica formulada especificamente para engenharia de tráfego. Diferente de erros percentuais simples — que distorcem a avaliação em trechos com baixo volume (pequenas diferenças absolutas geram erros percentuais enormes) e são complacentes em trechos saturados (grandes discrepâncias absolutas geram erros percentuais baixos) —, o GEH equilibra grandezas relativas e absolutas:

$$GEH_i = \sqrt{ \frac{2 (M_i - C_i)^2}{M_i + C_i} }$$

em que:

* $M_i$ é o volume modelado no posto $i$ (após a aplicação do *Fator modelo → contagem*, $M = \text{volume alocado} \times \text{fator}$);
* $C_i$ é o volume contado/observado em campo no posto $i$.

Quando a soma $M_i + C_i = 0$, adota-se formalmente $GEH = 0,0$.

### 7.2 Faixas Normativas de Classificação

O valor do GEH de cada posto casado é classificado em quatro faixas operacionais (com limites fechados à esquerda):

| Faixa GEH | Intervalo | Interpretação Operacional |
|:---:|:---:|---|
| **Faixa A** | $GEH < 5$ | **Excelente aderência**: os volumes modelado e observado são praticamente coincidentes. |
| **Faixa B** | $5 \le GEH < 10$ | **Aderência aceitável**: discrepância tolerável para modelos de macrossimulação e planejamento regional. |
| **Faixa C** | $10 \le GEH < 12$ | **Alerta de divergência moderada**: requer atenção; indica possíveis imprecisões de zoneamento ou capacidade. |
| **Faixa D** | $GEH \ge 12$ | **Divergência severa**: inconsistência significativa; aponta distorções graves na rede, na matriz ou na contagem. |

### 7.3 Critério DNIT ("% mínimo desejado")

As notas técnicas do Plano Nacional de Contagem de Tráfego do DNIT (PNCT 2018, 2021, 2025 e 2026), em consonância com diretrizes internacionais consagradas (como o *Design Manual for Roads and Bridges* — DMRB, Volume 12, do Reino Unido), definem o **critério de calibração aceitável da macrossimulação** com base no percentual mínimo desejado de postos válidos:

* **No mínimo 60%** dos postos de contagem situados na **Faixa A** ($GEH < 5$);
* **No mínimo 95%** dos postos de contagem situados no acumulado das **Faixas A + B** ($GEH < 10$).

O plugin avalia automaticamente o conjunto de postos casados e reporta na barra de mensagens se a modelagem **atende** ou **não atende** ao critério oficial do DNIT.

### 7.4 Percentual do Erro Médio Quadrático (%RMSE)

Além das faixas de GEH, o plugin calcula o **%RMSE** (*Percent Root Mean Square Error*), que expressa o desvio padrão dos erros em relação à média dos volumes contados:

$$\%RMSE = 100 \times \frac{\sqrt{\frac{1}{n} \sum_{i=1}^n (M_i - C_i)^2}}{\frac{1}{n} \sum_{i=1}^n C_i}$$

em que $n$ é o total de postos com trecho viário associado dentro da distância máxima de casamento. Postos isolados (`faixa = 'sem_link'`) não entram no cômputo de $n$.

### 7.5 Estimação da matriz OD por contagens (ODME)

O botão **Estimar matriz OD (ODME)** ajusta a matriz OD às contagens pelo **gradiente multiplicativo de Spiess (1990)**, em dois níveis (alocação × ajuste da matriz).

**Função objetivo.** Minimiza-se, sobre os postos $p$ com contagem:

$$Z = \tfrac{1}{2} \sum_p (v_p - \hat c_p)^2, \qquad v_p = \sum_{od} P_{od,p}\, t_{od}$$

em que $t_{od}$ é a demanda do par $od$, $P_{od,p}$ é o número de arcos do posto $p$ usados pelo caminho do par $od$ e $\hat c_p$ = contagem / fator (o ajuste ocorre em unidades do modelo).

**Gradiente e atualização.**

$$g_{od} = \sum_p P_{od,p}\,(v_p - \hat c_p), \qquad t_{od} \leftarrow t_{od}\,(1 - \lambda\, g_{od})$$

**Passo ótimo.** Com $v'_p = -\sum_{od} P_{od,p}\, t_{od}\, g_{od}$:

$$\lambda^* = \frac{\sum_p v'_p\,(\hat c_p - v_p)}{\sum_p v'^2_p}, \qquad \lambda \le \frac{0{,}9}{\max(g_{od} > 0)}$$

O teto garante que nenhuma célula chegue a zero ou fique negativa. O laço interno para se $\sum_p v'^2_p = 0$, se $\lambda^* \le 0$ ou ao atingir o número de iterações de gradiente.

**Laço externo (bi-nível).**

1. Aloca-se a matriz atual com o método da aba Alocação.
2. Com os custos finais (fluxo livre $t_0$ no AoN; BPR nos fluxos finais no MSA/FW), roda-se um AoN que registra o caminho de cada par, obtendo $P$ (0/1 por caminho).
3. Executam-se as iterações internas com $P$ fixo.
4. Realoca-se e repete-se, até o máximo de iterações externas ou até a melhora relativa do %RMSE ficar abaixo de 0,1 %.

**Limitações.**

* Células zero continuam zero: o ODME não cria viagens em pares que a matriz semente não tem.
* Pares cujo caminho não cruza nenhum posto não mudam.
* As proporções de rota vêm de um AoN sobre custos de equilíbrio, o que é uma aproximação (o equilíbrio divide um par entre várias rotas).
* O ODME ajusta a matriz às contagens e pode distorcer a estrutura da matriz original se as contagens forem ruins ou inconsistentes; confira o total de viagens e as maiores variações.

#### Multiclasse

Com a tabela de classes preenchida, o ODME ajusta **uma matriz por classe** a contagens por classe. É a extensão do gradiente de Spiess (1990) a observações que cobrem conjuntos de classes.

**Observação e volume modelado.** Uma observação $o$ é o trio (arcos do posto $p_o$, conjunto de classes $C_o$ que a contagem cobre, meta $\hat c_o$ = contagem / fator). O volume modelado é em **veículos** (não em UCP):

$$v_o = \sum_{c \in C_o} \sum_{od} P_{od,p_o}\, t_{c,od}$$

Cada variável é um par (classe $c$, par $od$) com demanda $t_{c,od}$; a incidência $P_{od,p_o}$ só vale nas observações com $c \in C_o$. Um posto com várias contagens (por exemplo leves, pesados e total) gera uma observação por contagem.

**Gradiente e atualização.** Com $Z = \tfrac{1}{2} \sum_o (v_o - \hat c_o)^2$:

$$g_{c,od} = \sum_{o:\, c \in C_o} P_{od,p_o}\,(v_o - \hat c_o), \qquad t_{c,od} \leftarrow t_{c,od}\,(1 - \lambda\, g_{c,od})$$

**Passo único.** Há **um só $\lambda$ para todas as classes**: o passo ótimo $\lambda^*$ tem a mesma fórmula da classe única, somada sobre as observações, com $v'_o = -\sum_{c \in C_o} \sum_{od} P_{od,p_o}\, t_{c,od}\, g_{c,od}$, e o teto é tomado sobre todas as classes juntas:

$$\lambda \le \frac{0{,}9}{\max(g_{c,od} > 0)}$$

Com uma única classe o método se reduz exatamente ao ODME de classe única (teste de regressão com tolerância de $10^{-9}$).

**Laço externo.** É o mesmo da classe única (amortecimento e parada quando a melhora relativa do %RMSE fica abaixo de 0,1 %), mas a realocação usa `assign_multiclasse`: equilíbrio multiclasse em UCP, com custo comum a todas as classes (BPR sobre o fluxo total em UCP, capacidade em UCP/h). Os custos dos caminhos são $t_0$ no AoN e BPR sobre o fluxo total final em UCP nos métodos de equilíbrio. Como o custo é comum, o caminho AoN de um par é o mesmo para todas as classes; os caminhos são calculados uma vez por iteração externa, sobre a união dos pares com demanda > 0 em alguma classe.

**Fator K e fator modelo → contagem (D5).** A alocação sempre roda em hora de pico. Com a matriz em veíc/dia, as demandas das classes são multiplicadas por K antes do ODME (como na alocação) e a matriz estimada é dividida por K na saída ($t_{dia} = t_{h} / K$), voltando na unidade de entrada; por ser multiplicativo, equivale a ajustar na escala diária. A meta é contagem / fator. Para contagens diárias (VMDa) com matriz diária, use fator $= 1/K$ (por exemplo, K = 0,10 → fator 10). A mensagem final sempre declara unidade, K e fator; com veíc/dia e fator = 1 ela acrescenta um aviso (não bloqueante) de que as contagens foram comparadas como volumes de hora de pico. **O ODME de classe única também aceita veíc/dia** (K aplicado na entrada, ÷K na saída, nota na mensagem); com veíc/h o comportamento é o de antes.

**Limitações específicas.**

* Células zero continuam zero **por classe**.
* Uma classe que nenhuma observação cobre não muda.
* Uma contagem agregada (por exemplo P_I + P_II) escala as duas classes pelo mesmo fator multiplicativo em cada par, preservando a razão P_I/P_II da semente.
* As proporções de rota são caminhos AoN sobre custos de equilíbrio (aproximação).
* Num posto com contagem total **e** contagens classificadas que cobrem todas as suas classes, a observação mais agregada é excluída do ajuste (fica só no diagnóstico), para não contar duas vezes; sem cobertura completa, ela entra normalmente.

**Arranjo do DNIT (2026).** DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, itens iii a v, descreve: (iii) alocação de equilíbrio multiclasse com UCP 1 para leves e 2 para pesados; (iv) 500 iterações de alocação e 20 iterações de ajuste da matriz OD; (v) gap relativo de 0,0001 nos dois processos. Os parâmetros do painel permitem esse arranjo: método BFW, *Iterações* = 500 e *Tolerância do gap* = 0,0001 na aba Alocação, e *Iterações externas (realocação)* = 20 (20 ajustes = Outer 20). **Ressalva:** o laço externo do ODME do plugin para antes se a melhora relativa do %RMSE ficar abaixo de 0,1 %; ele **não** usa gap de 0,0001 como regra de parada do ajuste da matriz, então pode rodar menos de 20 iterações.

**Referência:** Spiess, H. (1990). *A gradient approach for the O-D matrix adjustment problem*. Centre de Recherche sur les Transports, Université de Montréal, publicação 693.

### 7.6 O que NÃO é feito (Limitações de Escopo)

Para evitar ambiguidades metodológicas, destaca-se uma premissa fundamental do escopo:

* **O GEH mede aderência, não é teste estatístico formal**: O GEH é uma métrica heurística e empírica consagrada na engenharia de tráfego. Ele **não constitui um teste estatístico de hipóteses** (como qui-quadrado, ANOVA ou teste $t$ de Student) e não estabelece distribuições amostrais teóricas ou níveis de significância probabilística ($p$-valor).

### 7.7 Aplicação urbana: RMBH

Calibração GEH da alocação de autos da RMBH nas horas-pico das 7h e das 17h, medida em 2026-12-08 por `scripts/calibra_rm_geh.py` (2 CPUs, 7,8 GiB RAM; Python 3.12.3, QGIS 3.34.4, GISBR 1.4.1, SciPy 1.17.1). **É um exercício de aplicação, não uma calibração bem-sucedida: os critérios do DNIT não são atendidos (tabela abaixo).**

* **Contagens**: radares da BHTrans, **abril/2023** (dados abertos da PBH; 88 postos por endereço e sentido). Volume = mediana de `volume_auto` na hora (07:00-07:59 e 17:00-17:59) em terças, quartas e quintas, sem 2023-04-06 (Quinta Santa) e sem horas com menos faixas vistas que o máximo do posto (radar parcial: 5 horas descartadas às 7h e 2 às 17h); mínimo de 4 dias válidos (nenhum posto saiu por isso). Endereços com os dois sentidos medidos têm os dois somados (9); com um só sentido, só `Centro/Bairro` (`afasta`, 25) ou `Bairro/Centro` (`aproxima`, 29) entram. **16 postos de sentido único entre bairros foram excluídos** (ex.: `Betânia/Barreiro`, `Savassi / Sta. Efigênia`); ficaram **63 contagens** por hora-pico.
* **Casamento posto-arco** (regra revisada duas vezes após diagnósticos dos postos com modelado zero: a primeira versão, só por distância, casava vários postos com via de serviço, rua lateral ou alça ao lado da avenida): raio de 50 m, sobre a rede antes da contração. (1) Para `afasta`/`aproxima`, ficam os arcos de qualquer link do raio cuja extremidade final está mais longe/mais perto da Praça Sete (-43,9386; -19,9191) que a inicial. **Postos de soma (sentido vazio)** aplicam a regra uma vez com `afasta` e outra com `aproxima` e somam os dois volumes (cobre pista simples de mão dupla e pista dupla com dois links); se um dos sentidos não achar arco, o posto sai. (2) Entre os arcos, **prefere-se o arco cujo `name` OSM, normalizado (sem acento, minúsculas, "Av."→"avenida", "R."→"rua", sem número nem complemento), é igual ao nome da via do posto** (coluna `via`, vinda do `endereco` do cadastro); nome **aproximado** (`difflib.SequenceMatcher`, razão ≥ 0,85) também conta (`nome_aprox`), com o exato à frente; **guarda de classe**: casamento por nome em arco `residential`, `service`, `living_street`, `unclassified` ou `track` não vale quando há, no raio e no sentido certo, arco `tertiary` ou superior cujo nome também case. Sem nenhum nome casando, vale a **classe funcional mais alta** (`motorway` > `trunk` > `primary` > `secondary` > `tertiary` > `unclassified` > `residential` > `living_street` > `service`; `*_link` logo abaixo da base). (3) Desempate pela **distância** (arcos do mesmo link a até 1 m somam). Resultado, igual às 7h e às 17h: **63 de 63 postos casados** (0 sem arco no raio, 0 sem arco no sentido; 16 postos de sentido único entre bairros já tinham sido excluídos nas contagens), dos quais **51 por nome da via, 5 por nome aproximado, 5 por classe funcional e 2 por distância**. Os 9 postos de soma têm 2 ou mais arcos cada. O mesmo arco serve a mais de um posto (62 arcos distintos nos 63 postos). **Postos que seguem com modelado zero ou quase zero** (iguais às 7h e às 17h): **326** (0) e **403** (13,0 às 7h; 11,7 às 17h): não há arco da via do posto a até 50 m, só ruas residenciais e becos (a Av. Cristiano Machado e a Av. Nossa Senhora do Carmo não estão no raio); **386** (0): o casamento está certo (Avenida Eliseu Resende, `secondary`, nos dois sentidos), os arcos estão no maior componente fortemente conexo da rede (180.889 dos 181.429 nós; 390 das 393 zonas no mesmo componente), mas nenhum caminho mínimo da OD passa por eles; por que a rota alternativa domina **não foi investigado**. O posto 321 ("Teresa" no cadastro, "Tereza" no OSM) agora casa por nome aproximado com a trunk (modelado 2.812,5 veíc/h às 7h e 695,2 às 17h).
* **Demanda**: OD 2019 por telefonia (ARMBH; todos os modos, pessoas, 393 UEs) multiplicada pela fração auto por UE e hora da OD 2012. 55.347 pares e 168.817 veíc/h às 7h; 55.031 pares e 142.428 veíc/h às 17h; toda a demanda foi alocável.
* **Malha**: OSM via GISBR, bbox declarado da RMBH `(-44,50; -20,35; -43,45; -19,20)`, cache baixado em 2026-12-08 (mesmo do benchmark da seção 5): 149.555 ways, 251.258 arcos após a consolidação, 457.579 arcos dirigidos; com conectores das 393 UEs (786 arcos; nenhuma UE sem conector; classes proibidas `motorway`, `trunk` e seus `_link`), 458.993 arcos; contração para 426.283, protegendo os 71 arcos dos postos. Capacidades pela tabela padrão por classe (89% dos arcos sem `lanes`).
* **Motor**: BFW com o AoN do SciPy (`AON_MOTOR = 'scipy'`); 1ª iteração 15,5 s e iterações seguintes ~16,4 s às 7h (15,2 s e 16,3 s às 17h). `--max-iter 30`, gap-alvo 1e-3.

| Hora | Situação | Postos | % GEH<5 | % GEH<10 | %RMSE | k | Iterações; gap final |
|---|---|---:|---:|---:|---:|---:|---|
| 7h | antes (fator 1) | 63 | 9,5% | 25,4% | 61,6% | | 30; 2,0e-3 |
| 7h | depois (matriz × k, realocada) | 63 | 9,5% | 25,4% | 61,7% | 0,9976 | 30; 3,0e-3 |
| 17h | antes (fator 1) | 63 | 15,9% | 25,4% | 64,1% | | 12; 8,1e-4 |
| 17h | depois (matriz × k, realocada) | 63 | 7,9% | 27,0% | 61,4% | 1,1545 | 24; 9,0e-4 |

O fator global k é o de mínimos quadrados, Σ(m·c)/Σ(m²). Escalar a matriz e realocar **não melhora** a aderência (às 17h o %GEH<5 cai de 15,9% para 7,9%): o erro não é de escala global, mas de distribuição espacial dos fluxos (%RMSE em ~61-64%). Com a regra só por distância os resultados eram 6,3% e 11,1% de GEH<5 antes e %RMSE de ~81-83%; a regra por via os reduziu, sem atingir os critérios do DNIT.

**Limitações**: defasagem entre a OD (2019) e as contagens (2023), e conversão de pessoas em veículos absorvida em k; fração auto de 2012 aplicada a 2019; a OD só tem adultos e viagens acima de 500 m; tráfego de passagem externo à RMBH e carga (veículos pesados) não são modelados; carona fora do numerador; capacidades pela tabela padrão; o recorte é um retângulo, não o polígono da RM; o casamento por nome depende da grafia (limiar 0,85 escolhido, não calibrado) e os postos 326, 386 e 403 seguem com modelado zero ou quase zero.

---

## 8. Comparação de cenários

A aba **Cenários** compara duas camadas de alocação arco a arco. Esta seção define os indicadores e os limites da comparação; o fluxo de uso está em [Macrossimulação (Rodoviário)](../guias/alocacao-rodovias.md#comparacao-de-cenarios).

### 8.1 Indicadores de sistema

Para os arcos dirigidos $i$ publicados (conectores de centroide ficam de fora), com volume $v_i$, comprimento $L_i$ (km), tempo de viagem $t_i$ (h), atraso $d_i$ (h) e razão $v/c$:

| Indicador | Definição | Unidade |
|---|---|---|
| Extensão da rede | $\sum_i L_i$ | km |
| Veículos·km | $\sum_i v_i L_i$ | veíc·km |
| Veículos·hora | $\sum_i v_i t_i$ | veíc·h |
| Atraso total | $\sum_i v_i d_i$ | veíc·h |
| Velocidade média | $\sum_i v_i L_i \,/\, \sum_i v_i t_i$ (vazio se veíc·h = 0) | km/h |
| Extensão com v/c > 1 | $\sum L_i$ dos arcos com $v/c > 1$ | km |
| v/c máximo | $\max_i (v/c)_i$ | — |

Mais a extensão por LOS (A–F). Valores nulos contam como 0. A **extensão é contada por arco dirigido**: um trecho de pista dupla com os dois sentidos publicados soma o comprimento duas vezes, e as tabelas "km" do layout seguem a mesma convenção. Como os volumes estão na unidade da matriz OD (em geral veíc/h de pico), veíc·km e veíc·h são **por hora de pico**, não diários.

### 8.2 Casamento por `arc_id`

Base e proposto são casados pelo `arc_id`. Cada arco recebe o status `ambos`, `so_base` (trecho removido) ou `so_proposto` (trecho novo). Para os arcos em `ambos` calculam-se $\Delta v$, $\Delta v\%$ (vazio se o volume base for 0), $\Delta (v/c)$ e a mudança de LOS (piorou, melhorou ou igual, pela ordem A–F). Um `arc_id` repetido num dos lados — a partir da segunda ocorrência — interrompe a comparação com erro, indicando o lado e o id.

### 8.3 Limitações

* **O `arc_id` muda se o `link_id` mudar.** Renumerar trechos na cópia da malha faz o mesmo trecho aparecer como removido e novo. Preserve os `link_id` dos trechos que não mudam.
* **Arco partido por conector.** Quando um conector de centroide ancora num ponto interior de um link, o arco é dividido; se a posição do conector muda entre os cenários, o arco original aparece em um e os arcos divididos em outro, e o casamento falha nesse trecho.
* **Ruído de convergência.** Com MSA/Frank-Wolfe os volumes só são conhecidos até o gap. Diferenças menores que o erro de convergência não são conclusivas; compare usando o mesmo método, as mesmas iterações e a mesma matriz.
* **AoN ignora congestão.** Com AoN os tempos não realimentam a escolha de rotas; o layout avisa quando um dos cenários usa AoN ou quando os métodos diferem.
* **LOS aproximado.** A mudança de LOS herda a aproximação por faixas de v/c da [seção 3](#3-classificacao-de-nivel-de-servico-los-aproximado).

---

## 9. Alocação multiclasse e fator K

Esta seção descreve a alocação com várias classes de veículos (issue #4), implementada em [`traffic/multiclass.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/multiclass.py). O fluxo de uso está em [Matrizes por classe](../guias/alocacao-rodovias.md#matrizes-por-classe-ex-pnt).

### 9.1 Equilíbrio em UCP

Cada classe $c$ tem demanda própria, em veículos, e uma UCP fixa $p_c > 0$. Todas as classes enxergam **o mesmo custo**: o BPR sobre o fluxo total em UCP,

$$v_a^{UCP} = \sum_c p_c\, x_{c,a}, \qquad t_a = t_{0,a}\left[1 + \alpha \left(\frac{v_a^{UCP}}{C_a}\right)^{\beta}\right]$$

onde $x_{c,a}$ é o fluxo da classe $c$ no arco $a$ (veículos) e $C_a$ a capacidade em UCP/h.

* **AoN multiclasse**: um Dijkstra por origem (da união das origens de todas as classes) serve a todas as classes; cada uma carrega a sua demanda nos mesmos caminhos mínimos. Pares ignorados e inalcançáveis são contados por par e por classe.
* **MSA, FW, CFW e BFW**: o passo $\lambda$ (busca linear de Beckmann), o coeficiente $\alpha$ do CFW e os $\beta_i$ do BFW são calculados sobre os **vetores totais em UCP**, exatamente como na classe única, e aplicados **igualmente a cada classe**: $x_c \leftarrow x_c + \lambda\,(s_c - x_c)$, com $s_c$ a combinação das direções-alvo da classe pelos mesmos coeficientes. A sequência de direções (FW, CFW, BFW) e o reinício são os da seção 1.4.
* **Gap relativo**: calculado com os totais em UCP.
* Com uma classe e UCP = 1 o resultado coincide com o da classe única.

### 9.2 Capacidade sem f_HV

No modo multiclasse os pesados já entram pela UCP. Descontá-los também no HCM (fator $f_{HV}$) os contaria duas vezes; por isso a capacidade é calculada com **percentual de pesados = 0** ($f_{HV} = 1$): $C = c_{base}\cdot PHF$ (pista simples) ou o equivalente multifaixa, em **UCP/h**. O parâmetro de pesados desses arcos recebe a proveniência `'multiclasse'` (`src_pct_veic_pesados`), e o resumo de proveniência não o conta. Uma **capacidade informada** pelo usuário é interpretada como UCP/h.

### 9.3 Fator K, período, divisão direcional D e unidade da matriz

Por padrão (*Unidade da capacidade* = `veíc/h`), a alocação e a capacidade HCM operam em **hora de pico por sentido**. A *Unidade da matriz* aceita três opções (tanto em classe única quanto em multiclasse):

* **veíc/h (hora de pico)**: sem conversão temporal ($K = 1$).
* **veíc/dia (VMDa)**: exige o fator de hora de pico $K$ ($0 < K \le 1$).
* **veíc/período (N horas)**: exige a duração do período $N > 0$ (em horas) e o fator de hora de pico $K$ ($0 < K \le 1$), que converte a demanda acumulada no período de $N$ horas para a hora de pico.

Quando a matriz OD contém demanda **nos dois sentidos** (*Matriz nos dois sentidos*), aplica-se também a **divisão direcional** $D$ ($0{,}5 \le D \le 1$, obrigatória quando marcada; caso contrário $D = 1$). O fator combinado de conversão (`fator_conversao`) é:

$$f = K \cdot D, \qquad q_{\text{hora,dir}} = f \cdot q_{\text{entrada}}$$

aplicado a **toda a demanda** (todas as classes no modo multiclasse). Valor `0` em qualquer campo obrigatório ($N$, $K$ ou $D$) significa "não informado" e bloqueia a execução. A unidade da matriz (`unidade_matriz`), a unidade da capacidade (`unidade_capacidade`: `'hora'` ou `'dia'`), o período (`periodo_h`), $K$ (`fator_k`), $D$ (`fator_d`) e o fator combinado (`fator_conversao`) vão para os `stats`, para a tabela `_resumo` e para a mensagem final, junto com a dica $1/K$ ou $1/f$ para calibração (que também pode ser aplicada explicitamente pelo botão *Usar 1/f da unidade da matriz* na aba Calibração). Quando *Unidade da capacidade* = **veíc/dia**, a alocação opera diretamente na escala diária (exigindo matriz em *veíc/dia*, capacidade informada `> 0` em todos os links e atraso Akçelik por aproximação desmarcado): o fator $K$ é ignorado ($f = D$) e `fator_k` não é gravado em `_resumo`.

### 9.4 Fontes do preset PNT

PNT é a **Pesquisa Nacional de Tráfego**. O preset do plugin usa:

* **Classes**: DNIT (2018), *Síntese do desenvolvimento técnico-científico da metodologia do VMDa* — matrizes da PNT 2016-2017 em Veículos Leves (L), Pesados_I (P_I; caminhões e ônibus com até 4 eixos) e Pesados_II (P_II; caminhões com 5 ou mais eixos).
* **UCP**: DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, item iii — PCE 1 para Leves e 2 para Pesados. O DNIT agrega P_I e P_II em Pesados; por isso os dois recebem 2.
* **K = 0,10**: razão capacidade/hora ÷ capacidade/dia inferida da **Tabela 3.1** do DNIT (2023–2026), com cap/dia = 10 × cap/hora. É uma **inferência da tabela, não um parâmetro declarado do modelo do DNIT**; com capacidades diárias na camada, o caminho equivalente (mesmo $v/c$, mesmos tempos e rotas, sem $K$) é selecionar *Unidade da capacidade* = `veíc/dia`.
* **Convergência**: o DNIT usa **500 iterações** e **gap relativo de 0,0001** na alocação do VMDa (mesmo item da nota de 2026), o que coincide com o padrão BFW / 500 / 1e-4 do plugin.

### 9.5 ODME e limitações

* **O ODME roda também em multiclasse**, com contagens por classe (ver [Multiclasse](#multiclasse) em 7.5), e aceita conversão de entrada (*veíc/dia*, *veíc/período (N horas)* e/ou *Matriz nos dois sentidos*) com o fator combinado $f = K \cdot D$ ($f$ aplicado na entrada, matriz estimada $\div f$ na saída).
* **UCP fixa por classe.** A UCP não varia com o arco, o relevo nem o nível de congestionamento.
* **Mesma função de custo para todas as classes.** Não há tempo, custo de pedágio ou valor do tempo por classe; as classes se distinguem apenas pela UCP e pela demanda.
* **UCP vem do usuário ou do preset.** O plugin não infere UCP.
* **Calibração GEH** usa o campo `volume` (veículos totais), não o `volume_ucp`.

---

## 10. Modelo de demanda gravitacional

Esta seção descreve o modelo de distribuição de demanda para projetar cenários (issue #8), implementado em [`traffic/demand.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/demand.py) (Python puro, sem QGIS). Ele distribui as viagens com uma função de impedância sobre o **tempo congestionado** do skim (ver [Matriz de skims](../guias/alocacao-rodovias.md#matriz-de-skims-tempo-e-distancia-entre-zonas)), calibra o parâmetro pela matriz OD observada, balanceia produções e atrações e, opcionalmente, realimenta a alocação. O fluxo de uso está em [Modelo de demanda gravitacional](../guias/alocacao-rodovias.md#modelo-de-demanda-gravitacional).

### 10.1 Funções de impedância

Seja $c_{od}$ o tempo congestionado (em **horas**, `tempo_h` do skim) entre as zonas $o$ e $d$. A semente do par é $f(c_{od})$:

| Função | $f(c)$ | Observação |
|---|---|---|
| `exponencial` | $e^{-\beta c}$ | |
| `potencia` | $c^{-\beta}$ | par com $c \le 0$ é ignorado |
| `gama` | $c^{-a}\,e^{-\beta c}$ | o expoente de forma $a$ é informado pelo usuário (padrão 1,0) |

Em todas as funções só $\beta$ é calibrado. Pares sem custo (inalcançáveis) e a diagonal ($o = d$) ficam fora e recebem demanda 0.

### 10.2 Balanceamento de Furness (dupla restrição)

A semente $f(c_{od})$ é balanceada por **Furness/IPF**: alternam-se fatores de linha (produções $P_o$) e de coluna (atrações $A_d$) até o erro relativo máximo das margens ficar abaixo de $10^{-6}$ (máximo de 100 iterações):

$$T_{od} = a_o\, b_d\, f(c_{od}), \qquad \sum_d T_{od} = P_o, \quad \sum_o T_{od} = A_d$$

* Se $\sum A_d \neq \sum P_o$, as atrações são **escaladas** para $\sum P_o$ (as produções mandam) e a mensagem final avisa.
* Zona com produção ou atração positiva mas **sem nenhum par alcançável** não é silenciada: aparece na mensagem como "zona sem par" e fica fora do cálculo.
* Sem campos de produção/atração, as margens são as da **matriz observada** (reprodução do ano-base).

### 10.3 Calibração pelo tempo médio de viagem

Dado o tempo médio observado $\bar{c}_{obs} = \sum T^{obs}_{od}\, c_{od} / \sum T^{obs}_{od}$ (método de Hyman, simplificado), busca-se $\beta > 0$ tal que a matriz distribuída com as **margens da matriz observada** tenha o mesmo tempo médio. Como o tempo médio modelado é monótono decrescente em $\beta$, usa-se **bissecção** no intervalo inicial $[10^{-6}, 50]$, expandido enquanto não contiver o alvo, com tolerância relativa $10^{-4}$ e no máximo 100 iterações. Se o tempo médio observado estiver fora do alcance da função, o botão falha com mensagem clara. O $\beta$ não depende da escala da matriz, por isso a calibração e a distribuição trabalham na **unidade da matriz de entrada**.

### 10.4 Realimentação distribuição ↔ alocação (MSA sobre matrizes)

Com a opção *Realimentação com a alocação* ("Feedback with assignment"), o laço é, para $n = 1, 2, \dots$:

1. $T^{novo} = \text{distribuir}(c_n)$, com $\beta$ **fixo** (calibrado uma vez no ano-base);
2. $T_n = T_{n-1} + (T^{novo} - T_{n-1})/n$ (média sucessiva, MSA sobre as matrizes);
3. $c_{n+1}$ = skim da alocação de $T_n$ (com o mesmo método e o fator $K \cdot D$ da aba).

Para quando $\sum |T_n - T_{n-1}| / \sum T_n$ fica abaixo da tolerância (a 1ª iteração compara com a matriz vazia e nunca converge) ou ao atingir o máximo de iterações — neste caso a mensagem é um aviso. Sob AoN os custos não dependem do volume e o laço converge em 2 iterações.

### 10.5 Unidade da matriz

A alocação usa a demanda multiplicada pelo fator $f = K \cdot D$ (seção 9.3), mas o modelo trabalha e grava na **unidade da matriz de entrada**: só a chamada de alocação aplica $f$, e a tabela `matriz_od_gravidade` volta na mesma unidade da entrada, podendo ser relida como matriz OD.

### 10.6 Limitações

* **Classe única.** O botão recusa o modo multiclasse.
* **Sem divisão modal.** O plugin é rodoviário: todas as viagens vão para a rede viária.
* **$\beta$ fixo no laço.** A calibração é feita uma vez, no ano-base; a realimentação não recalibra.
* **Demanda intrazonal** ($o = d$) não entra na distribuição.
* **Um parâmetro calibrado.** Na função gama o expoente $a$ é dado, não estimado.

---

## 11. Funções de atraso (VDF)

As funções volume-atraso (*Volume-Delay Functions*, VDF) relacionam o volume alocado $v$ à impedância (tempo de viagem) $t(v)$ de cada arco. Estão implementadas em [`traffic/vdf.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/vdf.py) (Python puro) e são usadas de forma uniforme por todos os métodos iterativos (**MSA**, **FW**, **CFW**, **BFW** e **SUE**), pela alocação multiclasse, pelo ODME, pelos skims e no cálculo de tempos e atrasos das camadas de saída.

A escolha da função e de seus parâmetros é feita **por arco** via parâmetro `funcao_atraso` (padrão `'bpr'`; acentos são normalizados e valores desconhecidos caem em `'bpr'`). Em todas as funções, $t_0$ é o tempo em fluxo livre em **minutos**, $v$ é o volume em **veíc/h** (ou **UCP/h** no modo multiclasse), $c$ é a capacidade por sentido na mesma unidade e $x = v / c$. Quando $v \le 0$, $t(v) = t_0$; quando $c \le 0$, aplica-se o piso numérico $c = 10^{-6}$.

### 11.1 Fórmulas e derivadas

As derivadas $t'(v) = dt/dv$ (em $\text{min}/(\text{veíc/h})$) são usadas como curvatura $H_a = t'_a(x_a)$ nos métodos conjugado e biconjugado (CFW e BFW, [seção 1.4](#14-frank-wolfe-conjugado-e-biconjugado-cfwbfw)).

* **BPR (`bpr`, padrão)** — *Bureau of Public Roads*:

    $$t(v) = t_0 \left[ 1 + \alpha \left(\frac{v}{c}\right)^{\beta} \right], \qquad t'(v) = t_0\,\alpha\,\beta\,\frac{v^{\beta - 1}}{c^{\beta}}$$

    ($t'(v) = 0$ se $v \le 0$ ou $\beta = 0$).

* **Cônica (`conica`)** — Spiess (1990), com $\alpha > 1$ e $\beta = \dfrac{2\alpha - 1}{2\alpha - 2}$:

    $$t(v) = t_0 \left[ 2 + \sqrt{\alpha^2 (1 - x)^2 + \beta^2} - \alpha (1 - x) - \beta \right]$$

    $$t'(v) = \frac{t_0\,\alpha}{c}\left(1 - \frac{\alpha(1 - x)}{\sqrt{\alpha^2(1 - x)^2 + \beta^2}}\right)$$

    Para qualquer $\alpha > 1$, satisfaz $t(0) = t_0$ e $t(c) = 2\,t_0$, é estritamente crescente em todo $v \ge 0$ (derivada positiva mesmo em $v = 0$) e cresce de forma assintoticamente linear para $x > 1$ (inclinação $2\alpha t_0 / c$), evitando a explosão polinomial da BPR em links supersaturados.

* **Akçelik (`akcelik`)** — Akçelik (1991), com parâmetro de atraso $J \ge 0$ e período de análise $T > 0$ em **horas**:

    $$t(v) = t_0 + 15\,T\left[(x - 1) + \sqrt{(x - 1)^2 + \frac{8 J x}{c\,T}}\right]$$

    $$t'(v) = \frac{15\,T}{c}\left(1 + \frac{(x - 1) + \frac{4J}{cT}}{\sqrt{(x - 1)^2 + \frac{8Jx}{cT}}}\right)$$

    O fator $15\,T$ corresponde a $0{,}25\,T$ (em horas, quando $c$ está em veíc/h) multiplicado por $60\text{ min/h}$ para somar a $t_0$ em minutos. No caso limite $J = 0$, $t(v) = t_0$ para $x \le 1$ e $t(v) = t_0 + 30\,T(x - 1)$ (com $t'(v) = 30\,T/c$) para $x > 1$. Diferente da BPR e da cônica, o atraso de Akçelik é **aditivo** (não proporcional a $t_0$) e depende diretamente da duração do período de pico $T$.

### 11.2 Parâmetros e valores padrão

| Função (`funcao_atraso`) | Parâmetros (`params.py`) | Padrão | Domínio válido | Campos candidatos |
|---|---|---|---|---|
| `bpr` | `bpr_alpha`, `bpr_beta` | `0,15`, `4,0` | finitos | `bpr_alpha`/`alpha_bpr`, `bpr_beta`/`beta_bpr` |
| `conica` | `conica_alpha` | `4,0` | $\alpha > 1$ | `conica_alpha`/`alpha_conica` |
| `akcelik` | `akcelik_j`, `akcelik_t` | `0,2`, `1,0` h | $J \ge 0$, $T > 0$ | `akcelik_j`/`j_akcelik`, `akcelik_t`/`t_akcelik` |

O identificador da função é lido de `funcao_atraso`, `vdf` ou `funcao_vdf` (ou fixado na tabela da aba *Alocação*). Parâmetros ausentes ou fora do domínio válido na feição recaem no padrão da respectiva função.

### 11.3 Quando usar cada função

* **BPR (`bpr`)**: primeira escolha para **rodovias interurbanas**, compatibilidade com benchmarks clássicos (Sioux Falls) e cadastros existentes (DNIT/PNCT), ou quando $\alpha$ e $\beta$ já estão calibrados. Cuidado em links muito saturados ($v/c \gg 1$) com $\beta$ alto, onde o tempo cresce rapidamente e pode distorcer o atraso total.
* **Cônica (`conica`)**: recomendada em **redes saturadas** ou quando se deseja uma curva com **um único parâmetro** ($\alpha > 1$), derivada positiva em baixo volume (melhor condicionamento do equilíbrio) e crescimento linear (controlado) acima da capacidade ($x > 1$).
* **Akçelik (`akcelik`)**: indicada para **corredores urbanos, arteriais curtas e cenários com fila** durante um período de pico conhecido $T$ (em horas), onde o atraso é governado pela fila acumulada na capacidade $c$ e não pelo comprimento do segmento ($t_0$). Valores menores de $J$ (ex.: `0,05`–`0,1`) representam vias expressas e arteriais mais fluidas; valores maiores (ex.: `0,2`–`0,6`) representam vias urbanas mais interrompidas.

**Referências:** Spiess, H. (1990). *Conical volume-delay functions*. Transportation Science 24(2):153-158. Akçelik, R. (1991). *Travel time functions for transport planning purposes: Davidson's function, its time-dependent form and an alternative travel time function*. Australian Road Research 21(3):49-59.

---

## 12. Conversões e interseções

A modelagem de proibições de conversão, penalidades fixas de movimento e atraso macroscópico dependente do fluxo em interseções é implementada em [`traffic/movimentos.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/movimentos.py) (`expandir`), complementada pela importação nativa de relações OSM `type=restriction` em [`traffic/restricoes_osm.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/restricoes_osm.py) (`ler_arquivo`, `regras_de_restricoes`), ambos em Python puro. No painel (aba *Alocação*), os controles opcionais são: **Controle de interseção** (pontos com campo `controle`), **Conversões proibidas/penalizadas** (tabela ou camada com `de_link` e `para_link`), **Restrições de conversão OSM** (arquivo `.osm`/`.xml` ou Overpass `.json`) e a caixa **Atraso dependente do fluxo em interseções (aproximação Akçelik)**.

### 12.1 Expansão seletiva de nó

Em vez de expandir toda a malha, o motor divide **somente os nós** que possuem controle efetivo (com ao menos um arco real de chegada e um de saída) ou regra explícita válida (da tabela do usuário ou importada do OSM):

* Cada arco real que chega a um nó expandido $N$ é copiado (sem mutar os arcos originais e **preservando `arc_id`**) para terminar em um nó virtual de chegada $N_{\text{in}}$ (`'2_in'`); cada arco real que sai de $N$ passa a partir de um nó virtual de saída $N_{\text{out}}$ (`'3_out'`).
* Quando **`atraso_fluxo = True`** e o nó possui controle diferente de `sem_controle` ([seção 12.4](#124-atraso-dependente-do-fluxo-por-aproximacao-akcelik)), cada arco real de chegada passa a terminar num nó virtual de aproximação (`'0_aprox'`), ligado ao respectivo nó `'2_in'` por um **arco virtual de aproximação** (`scope = 'movimento'`, `params['movimento'] = 'aproximacao'`, `length = 0`, `t0 = 0`, `funcao_atraso = 'akcelik'`, `akcelik_t = 1,0` h) cujo fluxo é a soma de todos os movimentos que chegam por aquele braço.
* Cada movimento permitido $(\text{arco de chegada} \to \text{arco de saída})$ vira um **arco virtual** (`'2_in' -> '3_out'`) com `scope = 'movimento'`, `length = 0`, `t0 = penalidade_s / 60` (em minutos), capacidade alta (`999 999` veíc/h) e função de atraso fixa (`bpr_alpha = 0`), de modo que a penalidade fixa não varia com o volume e **soma-se em série** ao atraso de aproximação (quando ativo).
* **Movimentos proibidos** simplesmente não recebem arco virtual, tornando a conversão inalcançável no roteamento (Dijkstra e Dial).
* **Conectores de centróide** (`scope = 'conector'`) permanecem **livres**: ligam-se a todos os arcos reais incidentes ao nó expandido com penalidade zero, sem passar pelo arco de aproximação e sem sujeição a controles nem proibições.
* **Casamento espacial de pontos de controle**: na interface, pontos da camada de controles são reprojetados para o CRS da rede e associados ao nó de malha correspondente (coordenada exata, chave arredondada ou nó mais próximo em até **15 m**).
* **Precedência no movimento**: (1) regra explícita com `proibido = True` → movimento omitido; (2) regra explícita com `penalidade_s` → penalidade da regra (proveniência `'usuario'` por padrão); (3) penalidade do controle no nó (coluna customizada `pen_<mov>_s` → `'usuario'`; caso contrário, tabela padrão → `'padrao'`); (4) `0,0` s quando o nó só foi expandido por uma regra em outro par. Quando há arquivo OSM e tabela do usuário ao mesmo tempo, as regras do usuário entram depois e prevalecem sobre as do OSM.
* **Saídas e desempenho**: arcos virtuais `scope = 'movimento'` (movimentos, pontes de conector e aproximações) não entram na camada de links (`flows_to_layer`). Quando há pelo menos um nó expandido, o plugin grava a camada de pontos **`<tabela>_movimentos`** — omitindo como linhas próprias os arcos internos (`conector` e `aproximacao`) — com os campos `no`, `de_link_id`, `para_link_id`, `de_arc_id`, `para_arc_id`, `movimento`, `controle`, `penalidade_s`, `volume`, `atraso_veic_h`, `src_penalidade_s` e os três campos de aproximação (preenchidos quando o braço tem arco de aproximação, ou `NULL` caso contrário):
    - **`cap_aprox`** (`double`): capacidade do arco de aproximação em veíc/h (ou UCP/h no modo multiclasse);
    - **`atraso_aprox_s`** (`double`): atraso dependente do fluxo da aproximação em segundos, avaliado pela VDF Akçelik sobre o fluxo alocado no braço (em UCP no modo multiclasse);
    - **`src_cap_aprox`** (`string`): proveniência de `cap_aprox` (`'padrao'` ou `'usuario'`);
    - além das colunas `vol_<classe>` e `volume_ucp` no modo multiclasse.

    O atraso por movimento (`atraso_veic_h`) e o total na tabela `_resumo` (`atraso_intersecoes_veic_h`) somam a penalidade fixa e o atraso de aproximação: $\sum v \cdot (\text{penalidade\_s} + \text{atraso\_aprox\_s}) / 3600$ (tomando `atraso_aprox_s = 0` quando ausente). O impacto de desempenho no pior caso (100 % dos nós expandidos em ~50 000 arcos, nos modos fixo e Akçelik) está medido na [seção 5](#desempenho-da-expansao-de-intersecoes-benchmark).

### 12.2 Classificação dos movimentos por ângulo

Quando um nó expandido possui controle, cada par $(\text{arc\_in} \to \text{arc\_out})$ é classificado em uma de quatro categorias a partir do ângulo assinado de deflexão $\Delta\theta \in (-180^\circ, 180^\circ]$ entre o vetor tangente de chegada $\vec{v}_{\text{in}}$ e o vetor tangente de saída $\vec{v}_{\text{out}}$ no plano cartesiano ($+x$ leste, $+y$ norte), calculado por $\operatorname{atan2}(\vec{v}_{\text{in}} \times \vec{v}_{\text{out}},\;\vec{v}_{\text{in}} \cdot \vec{v}_{\text{out}})$:

| Movimento | Critério | Descrição |
|---|---|---|
| `frente` | $|\Delta\theta| \le 30^\circ$ | Seguir em frente (também *fallback* se a geometria for degenerada) |
| `esquerda` | $30^\circ < \Delta\theta < 150^\circ$ | Conversão à esquerda (sentido anti-horário) |
| `direita` | $-150^\circ < \Delta\theta < -30^\circ$ | Conversão à direita (sentido horário) |
| `retorno` | $|\Delta\theta| \ge 150^\circ$ ou mesmo link em sentido oposto | Retorno (*U-turn*) |

Arcos que representam sentidos opostos do mesmo `link_id` (`arc_in.link_id == arc_out.link_id` com nós invertidos) são classificados como `retorno` topologicamente, independentemente da geometria.

### 12.3 Tabela de penalidades padrão

Valores macroscópicos de referência por tipo de controle e movimento (`PENALIDADE_PADRAO_S`, em **segundos**; convertidos para minutos por $\div 60$ no `t0` do arco virtual):

| Controle (`controle`) | `frente` (s) | `direita` (s) | `esquerda` (s) | `retorno` (s) | Aliases reconhecidos |
|---|---:|---:|---:|---:|---|
| `sem_controle` (sem dispositivo) | 0 | 2 | 5 | 10 | — |
| `pare` | 10 | 8 | 15 | 20 | `stop`, `parada` |
| `rotatoria` | 8 | 5 | 12 | 15 | `roundabout` |
| `semaforo` | 20 | 15 | 30 | 40 | `sinal`, `sinalizado`, `signal`, `traffic_signals` |
| `preferencial` | 0 | 5 | 12 | 20 | `give_way`, `yield`, `prioridade` |

As quatro primeiras linhas são a tabela da decisão de arquitetura A3; `preferencial` é extensão própria (sinônimo do `give_way` do OSM). Valores `nenhum`, `livre`, `none` ou vazio não expandem o nó. A camada de pontos aceita o campo `controle` (ou `tipo`, `control`) e colunas opcionais por movimento (`pen_frente_s`, `pen_direita_s`, `pen_esquerda_s`, `pen_retorno_s`, ou formas curtas `pen_<mov>` / `<mov>_s`), que sobrescrevem a tabela padrão com proveniência `'usuario'`. As penalidades padrão refletem atrasos médios macroscópicos de referência para interseções urbanas (HCM / Ortúzar & Willumsen) e recebem proveniência `'padrao'`.

### 12.4 Atraso dependente do fluxo por aproximação (Akçelik)

Quando a opção **Atraso dependente do fluxo em interseções (aproximação Akçelik)** (`atraso_fluxo = True`, desmarcada por padrão) está ativa, o motor insere um **arco virtual de aproximação** antes do leque de movimentos de cada braço de chegada nos nós expandidos que tenham controle diferente de `sem_controle`:

$$\text{arco real de chegada} \longrightarrow N_{\text{aprox}} \xrightarrow[\text{Akçelik }(t_0 = 0,\; C_{\text{aprox}},\; J_{\text{aprox}},\; T = 1\text{ h})]{\text{arco de aproximação}} N_{\text{in}} \xrightarrow[\text{fixo }(\text{penalidade\_s}/60)]{\text{arco de movimento}} N_{\text{out}}$$

* **Soma com a penalidade fixa**: o fluxo no arco de aproximação é a soma de todos os movimentos que chegam por aquele link (`v_aprox`, em veíc/h ou em UCP/h no modo multiclasse). O atraso de aproximação $d_{\text{aprox}}(v_{\text{aprox}})$ é calculado pela função de Akçelik da [seção 11.1](#111-formulas-e-derivadas) com $t_0 = 0$ e $T = 1{,}0\text{ h}$, e **soma-se** à penalidade fixa do movimento (`penalidade_s`): o tempo total na interseção para um movimento é $d_{\text{aprox}}(v_{\text{aprox}}) + \text{penalidade\_s}/60$ (em minutos).
* **Integração com todos os motores**: por ser um arco VDF padrão (`funcao_atraso = 'akcelik'`), entra automaticamente no equilíbrio determinístico (MSA, FW, CFW e BFW — com derivada analítica $t'(v)$ na curvatura $H_a$), no SUE (Dial), no modo multiclasse, no ODME e nos skims. No AoN ($t_0 = 0$), apenas as penalidades fixas influenciam o caminho em fluxo livre. Com a opção desmarcada (`atraso_fluxo = False`), nenhum arco de aproximação é criado e os resultados são idênticos ao modo de penalidade fixa.
* **Padrões por tipo de controle** (`CAPACIDADE_APROX_PADRAO_VPH` e `AKCELIK_J_APROX_PADRAO`, valores macroscópicos de referência segundo Akçelik 1991 / HCM):

| Controle (`controle`) | Capacidade padrão `cap_aprox` (veíc/h) | Parâmetro $J$ padrão (`j_aprox`) | Referência macroscópica |
|---|---:|---:|---|
| `semaforo` | 900 | 0,8 | Fluxo de saturação de 1 800 veíc/h com $g/C = 0{,}5$ |
| `pare` | 450 | 0,8 | Parada obrigatória |
| `preferencial` | 700 | 0,4 | Dê a preferência (*give way*) |
| `rotatoria` | 1 200 | 0,4 | Entrada de rotatória |
| `sem_controle` | — | — | Não recebe arco de aproximação (apenas penalidades fixas) |

* **Sobrescrita por interseção e proveniência**: a camada de pontos de controle aceita as colunas opcionais `cap_aprox` (alias `capacidade_aprox`, número finito $> 0$, em veíc/h ou UCP/h no multiclasse) e `j_aprox` (alias `akcelik_j`, número finito $\ge 0$). Quando informados, sobrescrevem os padrões acima com proveniência `'usuario'` (caso contrário, `'padrao'`); valores inválidos geram aviso no log e recaem no padrão do controle.
* **Natureza macroscópica**: trata-se de uma aproximação de planejamento estratégico por braço de chegada, **não** de análise operacional do HCM (sem tempos de ciclo, faseamento, verde efetivo explícito nem conflito com fluxo oposto).

### 12.5 Regras de/para (tabela do usuário)

A tabela de regras de conversão usa pares dirigidos **`de` → `para`** sobre os identificadores da rede (`link_id` ou `arc_id`):

* **Campos obrigatórios**: `de` (aliases: `de_link`, `from_link`, `link_de`, `from_arc`) e `para` (aliases: `para_link`, `to_link`, `link_para`, `to_arc`).
* **Proibição ou penalidade**: `penalidade_s` (`penalidade`, `atraso_s` — segundos $\ge 0$) **vazia/ausente sem `proibido` explícito ⇒ movimento proibido** (mesmo formato do `type=restriction` do OSM); número ⇒ penalidade. O campo `proibido` (`proibida`, `proibir` — booleano) explicita a intenção: `True` proíbe; `False` sem `penalidade_s` é um no-op ignorado com aviso.
* **Campos opcionais**: `no` (`node`) para restringir a um nó específico, e `origem` (`proveniencia`, `fonte`, `source`; padrão `'usuario'`).
* **Casamento na rede**: quando informados por `link_id`, o plugin encontra todos os pares `(arc_in, arc_out)` que compartilham um nó comum (`arc_in.to_node == arc_out.from_node`). Em regras de retorno no mesmo link (`de == para`), só são casados sentidos opostos do mesmo link (evitando bloquear a continuação reta de um link dividido por conector). Regras inválidas, sem nó comum ou duplicadas geram avisos no log (na duplicidade prevalece a última definição).

Para proibições vindas diretamente do OpenStreetMap sem converter manualmente para esta tabela, veja a [seção 12.6](#126-importacao-de-restricoes-typerestriction-do-osm). Quando as duas fontes são informadas juntas, as regras desta tabela prevalecem sobre as restrições importadas do OSM.

### 12.6 Importação de restrições `type=restriction` do OSM

O módulo [`traffic/restricoes_osm.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/restricoes_osm.py) (`ler_arquivo` e `regras_de_restricoes`) lê relações **`type=restriction`** do OpenStreetMap e as converte em regras de proibição (`proibido = True`, `origem = 'osm'`) para `movimentos.expandir`:

* **Formatos aceitos**: arquivos **OSM XML** (`.osm` / `.xml`, raiz `<osm>`) e exportações **Overpass JSON** (`.json`, objeto com `elements`, incluindo saídas `out geom;` com coordenadas embutidas nos membros). O formato é detectado automaticamente pelo conteúdo.
* **Tags e tipos suportados**: lê relações com `type = restriction` ou `type = restriction:motorcar`, usando a tag `restriction`, senão `restriction:motorcar`. Relações restritas a outros modos (ex.: apenas `restriction:bicycle`) são ignoradas silenciosamente. São aceitos os 8 tipos de nó único:
    - **Proibições negativas** (`no_left_turn`, `no_right_turn`, `no_straight_on`, `no_u_turn`): geram **1 regra proibindo** `arc_in -> arc_out`.
    - **Restrições exclusivas** (`only_left_turn`, `only_right_turn`, `only_straight_on`, `only_u_turn`): expandem-se automaticamente em regras **proibindo todos os demais arcos reais de saída** daquele nó a partir de `arc_in` (exceto o arco permitido `arc_out` e o próprio `arc_in`).
* **Tag `except`**: o motor de alocação não diferencia proibições de conversão por classe de veículo, portanto a tag `except` é **ignorada** para exceções de outros modos/classes (como `bicycle`, `psv`, `bus` ou `hgv`, mantendo a proibição para a malha viária); apenas quando uma `restriction` genérica traz `motorcar` ou `motor_vehicle` em `except` a relação é descartada por não se aplicar a automóveis.
* **Casamento geométrico à malha**: no painel, as coordenadas OSM (`EPSG:4326`) são reprojetadas para o CRS métrico de trabalho da malha. Em seguida, `regras_de_restricoes` (1) encaixa `via` no nó real mais próximo dentro de **`15 m`** (`TOL_VIA_PADRAO_M`), e (2) seleciona o arco real de chegada e o arco real de saída mais alinhados às tangentes de `from` e `to` no nó `via` dentro de **`45°`** (`TOL_ANG_PADRAO_GRAUS`).
* **Avisos no log**: são ignoradas com aviso explícito relações cujo membro `via` seja uma `way` (restrição multi-arco, não suportada), que tenham membro obrigatório ausente na relação ou no arquivo, múltiplos membros `from`/`via`/`to`, nó `via` fora da extremidade da *way* `from` ou `to`, tipo de restrição desconhecido, falha de reprojeção, nó `via` fora da tolerância de `15 m`, geometria degenerada ou falta de arco de chegada/saída dentro de `45°`.
* **Precedência das regras do usuário**: as regras importadas do OSM são inseridas **antes** da tabela *Conversões proibidas/penalizadas* do usuário; em caso de conflito no mesmo `(no, arc_in, arc_out)`, **as regras do usuário prevalecem** (permitindo, por exemplo, liberar ou trocar por penalidade uma conversão proibida no OSM).
* **Limitação com o GISBR**: o plugin **GISBR ainda não fornece relações `type=restriction` do OSM** (entrega apenas a geometria e atributos das vias). Para usar esta funcionalidade, exporte um recorte `.osm`/`.xml` ou consulta Overpass `.json` da área de estudo e selecione o arquivo no painel.

### 12.7 O que ficou para depois

* **Programação semafórica e HCM operacional (Capítulos 19–22)**: o atraso por aproximação (seção 12.4) é macroscópico e opcional; continuam fora de escopo tempos de ciclo, faseamento, coordenação de onda verde, razão verde/ciclo ($g/C$) explícita e formação/propagação de filas (*spillback*).
* **Capacidade própria por movimento e conflito com fluxo oposto**: o arco de aproximação agrega o volume total que chega pelo braço, sem VDF individual por movimento nem penalização dinâmica de conversão à esquerda em função do fluxo oposto.
* **Restrições multi-arco (`via` como *way*)**: o modelo trata restrições locais em um único nó (`de_arc -> para_arc`); relações OSM com `via` *way* são ignoradas com aviso.
* **Exceções por classe de veículo e restrições temporais**: proibições importadas do OSM aplicam-se uniformemente a todas as classes do modelo (sem `except` por modo/classe como ônibus ou caminhões, nem restrições condicionais por horário).
* **Extração automática via GISBR**: ainda não há extração automática de `highway=traffic_signals`/`stop`/`give_way` nem fornecimento de relações `type=restriction` pelo GISBR.
* **Mão inglesa**: as penalidades padrão assumem tráfego pela direita (conversão à esquerda mais penalizada que à direita).

---

## 13. Capacidade por classe funcional urbana

Para redes urbanas (como extrações do OpenStreetMap), o plugin reconhece o parâmetro **`classe_funcional`** (campos candidatos: `classe_funcional`, `highway`, `fclass`, `hierarquia`, `classe_via`), resolvido na primeira passada de [`traffic/params.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/params.py). Variantes de alça/acesso com sufixo `_link` (ex.: `motorway_link`, `trunk_link`, `primary_link`, `secondary_link`, `tertiary_link`) são normalizadas automaticamente para a classe base.

Quando a classe é reconhecida e `capacidade` não foi informada (`capacidade <= 0`, sentinela `0,0`), [`traffic/network.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/network.py) calcula a capacidade por sentido diretamente por:

$$C = C_{\text{faixa}}(\text{classe}) \times \text{lanes}$$

(em veíc/h por sentido, ou UCP/h no modo multiclasse) e marca o arco com **`escopo = 'urbano'`**, sem acionar o HCM rodoviário. Qualquer valor de `lanes`, `vel_livre` ou `capacidade > 0` presente na feição, na camada complementar ou informado/fixado pelo usuário **sempre prevalece** sobre a tabela (mantendo `escopo = 'urbano'`). Classes ausentes ou não reconhecidas (ex.: `track`) seguem a regra rodoviária padrão (HCM Cap. 12/15).

### Tabela de padrões e capacidade por classe funcional (A4)

| `classe_funcional` (OSM `highway`) | Faixas padrão / sentido (`lanes`) | Velocidade livre padrão (`vel_livre`, km/h) | Capacidade padrão / faixa (veíc/h/faixa) | Capacidade padrão resultante (veíc/h/sentido) |
|---|---:|---:|---:|---:|
| `motorway` | 2 | 80 | 2 000 | 4 000 |
| `trunk` | 2 | 80 | 1 800 | 3 600 |
| `primary` | 2 | 60 | 900 | 1 800 |
| `secondary` | 1 | 60 | 800 | 800 |
| `tertiary` | 1 | 40 | 700 | 700 |
| `unclassified` | 1 | 40 | 600 | 600 |
| `residential` | 1 | 30 | 500 | 500 |
| `living_street` | 1 | 30 | 300 | 300 |
| `service` | 1 | 30 | 400 | 400 |

### Fonte de cada número

| Número | Fonte | Situação |
|---|---|---|
| `vel_livre` das classes urbanas | **CTB** (Lei nº 9.503/1997), **art. 61, § 1º, I**: via de trânsito rápido 80 km/h, arterial 60 km/h, coletora 40 km/h, local 30 km/h. O mapeamento das classes OSM para essas categorias é do plugin: `motorway` e `trunk` → trânsito rápido; `primary` e `secondary` → arterial; `tertiary` e `unclassified` → coletora; `residential`, `living_street` e `service` → local | Fonte nacional |
| Faixas por sentido (`lanes`) | Padrão do plugin, para quando o OSM não traz `lanes` | Sem fonte publicada |
| Capacidade por faixa (`cap_faixa`) | **Padrão de macromodelo adotado pelo plugin**; ordem de grandeza conferida com o `default_capacity_dict` do osm2gmns (de origem norte-americana) e com faixas típicas de planejamento (HCM 6ª Edição; Ortúzar & Willumsen) | **Sem fonte nacional publicada — pendência explícita** |

### Proveniência e substituição pelo usuário

* **Natureza aproximada (Regra D7)**: os valores de capacidade por faixa e de faixas **não** constituem norma oficial brasileira (DNIT/CET); entram com proveniência **`padrao`** e devem ser sobrescritos por contagens, larguras/faixas reais ou capacidades locais sempre que disponíveis. Veja a cascata completa de resolução em [Parâmetros HCM e Regra de Proveniência](parametros-hcm.md).
* **Tabela de classes do usuário (CSV)**: o campo *Tabela de classes (CSV)* do painel aceita um arquivo com as colunas `classe,lanes,vel_livre,cap_faixa`, separado por vírgula ou ponto e vírgula; células vazias mantêm o padrão da classe e classe desconhecida ou valor inválido interrompe a leitura com o número da linha. O valor que vem do CSV tem proveniência **`usuario`**; o valor presente na feição (por exemplo, `maxspeed` do OSM) continua prevalecendo como `oficial`.
* **Classe `_link`**: usa a linha da classe base.
