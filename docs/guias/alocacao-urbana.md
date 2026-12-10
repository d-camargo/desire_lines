# Macrossimulação (Urbano)

O painel **Macrossimulação (Urbano)** ("Macro-simulation (Urban)") carrega a matriz OD sobre uma **malha urbana** — a do OpenStreetMap baixada via GisBR, ou uma pasta [GMNS](https://github.com/zephyr-data-specs/GMNS) — e aloca o tráfego em nível macroscópico de planejamento estratégico: capacidade e velocidade de fluxo livre padrão por **classe funcional urbana**, funções de atraso por arco, SUE logit de Dial e expansão seletiva de interseções com conversões. Devolve volume, relação volume/capacidade (`vc`) e nível de serviço aproximado por arco.

Ele é o painel-irmão de [Macrossimulação (Rodoviário)](alocacao-rodovias.md): os dois usam o mesmo código, o mesmo layout (campo *GeoPackage de saída* e as abas Rede, Capacidade, Alocação, Calibração e Cenários) e o **mesmo motor de cálculo**. Este guia descreve só o que é do painel urbano. O resto — cascata de parâmetros, métodos de alocação, skims, select link, modelo gravitacional, matrizes por classe, calibração GEH, ODME e comparação de cenários — funciona como descrito no [guia rodoviário](alocacao-rodovias.md), e as seções abaixo apontam para ele.

Para abrir o painel, use o **botão único da barra com seta de menu** (a seta abre o menu com *Macrossimulação (Urbano)*) ou o menu **Vetor ▸ Desire Lines ▸ Macrossimulação (Urbano)**. Os dois painéis de macrossimulação abrem e fecham de forma independente.

!!! warning "Escopo: macroscópico, em nível de planejamento estratégico"
    Para **redes urbanas** (malhas OSM ou municipais) em nível macroscópico de planejamento estratégico, o painel oferece capacidade e FFS padrão por **classe funcional urbana**, **funções de atraso por arco** (BPR, cônica de Spiess e Akçelik), **SUE logit de Dial** e **expansão seletiva de interseções** com proibições (incluindo importação de `type=restriction` do OSM), penalidades fixas e atraso dependente do fluxo opcional e macroscópico por aproximação (Akçelik) — veja [Escopo Operacional](../referencia/metodos.md#4-escopo-operacional-rodoviario-e-urbano). Continuam **fora de escopo**: HCM urbano operacional/analítico (caps. 16–22: programação semafórica, verde efetivo $g/C$, capacidade analítica por movimento e conflito com fluxo oposto, rotatórias e *weaving*), propagação de filas (*spillback*) e alocação dinâmica (DTA), transporte coletivo / divisão modal e microssimulação.

## O que muda em relação ao painel rodoviário

| Item | Painel urbano | Painel rodoviário |
|---|---|---|
| Malha | Sempre **OSM**: o campo *Tipo de malha* fica oculto e fixo em *Urbana OSM (Overpass)*, e a lista de fontes SNV/DER não aparece. Uma camada existente (ou importada de GMNS) também pode ser usada | Oficial SNV/DER; o tipo de malha é fixo em *oficial* |
| Controles da aba Alocação e da aba Rede | Todos, incluindo os exclusivos listados abaixo | Os exclusivos do urbano ficam **ocultos** |
| Linhas do catálogo de parâmetros | Inclui `classe_funcional`, `funcao_atraso`, `conica_alpha`, `akcelik_j` e `akcelik_t` | Essas cinco linhas não existem |
| Tabelas de saída | Prefixo **`urb_`** (ver [Tabelas de saída](#tabelas-de-saida-prefixo-urb_)) | Nomes sem prefixo |

Os controles exclusivos do urbano são: *Tipo de malha*, *Tabela de classes (CSV)*, *Conectores por zona*, *Classes proibidas para conector*, *Controle de interseção*, *Conversões proibidas/penalizadas*, *Restrições de conversão OSM*, *Atraso dependente do fluxo em interseções (aproximação Akçelik)*, *Contrair nós de grau 2*, *Importar GMNS…* e *Exportar GMNS*. No painel rodoviário eles ficam ocultos e **nunca são lidos**: mesmo que um campo escondido tenha valor, a rede montada não muda.

## Aba Rede

O grupo de download tem só a malha urbana OSM; o painel também aceita *Usar uma camada existente* (por exemplo, uma malha OSM já baixada ou a camada importada de GMNS), com o mesmo recorte pela extensão dos centroides e a mesma reprojeção automática para CRS métrico descritos no [guia rodoviário](alocacao-rodovias.md#aba-rede).

### Malha urbana OSM (via GisBR)

Para uma rede **urbana** (uma Região Metropolitana inteira, por exemplo), passo a passo:

1. No grupo de download, o tipo de malha já é *Urbana OSM (Overpass)* (o campo *Tipo de malha* fica oculto e fixo). A malha OSM **não se soma** à SNV/DER: o OSM já traz as rodovias, e somar as duas duplicaria vias.
2. Defina a *Área de download* como no [guia rodoviário](alocacao-rodovias.md#aba-rede) (extensão dos centroides, UF inteira ou recorte regional; os recortes regionais pedem a UF e a escolha da *Região*). A consulta ao Overpass é **uma por limite**.
3. Clique em **Baixar malha**. O botão só habilita se o GisBR instalado tiver os módulos OSM; com um GisBR antigo, a mensagem pede para atualizar o plugin. O download roda em segundo plano, e o payload do Overpass fica em cache local (`~/.cache/desire-lines/osm`, validade de 30 dias): repetir o mesmo recorte não consulta o Overpass de novo.
4. O plugin consolida as **interseções complexas** (nós de junção a até 20 m, como as quatro junções de um cruzamento entre duas pistas duplas, viram um nó) e grava a camada **`urb_malha_osm_<recorte>`** no GeoPackage de saída, em CRS métrico, selecionada em *Usar uma camada existente*. A mensagem final informa os trechos gravados, **nós e arcos antes e depois da consolidação** e quantas vias vêm **sem `lanes`** e **sem `maxspeed`**.
5. Siga para a aba Capacidade e a aba Alocação como com qualquer malha.

Os atributos vêm das tags do OSM: `highway` vira `classe_funcional`; `lanes`, por sentido; `maxspeed`, em km/h (`mph` é convertido; valores como `BR:urban` ficam vazios); `oneway`, em `mao_unica`. Atributo presente no OSM entra com proveniência `oficial`; atributo ausente cai no **padrão da classe** (proveniência `padrao`, tabela em [Métodos §13](../referencia/metodos.md#13-capacidade-por-classe-funcional-urbana)). Campos da camada: [Campos de saída](../referencia/campos-de-saida.md#12-malha-urbana-osm-e-malha-gmns-aba-4).

### Importar uma rede GMNS

O botão ***Importar GMNS…*** ("Import GMNS…"), na aba Rede, lê uma pasta no formato [GMNS](https://github.com/zephyr-data-specs/GMNS) (`node.csv` e `link.csv`, mais `movement.csv` opcional, como a saída do osm2gmns), grava a malha no GeoPackage de saída como **`urb_malha_gmns_<pasta>`** e a seleciona como camada de rodovias (campo de id `link_id`).

* As coordenadas precisam estar em **graus WGS84** (EPSG:4326); o plugin as **reprojeta** para um CRS métrico (UTM da zona ou SIRGAS 2000 / Brazil Albers, a mesma regra da malha OSM). Coordenadas fora da faixa de graus recusam a importação.
* A **capacidade GMNS é em veíc/h por faixa** (convenção do GMNS); o plugin multiplica pelas faixas. `free_speed` vira `vel_livre` (km/h) e `lanes` vira `lanes`.
* A classe funcional vem de `facility_type` ou `link_type_name` **em texto** (por exemplo, `primary`). Um `link_type` **numérico não é interpretado**: sem texto de classe, o link usa os padrões gerais.
* Links cujo `allowed_uses` **não inclui `auto`** são descartados e contados na mensagem final, assim como links sem geometria/nós e com id duplicado.
* `movement.csv` vira a tabela **`urb_regras_gmns_<pasta>`** (proibições e penalidades de conversão, [Métodos §12](../referencia/metodos.md#12-conversoes-e-intersecoes)), já selecionada no campo de conversões da aba Alocação.
* Os parâmetros lidos do arquivo têm proveniência **`usuario`**. Essa marca depende da propriedade de camada `desire_lines/origem=gmns`, que fica **no projeto QGIS e não no GeoPackage**: se você abrir apenas o `.gpkg` num projeto novo, a proveniência volta a `oficial`. Salve o projeto junto.

## Aba Capacidade

A tabela de parâmetros do painel urbano traz **14 parâmetros**: os 13 do painel rodoviário mais a **classe funcional** (`classe_funcional`, por exemplo `primary`, `secondary`, `residential`). Quando `classe_funcional` é reconhecida e `capacidade` não é informada (`0`), a capacidade padrão sai por $C_{\text{faixa}} \times \text{faixas}$ com `escopo='urbano'` (ver [Capacidade por classe funcional urbana](../referencia/metodos.md#13-capacidade-por-classe-funcional-urbana)). As quatro colunas da tabela, os campos de dados complementares e a cascata de resolução são os do [guia rodoviário](alocacao-rodovias.md#aba-capacidade).

### Tabela de classes (CSV)

O campo ***Tabela de classes (CSV)*** ("Class table (CSV)") aceita um arquivo opcional que **substitui os padrões por classe funcional urbana**. Colunas, nesta ordem de cabeçalho: `classe,lanes,vel_livre,cap_faixa` (separador vírgula ou ponto e vírgula; com ponto e vírgula, a vírgula decimal é aceita):

```csv
classe,lanes,vel_livre,cap_faixa
primary,3,50,1000
residential,,20,
```

* `classe` é uma das nove classes OSM (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `unclassified`, `residential`, `living_street`, `service`); `*_link` usa a linha da classe base.
* **Célula vazia mantém o padrão** daquele parâmetro (acima, `residential` só muda a velocidade para 20 km/h). Uma linha sem nenhum valor é erro.
* Classe desconhecida ou valor inválido interrompe a leitura com uma mensagem crítica que cita a **linha** do arquivo, e a execução não roda.
* O valor vindo da tabela entra com proveniência **`usuario`**. A precedência completa é a [cascata](alocacao-rodovias.md#precedencia-e-cascata-de-resolucao-decisoes-d4-e-d7): valor **fixado** no painel e atributo **presente na feição** (por exemplo, o `maxspeed` do OSM) vêm antes da tabela, e a tabela antes do padrão. A tabela vale para capacidade, alocação, ODME, *select link* e skims.

Os padrões atuais, com a fonte de cada número (a velocidade segue o **CTB, art. 61, § 1º, I**; a capacidade por faixa é o padrão do plugin, sem fonte nacional publicada), estão em [Métodos §13](../referencia/metodos.md#13-capacidade-por-classe-funcional-urbana).

## Aba Alocação

Os grupos e botões da aba Alocação (matriz, centroides, método, skims, *select link*, modelo gravitacional, classes de demanda) são os do [guia rodoviário](alocacao-rodovias.md#aba-alocacao). O painel urbano acrescenta os campos abaixo ao grupo *Alocação*:

| Campo | O que escolher |
|---|---|
| *Controle de interseção (pontos, campo controle)* ("Intersection control (points, field controle)") | Camada de pontos opcional com campo `controle` (`sem_controle`, `pare`, `rotatoria`, `semaforo`, `preferencial`) para expansão seletiva de nós; aceita colunas opcionais `cap_aprox` e `j_aprox` ([seção 12 de Métodos](../referencia/metodos.md#12-conversoes-e-intersecoes)) |
| *Conversões proibidas/penalizadas* ("Prohibited/penalized turns (de_link, para_link, penalidade_s)") | Tabela ou camada opcional de regras `de_link` → `para_link` com `penalidade_s` em segundos (vazia ⇒ proibido) ou `proibido` booleano ([seção 12 de Métodos](../referencia/metodos.md#12-conversoes-e-intersecoes)) |
| *Restrições de conversão OSM (.osm / Overpass .json)* ("OSM turn restrictions (.osm / Overpass .json)") | Arquivo opcional OSM XML (`.osm`/`.xml`) ou Overpass JSON (`.json`) com relações `type=restriction` de nó único (`from`/`via`/`to`), casadas geometricamente à malha; regras do usuário prevalecem ([seção 12.6 de Métodos](../referencia/metodos.md#126-importacao-de-restricoes-typerestriction-do-osm)) |
| *Atraso dependente do fluxo em interseções (aproximação Akçelik)* ("Flow-dependent intersection delay (Akçelik approach)") | Caixa opcional (desmarcada por padrão) que adiciona um arco de aproximação Akçelik por link de chegada em interseções controladas (`semaforo`, `pare`, `preferencial`, `rotatoria`), somado às penalidades fixas; sobrescrevível por `cap_aprox` e `j_aprox` ([seção 12.4 de Métodos](../referencia/metodos.md#124-atraso-dependente-do-fluxo-por-aproximacao-akcelik)) |
| *Conectores por zona* ("Connectors per zone") | Número *k* de pontos de ancoragem de cada centroide (padrão **1**, que reproduz o comportamento anterior). Com *k* > 1, a zona ancora nos *k* links elegíveis mais próximos e **a demanda se divide igualmente** entre os conectores; o total alocado se conserva. **A ODME exige 1 conector por zona**: com *k* > 1 o painel avisa e não executa |
| *Classes proibidas para conector* ("Classes forbidden for connector") | Lista de classes funcionais (separadas por vírgula, ponto e vírgula ou espaço; vazio por padrão) onde o centroide **não** pode ancorar. Para redes urbanas, recomenda-se `motorway,trunk,motorway_link,trunk_link`. Zona sem link elegível dentro do *Conector máximo* fica de fora da alocação, e o plugin diz quantas |
| *Contrair nós de grau 2* ("Contract degree-2 nodes") | Caixa **ligada por padrão**. Funde as cadeias de nós intermediários antes de alocar e devolve os fluxos aos arcos originais, sem mudar o resultado (exata por construção: só funde arcos de mesma capacidade com BPR ou cônica de mesmos parâmetros; Akçelik nunca contrai). **Vale só para a Alocação** (AoN, MSA, FW, CFW e BFW, classe única e multiclasse) e para o modelo gravitacional; **SUE, ODME, calibração, *select link* e skims rodam na malha original** |
| *Exportar GMNS* ("Export GMNS") | Caixa opcional (desmarcada por padrão). Após a alocação, grava a malha e o resultado como GMNS na pasta `<nome do GeoPackage>_gmns_<tabela>`, ao lado do GeoPackage de saída |

### Grupo Parâmetros de alocação (BPR, cônica, Akçelik, fluxo livre e topologia)

Abaixo do grupo *Alocação*, o grupo *Parâmetros de alocação (BPR, fluxo livre e topologia)* ("Assignment parameters (BPR, free flow and topology)") traz 10 linhas, nesta ordem: FFS (`vel_livre`), função de atraso (`funcao_atraso`: `bpr`, `conica` ou `akcelik`), alfa do BPR, beta do BPR, alfa da cônica (`conica_alpha`), $J$ de Akçelik (`akcelik_j`), período $T$ de Akçelik (`akcelik_t`), capacidade informada (`capacidade`), tempo de fluxo livre (`tempo_livre`) e mão única (`mao_unica`). As fórmulas e recomendações de cada função de atraso estão em [Funções de atraso (VDF)](../referencia/metodos.md#11-funcoes-de-atraso-vdf).

A tabela tem as mesmas quatro colunas (*Parâmetro*, *Valor onde não há dado*, *Fixar*, *Campo da camada*) e a mesma cascata de resolução da aba Capacidade — ver a [tabela de quatro colunas](alocacao-rodovias.md#aba-capacidade) e a [cascata](alocacao-rodovias.md#precedencia-e-cascata-de-resolucao-decisoes-d4-e-d7) do guia rodoviário. O FFS é espelhado com a aba Capacidade: é o mesmo valor, e alterar valor, *Fixar* ou campo da camada em uma aba altera na outra.

### Escala urbana: conectores, contração e exportação GMNS

Em redes urbanas, três controles da aba Alocação merecem atenção:

* **Conectores.** Em malha OSM, um centroide pode cair ao lado de uma via expressa que não oferece acesso naquele ponto. Preencha *Classes proibidas para conector* com `motorway,trunk,motorway_link,trunk_link` e, se uma zona grande fica mal representada por um único ponto, aumente *Conectores por zona*. A divisão é igual entre os conectores (sem pesos), e a ODME exige voltar a 1.
* **Contração.** Ligada por padrão, ela é o que torna a alocação viável em malhas com centenas de milhares de arcos, porque a maior parte dos nós OSM tem grau 2. Ela não muda o fluxo por arco. O resumo `<tabela>_resumo` registra `arcos_antes` e `arcos_depois`. Com **SUE**, a contração é ignorada (aviso no log).
* **Exportar GMNS.** Grava `node.csv` e `link.csv` (com as colunas extras `volume`, `vc`, `escopo` e `t0`) em `<nome do GeoPackage>_gmns_<tabela>`, em graus WGS84. A exportação **inclui os pedaços de link criados pelas âncoras de centroides** (ids com sufixo `_p<k>`) e **não exporta as regras de conversão**. A capacidade sai **por faixa**, como pede o GMNS. Em [Campos de saída](../referencia/campos-de-saida.md#12-malha-urbana-osm-e-malha-gmns-aba-4) estão as colunas.

Tempos de execução em malha metropolitana: ver [Métodos §5](../referencia/metodos.md#5-envelope-de-desempenho-decisao-d4); calibração GEH urbana: ver [Métodos §7](../referencia/metodos.md#7-calibracao-da-macrossimulacao-pelo-geh).

## Tabelas de saída (prefixo `urb_`)

Todas as tabelas e camadas que o painel urbano grava no *GeoPackage de saída* levam o prefixo **`urb_`**; o painel rodoviário mantém os nomes sem prefixo. Assim, resultados urbanos e rodoviários convivem no mesmo `.gpkg` sem se sobrescrever. Nomes derivados de uma tabela já prefixada herdam o prefixo, e ele nunca é aplicado duas vezes.

| Tabela no painel urbano | Gerada por |
|---|---|
| `urb_malha_osm_<recorte>` | Botão **Baixar malha** (campos em [Campos de saída](../referencia/campos-de-saida.md#12-malha-urbana-osm-e-malha-gmns-aba-4)) |
| `urb_malha_gmns_<pasta>` e `urb_regras_gmns_<pasta>` | Botão **Importar GMNS…** |
| `urb_capacidade_hcm` | Botão **Calcular capacidade** |
| `urb_alocacao_<método>` ou `urb_alocacao_<método>_<cenário>` | Botão **Alocar**; com `_resumo`, `_movimentos` e `_skim` derivados (por exemplo, `urb_alocacao_bfw_resumo`) |
| `urb_alocacao_<...>_sl`, `_sl_matriz` e `_sl_desejo` | Botão **Análise select-link** (a base é o nome da camada de alocação, já prefixado) |
| `urb_matriz_od_gravidade` | Botão **Rodar modelo gravitacional** |
| `urb_matriz_od_classes` | Botão **Importar matrizes por classe (XLSX/CSV)…** |
| `urb_calibracao_geh` (classe única) ou `urb_calibracao_geh_<campo>` (multiclasse, uma por linha) | Botão **Calibrar** |
| `urb_alocacao_odme`, `urb_matriz_od_odme`, `urb_matriz_od_odme_classes` e `urb_calibracao_geh_odme_<campo>` | Botão **Estimar matriz OD (ODME)** |
| `urb_comparacao_<base>_x_<proposto>` (cortada em 60 caracteres) | Aba **Cenários** |

A pasta da exportação GMNS segue a tabela de alocação: `<nome do GeoPackage>_gmns_<tabela>`, com a tabela já prefixada.

## Aplicação: Região Metropolitana de Belo Horizonte

A calibração GEH da alocação de autos da RMBH sobre a malha OSM, com as medidas de contagem, casamento posto-arco e demanda, está em [Métodos §7.7](../referencia/metodos.md#77-aplicacao-urbana-rmbh). É um exercício de aplicação, **não** uma calibração bem-sucedida: os critérios do DNIT não são atendidos. Os tempos de execução em malha metropolitana estão em [Métodos §5](../referencia/metodos.md#5-envelope-de-desempenho-decisao-d4).

**Próximo passo:** [Macrossimulação (Rodoviário)](alocacao-rodovias.md) para a calibração, o ODME e a comparação de cenários, que valem para os dois painéis.
