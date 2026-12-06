# Métodos de Alocação e Escopo Operacional

Esta página detalha os métodos de alocação de tráfego disponíveis no **Desire Lines**, as diferenças conceituais entre as abordagens de rede sintética e rede real, a classificação aproximada de Nível de Serviço (LOS), as limitações de escopo em áreas urbanas, o envelope de desempenho do motor de alocação e o procedimento de calibração da macrossimulação com contagens pelo GEH.

---

## 1. Métodos de Alocação de Tráfego

O plugin disponibiliza cinco métodos principais de alocação de tráfego sobre redes viárias (definidos no módulo [`traffic/assignment.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/assignment.py)): **All-or-Nothing (AoN)**, **Equilíbrio por Médias Sucessivas (MSA + BPR)** e **Equilíbrio de Frank-Wolfe (FW + BPR)** (método padrão recomendado) e suas variantes **conjugada (CFW + BPR)** e **biconjugada (BFW + BPR)**.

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

**Notação** (por arco $a$): $x$ é o fluxo corrente; $y$, o AoN nos tempos $t(x)$; $s$, a direção-alvo mais recente; $s_{prev}$, a anterior; $H_a = t'_a(x_a) = t_0\,\alpha\,\beta\,x_a^{\beta-1}/c^{\beta}$ (0 se $x_a \le 0$ ou $\beta = 0$); e $\langle u, w\rangle_H = \sum_a H_a u_a w_a$.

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

### 1.5 Quando usar Frank-Wolfe × MSA

| Critério | Frank-Wolfe + BPR (Recomendado) | MSA + BPR |
|---|---|---|
| **Velocidade de convergência** | **Rápida**: erro médio < 0,5% em 100 iterações; em Sioux Falls, gap < 0,001 a partir da iteração 132 | **Lenta**: com passo $1/k$, em Sioux Falls o gap só fica abaixo de 0,001 na iteração 915 |
| **Passo de atualização** | Ótimo ($\lambda$ via busca linear na função de Beckmann) | Pré-determinado ($1/k$) |
| **Recomendação de uso** | **Primeira escolha** para qualquer estudo de planejamento, modelagem de tráfego e projetos reais | Uso acadêmico/didático, comparações históricas ou baseline de métodos sem busca linear |

---

## 2. Comparativo de Métodos no Desire Lines

| Característica | AoN Sintético (Delaunay — Aba 3) | AoN Rodoviário (Painel Rodovias) | MSA + BPR (Painel Rodovias) | Frank-Wolfe + BPR (Painel Rodovias) | CFW + BPR (Painel Rodovias) | BFW + BPR (Painel Rodovias) |
|---|---|---|---|---| --- | --- |
| **Tipo de Rede** | **Sintética** (Triangulação de Delaunay entre centroides) | **Real** (Malha rodoviária do SNV/DER via GISBR) | **Real** (Malha rodoviária do SNV/DER via GISBR) | **Real** (Malha rodoviária do SNV/DER via GISBR) | **Real** (Malha rodoviária do SNV/DER via GISBR) | **Real** (Malha rodoviária do SNV/DER via GISBR) |
| **Passadas / Iterações** | Passada única (1-shot) | Passada única (1-shot) | Iterativo (passo 1/k) | Iterativo (passo ótimo λ) | Iterativo (direção conjugada, passo ótimo λ) | **Padrão do painel** — iterativo (duas direções anteriores, passo ótimo λ), 500 it, gap 1e-4 |
| **Considera Capacidade?** | Não (rede abstrata sem atributos físicos) | Sim (calcula HCM, mas não realimenta tempo) | Sim (calcula HCM e realimenta tempos via BPR) | Sim (calcula HCM e realimenta tempos via BPR) | Sim (calcula HCM e realimenta tempos via BPR) | Sim (calcula HCM e realimenta tempos via BPR) |
| **Redistribuição de Rotas?** | Não | Não | Sim (redistribui tráfego com passo 1/k) | Sim (redistribui tráfego com passo ótimo) | Sim (redistribui tráfego com direção conjugada) | Sim (redistribui tráfego com duas direções anteriores) |
| **Interpretação do `v/c > 1`** | N/A | Diagnóstico de sobrecarga local | Tendência ao equilíbrio | Tendência ao equilíbrio rigoroso | Tendência ao equilíbrio rigoroso | Tendência ao equilíbrio rigoroso |
| **Desempenho / Convergência** | Instantâneo | Uma passada (equilíbrio: uma por iteração) | Moderado (convergência assintótica lenta) | Rápido e preciso (convergência acelerada) | Mais rápido que o FW em iterações (seção 6) | Em gaps rigorosos (≤ 1e-4), menos iterações que o CFW (seção 6) |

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

## 4. Escopo Operacional e Sinalização Urbana

### 4.1 Escopo Exclusivamente Rodoviário (Decisão D2)

O módulo de cálculo de capacidade do Desire Lines foi desenvolvido especificamente para **rodovias rurais e interurbanas**:

* **Pistas Simples / Duas Faixas**: Procedimento completo segundo o **HCM 6ª Edição, Capítulo 15**.
* **Pistas Duplas / Multilane e Freeways**: Procedimento completo segundo o **HCM 6ª Edição, Capítulo 12**.

**Fora de Escopo**: Interseções semaforizadas, cruzamentos urbanos, rotatórias, rampas de acesso e trechos de *weaving* (Capítulos 16 a 19 do HCM). A base oficial do SNV/DNIT não fornece parâmetros operacionais urbanos (como tempos de ciclo de semáforo, faseamento e distâncias entre cruzamentos), inviabilizando a aplicação rigorosa do HCM urbano sem invenção de dados.

### 4.2 Aviso e Marcação de Travessias Urbanas (Decisão D11)

Em trechos de travessia urbana integrados à malha rodoviária, a capacidade real da via é governada por controles semafóricos e cruzamentos, e não pelas características geométricas do segmento. Aplicar a fórmula rodoviária nesses trechos **superestima a capacidade real da via urbana**.

Para tratar essa limitação com total transparência:

1. **Conectividade Mantida**: O plugin **não remove** as travessias urbanas do grafo, garantindo a integridade dos caminhos mínimos de transporte.
2. **Marcação de Escopo**: Cada arco urbano processado é etiquetado com o atributo `escopo = 'urbano'` (enquanto os demais recebem `escopo = 'rodoviario'`).
3. **Alerta no Log**: Ao finalizar o cálculo de capacidade e a alocação, o log do plugin reporta explicitamente a quantidade de trechos urbanos processados com a aproximação rodoviária.
4. **Filtragem pelo Analista**: O analista pode utilizar o campo `escopo` para isolar ou filtrar trechos urbanos em relatórios e pós-processamentos cartográficos.

---

## 5. Envelope de Desempenho (Decisão D4)

Para contornar as limitações de desempenho do motor de redes C++ nativo do QGIS — que não permite atualizar custos de arcos *in-place* sem recriar todo o grafo a cada iteração de equilíbrio —, o Desire Lines utiliza um **motor de grafo próprio em Python puro** ([`traffic/graph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/graph.py)).

### Capacidades e Limites de Processamento

* **Tamanho de Malha Recomendado**: Confortável para redes contendo até **~50.000 arcos** direcionados.
* **Iterações de Equilíbrio**: Excelente desempenho com o padrão de **500 iterações** do BFW (ou com Frank-Wolfe/MSA) em áreas de estudo estaduais e regionais.
* **Dijkstra por Origem**: A busca de menor caminho é executada **uma vez por origem única** (e não por par OD individual), reduzindo drasticamente o tempo total de processamento.
* **Ganho do AoN**: Como a alocação All-or-Nothing realiza apenas uma passada de Dijkstra, sua execução é proporcionalmente mais rápida que os métodos de equilíbrio, que repetem essa passada a cada iteração (até **500** no padrão), permitindo processar malhas maiores em poucos segundos.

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

A alocação e a capacidade HCM operam sempre em **hora de pico por sentido**. A *Unidade da matriz* aceita três opções (tanto em classe única quanto em multiclasse):

* **veíc/h (hora de pico)**: sem conversão temporal ($K = 1$).
* **veíc/dia (VMDa)**: exige o fator de hora de pico $K$ ($0 < K \le 1$).
* **veíc/período (N horas)**: exige a duração do período $N > 0$ (em horas) e o fator de hora de pico $K$ ($0 < K \le 1$), que converte a demanda acumulada no período de $N$ horas para a hora de pico.

Quando a matriz OD contém demanda **nos dois sentidos** (*Matriz nos dois sentidos*), aplica-se também a **divisão direcional** $D$ ($0{,}5 \le D \le 1$, obrigatória quando marcada; caso contrário $D = 1$). O fator combinado de conversão (`fator_conversao`) é:

$$f = K \cdot D, \qquad q_{\text{hora,dir}} = f \cdot q_{\text{entrada}}$$

aplicado a **toda a demanda** (todas as classes no modo multiclasse). Valor `0` em qualquer campo obrigatório ($N$, $K$ ou $D$) significa "não informado" e bloqueia a execução. A unidade (`unidade_matriz`), o período (`periodo_h`), $K$ (`fator_k`), $D$ (`fator_d`) e o fator combinado (`fator_conversao`) vão para os `stats`, para a tabela `_resumo` e para a mensagem final, junto com a dica $1/K$ ou $1/f$ para calibração (que também pode ser aplicada explicitamente pelo botão *Usar 1/f da unidade da matriz* na aba Calibração).

### 9.4 Fontes do preset PNT

PNT é a **Pesquisa Nacional de Tráfego**. O preset do plugin usa:

* **Classes**: DNIT (2018), *Síntese do desenvolvimento técnico-científico da metodologia do VMDa* — matrizes da PNT 2016-2017 em Veículos Leves (L), Pesados_I (P_I; caminhões e ônibus com até 4 eixos) e Pesados_II (P_II; caminhões com 5 ou mais eixos).
* **UCP**: DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, item iii — PCE 1 para Leves e 2 para Pesados. O DNIT agrega P_I e P_II em Pesados; por isso os dois recebem 2.
* **K = 0,10**: razão capacidade/hora ÷ capacidade/dia da tabela de capacidades por tipo de pista do DNIT (2026), com cap/dia = 10 × cap/hora. É uma **inferência da tabela, não um K declarado**.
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
