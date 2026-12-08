# Macrossimulação (Rodoviário)

O painel **Macrossimulação (Rodoviário)** carrega a matriz OD sobre a **malha rodoviária
real** (SNV/DER), calcula a **capacidade de cada trecho pelo procedimento do
HCM 6ª edição** e devolve volume, relação volume/capacidade (`vc`) e nível de
serviço por arco. É o resultado que a rede sintética da aba
[AoN (Delaunay)](aon-delaunay.md) não consegue dar — lá não há capacidade.

Para abrir o painel, use o **botão único da barra com seta de menu** (o clique abre o diálogo principal; a seta, o menu com *Desire Lines* e *Macrossimulação (Rodoviário)* ["Highway Assignment"]) ou acesse o menu **Vetor ▸ Desire Lines ▸ Macrossimulação (Rodoviário)**.
O painel ancora no lado direito da janela do QGIS e pode permanecer aberto
enquanto você navega no mapa ou edita camadas.

Logo acima das abas, o campo **GeoPackage de saída** ("Output GeoPackage") define o
arquivo `.gpkg` compartilhado onde todas as camadas geradas são gravadas (por padrão
`~/output.gpkg`). Abaixo dele, o painel é dividido em quatro abas operacionais:
**Rede** ("Network"), **Capacidade** ("Capacity"), **Alocação** ("Assignment") e
**Calibração** ("Calibration").

!!! warning "Escopo: rodovias (HCM) e redes urbanas (macroscópico)"
    Em rodovias rurais e interurbanas (arcos sem `classe_funcional` urbana), a
    capacidade vem do **HCM 6ª edição** (**cap. 15** pista simples e **cap. 12**
    pista dupla / multifaixa / freeway). Para **redes urbanas** (como malhas OSM
    ou municipais) em nível macroscópico de planejamento estratégico, o painel
    oferece capacidade e FFS padrão por **classe funcional urbana**, **funções
    de atraso por arco** (BPR, cônica de Spiess e Akçelik), **SUE logit de Dial**
    e **expansão seletiva de interseções** com proibições (incluindo importação
    de `type=restriction` do OSM), penalidades fixas e atraso dependente do
    fluxo opcional e macroscópico por aproximação (Akçelik) — veja
    [Escopo Operacional](../referencia/metodos.md#4-escopo-operacional-rodoviario-e-urbano).
    Continuam **fora de escopo**: HCM urbano operacional/analítico (caps. 16–22:
    programação semafórica, verde efetivo $g/C$, capacidade analítica por
    movimento e conflito com fluxo oposto, rotatórias e *weaving*), propagação
    de filas (*spillback*) e
    alocação dinâmica (DTA), transporte coletivo / divisão modal e
    microssimulação. A malha urbana pode vir do OSM (download via GisBR) ou
    de uma pasta GMNS — ver [Malha urbana OSM](#malha-urbana-osm-via-gisbr) e
    [Importar uma rede GMNS](#importar-uma-rede-gmns). Travessias urbanas em malhas rodoviárias sem
    `classe_funcional` nem `capacidade` informada continuam marcadas com
    `escopo='urbano'` e contadas no aviso final.

## Aba Rede

A aba **Rede** ("Network") define a malha viária de trabalho utilizada tanto para o
cálculo de capacidade quanto para a alocação de tráfego.

O grupo *Rede* ("Network") tem duas opções, mutuamente exclusivas:

| Opção | O que preencher | Quando usar |
|---|---|---|
| *Usar uma camada existente* ("Use an existing layer") | *Camada de rodovias* ("Highway layer") e, opcionalmente, *Campo de id do link (opcional)* ("Link id field (optional)") | Você já tem a malha carregada no projeto (arquivo local, recorte próprio) |
| *Baixar via GisBR (malha oficial SNV/DER)* ("Download via GisBR (official SNV/DER network)") | *Estado (UF)* ("State (UF)") (sigla de **2 letras**), *Área de download* ("Download area"), se regional, *Região* ("Region"), e botão *Baixar malha* ("Download network") | Quer a malha oficial baixada na hora; as execuções usam a camada baixada |

O *Campo de id do link (opcional)* é opcional: serve para o campo `link_id` da saída
apontar de volta para o identificador da sua base. Sem ele, o plugin gera um
id próprio.

!!! warning "O download depende do plugin GisBR"
    A opção de download só habilita se o plugin
    [GisBR](https://github.com/d-camargo/gisbr) estiver instalado — sem ele, o
    aviso no topo do painel fica visível e o plugin volta sozinho para *Usar uma
    camada existente*. O resto do painel **funciona normalmente** com camada
    própria; só o download é bloqueado.

O combo *Área de download* ("Download area") define a abrangência territorial da malha a ser baixada e recortada, com seis opções disponíveis:

1. **Extensão dos centroides (+ raio)** ("Centroid extent (+ radius)"): a área de estudo é a envoltória retangular dos centroides carregados acrescida do raio configurado em *Conector máximo (m)* ("Max connector (m)"). É a opção padrão e recomendada para focar o grafo apenas nos arredores da demanda.
2. **UF inteira** ("Whole state"): faz o download da malha completa do estado informado em *Estado (UF)* ("State (UF)").
3. **Região Metropolitana** ("Metropolitan area"): recorta a malha pela extensão da Região Metropolitana selecionada.
4. **Microrregião** ("Micro-region"): recorta a malha pela extensão da microrregião geográfica (IBGE) selecionada.
5. **Mesorregião** ("Meso-region"): recorta a malha pela extensão da mesorregião geográfica (IBGE) selecionada.
6. **Macrorregião de saúde** ("Health macro-region"): recorta a malha pela extensão da macrorregião de saúde selecionada.

As quatro opções regionais (*Região Metropolitana*, *Microrregião*, *Mesorregião* e *Macrorregião de saúde*) exigem o preenchimento da *UF* (2 letras), que faz o plugin carregar dinamicamente as regiões disponíveis daquele estado, e a escolha obrigatória de um item no combo *Região* ("Region"). Enquanto uma região válida não for selecionada, o botão de download permanece desabilitado.

O download é acionado pelo botão **Baixar malha** ("Download network"). Ao informar o *Estado (UF)*, o plugin preenche a lista **Fontes** ("Sources") com todas as bases rodoviárias oficiais disponíveis para aquela UF no catálogo do GisBR — a malha federal do DNIT (SNV) e as bases estaduais cadastradas (DERs) —, todas marcadas por padrão. O usuário pode desmarcar qualquer fonte antes de iniciar o download. Caso o download de qualquer uma das fontes marcadas falhe (por exemplo, por indisponibilidade de servidor), o processo é **interrompido imediatamente** com mensagem de erro nomeando a fonte que falhou, evitando gravar malhas incompletas.

O download roda em **segundo plano**: o progresso e o cancelamento são acompanhados pelo **gerenciador de tarefas do QGIS** (canto inferior), e o QGIS continua perfeitamente usável durante todo o processo.

Quanto ao recorte da malha:

- No modo **UF inteira** e nos recortes regionais (*Região Metropolitana*, *Microrregião*, *Mesorregião* e *Macrorregião de saúde*), a malha é cortada pelo **limite oficial** (IBGE, via GisBR), com folga de 500 m na divisa.
- No modo **Extensão dos centroides (+ raio)**, o recorte segue o retângulo dos centroides acrescido da distância máxima (*Conector máximo (m)*).

Quando mais de uma fonte está marcada, o plugin realiza a **junção geométrica com precedência**:

- **Precedência DNIT → estaduais**: a malha federal do DNIT é a referência principal e entra integralmente; as malhas estaduais subsequentes contribuem apenas com os trechos que não duplicam vias já presentes.
- **Tratamento de sobreposição**: trechos estaduais sobrepostos à malha de referência ao longo de **≥ 100 m dentro de uma faixa de 20 m** de tolerância são aparados (subtraídos). Toques curtos em entroncamentos (< 100 m) são preservados para manter a integridade das conexões, e fragmentos residuais com menos de 50 m são descartados. Trechos planejados de qualquer fonte são eliminados previamente.
- **Costura topológica (30 m)**: pontas soltas a **até 30 m** de outra via são conectadas por *snap* na ponta mais próxima (nó-nó) ou projetadas ortogonalmente dividindo a via atingida em uma junção em "T". Cruzamentos em níveis diferentes (como viadutos e passagens em desnível) sem pontas soltas próximas **não** são conectados, preservando a ausência de conversão real.

Cada feição da malha resultante recebe os atributos de rastreabilidade **`fonte`** (identificador da base de origem, como `dnit_snv` ou `der_mg_rodovias`) e **`ajuste`** (vazio para inalterada, `'aparada'` para cortes de sobreposição, `'costurada'` para conexões de pontas, ou `'aparada+costurada'`). Os demais campos das fontes são unificados. A malha final é gravada no GeoPackage de saída como a camada **`malha_gisbr_<uf>`** (por exemplo, `malha_gisbr_mg`), carregada diretamente no projeto QGIS e selecionada automaticamente em *Usar uma camada existente*, pronta para o cálculo de capacidade e a alocação. A mensagem final na barra de mensagens separa os trechos **removidos por duplicidade**, **aparados** e **costurados** (com relatório detalhado por fonte no Registro de Mensagens).

Quando utilizada a opção *Usar uma camada existente*, a área de estudo também é recortada pela extensão dos centroides (com buffer de conector), limitando o tamanho da rede e acelerando a montagem do grafo. Se o recorte falhar, o plugin exibe um aviso e segue com a malha inteira.

!!! note "Reprojeção automática para CRS métrico"
    Camadas em CRS geográfico (graus) — tanto no download via GisBR quanto em camada existente — são reprojetadas sozinhas para um CRS métrico (UTM da região, ou SIRGAS 2000 / Brazil Albers se a área cobrir mais de uma zona). A camada de saída sai nesse CRS, e o aviso *Malha rodoviária reprojetada…* (*Highway network reprojected…*) aparece na barra de mensagens (*message bar*).

### Malha urbana OSM (via GisBR)

Para uma rede **urbana** (uma Região Metropolitana inteira, por exemplo), o grupo de download tem o seletor ***Tipo de malha*** ("Network type"), com duas opções: *Rodoviária oficial (SNV/DER)* ("Official highway (SNV/DER)"), o comportamento descrito acima, e *Urbana OSM (Overpass)* ("Urban OSM (Overpass)"). Passo a passo:

1. Em *Baixar via GisBR*, escolha ***Urbana OSM (Overpass)*** em *Tipo de malha*. A lista **Fontes** fica desabilitada: a malha OSM **não se soma** à SNV/DER (o OSM já traz as rodovias, e somar as duas duplicaria vias).
2. Defina a *Área de download* exatamente como no caso oficial (extensão dos centroides, UF inteira ou recorte regional; os recortes regionais pedem a UF e a escolha da *Região*). A consulta ao Overpass é **uma por limite**.
3. Clique em **Baixar malha**. O botão só habilita se o GisBR instalado tiver os módulos OSM; com um GisBR antigo, a mensagem pede para atualizar o plugin. O download roda em segundo plano, e o payload do Overpass fica em cache local (`~/.cache/desire-lines/osm`, validade de 30 dias): repetir o mesmo recorte não consulta o Overpass de novo.
4. O plugin consolida as **interseções complexas** (nós de junção a até 20 m, como as quatro junções de um cruzamento entre duas pistas duplas, viram um nó) e grava a camada **`malha_osm_<recorte>`** no GeoPackage de saída, em CRS métrico, selecionada em *Usar uma camada existente*. A mensagem final informa os trechos gravados, **nós e arcos antes e depois da consolidação** e quantas vias vêm **sem `lanes`** e **sem `maxspeed`**.
5. Siga para a aba Capacidade e a aba Alocação como com qualquer malha.

Os atributos vêm das tags do OSM: `highway` vira `classe_funcional`; `lanes`, por sentido; `maxspeed`, em km/h (`mph` é convertido; valores como `BR:urban` ficam vazios); `oneway`, em `mao_unica`. Atributo presente no OSM entra com proveniência `oficial`; atributo ausente cai no **padrão da classe** (proveniência `padrao`, tabela em [Métodos §13](../referencia/metodos.md#13-capacidade-por-classe-funcional-urbana)). Campos da camada: [Campos de saída](../referencia/campos-de-saida.md#12-malha-urbana-osm-e-malha-gmns-aba-4).

### Importar uma rede GMNS

O botão ***Importar GMNS…*** ("Import GMNS…"), na aba Rede, lê uma pasta no formato [GMNS](https://github.com/zephyr-data-specs/GMNS) (`node.csv` e `link.csv`, mais `movement.csv` opcional, como a saída do osm2gmns), grava a malha no GeoPackage de saída como **`malha_gmns_<pasta>`** e a seleciona como camada de rodovias (campo de id `link_id`).

* As coordenadas precisam estar em **graus WGS84** (EPSG:4326); o plugin as **reprojeta** para um CRS métrico (UTM da zona ou SIRGAS 2000 / Brazil Albers, a mesma regra da malha OSM). Coordenadas fora da faixa de graus recusam a importação.
* A **capacidade GMNS é em veíc/h por faixa** (convenção do GMNS); o plugin multiplica pelas faixas. `free_speed` vira `vel_livre` (km/h) e `lanes` vira `lanes`.
* A classe funcional vem de `facility_type` ou `link_type_name` **em texto** (por exemplo, `primary`). Um `link_type` **numérico não é interpretado**: sem texto de classe, o link usa os padrões gerais.
* Links cujo `allowed_uses` **não inclui `auto`** são descartados e contados na mensagem final, assim como links sem geometria/nós e com id duplicado.
* `movement.csv` vira a tabela **`regras_gmns_<pasta>`** (proibições e penalidades de conversão, [Métodos §12](../referencia/metodos.md#12-conversoes-e-intersecoes)), já selecionada no campo de conversões da aba Alocação.
* Os parâmetros lidos do arquivo têm proveniência **`usuario`**. Essa marca depende da propriedade de camada `desire_lines/origem=gmns`, que fica **no projeto QGIS e não no GeoPackage**: se você abrir apenas o `.gpkg` num projeto novo, a proveniência volta a `oficial`. Salve o projeto junto.

## Aba Capacidade

A aba **Capacidade** ("Capacity") reúne as configurações operacionais e geométricas para o cálculo de capacidade HCM e parâmetros da rede viária.

O grupo *Parâmetros HCM (padrão, ou sobrescrever globalmente / por campo)* ("HCM parameters (default, or override globally / by field)") traz a tabela com 14 parâmetros operacionais (tipo de segmento, classe funcional urbana OSM, faixas, pavimentado, trecho urbano, terreno, % de veículos pesados, FFS, PHF, largura de faixa e acostamento, ultrapassagem proibida, densidade de acessos e divisão direcional). Quando `classe_funcional` (ex.: `primary`, `secondary`, `residential`) é reconhecida e `capacidade` não é informada (`0`), a capacidade padrão sai por $C_{\text{faixa}} \times \text{faixas}$ com `escopo='urbano'` (ver [Capacidade por classe funcional urbana](../referencia/metodos.md#13-capacidade-por-classe-funcional-urbana)). A função de atraso (`funcao_atraso` e parâmetros da BPR, cônica e Akçelik), capacidade informada, tempo livre e mão única ficam na aba **Alocação**, no grupo [Parâmetros de alocação](#grupo-parametros-de-alocacao-bpr-fluxo-livre-e-topologia). O FFS aparece nas duas abas: é o **mesmo valor** da aba Alocação (editar um atualiza o outro), pois alimenta tanto a capacidade-base do HCM quanto o tempo de fluxo livre.

Cada linha da tabela é composta por quatro colunas:

| Coluna | Descrição |
|---|---|
| **Parâmetro** ("Parameter") | Nome do parâmetro operacional ou geométrico do HCM. |
| **Valor onde não há dado** ("Value where there is no data") | Valor utilizado caso a feição na malha e a camada complementar não tragam informação (etapa 6 da cascata). Se modificado pelo usuário em relação ao catálogo, é registrado como proveniência **`usuario`**. |
| **Fixar** ("Fix") | Caixa de seleção (`QCheckBox`) que, quando marcada (sem campo mapeado), força o valor digitado sobre toda a rede viária (etapa 1 da cascata). O valor prevalece sobre atributos da camada e complementos, sendo registrado com proveniência **`usuario`**. |
| **Campo da camada** ("Layer field") | *Combobox* que permite mapear diretamente qualquer coluna da camada viária ao parâmetro (etapa 2 da cascata). Valores lidos com sucesso recebem proveniência **`oficial`**. |

Quando você utiliza a opção *Baixar via GisBR (malha oficial SNV/DER)* na aba Rede, a malha viária baixada (`malha_gisbr_<uf>`) já chega padronizada no esquema de 35 colunas no vocabulário técnico do HCM: as 21 colunas de dados mais as 14 colunas de proveniência `src_<p>`, que marcam se cada campo do HCM veio da fonte (`oficial`) ou de um valor padrão (`padrao`) — nenhum campo do HCM vem `NULL`. Dessa forma, o plugin reconhece e lê automaticamente os dados oficiais diretamente da camada sem que você precise mapear nenhum campo manualmente.

### Grupo Dados complementares (opcional)

Localizado logo abaixo da tabela de parâmetros, o grupo **Dados complementares (opcional)** ("Complementary data (optional)") permite enriquecer a malha viária com dados de fontes secundárias (Decisões D4 e D6):

* **Camada complementar** ("Complementary layer"): *Combobox* que aceita qualquer camada vetorial adicional carregada no projeto QGIS (linhas como eixos do OSM ou `osm_links_rm<id>`, pontos como postos de contagem contendo % de veículos pesados, ou polígonos como áreas urbanizadas do IBGE). Deixe vazio caso deseje trabalhar apenas com os dados da rede viária.
* **Distância máxima** ("Max. distance"): Raio de busca em metros (padrão **30 m**). O plugin avalia o ponto médio geométrico de cada link rodoviário e busca a feição complementar mais próxima dentro do raio configurado (medido no CRS métrico da malha).

Os atributos da feição complementar encontrada passam por tradução automática (`oficiais.traduz`) e busca por candidatos padrão, e os parâmetros absorvidos recebem a proveniência **`complementar`** (etapa 5 da cascata).

### Precedência e Cascata de Resolução (Decisões D4 e D7)

A resolução dos parâmetros ocorre em duas passadas através de uma cascata rigorosa de 8 etapas implementada em `params.resolve()`. A primeira etapa que fornecer um valor válido vence:

| Precedência | Origem | Registrada como |
|---|---|---|
| 1º | Parâmetro fixado na UI marcando a opção **Fixar** (sem campo mapeado) | `usuario` |
| 2º | Coluna da camada selecionada na coluna **Campo da camada** | `oficial` |
| 3º | Tradução automática de atributos de fontes oficiais conhecidas (`oficiais.traduz`) | `oficial` |
| 4º | Colunas com nomes candidatos padrão presentes na feição (incluindo o esquema da malha padronizada) | `oficial` |
| 5º | Feição mais próxima da **Camada complementar** a até a distância máxima configurada | `complementar` |
| 6º | Valor digitado na coluna **Valor onde não há dado** | `usuario` |
| 7º | Padrão por classe de rodovia (`PADRAO_POR_CLASSE`: pista dupla, simples ou não pavimentada) | `padrao` |
| 8º | Padrão de fábrica do catálogo do plugin (`PARAMS`) | `padrao` |

!!! note "A proveniência vai para a camada de saída"
    Cada arco carrega um campo `src_<parâmetro>` com `oficial`, `complementar`, `usuario` ou
    `padrao`, e a mensagem final resume quantos (arco, parâmetro) vieram de
    cada origem. É o que separa "capacidade calculada com o dado da base" de
    "capacidade calculada com o padrão de fábrica" — ver
    [Parâmetros HCM](../referencia/parametros-hcm.md).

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
* O valor vindo da tabela entra com proveniência **`usuario`**. A precedência completa é a [cascata](#precedencia-e-cascata-de-resolucao-decisoes-d4-e-d7): valor **fixado** no painel e atributo **presente na feição** (por exemplo, o `maxspeed` do OSM) vêm antes da tabela, e a tabela antes do padrão. A tabela vale para capacidade, alocação, ODME, *select link* e skims.

Os padrões atuais, com a fonte de cada número (a velocidade segue o **CTB, art. 61, § 1º, I**; a capacidade por faixa é o padrão do plugin, sem fonte nacional publicada), estão em [Métodos §13](../referencia/metodos.md#13-capacidade-por-classe-funcional-urbana).

### Botão Calcular capacidade

O botão **Calcular capacidade** ("Compute capacity"), localizado no rodapé da aba, roda **só** a parte HCM:
monta os arcos a partir da malha, resolve os parâmetros operacionais e publica a camada
**`capacidade_hcm`**, com `volume = 0` no GeoPackage de saída compartilhado. Serve para conferir a capacidade e a
proveniência **antes** de gastar tempo com a alocação — e não exige matriz nem
centroides, só a rede. Arcos cuja capacidade sai **zero ou inválida** são descartados. O botão também lê a capacidade informada e a mão única do grupo *Parâmetros de alocação* da aba **Alocação**.

## Aba Alocação

A aba **Alocação** ("Assignment") configura a demanda e executa a alocação de tráfego sobre a malha rodoviária.

O grupo *Alocação* ("Assignment") pede a matriz e os centroides:

| Campo | O que escolher |
|---|---|
| *Matriz OD* ("OD matrix") | Camada da matriz — o combo lista camadas **sem geometria** |
| *Origem* ("Origin") / *Destino* ("Destination") | Colunas de id de zona na matriz |
| *Demanda (veíc/h)* ("Demand (veh/h)") | Coluna numérica de demanda — aqui a unidade importa: a capacidade HCM é em **veículos por hora por sentido** |
| *Centroides* ("Centroids") | Camada de centroides |
| *ID de Tráfego* ("Traffic id") | Campo dos centroides com o mesmo id usado em Origem/Destino |
| *Conector máximo (m)* ("Max connector (m)") | Distância máxima aceita entre um centroide e a malha rodoviária (`max_dist_m`, padrão 5000 m) |
| *Velocidade do conector (km/h)* ("Connector speed (km/h)") | Velocidade do conector (padrão **999 km/h**) |
| *Capacidade do conector (veic/h)* ("Connector capacity (veh/h)") | Capacidade do conector (padrão **999999 veic/h**) |
| *Controle de interseção (pontos, campo controle)* ("Intersection control (points, field controle)") | Camada de pontos opcional com campo `controle` (`sem_controle`, `pare`, `rotatoria`, `semaforo`, `preferencial`) para expansão seletiva de nós; aceita colunas opcionais `cap_aprox` e `j_aprox` ([seção 12 de Métodos](../referencia/metodos.md#12-conversoes-e-intersecoes)) |
| *Conversões proibidas/penalizadas* ("Prohibited/penalized turns (de_link, para_link, penalidade_s)") | Tabela ou camada opcional de regras `de_link` → `para_link` com `penalidade_s` em segundos (vazia ⇒ proibido) ou `proibido` booleano ([seção 12 de Métodos](../referencia/metodos.md#12-conversoes-e-intersecoes)) |
| *Restrições de conversão OSM (.osm / Overpass .json)* ("OSM turn restrictions (.osm / Overpass .json)") | Arquivo opcional OSM XML (`.osm`/`.xml`) ou Overpass JSON (`.json`) com relações `type=restriction` de nó único (`from`/`via`/`to`), casadas geometricamente à malha; regras do usuário prevalecem ([seção 12.6 de Métodos](../referencia/metodos.md#126-importacao-de-restricoes-typerestriction-do-osm)) |
| *Atraso dependente do fluxo em interseções (aproximação Akçelik)* ("Flow-dependent intersection delay (Akçelik approach)") | Caixa opcional (desmarcada por padrão) que adiciona um arco de aproximação Akçelik por link de chegada em interseções controladas (`semaforo`, `pare`, `preferencial`, `rotatoria`), somado às penalidades fixas; sobrescrevível por `cap_aprox` e `j_aprox` ([seção 12.4 de Métodos](../referencia/metodos.md#124-atraso-dependente-do-fluxo-por-aproximacao-akcelik)) |
| *Exportar skims (tempo e distância entre zonas)* ("Save skim matrix (time and distance)") | Caixa opcional (desmarcada por padrão) para gravar a tabela `<tabela>_skim` com tempos e distância zona × zona |
| *Conectores por zona* ("Connectors per zone") | Número *k* de pontos de ancoragem de cada centroide (padrão **1**, que reproduz o comportamento anterior). Com *k* > 1, a zona ancora nos *k* links elegíveis mais próximos e **a demanda se divide igualmente** entre os conectores; o total alocado se conserva. **A ODME exige 1 conector por zona**: com *k* > 1 o painel avisa e não executa |
| *Classes proibidas para conector* ("Classes forbidden for connector") | Lista de classes funcionais (separadas por vírgula, ponto e vírgula ou espaço; vazio por padrão) onde o centroide **não** pode ancorar. Para redes urbanas, recomenda-se `motorway,trunk,motorway_link,trunk_link`. Zona sem link elegível dentro do *Conector máximo* fica de fora da alocação, e o plugin diz quantas |
| *Contrair nós de grau 2* ("Contract degree-2 nodes") | Caixa **ligada por padrão**. Funde as cadeias de nós intermediários antes de alocar e devolve os fluxos aos arcos originais, sem mudar o resultado (exata por construção: só funde arcos de mesma capacidade com BPR ou cônica de mesmos parâmetros; Akçelik nunca contrai). **Vale só para a Alocação** (AoN, MSA, FW, CFW e BFW, classe única e multiclasse) e para o modelo gravitacional; **SUE, ODME, calibração, *select link* e skims rodam na malha original** |
| *Exportar GMNS* ("Export GMNS") | Caixa opcional (desmarcada por padrão). Após a alocação, grava a malha e o resultado como GMNS na pasta `<nome do GeoPackage>_gmns_<tabela>`, ao lado do GeoPackage de saída |

Cada centroide é ligado à malha por um **conector** de ida e volta (os conectores ligam o centroide à malha para o cálculo, mas **não aparecem** na camada de saída), com
capacidade alta e custo desprezível — ele existe só para injetar a demanda na
rede, não representa via nenhuma. A velocidade e a capacidade do conector são configuráveis (padrões 999 km/h e 999999 veic/h; antes eram constantes fixas de 200 km/h e 99999 veic/h), para que o conector não pese no custo da rota nem congestione. A âncora é o ponto mais próximo **do link** (o link é
dividido ali). Centroide cuja distância à malha está além do
*Conector máximo (m)* fica **fora** da alocação, e o plugin diz quantos.

### Grupo Parâmetros de alocação (BPR, fluxo livre e topologia)

Abaixo do grupo *Alocação*, o grupo *Parâmetros de alocação (BPR, fluxo livre e topologia)* ("Assignment parameters (BPR, free flow and topology)") traz 10 linhas, nesta ordem: FFS (`vel_livre`), função de atraso (`funcao_atraso`: `bpr`, `conica` ou `akcelik`), alfa do BPR, beta do BPR, alfa da cônica (`conica_alpha`), $J$ de Akçelik (`akcelik_j`), período $T$ de Akçelik (`akcelik_t`), capacidade informada (`capacidade`), tempo de fluxo livre (`tempo_livre`) e mão única (`mao_unica`). As fórmulas e recomendações de cada função de atraso estão em [Funções de atraso (VDF)](../referencia/metodos.md#11-funcoes-de-atraso-vdf).

A tabela tem as mesmas quatro colunas (*Parâmetro*, *Valor onde não há dado*, *Fixar*, *Campo da camada*) e a mesma cascata de resolução da aba Capacidade — ver a [tabela de quatro colunas](#aba-capacidade) e a [cascata](#precedencia-e-cascata-de-resolucao-decisoes-d4-e-d7) acima. O FFS é espelhado com a aba Capacidade: é o mesmo valor, e alterar valor, *Fixar* ou campo da camada em uma aba altera na outra.

!!! note "Calcular capacidade também lê este grupo"
    O botão **Calcular capacidade** (aba Capacidade) lê a capacidade informada e a mão única das linhas deste grupo.

### Parâmetros Especiais de Rede e a Sentinela `0`

Três parâmetros deste grupo (`capacidade`, `tempo_livre` e `mao_unica`) permitem incorporar diretamente atributos conhecidos de malhas já calibradas (como redes municipais ou benchmarks tipo Sioux Falls):

* **Capacidade por sentido (0 = HCM)** (`capacidade`): Capacidade por sentido em veíc/h. A sentinela **`0`** indica cálculo automático pelo procedimento do HCM 6ª edição (Cap. 15 pista simples ou Cap. 12 pista dupla/freeway). Qualquer valor **`> 0`** substitui a capacidade do HCM.
* **Tempo de fluxo livre (0 = comprimento ÷ FFS)** (`tempo_livre`): Tempo em fluxo livre em minutos. A sentinela **`0`** calcula o tempo com base no comprimento geométrico e na velocidade livre (`comprimento ÷ vel_livre`). Qualquer valor **`> 0`** substitui o tempo calculado.
* **Mão única (sentido da geometria)** (`mao_unica`): Booleano. Se verdadeiro (`True`, `1`, `'sim'`, `'yes'`), gera apenas o arco no sentido da geometria (`fw`), omitindo o reverso (`bw`). Se falso (`False`), gera os dois arcos direcionados (`fw` e `bw`).

### Método: AoN, Equilíbrio MSA, Frank-Wolfe (FW, CFW, BFW) ou SUE (Dial)

O campo *Método* ("Method") define o algoritmo de carregamento (todos os métodos iterativos avaliam o tempo pela função de atraso configurada por arco — BPR no padrão, além de cônica e Akçelik):

| Método | Como carrega | Quando usar |
|---|---|---|
| *Tudo-ou-Nada (sem restrição de capacidade)* ("All-or-Nothing (no capacity restraint)") | Uma passada pelo caminho de menor tempo a **fluxo livre**; todo o fluxo do par vai por esse caminho | Diagnóstico de sobrecarga: onde a demanda excede a capacidade se ninguém desviar |
| *Equilíbrio MSA + BPR* ("Equilibrium MSA + BPR") | Iterativo: o tempo de cada arco cresce com o carregamento (VDF do arco; **BPR** padrão) e a demanda se redistribui pela **média de sucessivas** (passo rígido $1/k$) | Estimativa de equilíbrio para estudos didáticos ou comparativo com métodos clássicos |
| *Equilíbrio Frank-Wolfe + BPR* ("Equilibrium Frank-Wolfe + BPR") | Iterativo com passo ótimo: a cada iteração avalia a função de Beckmann e calcula o tamanho de passo ótimo $\lambda$ por **busca linear por bisseção** | Equilíbrio do Usuário de Wardrop com rápida convergência; era o padrão até a introdução do BFW |
| *Equilíbrio Frank-Wolfe conjugado (CFW) + BPR* ("Equilibrium conjugate Frank-Wolfe (CFW) + BPR") | Como o Frank-Wolfe, mas a direção de descida combina a direção atual com a anterior (direção conjugada), mantendo a busca linear por bisseção | Gaps rigorosos com menos iterações que o Frank-Wolfe (ver [Convergência de FW, CFW e BFW](../referencia/metodos.md#convergencia-de-fw-cfw-e-bfw-benchmark)) |
| *Equilíbrio Frank-Wolfe biconjugado (BFW) + BPR* ("Equilibrium biconjugate Frank-Wolfe (BFW) + BPR") | Combina a direção atual com as **duas** anteriores (biconjugada), com a mesma busca linear | Gaps rigorosos com o menor número de iterações medido em Sioux Falls (99 a gap 1e-4, contra 1093 do Frank-Wolfe) |
| *SUE (logit, Dial)* | Carregamento probabilístico logit de Dial fechado por MSA ($1/k$), controlado pelo parâmetro de dispersão **$\theta$ (`1/min`)** (padrão `1,0`) e parada por gap relativo de fluxo ([seção 1.5 de Métodos](../referencia/metodos.md#15-equilibrio-estocastico-do-usuario-sue-logit-de-dial)) | Malhas densas (ex.: urbanas) quando se deseja repartir fluxo entre rotas eficientes de custo próximo; somente classe única (sem multiclasse, ODME nem *select-link*) |

*Iterações* ("Iterations", padrão **500**, configurável até 5000) e *Tolerância do gap* ("Gap tolerance", padrão **0,0001**, mínimo 0,000001) valem para os métodos iterativos (**Frank-Wolfe**, **CFW**, **BFW**, **MSA** e **SUE**) — com Tudo-ou-Nada selecionado, ambos os campos ficam desabilitados; o campo **$\theta$ (1/min)** só habilita quando *SUE (logit, Dial)* está selecionado. O algoritmo encerra quando o gap atinge a tolerância configurada ou quando se esgota o número de iterações; a mensagem final na barra de mensagens informa o gap alcançado e o número de iterações executadas.

!!! warning "Aviso de gap-alvo não atingido"
    Se o algoritmo termina por esgotar as iterações com o gap final acima da tolerância, a mensagem final sai como **aviso** (e não como sucesso) com o texto *"gap target not reached: final gap … > … after … iteration(s) — increase the iterations"* (em português, *"gap-alvo não atingido: …"*). O resultado foi publicado, mas não convergiu até a tolerância pedida: aumente as *Iterações* ou relaxe a *Tolerância do gap*.

O método selecionado por padrão é o **Equilíbrio Frank-Wolfe biconjugado (BFW) + BPR**, com **500 iterações** e gap-alvo **0,0001**: em Sioux Falls ele chega a gap 1e-4 em 99 iterações, contra 1093 do Frank-Wolfe e mais de 5000 do MSA.

!!! note "Mudança de padrão"
    O padrão do painel passou de Frank-Wolfe / 100 iterações / gap 0,001 para **BFW / 500 iterações / gap 1e-4**. O motivo: diferenças entre cenários menores que o erro de convergência não são conclusivas, e um gap de 0,001 deixa esse erro grande demais para comparar cenários.

!!! warning "Sob AoN, vc > 1 não é equilíbrio — é sobrecarga"
    No AoN a capacidade **nunca** volta para o custo, então nada impede que um
    arco receba mais viagens do que comporta. O gap sai como "n/a" de
    propósito. Um `vc` acima de 1 ali diz *"a demanda excede a capacidade neste
    trecho"*, não *"este é o carregamento de equilíbrio"*.

### Escala urbana: conectores, contração e exportação GMNS

Em redes urbanas, três controles da aba Alocação importam mais do que nas rodoviárias:

* **Conectores.** Em malha OSM, um centroide pode cair ao lado de uma via expressa que não oferece acesso naquele ponto. Preencha *Classes proibidas para conector* com `motorway,trunk,motorway_link,trunk_link` e, se uma zona grande fica mal representada por um único ponto, aumente *Conectores por zona*. A divisão é igual entre os conectores (sem pesos), e a ODME exige voltar a 1.
* **Contração.** Ligada por padrão, ela é o que torna a alocação viável em malhas com centenas de milhares de arcos, porque a maior parte dos nós OSM tem grau 2. Ela não muda o fluxo por arco. O resumo `<tabela>_resumo` registra `arcos_antes` e `arcos_depois`. Com **SUE**, a contração é ignorada (aviso no log).
* **Exportar GMNS.** Grava `node.csv` e `link.csv` (com as colunas extras `volume`, `vc`, `escopo` e `t0`) em `<nome do GeoPackage>_gmns_<tabela>`, em graus WGS84. A exportação **inclui os pedaços de link criados pelas âncoras de centroides** (ids com sufixo `_p<k>`) e **não exporta as regras de conversão**. A capacidade sai **por faixa**, como pede o GMNS. Em [Campos de saída](../referencia/campos-de-saida.md#12-malha-urbana-osm-e-malha-gmns-aba-4) estão as colunas.

Tempos de execução em malha metropolitana: ver [Métodos §5](../referencia/metodos.md#5-envelope-de-desempenho-decisao-d4); calibração GEH urbana: ver [Métodos §7](../referencia/metodos.md#7-calibracao-da-macrossimulacao-pelo-geh).

### Botão Alocar

O botão **Alocar** ("Assign"), no rodapé da aba, executa o processo completo de construção do grafo, leitura da matriz OD e alocação de tráfego, publicando a camada **`alocacao_bfw`**, **`alocacao_cfw`**, **`alocacao_fw`**, **`alocacao_msa`**, **`alocacao_sue`** ou **`alocacao_aon`** (conforme o método escolhido) no GeoPackage compartilhado — além da camada de pontos **`<tabela>_movimentos`** quando há interseções expandidas.

Ao concluir com sucesso, o plugin preenche e seleciona automaticamente a camada recém-publicada no campo *Camada de alocação* da **Aba Calibração**.

### Matriz de skims (tempo e distância entre zonas)

A opção **Exportar skims (tempo e distância entre zonas)** ("Save skim matrix (time and distance)"), na aba **Alocação** (desmarcada por padrão), calcula a matriz de impedâncias zona × zona ao final da alocação (tanto em classe única quanto em multiclasse) e grava a tabela sem geometria **`<tabela>_skim`** no GeoPackage de saída (por exemplo, `alocacao_bfw_skim`, ou `alocacao_bfw_base_skim` quando há nome de cenário), carregando-a no projeto QGIS.

Cada linha corresponde a um par ordenado (`origem`, `destino`), sem a diagonal (`origem == destino`), contendo o tempo congestionado (`tempo_h`), o tempo em fluxo livre (`tempo_livre_h`), a distância (`dist_km`, incluindo os conectores de centroide) e o indicador `alcancavel` (`1` ou `0`, com `NULL` nas métricas dos pares inalcançáveis). Nos métodos de equilíbrio os custos usam a função BPR aplicada aos fluxos finais (na hora de projeto quando a matriz é `veíc/dia` com fator $K$); no AoN usam o tempo em fluxo livre ($t_0$). A mensagem final informa o nome da tabela, o total de pares e quantos ficaram inalcançáveis. Especificação completa dos campos em [Tabela de skims](../referencia/campos-de-saida.md#9-tabela-de-skims-aba-4).

!!! warning "Tamanho da tabela: $n \cdot (n - 1)$ linhas"
    Para $n$ zonas conectadas, a tabela de skims gera exatamente **$n \cdot (n - 1)$ linhas** (crescimento quadrático): 100 zonas produzem 9.900 linhas; 500 zonas, 249.500 linhas; já um zoneamento nacional como a PNT (~5.576 zonas) ultrapassa **31 milhões de linhas**, com impacto relevante em tempo de execução, memória e tamanho do GeoPackage. Por isso a opção vem desmarcada por padrão — habilite-a apenas quando precisar das matrizes de tempo e distância.

**Como reler a tabela como Matriz OD.** Como `<tabela>_skim` é uma tabela sem geometria em formato longo com as colunas `origem`, `destino` e as métricas numéricas (`tempo_h`, `tempo_livre_h`, `dist_km`), ela aparece diretamente nos combos de **Matriz** / **Matriz OD** das demais abas do plugin — por exemplo, para visualizar tempos ou distâncias em [Linhas de desejo](linhas-de-desejo.md), fazer uma leitura rápida em [AoN (Delaunay)](aon-delaunay.md) ou reutilizá-la na própria aba **Alocação**:

1. Selecione **`<tabela>_skim`** no combo *Matriz* / *Matriz OD*.
2. Escolha **`origem`** em *Origem* ("Origin") e **`destino`** em *Destino* ("Destination") — os ids são gravados como inteiro quando numéricos, compatíveis com as abas que exigem campos inteiros.
3. Escolha a métrica desejada (**`tempo_h`**, **`tempo_livre_h`** ou **`dist_km`**) como campo de valor/demanda.

Pares inalcançáveis trazem `NULL` nas três métricas (`alcancavel = 0`): ao reler a tabela na aba **Alocação**, essas linhas são ignoradas automaticamente e contadas na mensagem final; para visualização em *Linhas de Desejo* ou consultas no QGIS, filtre por `alcancavel = 1` (e, com muitas zonas, por uma origem específica).

### Análise select link

O botão **Análise select-link** ("Select link analysis"), ao lado de **Alocar** na aba **Alocação**, decompõe o tráfego que passa por um ou mais arcos (ou postos de contagem) selecionados: mostra de quais pares origem–destino vêm essas viagens e por quais outros trechos da rede elas circulam. O botão fica habilitado quando as entradas da aba Alocação estão prontas **e** há uma camada selecionada em *Camada de alocação* (aba Calibração, preenchida automaticamente após clicar em *Alocar*).

**Como selecionar arcos ou postos**

Antes de clicar em **Análise select-link**, selecione ao menos uma feição usando a ferramenta de seleção do QGIS em uma das duas camadas:

1. **Arcos da camada de alocação** (*Camada de alocação*, ex.: `alocacao_bfw`): selecione um ou mais arcos dirigidos. Como cada sentido (`fw` e `bw`) é uma feição separada, marcar apenas `fw` isola um sentido; marcar ambos inclui os dois sentidos.
2. **Postos de contagem** (*Postos de contagem*, aba Calibração): selecione um ou mais pontos. O plugin casa cada posto selecionado com a malha pela mesma regra da calibração (usando a *Distância máxima de casamento* da aba Calibração), selecionando todos os arcos do trecho mais próximo (os dois sentidos em pista bidirecional, ou o sentido único em mão única).

Se houver feições selecionadas nas duas camadas ao mesmo tempo, o plugin usa os **postos** quando a camada de postos é a **camada ativa** no QGIS; caso contrário, usa os **arcos** da camada de alocação (e, se nenhum arco estiver selecionado, cai para os postos). Quando vários arcos ou postos são selecionados — mesmo em série ao longo da mesma rota —, a análise calcula a **união** das viagens cujo caminho passa por **ao menos um** arco selecionado, contando cada viagem no máximo uma vez por iteração (**sem contagem dupla**).

**O que sai**

A análise roda com as configurações atuais da aba Alocação (método, iterações, tolerância do gap, classe única ou multiclasse, unidade e fator $K$) e grava três camadas no GeoPackage compartilhado de saída, carregando-as no projeto QGIS — onde `<base>` é o nome padronizado da *Camada de alocação* (ex.: `alocacao_bfw` ou `alocacao_bfw_base`):

* **`<base>_sl`** (linhas, sem conectores de centroide): todos os arcos da malha com o volume select-link (`volume_sl`), o volume total alocado (`volume_total`), a participação percentual (`pct_sl`) e o indicador `selecionado` (`1`/`0`). Em modo multiclasse, inclui também `vol_sl_<classe>` em veículos por classe (enquanto `volume_sl` e `volume_total` saem em UCP/h).
* **`<base>_sl_matriz`** (tabela sem geometria, formato longo): submatriz OD (`origem`, `destino`, `demanda`) contendo apenas os pares com `demanda > 0` que atravessam ao menos um arco selecionado. Por seguir o formato longo, pode ser selecionada diretamente nos combos de Matriz OD das demais abas do plugin.
* **`<base>_sl_desejo`** (linhas retas entre centroides): linhas de desejo dos pares de `<base>_sl_matriz`, já estilizadas automaticamente por largura de traço graduada em 5 classes (Quebras Naturais / Jenks) sobre `demanda`.

A mensagem final informa o método, o número de arcos selecionados, o número de pares OD, a demanda total selecionada (`veíc` em classe única; `UCP` em multiclasse; hora de projeto com matriz `veíc/dia` e fator $K$) e os nomes das três camadas gravadas. Especificação completa dos campos em [Análise select link](../referencia/campos-de-saida.md#10-analise-select-link-aba-4).

!!! warning "Aproximação nos métodos de equilíbrio (proporções das iterações, não rota única)"
    No equilíbrio de Wardrop (**MSA**, **FW**, **CFW** e **BFW**), os **volumes totais por arco** são únicos, mas a decomposição em **rotas individuais** em geral **não é única** quando existem caminhos paralelos com o mesmo custo de equilíbrio. A análise select-link recompõe exatamente as cargas Tudo-ou-Nada registradas ao longo das iterações com os pesos do algoritmo (para um arco isolado, a soma da submatriz bate com o volume total do arco e `pct_sl = 100%`), refletindo as **proporções produzidas pela combinação das iterações** — não uma rota única de equilíbrio. Além disso, **com gap alto**, o resultado reflete o **estado não convergido** da alocação: garanta convergência adequada (por exemplo, o padrão BFW / 500 iterações / gap `0,0001`) antes de interpretar as participações. No método **AoN** (*All-or-Nothing*) há um único caminho mínimo em fluxo livre por par OD, então cada par entra inteiro ou não entra.

### Modelo de demanda gravitacional

O grupo **Modelo de demanda (gravitacional)** ("Demand model (gravity)"), na aba **Alocação** logo abaixo do grupo *Classes de demanda*, projeta uma nova matriz OD para cenários futuros: calibra uma função de impedância sobre a matriz observada, redistribui a demanda com balanceamento de dupla restrição e, se pedido, realimenta a alocação. Funciona somente em **classe única** — com linhas na tabela de classes o botão fica desabilitado e a execução recusa com aviso. A teoria está em [Modelo de demanda gravitacional](../referencia/metodos.md#10-modelo-de-demanda-gravitacional).

| Campo | O que escolher |
|---|---|
| *Função de impedância* ("Impedance function") | Exponencial, Potência ou Gama |
| *Expoente de forma a* ("Shape exponent a") | Só habilitado em Gama (padrão 1,0); somente o $\beta$ é calibrado |
| *Campo de produção* ("Production field") / *Campo de atração* ("Attraction field") | Campos numéricos da camada de **centroides**, na unidade da matriz OD. Opcionais: vazios, usam as margens da matriz observada (reprodução do ano-base) |
| *Realimentação com a alocação* ("Feedback with assignment") | Repete distribuição e alocação (MSA sobre as matrizes) até convergir |
| *Iterações máximas* / *Tolerância* | Parâmetros do laço de realimentação (padrão 10 e 0,01); só habilitados com a realimentação marcada |

O botão **Rodar modelo gravitacional** ("Run gravity model") fica habilitado quando as entradas da aba Alocação estão prontas e não há classes. Ao clicar, o plugin:

1. aloca a matriz observada (com o fator $K \cdot D$ da unidade escolhida, se houver) e calcula o skim de tempo congestionado, com o método da aba;
2. calibra o $\beta$ pelo tempo médio de viagem da matriz observada;
3. lê produções e atrações dos campos (ou usa as margens observadas) e distribui com Furness;
4. se a realimentação estiver marcada, repete distribuição e alocação até convergir (a alocação de cada iteração usa o mesmo método e o mesmo fator);
5. grava a tabela sem geometria **`matriz_od_gravidade`** (`origem`, `destino`, `demanda`) no GeoPackage de saída e a carrega no projeto.

A tabela volta **na mesma unidade da matriz de entrada** (por exemplo, `veíc/dia`), mesmo quando a alocação usa a hora de pico; como é uma tabela longa, ela aparece nos combos de *Matriz OD* e pode ser relida e alocada na própria aba. Especificação em [Matriz OD do modelo gravitacional](../referencia/campos-de-saida.md#11-matriz-od-do-modelo-gravitacional-aba-4).

A mensagem final informa a função, o $\beta$, os tempos médios de viagem observado e modelado (em minutos), as iterações de Furness, as iterações e a convergência da realimentação (se marcada), o aviso de **atrações escaladas** ao total das produções e as **zonas sem par** alcançável. Ela é um **aviso** quando a calibração, o Furness ou a realimentação não convergem; caso contrário, é de sucesso. Um campo de produção/atração com valor vazio, não numérico ou negativo é erro explícito, não zero em silêncio.

## Matrizes por classe (ex.: PNT)

A alocação pode tratar **várias classes de veículos** ao mesmo tempo (leves e pesados, por exemplo), cada uma com sua demanda e sua **UCP** (unidade de carro de passeio). O caso de uso é a **PNT** — Pesquisa Nacional de Tráfego —, cujas matrizes vêm em três classes: `Matriz_L` (leves), `Matriz_P_I` e `Matriz_P_II` (pesados), em **veículos por dia (VMDa)**.

Fluxo de trabalho:

1. **Tabela de demanda.** A camada/tabela da *Matriz OD* precisa estar no **formato longo**: uma linha por par origem-destino, com as colunas *Origem*, *Destino* e **uma coluna numérica por classe**. Se você tem as matrizes **largas** (zona × zona, uma por classe), use o botão **Importar matrizes por classe (XLSX/CSV)…** ([veja abaixo](#importar-as-matrizes-por-classe-formato-do-arquivo-da-pnt)).
2. **Grupo *Classes de demanda*** ("Demand classes"). A tabela vazia significa **classe única** (o campo *Demanda* do grupo *Alocação* continua valendo). Com **uma ou mais linhas** a alocação é multiclasse e o campo *Demanda* fica desabilitado. Cada linha tem *Campo* ("Field": a coluna da classe), *UCP* ("PCE": obrigatória, maior que zero) e *Pesado* ("Heavy": define o cálculo de `pct_pesados_mod`). Use **Adicionar classe** e **Remover classe** para editar a tabela.
3. **Botão *Preset PNT*** ("PNT preset"). Cria as três linhas (`Matriz_L`, `Matriz_P_I`, `Matriz_P_II`), casa cada *Campo* pelo nome da coluna (fica vazio se a coluna não existe), preenche as UCP **1, 2 e 2**, marca *Pesado* em P_I e P_II, ajusta a unidade para *veíc/dia (VMDa)* e o fator **K = 0,10**. Tudo pode ser editado depois.
4. **Unidade e fator K.** *Unidade da matriz* ("Matrix unit") tem três opções: *veíc/h (hora de pico)* (padrão, sem conversão temporal), *veíc/dia (VMDa)* e *veíc/período (N horas)* ("veh/period (N hours)"). Com *veíc/dia* o **Fator de hora de pico K** ("Peak-hour factor K", `0 < K ≤ 1`) é obrigatório; com *veíc/período (N horas)* são obrigatórios tanto o **Período (N horas)** ("Period (N hours)", `N > 0`) quanto o fator **K**. Além disso, a caixa opcional **Matriz nos dois sentidos (aplicar divisão direcional D)** ("Two-way matrix (apply directional split D)") exige a **Divisão direcional D** ("Directional factor D", `0,5 ≤ D ≤ 1`) quando marcada. Em todos esses campos, `0` significa "não informado" e bloqueia a execução com um aviso. O fator combinado de conversão é $f = K \cdot D$ (com $K = 1$ em *veíc/h* e $D = 1$ sem a caixa de dois sentidos), e **toda a demanda (classe única ou todas as classes) é multiplicada por $f$** antes de alocar. Para comparar os fluxos modelados com contagens na unidade da matriz, a aba Calibração oferece o botão **Usar 1/f da unidade da matriz** ("Use 1/f from matrix unit"), que preenche o *Fator modelo → contagem* com $1/f$ apenas sob clique explícito do usuário.
5. **Alocar.** Antes de rodar, o plugin avisa (e não roda) se alguma UCP está vazia ou ≤ 0, se algum *Campo* está vazio ou repetido, ou se falta `K`, `N` ou `D`; o aviso nomeia o campo ou a linha. A mensagem final lista as classes e UCP, a unidade e os fatores ($N$, $K$, $D$), e traz a dica *"para contagens diárias use o fator de calibração 1/K = …"* (ou *"para contagens na unidade da matriz use o fator de calibração 1/f = …"* quando há $D$) — o campo de calibração **não** é alterado sozinho. Com o preset intacto a mensagem cita *"preset PNT (DNIT)"*.

!!! warning "Capacidade em UCP/h no modo multiclasse"
    Os pesados já entram pela UCP, então a capacidade HCM é calculada **sem o fator f_HV** (percentual de pesados = 0 na conta) e fica em **UCP/h**; o parâmetro de pesados desses arcos recebe `src_pct_veic_pesados = 'multiclasse'`. Uma **capacidade informada** por você (campo de capacidade > 0) também é lida como **UCP/h** nesse modo. No modo de classe única nada muda.

**Origem dos valores do preset.** As classes seguem DNIT (2018), *Síntese do desenvolvimento técnico-científico da metodologia do VMDa*: matrizes da Pesquisa Nacional de Tráfego (PNT) 2016-2017 em Veículos Leves (L), Pesados_I (P_I; caminhões e ônibus com até 4 eixos) e Pesados_II (P_II; caminhões com 5 ou mais eixos). As UCP seguem DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, item iii: **PCE 1 para Leves e 2 para Pesados**; como o DNIT agrega P_I e P_II em Pesados, os dois recebem 2. O **K = 0,10** é a razão capacidade/hora ÷ capacidade/dia da tabela de capacidades por tipo de pista do DNIT (2026), em que cap/dia = 10 × cap/hora: é uma **inferência da tabela, não um K declarado**. Na tabela `_resumo` a proveniência desses valores é `padrao` (preset) ou `usuario` (editado). Na mesma nota o DNIT usa **500 iterações** e **gap relativo de 0,0001** na alocação do VMDa, o que coincide com o padrão BFW / 500 / 1e-4 do plugin.

### Importar as matrizes por classe (formato do arquivo da PNT)

O botão **Importar matrizes por classe (XLSX/CSV)…** ("Import class matrices (XLSX/CSV)…"), no grupo *Classes de demanda*, abre um seletor de arquivos e aceita **um único XLSX** ou **um ou mais CSV**:

* **XLSX**: cada **aba** cuja célula A1 é `O/D` é uma classe (o nome da aba é o nome da classe); abas sem `O/D` em A1, como a de cadastro dos centroides, são ignoradas. Em cada aba a **linha 1 e a coluna A** trazem os ids das zonas, na mesma ordem; **célula vazia vale 0**; os valores são inteiros ≥ 0 e a **diagonal** (viagens intrazonais) pode ser diferente de zero. O arquivo da PNT 2016-2017 tem as abas `Centroides` (Node_ID, Centroide, UF), `Matriz_L`, `Matriz_P_I` e `Matriz_P_II`, matrizes de 5576 × 5576 zonas, esparsas.
* **CSV**: um arquivo largo por classe, no mesmo formato (`O/D` na primeira coluna); o **nome do arquivo** (sem extensão) é o nome da classe; o separador (`;`, tab ou `,`) é detectado.

O que o botão faz: lê o arquivo (sem pandas, em fluxo), grava a tabela longa **`matriz_od_classes`** (*Origem*, *Destino* e uma coluna `Double` por classe, só com os pares de demanda > 0) no GeoPackage de saída, seleciona essa tabela como *Matriz OD* com *Origem*/*Destino* nos campos certos e **preenche a tabela de classes**. Se os nomes das classes casam com o preset PNT (`Matriz_L`, `Matriz_P_I`, `Matriz_P_II`), as UCP (1, 2, 2), o *Pesado*, a unidade *veíc/dia (VMDa)* e o K = 0,10 do preset são aplicados, com proveniência `padrao`; senão a UCP fica vazia e precisa ser preenchida.

A mensagem final informa as classes, o número de pares, o **total por classe** e o **total intrazonal** (a diagonal, que a alocação ignora). Zonas ausentes em alguma classe (tratadas como 0) e células não numéricas ignoradas viram **aviso** (amarelo), nunca passam em silêncio. Valor negativo ou arquivo ilegível interrompe a importação com erro.

!!! warning "Os ids das zonas têm de ser os ids dos centroides"
    As zonas da PNT são os **Node_ID da rede rodoviária vetorizada do DNIT**. A camada de *Centroides* precisa ter esse id no campo *ID de Tráfego*, senão os pares não casam e a alocação avisa.

**Resultado.** A camada de alocação ganha `vol_<classe>` (veículos, uma coluna por classe), `volume_ucp` e `pct_pesados_mod`; `volume` passa a ser o total em **veículos** e `vc` usa `volume_ucp` ÷ capacidade (ver [campos de saída](../referencia/campos-de-saida.md)). A calibração GEH continua funcionando, porque usa o campo `volume` (veículos).

!!! note "ODME com a tabela de classes"
    O botão **Estimar matriz OD (ODME)** funciona com a tabela de classes preenchida: nesse caso use o grupo *Contagens por classe (ODME multiclasse)* da aba Calibração (ver [Contagens por classe](#contagens-por-classe-odme-multiclasse)). O ODME também aceita a unidade veíc/dia, com o fator K (a matriz estimada volta na unidade de entrada).

Detalhes do modelo: [Alocação multiclasse e fator K](../referencia/metodos.md#9-alocacao-multiclasse-e-fator-k).

## Aba Calibração

A aba **Calibração** ("Calibration") confronta os volumes alocados pelo modelo contra contagens volumétricas observadas em campo (como os postos de contagem do PNCT/DNIT), calculando a estatística **GEH** e avaliando a aderência da macrossimulação a critérios normativos.

### Entradas da calibração

O grupo *Calibração com contagens de tráfego (GEH)* ("Calibration with traffic counts (GEH)") reúne os parâmetros necessários para a avaliação:

| Campo | O que preencher | Descrição |
|---|---|---|
| *Camada de alocação* ("Assignment layer") | Camada linear de alocação | Camada contendo os atributos `link_id` e `volume`. É preenchida automaticamente com a camada recém-gerada ao acionar o botão *Alocar*. |
| *Postos de contagem* ("Count posts") | Camada de pontos | Camada contendo a localização espacial dos postos de contagem de tráfego. |
| *Campo da contagem* ("Count field") | Coluna numérica | Campo da camada de postos com o volume observado (ex.: VMDa). |
| *Campo de id do posto (opcional)* ("Post id field (optional)") | Coluna identificadora (opcional) | Identificador legível do posto de contagem. Se vazio, o plugin adota o `FID` da feição. |
| *Distância máxima de casamento* ("Max. snapping distance") | Distância em metros (padrão **200 m**) | Raio máximo de busca para associar um posto ao trecho alocado mais próximo. |
| *Fator modelo → contagem* ("Model → count factor") | Fator numérico (padrão **1,0000**) | Multiplicador de escala aplicado ao volume alocado para compatibilizar unidades temporais e conceituais. |

### Casamento espacial posto → trecho

Para relacionar cada posto com a rede viária alocada, o algoritmo executa o casamento (*snapping*) espacial:

1. **Trecho mais próximo e soma dos dois sentidos**: A camada de alocação possui uma feição por arco dirigido (`fw` e `bw`), e trechos divididos pela ancoragem de centroides mantêm o mesmo `link_id`. Como as contagens em postos rodoviários (como o PNCT) são bidirecionais, o plugin localiza o trecho mais próximo ao posto e **soma os volumes de todas as feições do mesmo `link_id` cuja distância ao posto esteja dentro de 1 metro da menor distância**. Esse procedimento soma os dois sentidos (`fw` + `bw`) do mesmo trecho físico (e preserva vias de mão única naturalmente em um arco único).
2. **Postos sem trecho associado (`sem_link`)**: Se a menor distância entre o posto e a rede for superior à *Distância máxima de casamento* (padrão 200 m), o posto é considerado afastado da malha modelada. Ele é gravado na camada de saída com `faixa = 'sem_link'` e `geh` nulo (`NULL`), ficando **excluído** do total avaliado ($n$) nos percentuais do critério DNIT e no %RMSE.
3. **Contagens inválidas**: Postos com contagens nulas, não numéricas, negativas ou com geometria vazia são desconsiderados do cálculo e contabilizados no registro de mensagens.

### Fator modelo → contagem (Unidades)

Em respeito à regra de transparência de que **nada é assumido em silêncio**, o plugin exige que o usuário defina explicitamente a conversão entre a unidade da matriz e a unidade das contagens:

* A capacidade HCM e a matriz de viagens são modeladas habitualmente em **veículos por hora de pico** (veíc/h de pico).
* As contagens de rodovias (como as bases oficiais do PNCT) costumam ser expressas em **Volume Médio Diário anual (VMDa)**.
* Se a hora de pico representa, por exemplo, uma fração $K = 0,10$ do volume diário ($VMDa \approx \text{Pico} / K$), o **Fator modelo → contagem** deve ser definido como **$10,0$** ($1 / K$). Mais geralmente, quando a entrada usa conversão $f = K \cdot D$ (*veíc/dia*, *veíc/período (N horas)* e/ou *Matriz nos dois sentidos*), o fator correspondente para contagens na unidade da matriz é $1 / f$.
* Para conveniência, o botão **Usar 1/f da unidade da matriz** ("Use 1/f from matrix unit"), ao lado do campo na aba Calibração (habilitado quando há conversão de unidade ou dois sentidos), preenche o **Fator modelo → contagem** com $1 / f$ mediante clique explícito. **O campo só muda por ação do usuário** — o plugin nunca altera esse valor automaticamente ao trocar a unidade da matriz nem ao executar a alocação.
* O volume modelado comparado é calculado como $M = \text{volume alocado} \times \text{fator}$. O fator utilizado fica registrado no atributo `fator` de cada feição de saída.

### Botão Calibrar e leitura dos resultados

O botão **Calibrar** ("Calibrate"), posicionado no rodapé da aba, executa o casamento espacial e o cálculo do GEH, gravando a camada de pontos **`calibracao_geh`** no GeoPackage compartilhado. A camada é carregada no projeto QGIS e estilizada com símbolos categorizados por faixa de GEH:

* **Faixa A** ($GEH < 5$): verde (`#2ca02c`) — excelente calibração;
* **Faixa B** ($5 \le GEH < 10$): amarelo (`#ffff33`) — aderência aceitável;
* **Faixa C** ($10 \le GEH < 12$): laranja (`#ff7f00`) — divergência moderada;
* **Faixa D** ($GEH \ge 12$): vermelho (`#d7191c`) — divergência acentuada;
* **Sem link** (`sem_link`): cinza (`#808080`) — postos situados além da distância máxima de casamento.

Ao concluir, a barra de mensagens do QGIS apresenta o diagnóstico geral:
> `Calibração: N postos (k sem trecho a até X m) — A p% · A+B q% · %RMSE r — Critério DNIT (≥60% A, ≥95% A+B): atendido (ou não atendido) (fator f)`

A notificação é exibida em verde (*success*) quando o critério oficial do DNIT é satisfeito e em amarelo (*warning*) caso não seja atendido. Adicionalmente, o **Registro de Mensagens** do QGIS (*Message Log*, aba *Desire Lines*) relaciona os 10 postos com maior valor de GEH (posto, contagem, modelado e GEH), orientando onde concentrar ajustes de capacidade, zoneamento ou geração de viagens.

### Botão Exportar matriz OD calibrada

O botão **Exportar matriz OD calibrada** ("Export calibrated OD matrix"), ao lado de **Calibrar**, grava a matriz OD já multiplicada pelo fator de calibração.

* **O que é a matriz calibrada**: cada linha da matriz OD selecionada na aba Alocação, com a demanda multiplicada pelo *fator modelo → contagem* da última calibração bem-sucedida da sessão. O export **não estima** uma matriz: o resultado é a matriz × fator (um único fator global). Para ajustar cada célula individualmente, use o botão [Estimar matriz OD (ODME)](#estimacao-da-matriz-od-odme).
* **Formato**: CSV em UTF-8, separador `,`, ponto decimal e demanda com 4 casas decimais, no mesmo formato longo da entrada. As três colunas têm exatamente os nomes dos campos escolhidos em *Origem*, *Destino* e *Demanda* da aba Alocação, de modo que o arquivo pode ser carregado de volta como matriz OD da aba Alocação sem remapear campos.
* **Quando fica habilitado**: só depois de uma calibração terminar com sucesso **e** com a aba Alocação tendo uma matriz OD com Origem, Destino e Demanda escolhidos.
* **Linhas ignoradas**: linhas com demanda nula ou não numérica são puladas e contadas na mensagem de sucesso, que informa o caminho do arquivo, o número de pares, o fator e as linhas ignoradas.

!!! warning "Com MSA ou Frank-Wolfe o volume não é proporcional à demanda"
    Nos métodos de equilíbrio os volumes alocados não são exatamente proporcionais à demanda. Rode a alocação de novo com a matriz exportada para conferir.

### Estimação da matriz OD (ODME)

O grupo *Estimação da matriz OD (ODME)* ("OD matrix estimation (ODME)") e o botão **Estimar matriz OD (ODME)** ("Estimate OD matrix (ODME)"), ao lado de **Calibrar** e **Exportar matriz OD calibrada**, ajustam **célula a célula** a matriz OD para que os volumes alocados se aproximem das contagens. O método é o gradiente multiplicativo de Spiess (1990), descrito em [Estimação da matriz OD por contagens](../referencia/metodos.md#75-estimacao-da-matriz-od-por-contagens-odme).

* **Quando fica habilitado**: quando as entradas da aba Alocação estão preenchidas (as mesmas condições do botão *Alocar*: rede, centroides, matriz OD, campos Origem/Destino/Demanda, método etc.) **e** a camada de postos e o campo da contagem estão definidos. **Não** precisa da *Camada de alocação*: o ODME reconstrói a rede e aloca por conta própria, com todas as configurações da aba Alocação (método AoN/MSA/FW, iterações, conectores, parâmetros). Para casar os postos usa a *Distância máxima de casamento* e o *Campo de id do posto* da aba Calibração.
* **Parâmetros**:

| Campo | Faixa | Padrão | Descrição |
|---|---|---|---|
| *Iterações externas (realocação)* ("Outer iterations (re-assignment)") | 1–50 | 5 | Quantas vezes a matriz é realocada na rede. |
| *Iterações de gradiente por alocação* ("Gradient iterations per assignment") | 1–100 | 10 | Passos de gradiente com os caminhos fixos, entre duas alocações. |

* **Fator modelo → contagem (D3)**: o ODME trabalha em unidades do modelo. A meta de cada posto é `contagem / fator`, de modo que a matriz estimada **permanece na mesma unidade da matriz de entrada**. O GEH do relatório continua comparando modelado × fator com a contagem. Com fator = 1 o fator é transparente; ele precisa ser > 0. Com a matriz em **veíc/dia**, o fator K é aplicado na entrada (a alocação roda em hora de pico), a matriz estimada é gravada de volta dividida por K e a mensagem final declara unidade, K e fator (`unidade da matriz: veíc/dia (VMDa), K = …, fator = …`). Para contagens diárias (VMDa) use fator = 1/K (K = 0,10 → fator 10); com veíc/dia e fator = 1 a mensagem acrescenta o aviso (não bloqueante) `contagens comparadas como volumes de hora de pico (fator 1); para contagens diárias use 1/K = …`.
* **Postos excluídos**: postos `sem_link`, ou cujos arcos não estão no grafo atual, ficam de fora e são contados na mensagem.
* **Saídas**, no GeoPackage de saída:
    * camada **`alocacao_odme`**: alocação com a matriz estimada, com os mesmos campos e estilo de `alocacao_aon`/`msa`/`fw`; é selecionada automaticamente no combo *Camada de alocação* da aba Calibração;
    * tabela **`matriz_od_odme`** (sem geometria), em formato longo, com colunas nomeadas exatamente como os campos Origem/Destino/Demanda escolhidos na aba Alocação. Só entram as linhas casadas: linhas com id desconhecido ou demanda inválida são omitidas e contadas na mensagem.
* **Mensagem final**: `ODME (MÉTODO): n posto(s) (k excluído(s)) em N iteração(ões) externa(s) — %RMSE antes → depois · A x% → y% · A+B ... · viagens T0 → T1 (+d%) — Critério DNIT: atendido/não atendido`. Verde (*success*) se o critério DNIT é atendido, amarelo (*warning*) caso contrário.
* **Como usar o resultado**: selecione `matriz_od_odme` no combo de matriz OD da aba Alocação (os campos mantêm os mesmos nomes), clique em **Alocar** e depois em **Calibrar** para conferir o GEH. Confira também a variação do total de viagens e as maiores mudanças de célula em relação à matriz original.
* **Diferença para o export**: *Exportar matriz OD calibrada* multiplica a matriz por um único fator global (CSV); o ODME ajusta cada célula separadamente.

!!! warning "O ODME ajusta a matriz às contagens"
    Contagens ruins ou inconsistentes podem distorcer a estrutura da matriz original. Verifique sempre o total de viagens e as maiores variações antes de adotar a matriz estimada.

### Contagens por classe (ODME multiclasse)

O grupo *Contagens por classe (ODME multiclasse)* ("Counts by class (multiclass ODME)") fica abaixo do grupo ODME e ajusta **uma matriz por classe** a contagens por classe. Método: [ODME multiclasse](../referencia/metodos.md#multiclasse).

* **Quando fica habilitado**: só no modo multiclasse (tabela de classes da aba Alocação preenchida). Em classe única o ODME continua usando o *Campo da contagem*. O botão **Estimar matriz OD (ODME)** habilita quando as entradas da aba Alocação estão prontas, há camada de postos e **pelo menos uma linha** na tabela.
* **Como preencher**: a tabela tem as colunas *Campo de contagem* (campo numérico da camada de postos) e *Classes* (combo marcável com os nomes das classes da tabela da aba Alocação, isto é, os nomes dos campos da matriz). Use **Adicionar campo de contagem** e **Remover**. Uma linha por campo de contagem; marque as classes que a contagem cobre. **A agregação nunca é deduzida.**

Exemplo da PNT (classes `Matriz_L`, `Matriz_P_I`, `Matriz_P_II`):

| Campo de contagem | Classes marcadas |
|---|---|
| `cont_leves` | `Matriz_L` |
| `cont_pesados` | `Matriz_P_I` + `Matriz_P_II` |
| `cont_total` (opcional) | as três |

* **Linha do total**: é apenas uma linha com todas as classes marcadas. Pode marcar a linha do total sempre: num posto em que as linhas mais detalhadas (subconjuntos estritos das suas classes) cobrem juntas todas as classes dela (por exemplo total = leves + pesados, ou pesados = P_I + P_II), a observação mais agregada sai do ajuste, então nada é contado duas vezes; ela só aparece no diagnóstico (camada GEH da linha) e a mensagem final informa quantos postos ficaram fora por linha. Onde a cobertura é incompleta, a observação entra normalmente no ajuste.
* **Valores nulos**: um posto com valor nulo no campo de uma linha simplesmente não gera observação para essa linha (registrado no Message Log como `posto(s) sem valor válido`; não é erro).
* **Validação**: o botão recusa tabela vazia, linha sem campo, campo repetido e linha sem nenhuma classe marcada (a mensagem nomeia a linha).
* **Unidade veíc/dia**: com a matriz em veíc/dia o K é aplicado na entrada e a matriz estimada volta dividida por K. Para contagens diárias (VMDa), use fator = 1/K (K = 0,10 → fator 10). Na PNT, com VMDa: unidade veíc/dia, K = 0,10, fator 10.
* **Saídas**, no GeoPackage de saída (campos em [Campos de saída, seção 8](../referencia/campos-de-saida.md#8-estimacao-da-matriz-od-odme-aba-4-matriz_od_odme-e-alocacao_odme)):
    * tabela **`matriz_od_odme_classes`**: `Origem`, `Destino` e uma coluna por classe, na unidade da matriz de entrada;
    * camada **`alocacao_odme`** multiclasse (`vol_<classe>`, `volume_ucp`, `pct_pesados_mod`, `volume`; ver [Campos da alocação multiclasse](../referencia/campos-de-saida.md#campos-da-alocacao-multiclasse)), em hora de pico (veíc/h) mesmo com matriz veíc/dia; é selecionada automaticamente no combo *Camada de alocação*;
    * uma camada de pontos **`calibracao_geh_odme_<campo>`** por linha da tabela (por exemplo `calibracao_geh_odme_cont_pesados`).
* **Mensagem final**: `ODME (MÉTODO, multiclasse): n observação(ões) em N iteração(ões) externa(s) — <campo> (<classes unidas por +>): %RMSE antes → depois · A x% → y%; … — total: %RMSE … · A … · A+B … — viagens: <classe>: T0 → T1 (+d%), … — critério DNIT: atendido/não atendido; <notas de unidade/K/fator>; postos sem link; linhas da matriz ignoradas`. Verde se o critério DNIT **sobre o total** é atendido, amarelo caso contrário. O botão **Calibrar** continua comparando apenas o `volume` total.
* **Como reutilizar a matriz**: selecione `matriz_od_odme_classes` no combo de matriz OD da aba Alocação, com Origem = `Origem` e Destino = `Destino`, mantenha as linhas da tabela de classes (os nomes dos campos são os mesmos) e clique em **Alocar**.

## Comparação de cenários

A aba **Cenários** compara duas alocações da mesma malha — por exemplo, a situação atual e uma proposta de intervenção — e monta um **layout de impressão de 5 folhas** (A4 paisagem). Exige o QGIS 3.12 ou mais novo para o layout; em versões anteriores a camada de comparação é gravada, mas o layout não.

**Fluxo de trabalho**

1. Na aba **Alocação**, preencha **Nome do cenário (opcional)** ("Scenario name (optional)"), por exemplo `base`. A tabela de saída passa a se chamar `alocacao_<método>_<nome>` (ex.: `alocacao_fw_base`); sem nome, continua `alocacao_<método>`. O nome é reduzido a minúsculas, sem acentos e com `_` no lugar de qualquer outro caractere.
2. Clique em **Alocar**. Além da camada, o plugin grava a tabela `<tabela>_resumo` (sem geometria) com os indicadores do cenário, o método, as iterações, o gap, o nome e a data. A mensagem de sucesso passa a trazer também `veíc·h` e `veíc·km`.
3. Faça uma **cópia da malha** e edite a cópia (novo trecho, duplicação, remoção). **Não mude o `link_id`** dos trechos que continuam existindo: o casamento entre cenários é pelo `arc_id` (ver [Comparação de cenários](../referencia/metodos.md#8-comparacao-de-cenarios)).
4. Rode a alocação de novo sobre a cópia, com **outro nome de cenário** (ex.: `proposto`) e os mesmos parâmetros de método.
5. Abra a aba **Cenários**. Escolha a **Camada base** e a **Camada proposta** (camadas de linhas geradas pela alocação), opcionalmente os nomes de exibição (vazio = nome da camada) e o número de linhas da folha 5 (5–40, padrão 20).
6. Clique em **Comparar e montar layout** ("Compare and build layout").

As duas camadas precisam ser diferentes e conter os campos da camada de alocação; caso contrário o plugin avisa e não faz nada. O botão grava a tabela `comparacao_<base>_x_<proposto>` (cortada em 60 caracteres) no GeoPackage de saída, carrega duas camadas dela (**Δ volume — …**, estilizada pela variação de volume, e **Variação de LOS — …**, estilizada pela mudança de nível de serviço), cria o layout **Cenários — <base> × <proposto>** (um layout de mesmo nome é substituído) e o abre no designer. A mensagem final traz Δveíc·h e Δveíc·km (com a variação percentual), os trechos novos e removidos e o nome do layout.

**As 5 folhas do layout** (cada uma com título, subtítulo "Base: … × Proposto: …" e rodapé com a versão do plugin, a data e "Folha i/5")

| Folha | Conteúdo |
|---|---|
| 1. Resumo | Tabela de indicadores (extensão, veíc·km, veíc·h, atraso total, velocidade média, extensão com v/c > 1, v/c máximo) com base, proposto, Δ e Δ%; tabela de extensão por LOS (A–F); uma caixa por cenário (camada, método, iterações, gap final, arcos) com a contagem de trechos novos e removidos; e observações: volumes na unidade da matriz OD, diferenças menores que o gap não são conclusivas, e avisos se os métodos diferem ou se um deles é AoN |
| 2. Base × Proposto: v/c | Dois mapas lado a lado, com a **mesma extensão**, mostrando o v/c (LOS) de cada cenário; legenda única, barra de escala e seta de norte |
| 3. Variação de volume | Mapa grande da variação de volume (proposto − base) em 5 classes, com trechos novos (verde tracejado) e removidos (cinza tracejado); legenda, escala e norte |
| 4. Variação do nível de serviço | Mapa dos trechos em que o LOS piorou, melhorou ou ficou igual, mais uma tabela com o número de arcos e os km de cada mudança |
| 5. Maiores variações | Tabela com os trechos de maior \|Δ volume\|: trecho, sentido, volume base e proposto, Δ, Δ%, v/c base e proposto, LOS base→proposto |

!!! warning "Só compare o que é comparável"
    Use os mesmos parâmetros, o mesmo método e a mesma matriz OD nos dois cenários, e confira o gap final na folha 1: variações menores que o erro de convergência não são conclusivas. Veja as limitações em [Comparação de cenários](../referencia/metodos.md#8-comparacao-de-cenarios).

## O resultado

Todas as camadas são gravadas no arquivo configurado em **GeoPackage de saída**:
as camadas de alocação **`alocacao_bfw`**, **`alocacao_cfw`**, **`alocacao_fw`**, **`alocacao_msa`**, **`alocacao_sue`** ou **`alocacao_aon`** (além de **`<tabela>_movimentos`** quando há interseções expandidas e, quando marcada a opção de skims, a tabela sem geometria **`<tabela>_skim`**), as saídas da análise select-link (**`<base>_sl`**, **`<base>_sl_matriz`** e **`<base>_sl_desejo`**), a tabela **`matriz_od_gravidade`** do modelo gravitacional, a camada **`alocacao_odme`**, a tabela **`matriz_od_odme`** (ou, em multiclasse, a tabela **`matriz_od_odme_classes`** e as camadas **`calibracao_geh_odme_<campo>`**, uma por contagem), geradas pelo botão *Estimar matriz OD (ODME)*, a camada prévia **`capacidade_hcm`** (gerada pelo botão *Calcular capacidade*) e a camada de pontos **`calibracao_geh`** (gerada pelo botão *Calibrar*).

As camadas de arcos são estilizadas por **`vc`** em classes fixas de A a F (verde até
0,35; roxo grosso acima de 1,00). Campos principais da alocação:

| Campo | Significado |
|---|---|
| `arc_id` / `link_id` / `sentido` | Identificação do arco dirigido e do link de origem (`fw`/`bw`) |
| `tipo` | Classificação do arco: `link` (original intacto) ou `link_dividido` (dividido para ancorar centróide) |
| `faixas`, `comp_m`, `vel_livre` | Faixas por sentido, comprimento em metros, velocidade de fluxo livre |
| `capacidade` | Capacidade por sentido em veíc/h (HCM ou informada) |
| `volume` | Volume alocado no arco |
| `vc` | `volume / capacidade` |
| `los` | Nível de serviço **aproximado**, derivado do `vc` (o LOS oficial do HCM usa densidade/velocidade média de viagem) |
| `tempo_h`, `atraso_h` | Tempo de viagem no arco e atraso sobre o fluxo livre |
| `metodo`, `escopo` | Método usado (`bfw`/`cfw`/`fw`/`msa`/`sue`/`aon`/`capacidade`) e `rodoviario` ou `urbano` |
| `src_*` | Proveniência de cada parâmetro (incluindo `src_capacidade`, `src_tempo_livre`, `src_mao_unica`): `oficial`, `complementar`, `usuario` ou `padrao` |

A mensagem de sucesso ao final da alocação resume os pares alocados,
número de arcos, proveniência, contagem de arcos urbanos, gap,
linhas da matriz com id desconhecido e pares **inalcançáveis** (rede
desconexa) — ver [Campos de saída](../referencia/campos-de-saida.md)
e [Solução de problemas](../solucao-de-problemas.md).

!!! warning "Os ids precisam usar o mesmo esquema"
    Se *Origem*, *Destino* e *ID de Tráfego* não usarem a mesma codificação,
    nenhum par casa e a alocação aborta com aviso. Mesma armadilha da
    [Matriz OD](matriz-od.md).

**Próximo passo:** [Exemplos](exemplos.md).
