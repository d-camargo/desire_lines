# Campos de saída

Esta página apresenta a especificação técnica completa dos campos de atributos gerados em cada uma das camadas vetoriais de saída do plugin **Desire Lines**.

---

## 1. Camada de Linhas de Desejo (Aba 2)

A camada de **Linhas de Desejo** (*Desire Lines*) é gerada a partir da união (*JOIN*) entre a matriz OD e os centroides das zonas de tráfego. Cada feição representa um vetor reto (linha) conectando o centroide da zona de origem ao centroide da zona de destino para todos os pares OD com fluxo maior que zero (autopares onde origem é igual ao destino são descartados).

* **Nome padrão da camada / tabela:** `Desire_Lines` (salva no GeoPackage de saída ou como camada vetorial em memória).
* **Tipo de Geometria:** Linha (`LineString`).

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `<campo_origem>` | Texto ou Inteiro | - | Identificador da zona de origem do par OD (herdado do campo selecionado no CSV da matriz). |
| `<campo_destino>` | Texto ou Inteiro | - | Identificador da zona de destino do par OD (herdado do campo selecionado no CSV da matriz). |
| `<campo_fluxo>` | Decimal (`Double`) | Demanda (passageiros, veíc, etc.) | Volume de demanda/viagens associado ao par OD. |
| `geometry` | Linha (`LineString`) | - | Geometria da reta conectando a origem ao destino. |

!!! note "Nomes das colunas da camada"
    Os nomes reais das colunas `<campo_origem>`, `<campo_destino>` e `<campo_fluxo>` correspondem aos nomes dos campos selecionados nos *comboboxes* da interface na Aba 2 (ex.: `Origem`, `Destino`, `Passageiros`).

---

## 2. Camada de Alocação Sintética AoN Delaunay (Aba 3)

A camada de **Alocação Sintética AoN sobre rede Delaunay** contém os segmentos de reta resultantes da triangulação de Delaunay entre os centroides, acumulando o fluxo de viagens alocado pelos caminhos mínimos (Dijkstra) entre todos os pares OD.

* **Nome padrão da camada:** `aon_flows`
* **Tipo de Geometria:** Linha (`LineString`)
* **Módulo responsável:** `aon.py` (`edge_flows_to_layer`)

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `flow` | Decimal (`Double`) | Demanda (veíc/h ou unidades de fluxo) | Volume total de tráfego alocado no segmento da rede Delaunay. Corresponde à soma dos fluxos em ambas as direções do segmento (`flow = flow_ab + flow_ba`). |
| `flow_ab` | Decimal (`Double`) | Demanda | Volume alocado no sentido de orientação A -> B (do primeiro ao segundo vértice da feição). Gerado quando a opção **Split by direction** está ativada. |
| `flow_ba` | Decimal (`Double`) | Demanda | Volume alocado no sentido de orientação B -> A (do segundo ao primeiro vértice da feição). Gerado quando a opção **Split by direction** está ativada. |

---

## 3. Malha baixada do GisBR (Aba 4 — malha_gisbr_<uf>)

Gerada ao executar o comando **Baixar malha** (*Download network*) na aba Rede do painel de rodovias. A malha une as bases oficiais selecionadas (como DNIT e DERs estaduais), aplicando remoção de duplicidades, corte de sobreposições e costura topológica.

A camada é gravada com um **esquema padronizado de 35 colunas** no vocabulário técnico do HCM, idêntico para qualquer Unidade da Federação: as 21 colunas de atributos de identificação e parâmetros do HCM mais as 14 colunas de proveniência correspondentes (`src_*`).

* **Nome padrão da camada / tabela:** `malha_gisbr_<uf>` (ex.: `malha_gisbr_sp`, `malha_gisbr_mg`), gravada no GeoPackage compartilhado de saída.
* **Tipo de Geometria:** Linha (`LineString`).
* **Módulos responsáveis:** `traffic/malha_gisbr.py` e `traffic/oficiais.py`.

Os 14 campos operacionais do HCM **nunca vêm `NULL`**: onde a fonte oficial de fato possui a informação, o valor é gravado e a coluna de origem recebe `src_<p> = 'oficial'`. Onde a fonte não tem o dado, o campo é preenchido com o valor padrão correspondente (padrão por classe de rodovia ou padrão residual do catálogo) e registrado com `src_<p> = 'padrao'`.

### Especificação das 35 Colunas Padronizadas

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `fonte` | Texto (`String`) | - | Identificador da fonte oficial de origem no GisBR (ex.: `dnit_snv`, `der_sp_rodovias`). |
| `ajuste` | Texto (`String`) | - | Tratamento geométrico recebido na união: vazio (original intacto), `aparada` (corte de sobreposição), `costurada` (nó conectado) ou `aparada+costurada`. |
| `rodovia` | Texto (`String`) | - | Código ou sigla da rodovia (ex.: `BR-116`, `SP 095`). |
| `codigo_trecho` | Texto (`String`) | - | Identificador único do trecho ou subtrecho no cadastro do órgão de origem. |
| `km_ini` | Decimal (`Real`) | km | Quilometragem de início do trecho rodoviário na fonte oficial. |
| `km_fim` | Decimal (`Real`) | km | Quilometragem de término do trecho rodoviário na fonte oficial. |
| `administracao` | Texto (`String`) | - | Órgão ou regime de administração da rodovia (ex.: estadual, federal, concessionária). |
| `tipo_segmento` | Texto (`String`) | - | Tipologia HCM: `pista_dupla`, `2_faixas`, etc. |
| `lanes` | Inteiro (`Integer`) | faixas | Número de faixas de rolamento por sentido. |
| `pavimentado` | Inteiro (`Integer`) | 0/1 | Indicador de pavimento: `1` para pavimentado, `0` para não pavimentado. |
| `urbano` | Inteiro (`Integer`) | 0/1 | Indicador de travessia urbana: `1` para urbano, `0` para rural/interurbano. |
| `largura_faixa` | Decimal (`Real`) | m | Largura média da faixa de rolamento em metros. |
| `largura_acostamento` | Decimal (`Real`) | m | Largura média do acostamento em metros. |
| `terreno` | Texto (`String`) | - | Classificação do relevo (`plano`, `ondulado`, `montanhoso`). |
| `pct_veic_pesados` | Decimal (`Real`) | % | Percentual de veículos pesados (caminhões e ônibus). |
| `vel_livre` | Decimal (`Real`) | km/h | Velocidade de fluxo livre (*Free-Flow Speed* - FFS). |
| `phf` | Decimal (`Real`) | - | Fator de Hora de Pico (*Peak Hour Factor*). |
| `pct_no_passing` | Decimal (`Real`) | % | Percentual de extensão com ultrapassagem proibida. |
| `access_density` | Decimal (`Real`) | acessos/km | Densidade de acessos por quilômetro. |
| `directional_split` | Decimal (`Real`) | % | Distribuição direcional do fluxo. |
| `mao_unica` | Inteiro (`Integer`) | 0/1 | Sentido de circulação: `1` para mão única no sentido da geometria, `0` para mão dupla. |
| `src_tipo_segmento` | Texto (`String`) | - | Origem de `tipo_segmento`: `oficial` (da fonte) ou `padrao` (valor padrão). |
| `src_lanes` | Texto (`String`) | - | Origem de `lanes`: `oficial` ou `padrao`. |
| `src_pavimentado` | Texto (`String`) | - | Origem de `pavimentado`: `oficial` ou `padrao`. |
| `src_urbano` | Texto (`String`) | - | Origem de `urbano`: `oficial` ou `padrao`. |
| `src_largura_faixa` | Texto (`String`) | - | Origem de `largura_faixa`: `oficial` ou `padrao`. |
| `src_largura_acostamento` | Texto (`String`) | - | Origem de `largura_acostamento`: `oficial` ou `padrao`. |
| `src_terreno` | Texto (`String`) | - | Origem de `terreno`: `oficial` ou `padrao`. |
| `src_pct_veic_pesados` | Texto (`String`) | - | Origem de `pct_veic_pesados`: `oficial` ou `padrao`. |
| `src_vel_livre` | Texto (`String`) | - | Origem de `vel_livre`: `oficial` ou `padrao`. |
| `src_phf` | Texto (`String`) | - | Origem de `phf`: `oficial` ou `padrao`. |
| `src_pct_no_passing` | Texto (`String`) | - | Origem de `pct_no_passing`: `oficial` ou `padrao`. |
| `src_access_density` | Texto (`String`) | - | Origem de `access_density`: `oficial` ou `padrao`. |
| `src_directional_split` | Texto (`String`) | - | Origem de `directional_split`: `oficial` ou `padrao`. |
| `src_mao_unica` | Texto (`String`) | - | Origem de `mao_unica`: `oficial` ou `padrao`. |

### Atributos Oficiais vs. Valores Padrão (DNIT e DER-SP)

Ao unir bases oficiais, apenas os atributos que a fonte de origem efetivamente possui recebem proveniência `oficial`. Os demais parâmetros do HCM são preenchidos com valores padrão e marcados com proveniência `padrao`, garantindo que **nenhum campo do HCM venha `NULL`**:

| Parâmetro HCM | DNIT SNV (`dnit_snv`) | DER-SP (`der_sp_rodovias`) | Origem na malha baixada |
|---|:---:|:---:|---|
| `tipo_segmento` | Oficial (`Superficie_Federal`) | Oficial (`TipoPista`) | `src_tipo_segmento = 'oficial'` |
| `pavimentado` | Oficial (`Superficie_Federal`) | Oficial (`TipoPista`) | `src_pavimentado = 'oficial'` |
| `urbano` | Ausente (padrão `0` / rural) | Oficial (`PerimetroU`) | `src_urbano = 'oficial'` no DER-SP; `'padrao'` no DNIT |
| Demais 11 parâmetros* | Ausente (valor padrão) | Ausente (valor padrão) | `src_<p> = 'padrao'` |

*\* Os demais 11 parâmetros são: `lanes`, `largura_faixa`, `largura_acostamento`, `terreno`, `pct_veic_pesados`, `vel_livre`, `phf`, `pct_no_passing`, `access_density`, `directional_split` e `mao_unica`.*

### Tabela de Mapeamento da Identificação Oficial (D2c)

Para cada fonte oficial mapeada, o módulo `traffic/oficiais.py` traduz os campos cadastrais específicos daquele órgão para as colunas padronizadas de identificação:

| Campo padronizado | Tipo | DNIT (`dnit_snv`) | DER-SP (`der_sp_rodovias`) |
|---|---|---|---|
| `rodovia` | String | `Codigo_BR` | `Rodovia` |
| `codigo_trecho` | String | `Codigo_SNV` | `Subtrecho` |
| `km_ini` | Real | `Quilometragem_Inicio` | `KmInicial` |
| `km_fim` | Real | `Quilometragem_Fim` | `KmFinal` |
| `administracao` | String | `Administracao` | `Administra` |

Fontes estaduais sem mapeamento cadastral cadastrado mantêm as colunas de identificação como nulas (`NULL`), aplicando normalmente as regras de tradução dos atributos de capacidade.

!!! warning "Atributos brutos não são incluídos na malha padronizada"
    Os atributos brutos específicos de cada fonte (que acumulavam dezenas de colunas esparsas e não padronizadas) **não vêm mais** na camada baixada. A rastreabilidade e a localização exata de qualquer segmento na base oficial do órgão são asseguradas pela combinação: **`fonte` + `codigo_trecho` + `km_ini` / `km_fim`**.

---

## 4. Camada de Capacidade HCM (Aba 4 — Pré-alocação)

Gerada ao executar o comando **Calcular capacidade** (*Compute capacity*) na aba Capacidade do painel de rodovias. Contém a malha viária processada e simplificada com as capacidades calculadas segundo os procedimentos do HCM 6ª Edição (Capítulos 12 e 15), antes de receber qualquer alocação de demanda.

* **Nome padrão da camada:** `capacidade_hcm`
* **Tipo de Geometria:** Linha (`LineString`)
* **Módulo responsável:** `traffic/outputs.py` (`flows_to_layer`)

Possui exatamente os mesmos campos descritos na seção abaixo (Alocação em Rodovias Reais), mas com os seguintes valores padrão de pré-alocação:

* `volume = 0.0`
* `vc = 0.0`
* `los = 'A'`
* `tempo_h = t0 / 60` (tempo em fluxo livre; `t0` está em minutos, `tempo_h` em horas)
* `atraso_h = 0.0`
* `metodo = 'capacidade'`

---

## 5. Camada de Alocação em Rodovias Reais (Aba 4 — AoN / MSA / FW)

Gerada após executar a alocação de demanda da matriz OD sobre a malha rodoviária real (SNV/DER) através do comando **Alocar** (*Assign*).

* **Nome padrão da camada:** `alocacao_aon` (para All-or-Nothing), `alocacao_msa` (para Equilíbrio MSA) ou `alocacao_fw` (para Equilíbrio Frank-Wolfe).
* **Tipo de Geometria:** Linha (`LineString`)
* **Módulo responsável:** `traffic/outputs.py` (`flows_to_layer`)

### Atributos Principais de Tráfego e Desempenho

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `arc_id` | Texto (`String`) | - | Identificador único do arco direcionado no grafo (ex.: `('link101', 'fw')` ou `('link101', 'bw')`). |
| `link_id` | Inteiro (`Integer64`) ou Texto (`String`) | - | Identificador do segmento/link original da malha rodoviária de entrada (ex.: código do trecho SNV/DER). É **Inteiro (`Integer64`)** quando o id de origem é numérico (o padrão, FID da feição) e Texto (`String`) quando o *Campo de id do link* tem valores não numéricos. |
| `sentido` | Texto (`String`) | - | Sentido de trafegabilidade do arco: `fw` (*forward* — idêntico à orientação da geometria) ou `bw` (*backward* — inverso à geometria). |
| `faixas` | Inteiro (`Int`) | faixas | Número de faixas de rolamento disponíveis por sentido no trecho. |
| `comp_m` | Decimal (`Double`) | m | Comprimento real do trecho viário em metros. |
| `vel_livre` | Decimal (`Double`) | km/h | Velocidade de fluxo livre (*Free-Flow Speed* - FFS) considerada no cálculo. |
| `capacidade` | Decimal (`Double`) | veíc/h | Capacidade teórica máxima por sentido calculada segundo as normas do HCM 6ª Edição. |
| `volume` | Decimal (`Double`) | veíc/h | Volume total de tráfego alocado sobre o arco após a resolução do modelo de alocação. |
| `vc` | Decimal (`Double`) | adimensional | Razão Volume/Capacidade do arco (`v/c = volume / capacidade`). |
| `los` | Texto (`String`) | - | Nível de Serviço (*Level of Service*) operacional do trecho, de `A` a `F`, derivado do indicador `v/c`. |
| `tempo_h` | Decimal (`Double`) | h | Tempo total de viagem no trecho sob o fluxo alocado, determinado pela função de desempenho BPR (`t = t0 * [1 + alfa * (v/c) ^ beta]`), calculada em minutos e gravada em horas (`tempo_h = t / 60`). |
| `atraso_h` | Decimal (`Double`) | h | Atraso por trecho provocado pelo congestionamento em relação ao tempo em fluxo livre (`tempo_h - t0 / 60`), nunca negativo (`max(0, …)`). |
| `metodo` | Texto (`String`) | - | Algoritmo de alocação empregado: `aon` (*All-or-Nothing*), `msa` (*Successive Averages Equilibrium*) ou `fw` (*Frank-Wolfe Equilibrium*). |
| `escopo` | Texto (`String`) | - | Classificação do escopo territorial: `rodoviario` (rodovia rural/interurbana com capacidade HCM) ou `urbano` (travessia urbana mantida na rede sem recálculo de capacidade). |

---

### Campos de Proveniência dos Parâmetros HCM (`src_*`)

Para atender ao princípio de transparência total dos dados (**Regra D7 — "Nada é assumido em silêncio"**), a camada de saída inclui 18 campos adicionais indicando a proveniência exata de cada parâmetro operacional e de capacidade utilizado no cálculo.

Os campos `src_*` podem assumir um dos quatro valores possíveis:

* **`oficial`**: O parâmetro foi lido diretamente de um atributo existente na camada de rodovias de entrada (via mapeamento de campo na UI, busca em candidatos padrão ou atributos oficiais traduzidos).
* **`complementar`**: O parâmetro foi obtido a partir de uma feição correspondente em uma **camada complementar** espacialmente casada por proximidade (Decisões D4 e D6).
* **`usuario`**: O parâmetro foi informado ou sobrescrito manualmente pelo usuário na interface do plugin (parâmetro fixado via *Fixar* ou valor digitado em *Valor onde não há dado*).
* **`padrao`**: O parâmetro não constava na camada de entrada nem no complemento, e o plugin aplicou o valor padrão por classe de rodovia ou do catálogo residual DNIT/HCM.

| Campo de Proveniência | Parâmetro Associado | Descrição |
|---|---|---|
| `src_tipo_segmento` | `tipo_segmento` | Proveniência da tipologia do trecho (`2_faixas`, `multipista`, `freeway`). |
| `src_lanes` | `lanes` | Proveniência do número de faixas por sentido. |
| `src_pavimentado` | `pavimentado` | Proveniência do indicador de pavimentação. |
| `src_urbano` | `urbano` | Proveniência da indicação de travessia urbana. |
| `src_largura_faixa` | `largura_faixa` | Proveniência da largura da faixa de rolamento (m). |
| `src_largura_acostamento` | `largura_acostamento` | Proveniência da largura do acostamento (m). |
| `src_terreno` | `terreno` | Proveniência do tipo de terreno (plano, ondulado, montanhoso). |
| `src_pct_veic_pesados` | `pct_veic_pesados` | Proveniência do percentual de veículos pesados (caminhões e ônibus). |
| `src_vel_livre` | `vel_livre` | Proveniência da velocidade de fluxo livre (km/h). |
| `src_phf` | `phf` | Proveniência do Fator de Hora de Pico (*Peak Hour Factor*). |
| `src_pct_no_passing` | `pct_no_passing` | Proveniência do percentual de trecho com proibição de ultrapassagem. |
| `src_access_density` | `access_density` | Proveniência da densidade de acessos por quilômetro (acessos/km). |
| `src_directional_split` | `directional_split` | Proveniência da distribuição direcional do tráfego (ex.: 50/50, 60/40). |
| `src_bpr_alpha` | `bpr_alpha` | Proveniência do parâmetro `alfa` da equação de impedância BPR. |
| `src_bpr_beta` | `bpr_beta` | Proveniência do parâmetro `beta` da equação de impedância BPR. |
| `src_capacidade` | `capacidade` | Proveniência da capacidade por sentido informada (`oficial`, `complementar`, `usuario` ou `padrao`). |
| `src_tempo_livre` | `tempo_livre` | Proveniência do tempo de fluxo livre informado (`oficial`, `complementar`, `usuario` ou `padrao`). |
| `src_mao_unica` | `mao_unica` | Proveniência da indicação de sentido único / mão única (`oficial`, `complementar`, `usuario` ou `padrao`). |

---

### Campos da alocação multiclasse

Quando a alocação usa a tabela *Classes de demanda*, a camada ganha, depois de `escopo`:

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `vol_<classe>` | Decimal (`Double`) | veíc/h | Volume da classe no arco, em veículos (uma coluna por classe; o nome é o do campo da classe em minúsculas, sem acentos e com `_`, ex.: `vol_matriz_p_i`). |
| `volume_ucp` | Decimal (`Double`) | UCP/h | Fluxo total em UCP, $\sum_c UCP_c \cdot vol_c$. |
| `pct_pesados_mod` | Decimal (`Double`) | % | $100 \cdot \sum vol_{pesados} / \sum vol$; vazio (`NULL`) se o volume total é 0. |

Nesse modo `volume` é o total em **veículos**, `vc = volume_ucp / capacidade` (capacidade em UCP/h no modo horário ou UCP/dia no modo diário) e `tempo_h`/`atraso_h` usam o BPR com `volume_ucp`. A tabela `<camada>_resumo` registra sempre `unidade_capacidade` (na coluna `texto`: `'hora'` no modo horário ou `'dia'` no modo diário) e traz as linhas extras de unidade e conversão — também gravadas em classe única sempre que há conversão de entrada ou capacidade diária — `unidade_matriz`, `periodo_h` (duração $N$ em horas, quando `veíc/período`), `fator_k` (quando a matriz é `veíc/dia` ou `veíc/período` **com capacidade em `veíc/h`**; **ausente**, assim como `fator_k_origem`, no modo diário `unidade_capacidade = 'dia'`), `fator_d` (divisão direcional $D$, quando matriz nos dois sentidos) e `fator_conversao` (fator combinado $f = K \cdot D$, ou apenas $D$ no modo diário), além de `classes` (`nome:ucp;…`) e da proveniência `ucp_origem`/`fator_k_origem` (`padrao` do preset ou `usuario`).

## 6. Simbologia e Estilo Graduado por v/c

As camadas de saída de alocação em rodovias (`alocacao_aon`, `alocacao_msa` e `alocacao_fw`) são configuradas automaticamente com um renderizador de simbologia graduada nativo do QGIS (`QgsGraduatedSymbolRenderer`) aplicado sobre o campo **`vc`**.

O estilo utiliza uma escala de cores intuitiva de 6 classes (de verde escuro a roxo) acompanhada pelo aumento na espessura das linhas:

| Nível de Serviço | Intervalo de `v/c` | Cor Hexadecimal | Espessura (mm) | Condição Operacional |
|:---:|:---:|:---:|:---:|---|
| **LOS A** | `v/c <= 0.35` | `#1a9641` | 0.6 mm | **Fluxo Livre:** Condição excelente, sem restrição de manobra. |
| **LOS B** | `0.35 < v/c <= 0.55` | `#a6d96a` | 0.8 mm | **Fluxo Estável:** Pequeno aumento de densidade, velocidades mantidas. |
| **LOS C** | `0.55 < v/c <= 0.75` | `#ffffbf` | 1.0 mm | **Fluxo Restrito:** Liberdade de manobra reduzida, velocidade influenciada pelo tráfego. |
| **LOS D** | `0.75 < v/c <= 0.90` | `#fdae61` | 1.2 mm | **Fluxo Próximo da Instabilidade:** Alta densidade, pequenas perturbações causam retenção. |
| **LOS E** | `0.90 < v/c <= 1.00` | `#d7191c` | 1.5 mm | **Capacidade Máxima:** Operação no limite operacional, fluxo altamente instável. |
| **LOS F** | `v/c > 1.00` | `#7b3294` | 2.0 mm | **Sobre-saturação:** Demanda excede a capacidade teórica; formação de filas e congestionamento. |

!!! warning "LOS como aproximação operacional"
    A atribuição do Nível de Serviço no campo `los` e na simbologia automática é uma **aproximação derivada do indicador `v/c`**. O procedimento oficial do HCM 6ª Edição define o LOS através de parâmetros de desempenho específicos: *Percent Time-Spent-Following (PTSF)* e *Average Travel Speed (ATS)* para rodovias de pista simples (Capítulo 15), ou densidade de veículos por quilômetro e por faixa para rodovias multifaixas e freeways (Capítulo 12).

---

## 7. Camada de Calibração com Contagens GEH (Aba 4 — calibracao_geh)

Gerada após executar o comando **Calibrar** (*Calibrate*) na aba Calibração do painel de rodovias, confrontando os fluxos alocados na malha rodoviária contra os dados de uma camada de postos de contagem observada (ex.: PNCT/DNIT).

* **Nome padrão da camada / tabela:** `calibracao_geh` (gravada no GeoPackage compartilhado de saída).
* **Tipo de Geometria:** Ponto (`Point`).
* **Módulos responsáveis:** `traffic/outputs.py` (`calibration_to_layer`), `traffic/counts.py` (`casar_postos`), `traffic/calibration.py` (`geh`, `faixa_geh`, `resumo`).

### Especificação dos Atributos da Camada

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `posto` | Texto (`String`) | - | Identificador do posto de contagem (herdado do campo mapeado na interface ou FID da feição). |
| `contagem` | Decimal (`Double`) | veíc | Volume de tráfego contado em campo (ex.: VMDa). |
| `modelado` | Decimal (`Double`) | veíc | Volume modelado consolidado no trecho mais próximo (soma dos dois sentidos, se houver) multiplicado pelo fator de escala (`volume × fator`). |
| `fator` | Decimal (`Double`) | adimensional | Multiplicador de escala aplicado para equalizar as unidades do modelo e das contagens (ex.: 10,0 para converter pico em VMDa com $K = 0,10$). |
| `dif` | Decimal (`Double`) | veíc | Diferença absoluta com sinal entre o volume modelado e o contado ($M - C$). |
| `dif_pct` | Decimal (`Double`) | % | Diferença percentual em relação à contagem ($100 \times (M - C) / C$). Nulo quando a contagem é zero. |
| `geh` | Decimal (`Double`) | adimensional | Estatística GEH calculada para o posto ($GEH = \sqrt{2(M - C)^2 / (M + C)}$). Nulo caso o posto fique sem trecho viário associado. |
| `faixa` | Texto (`String`) | - | Faixa normativa de calibração do posto: `A` ($GEH < 5$), `B` ($5 \le GEH < 10$), `C` ($10 \le GEH < 12$), `D` ($GEH \ge 12$) ou `sem_link` (posto situado além da distância máxima de casamento). |
| `link_id` | Texto (`String`) | - | Identificador do trecho rodoviário mais próximo com o qual o posto foi casado. Nulo quando `faixa = 'sem_link'`. |
| `dist_m` | Decimal (`Double`) | m | Distância euclidiana em metros entre o posto de contagem e o trecho viário casado. Nulo quando `faixa = 'sem_link'`. |

---

### Simbologia e Estilo Categorizado por Faixa de GEH

A camada de pontos `calibracao_geh` é configurada automaticamente com um renderizador categorizado nativo do QGIS (`QgsCategorizedSymbolRenderer`) aplicado sobre o campo **`faixa`**, permitindo identificação visual imediata dos pontos aderentes e dos pontos com divergência severa:

| Categoria | Faixa GEH | Cor Hexadecimal | Símbolo | Significado |
|:---:|:---:|:---:|:---:|---|
| **A** | `GEH < 5` | `#2ca02c` | Círculo verde (3,0 mm) | **Excelente calibração**: aderência ótima entre modelo e contagem. |
| **B** | `5 <= GEH < 10` | `#ffff33` | Círculo amarelo (3,0 mm) | **Aderência aceitável**: dentro da tolerância para macrossimulação. |
| **C** | `10 <= GEH < 12` | `#ff7f00` | Círculo laranja (3,0 mm) | **Divergência moderada**: alerta para checagem de parâmetros locais. |
| **D** | `GEH >= 12` | `#d7191c` | Círculo vermelho (3,0 mm) | **Divergência acentuada**: ponto prioritário para calibração. |
| **sem_link** | Sem link | `#808080` | Círculo cinza (3,0 mm) | **Sem trecho associado**: posto além da distância máxima configurada. |

---

## 8. Estimação da Matriz OD — ODME (Aba 4 — matriz_od_odme e alocacao_odme)

Geradas pelo botão **Estimar matriz OD (ODME)** (*Estimate OD matrix (ODME)*) na aba Calibração. Ver o [guia](../guias/alocacao-rodovias.md#estimacao-da-matriz-od-odme) e o [método](metodos.md#75-estimacao-da-matriz-od-por-contagens-odme). No modo multiclasse (contagens por classe) o botão grava também a tabela `matriz_od_odme_classes` e as camadas `calibracao_geh_odme_<campo>`; ver [guia](../guias/alocacao-rodovias.md#contagens-por-classe-odme-multiclasse) e [método](metodos.md#multiclasse).

### Tabela `matriz_od_odme`

* **Tipo de Geometria:** nenhuma (tabela, formato longo), gravada no GeoPackage de saída.
* **Linhas:** apenas os pares casados; linhas com id desconhecido ou demanda inválida ficam de fora e são contadas na mensagem.

| Campo | Tipo | Descrição |
|---|---|---|
| *Origem* | Copiado da camada de entrada | Coluna com o **mesmo nome** do campo Origem escolhido na aba Alocação. |
| *Destino* | Copiado da camada de entrada | Coluna com o **mesmo nome** do campo Destino escolhido na aba Alocação. |
| *Demanda* | Decimal (`Double`) | Coluna com o **mesmo nome** do campo Demanda escolhido na aba Alocação; demanda estimada, na mesma unidade da matriz de entrada. |

Por manter os nomes dos campos, a tabela pode ser selecionada diretamente como matriz OD na aba Alocação.

### Camada `alocacao_odme`

Alocação com a matriz estimada: mesma geometria (`LineString`), mesmos campos e mesmo estilo graduado por `vc` da [seção 5](#5-camada-de-alocacao-em-rodovias-reais-aba-4-aon-msa-fw). O campo `metodo` registra o método de alocação usado.

Em multiclasse, `alocacao_odme` tem os campos da [alocação multiclasse](#campos-da-alocacao-multiclasse): `vol_<classe>` (uma coluna por classe), `volume_ucp`, `pct_pesados_mod` e `volume` (total em veículos). Os volumes são de **hora de pico** (veíc/h), mesmo quando a matriz é veíc/dia. Ela é selecionada automaticamente no combo *Camada de alocação* da aba Calibração.

### Tabela `matriz_od_odme_classes`

* **Tipo de Geometria:** nenhuma (tabela), gravada no GeoPackage de saída. Mesmo formato de `matriz_od_classes`.
* **Linhas:** apenas os pares casados; linhas ignoradas são contadas na mensagem.

| Campo | Tipo | Descrição |
|---|---|---|
| `Origem` | Copiado da camada de entrada | Id da zona de origem. |
| `Destino` | Copiado da camada de entrada | Id da zona de destino. |
| `<classe>` (uma coluna por classe) | Decimal (`Double`) | Demanda estimada da classe, com o **mesmo nome** do campo da classe (por exemplo `Matriz_L`), na unidade da matriz de entrada (dividida por K se veíc/dia). |

Para reutilizar: na aba Alocação, selecione a tabela no combo de matriz OD, com Origem = `Origem` e Destino = `Destino`, mantenha as linhas da tabela de classes (mesmos nomes de campo) e clique em **Alocar**.

### Camadas `calibracao_geh_odme_<campo>`

Uma camada de pontos por linha da tabela *Contagens por classe*, com os **mesmos campos e o mesmo estilo GEH** da [seção 7](#7-camada-de-calibracao-com-contagens-geh-aba-4-calibracao_geh). `<campo>` é o *slug* do nome do campo de contagem: minúsculas, sem acentos, todo caractere fora de `[a-z0-9]` vira `_`, sem `_` repetido ou nas pontas, no máximo 30 caracteres; se ficar vazio, usa `contagem`; colisões ganham `_2`, `_3`. Exemplo: `calibracao_geh_odme_cont_pesados`.

* `contagem`: a contagem daquele campo.
* `modelado`: volume da observação após o ODME (soma das classes da linha nos arcos do posto, nos dois sentidos) × fator.
* Postos sem trecho aparecem com `faixa = 'sem_link'`, `geh` nulo e `modelado` 0.

---

## 9. Tabela de skims (Aba 4)

Gerada junto com a alocação quando a opção **Exportar skims (tempo e distância entre zonas)** (*Save skim matrix (time and distance)*) está marcada na aba **Alocação** (funciona tanto em classe única quanto em alocação multiclasse). Ver o [guia](../guias/alocacao-rodovias.md#matriz-de-skims-tempo-e-distancia-entre-zonas).

* **Nome padrão da tabela:** `<tabela>_skim`, onde `<tabela>` é o nome da camada de alocação gerada (ex.: `alocacao_bfw_skim`, `alocacao_aon_skim`, ou `alocacao_bfw_<cenario>_skim` quando há nome de cenário), gravada no GeoPackage compartilhado de saída e carregada no projeto QGIS.
* **Tipo de Geometria:** nenhuma (tabela, formato longo).
* **Módulos responsáveis:** `traffic/skims.py` (`custos_equilibrio`, `calcular_skims`) e `traffic/outputs.py` (`skims_to_layer`).
* **Linhas:** todos os pares ordenados origem–destino entre as $n$ zonas, **sem a diagonal** (`origem == destino` fica de fora), totalizando $n \cdot (n - 1)$ linhas.

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `origem` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de origem. É `Int` quando todos os ids são inteiros em 32 bits, `Integer64` quando algum inteiro excede 32 bits e `String` quando há ids em texto ou mistos. |
| `destino` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de destino (mesma tipagem de `origem`). |
| `tempo_h` | Decimal (`Double`) | h | Tempo total de viagem no caminho mínimo entre `origem` e `destino`, avaliado sobre os custos finais por arco. `NULL` quando o par é inalcançável. |
| `tempo_livre_h` | Decimal (`Double`) | h | Tempo em fluxo livre acumulado ao longo do mesmo caminho mínimo ($\sum t_0 / 60$). `NULL` quando o par é inalcançável. |
| `dist_km` | Decimal (`Double`) | km | Distância percorrida ao longo do mesmo caminho mínimo ($\sum \text{comprimento} / 1000$), **incluindo os conectores de centroide** na origem e no destino. `NULL` quando o par é inalcançável. |
| `alcancavel` | Inteiro (`Int`) | 0/1 | Indicador de alcançabilidade: `1` se existe caminho no grafo entre `origem` e `destino`; `0` se o par é inalcançável (rede desconexa ou zona sem conector). |

### Regras de cálculo

* **Pares inalcançáveis:** recebem `NULL` em `tempo_h`, `tempo_livre_h` e `dist_km`, e `alcancavel = 0`.
* **Diagonal ausente:** autopares (`origem == destino`) não são gravados na tabela.
* **Conectores incluídos na distância e nos tempos:** o caminho mínimo é calculado entre os nós virtuais dos centroides, de modo que `dist_km` (assim como `tempo_h` e `tempo_livre_h`) inclui a extensão dos conectores de saída e chegada.
* **Custos por arco:** nos métodos de equilíbrio (**MSA**, **FW**, **CFW** e **BFW**), `tempo_h` usa os custos da **função BPR avaliada nos fluxos finais** da alocação (fluxos totais em UCP no modo multiclasse), com os parâmetros $\alpha$ e $\beta$ resolvidos por arco; no **AoN** (*All-or-Nothing*), não há realimentação de capacidade e o custo é o **tempo em fluxo livre ($t_0$)**, portanto `tempo_h = tempo_livre_h`.
* **Hora de projeto com matriz em `veíc/dia` (fator $K$):** quando a matriz OD é informada em `veíc/dia (VMDa)`, a demanda é multiplicada pelo fator $K$ antes da alocação; os fluxos finais e os tempos congestionados (`tempo_h`) dos skims correspondem, portanto, à **hora de projeto (hora de pico)**.

---

## 10. Análise select link (Aba 4)

Gerada pelo botão **Análise select-link** (*Select link analysis*) na aba **Alocação** (funciona tanto em classe única quanto em alocação multiclasse). Ver o [guia](../guias/alocacao-rodovias.md#analise-select-link).

A execução grava três camadas no GeoPackage compartilhado de saída e as carrega no projeto QGIS, usando o prefixo `<base>` derivado do nome da *Camada de alocação* (padronizado em minúsculas, sem acentos, com `_` e até 50 caracteres; se ausente, `alocacao_<método>` ou `alocacao_<método>_<cenário>`), por exemplo `alocacao_bfw_sl`, `alocacao_bfw_sl_matriz` e `alocacao_bfw_sl_desejo`.

* **Módulos responsáveis:** `traffic/selectlink.py` (`analisar`), `traffic/outputs.py` (`select_link_to_layer`, `select_link_matrix_to_layer`, `desire_lines_to_layer`) e `ui_common.py` (`apply_desire_lines_style`).

### Camada `<base>_sl`

* **Tipo de Geometria:** Linha (`LineString`), no CRS métrico da alocação. Conectores de centroide são omitidos.
* **Feições:** todos os arcos rodoviários direcionados da malha alocada.

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `arc_id` | Texto (`String`) | - | Identificador único do arco direcionado no grafo (ex.: `('link101', 'fw')`). |
| `link_id` | Inteiro (`Integer64`) ou Texto (`String`) | - | Identificador do link original da malha rodoviária (`Integer64` quando todos os ids publicados são numéricos; `String` caso contrário). |
| `sentido` | Texto (`String`) | - | Sentido do arco: `fw` (mesma orientação da geometria) ou `bw` (inverso). |
| `comp_m` | Decimal (`Double`) | m | Comprimento real do trecho viário em metros. |
| `escopo` | Texto (`String`) | - | Classificação do escopo territorial: `rodoviario` ou `urbano`. |
| `volume_sl` | Decimal (`Double`) | veíc/h ou UCP/h | Volume no arco pertencente às viagens que atravessam ao menos um arco selecionado (`veíc/h` em classe única; `UCP/h` total em multiclasse; hora de projeto quando a matriz é `veíc/dia` com fator $K$). |
| `volume_total` | Decimal (`Double`) | veíc/h ou UCP/h | Volume total alocado no arco (`veíc/h` em classe única; `UCP/h` total em multiclasse). |
| `pct_sl` | Decimal (`Double`) | % | Participação percentual do fluxo select-link sobre o volume total do arco (`100 × volume_sl / volume_total`). `NULL` quando `volume_total <= 0`. |
| `selecionado` | Inteiro (`Int`) | 0/1 | Indicador de seleção: `1` se o arco faz parte do conjunto selecionado; `0` caso contrário. |
| `vol_sl_<classe>` *(multiclasse)* | Decimal (`Double`) | veíc/h | Presente apenas em alocação multiclasse: uma coluna por classe (na ordem da tabela *Classes de demanda*, com o mesmo *slug* de `vol_<classe>`, ex.: `vol_sl_matriz_l`, `vol_sl_matriz_p_i`) contendo o volume select-link da classe em veículos. |

### Tabela `<base>_sl_matriz`

* **Tipo de Geometria:** nenhuma (tabela, formato longo).
* **Linhas:** apenas os pares ordenados `(origem, destino)` com `demanda > 0` cujas viagens atravessam ao menos um arco selecionado, ordenados por `(origem, destino)`. Com múltiplos arcos selecionados (inclusive em série na mesma rota), cada viagem é contada no máximo uma vez por iteração (sem contagem dupla).

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `origem` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de origem (`Int` para inteiros em 32 bits, `Integer64` se algum inteiro excede 32 bits e `String` para ids em texto ou mistos). |
| `destino` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de destino (mesma tipagem de `origem`). |
| `demanda` | Decimal (`Double`) | veíc/h ou UCP/h | Parcela da demanda do par OD que atravessa ao menos um arco selecionado (`veíc/h` em classe única; `UCP/h` total em multiclasse; hora de projeto quando a matriz é `veíc/dia` com fator $K$). |

### Camada `<base>_sl_desejo`

* **Tipo de Geometria:** Linha (`LineString`), no CRS métrico da alocação — reta conectando o centroide da zona de origem ao centroide da zona de destino para cada par de `<base>_sl_matriz` (pares cuja origem ou destino não possuam centroide válido são omitidos).
* **Simbologia:** estilizada automaticamente com renderizador graduado por largura de traço (`QgsGraduatedSymbolRenderer`, `GraduatedSize`, de `0,2` a `3,0 mm`) em **5 classes** por Quebras Naturais (*Jenks*) sobre o campo `demanda` (quando a camada possui feições).

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `origem` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de origem (mesma tipagem de `<base>_sl_matriz`). |
| `destino` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de destino (mesma tipagem de `origem`). |
| `demanda` | Decimal (`Double`) | veíc/h ou UCP/h | Demanda select-link do par OD (mesmo valor e unidade de `<base>_sl_matriz`). |

---

## 11. Matriz OD do modelo gravitacional (Aba 4)

Gerada pelo botão **Rodar modelo gravitacional** (*Run gravity model*) na aba **Alocação** (somente classe única). Ver o [guia](../guias/alocacao-rodovias.md#modelo-de-demanda-gravitacional).

* **Nome da tabela:** `matriz_od_gravidade`, gravada no GeoPackage compartilhado de saída e carregada no projeto QGIS (uma nova execução sobrescreve a tabela).
* **Tipo de Geometria:** nenhuma (tabela, formato longo).
* **Módulos responsáveis:** `traffic/demand.py` (`calibrar`, `distribuir`, `realimentar`) e `traffic/outputs.py` (`gravity_matrix_to_layer`).
* **Linhas:** os pares ordenados origem–destino com demanda positiva (sem a diagonal).

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `origem` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de origem (mesma tipagem das demais tabelas OD). |
| `destino` | Inteiro (`Int` / `Integer64`) ou Texto (`String`) | - | Identificador da zona de destino. |
| `demanda` | Decimal (`Double`) | **a mesma da matriz de entrada** | Demanda distribuída do par. Não é convertida para hora de pico: se a entrada é `veíc/dia`, a saída é `veíc/dia`. |

Por seguir o formato longo, a tabela pode ser selecionada diretamente nos combos de *Matriz OD* das demais abas do plugin.

---

## 12. Malha urbana OSM e malha GMNS (Aba 4)

Camadas e arquivos do escopo urbano: a malha baixada do OSM (`malha_osm_*`), a malha e as regras importadas de uma pasta GMNS (`malha_gmns_*`, `regras_gmns_*`), as linhas novas do resumo da alocação e a pasta de exportação GMNS. No painel *Macrossimulação (Urbano)* todas levam o prefixo `urb_` (por exemplo, `urb_malha_osm_*`; ver [Tabelas de saída](../guias/alocacao-urbana.md#tabelas-de-saida-prefixo-urb_)). Passo a passo no [guia](../guias/alocacao-urbana.md#malha-urbana-osm-via-gisbr).

### Camada `malha_osm_<recorte>`

Gerada pelo botão **Baixar malha** com *Tipo de malha* = *Urbana OSM (Overpass)*. O sufixo é a UF (ou `centroides`) ou, nos recortes regionais, o tipo e o nome do recorte (ex.: `malha_osm_mg` ou `malha_osm_rm_<nome-do-recorte>`).

* **Tipo de Geometria:** Linha (`LineString`), em CRS métrico (UTM da região ou SIRGAS 2000 / Brazil Albers), no GeoPackage compartilhado de saída.
* **Módulos responsáveis:** `traffic/malha_osm.py` e `traffic/osm_urbano.py`.
* **Valores ausentes:** `lanes`, `vel_livre` e `mao_unica` ficam `NULL` quando o OSM não traz o dado; a cascata de parâmetros usa então o padrão da classe (`src_* = 'padrao'`). Valor presente entra como `oficial`.

| Campo | Tipo | Unidade | Descrição |
|---|---|---|---|
| `link_id` | Inteiro 64 bits (`Integer64`) | - | Identificador do trecho na malha. |
| `osm_way_id` | Inteiro 64 bits (`Integer64`) | - | Identificador do *way* do OSM de origem. |
| `fonte` | Texto (`String`) | - | Sempre `osm`. |
| `name` | Texto (`String`) | - | Nome da via (tag `name`). |
| `classe_funcional` | Texto (`String`) | - | Tag `highway` (`motorway` … `service`, com `*_link`). |
| `lanes` | Inteiro (`Integer`) | faixas | Faixas **por sentido** (de `lanes:forward`/`lanes:backward`, ou `lanes` dividido em mão dupla). |
| `vel_livre` | Decimal (`Real`) | km/h | De `maxspeed` (`mph` convertido); valor não numérico fica `NULL`. |
| `mao_unica` | Inteiro (`Integer`) | 0/1 | 1 se o trecho é de mão única no sentido da geometria (geometria invertida quando o OSM manda `oneway=-1`). |

A mensagem final do download e o log informam o recorte e a consolidação de interseções: nós e arcos **antes e depois**, os trechos **sem `lanes`** e **sem `maxspeed`**, e os tempos por fase.

### Camada `malha_gmns_<pasta>` e tabela `regras_gmns_<pasta>`

Gerados por **Importar GMNS…**; `<pasta>` é o nome da pasta GMNS (sem acentos nem espaços).

* **`malha_gmns_<pasta>`**: Linha (`LineString`), em CRS métrico (reprojetada de EPSG:4326, mesma regra da malha OSM). Campos: `link_id` (inteiro 64 bits ou texto, conforme o arquivo), `name`, `classe_funcional` (somente se `facility_type`/`link_type_name` traz uma classe OSM em texto), `lanes` (por sentido), `vel_livre` (km/h, de `free_speed`), `capacidade` (veíc/h **por sentido**, de `capacity × lanes`), `tempo_livre`, `mao_unica` (0/1) e `fonte` (sempre `gmns`). A proveniência `usuario` depende da propriedade de camada `desire_lines/origem=gmns`, que fica no projeto QGIS e **não** no GeoPackage.
* **`regras_gmns_<pasta>`** (só quando há `movement.csv`): tabela sem geometria com `de_link`, `para_link`, `proibido` (0/1) e `penalidade_s` (segundos; `NULL` quando proibido), no formato lido pelo campo de conversões da aba Alocação ([Métodos §12](metodos.md#12-conversoes-e-intersecoes)).

### Linhas novas na tabela `<tabela>_resumo`

A tabela de resumo da alocação (campos `chave`, `valor`, `texto`) ganhou duas linhas, gravadas quando a alocação é feita pelo painel:

| `chave` | `valor` | Descrição |
|---|---|---|
| `arcos_antes` | Decimal | Arcos da malha de alocação antes da contração de nós de grau 2. |
| `arcos_depois` | Decimal | Arcos depois da contração. Igual a `arcos_antes` quando a contração está desligada ou não se aplica (por exemplo, SUE). |

### Pasta de exportação GMNS

Gerada pela opção **Exportar GMNS** após a alocação: pasta `<nome do GeoPackage sem extensão>_gmns_<tabela>`, ao lado do GeoPackage de saída, com coordenadas em graus WGS84.

| Arquivo | Conteúdo |
|---|---|
| `node.csv` | `node_id`, `x_coord`, `y_coord`, `ctrl_type`. |
| `link.csv` | `link_id`, `name`, `from_node_id`, `to_node_id`, `directed`, `geometry` (WKT), `dir_flag`, `length`, `facility_type`, `link_type_name`, `free_speed`, `lanes`, `capacity` (veíc/h **por faixa**, convenção GMNS), `allowed_uses` e as colunas extras `escopo`, `t0` (min), `volume` e `vc`. |

Cada arco real vira um link direcionado. A exportação **inclui os pedaços de link criados pelas âncoras de centroides** (ids com sufixo `_p<k>`; o sentido reverso leva `_bw` no fim), omite conectores e arcos de movimento e **não exporta regras de conversão** (não há `movement.csv` na exportação do painel).
