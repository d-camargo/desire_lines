# Arquitetura do Desire Lines

Este documento descreve a estrutura interna do plugin **Desire Lines**, a fronteira de dependências do QGIS, a execução da suíte de testes, o processo de empacotamento e o registro condensado das decisões de arquitetura (**D1–D16**) do módulo de alocação viária.

---

## 1. Mapa dos Módulos

Todo o código-fonte do plugin reside dentro da pasta `desire_lines/`:

```text
desire_lines/
├── __init__.py                # Ponto de entrada do plugin QGIS (classFactory)
├── desirelines.py             # Classe principal: initGui(), run(), unload()
├── desirelines_dialog.py      # Lógica de UI do diálogo principal (abas 1 a 3)
├── desirelines_dialog_base.ui # Interface Qt Designer (layout das 3 abas do diálogo)
├── traffic_panel.py           # Lógica de UI do painel acoplável (Macrossimulação (Rodoviário))
├── traffic_panel_base.ui      # Interface Qt Designer (layout do painel acoplável)
├── ui_common.py               # Mixin comum de UI (PluginUiMixin) compartilhado entre diálogo e painel
├── aon.py                     # Núcleo AoN em rede sintética de Delaunay (sem GUI)
├── metadata.txt               # Metadados oficiais lidos pelo QGIS e plugins.qgis.org
├── icon.png                   # Ícone do plugin no QGIS
├── i18n/                      # Traduções (DesireLines_pt.qm)
└── traffic/                   # Subpacote de alocação de tráfego sobre malha rodoviária/urbana real
    ├── __init__.py
    ├── hcm.py                 # Procedimentos de capacidade HCM (caps. 12 e 15)
    ├── graph.py               # Grafo dirigido em Python puro (heapq + Dijkstra)
    ├── network.py             # Construção de rede viária e conectores de centroides
    ├── params.py              # Tratamento de parâmetros HCM/urbanos e proveniência (src_*)
    ├── vdf.py                 # Funções de atraso por arco (BPR, cônica, Akçelik) e derivadas
    ├── assignment.py          # Motores de alocação (AoN, MSA, FW, CFW e BFW)
    ├── sue.py                 # Alocação estocástica por carregamento logit de Dial (SUE + MSA)
    ├── movimentos.py          # Expansão seletiva de interseções (proibições, penalidades e aproximações Akçelik)
    ├── restricoes_osm.py      # Leitura e casamento geométrico de relações OSM type=restriction (Python puro)
    ├── gisbr_bridge.py        # Integração e checagem em runtime do plugin GISBR
    ├── malha_gisbr.py         # Download, recorte e junção geométrica de malhas do GISBR
    ├── malha_osm.py           # Download da malha urbana OSM (Overpass via módulos do GISBR) e camada em CRS métrico
    ├── osm_urbano.py          # Tags OSM → atributos e consolidação de interseções complexas (Python puro)
    ├── contracao.py           # Contração exata de nós de grau 2 e expansão dos fluxos (Python puro)
    ├── gmns.py                # Importação e exportação GMNS (node/link/movement.csv; Python puro)
    ├── merge.py               # Costura de pontas soltas, limpeza e união de esquemas (Python puro)
    └── outputs.py             # Camadas de saída (capacidade_hcm/alocacao_*/_movimentos) e estilos v/c
```

### Detalhamento dos Componentes

- **`desirelines.py`**: Gerencia o ciclo de vida do plugin na barra de ferramentas e menus do QGIS. Instancia o diálogo `DesireLinesDialog` e controla a exibição dos dois painéis acopláveis de macrossimulação (`HighwayPanel` e `UrbanPanel`, ver [Os dois painéis de macrossimulação](#os-dois-paineis-de-macrossimulacao)).
- **`desirelines_dialog.py`**: Orquestra a interface gráfica do diálogo principal (abas Matriz OD, Desire Lines e AoN Delaunay).
- **`traffic_panel.py`**: Orquestra a interface do painéis acopláveis *Macrossimulação (Rodoviário)* e *Macrossimulação (Urbano)* (base comum `TrafficAssignmentPanel` e as subclasses `HighwayPanel` e `UrbanPanel`), conectando os controles do painel aos motores de cálculo em `traffic/`.
- **`traffic_panel_base.ui`**: Layout Qt Designer do painel acoplável (dock widget) com as duas abas internas: *Alocação* e *Parâmetros HCM*.
- **`ui_common.py`**: Provê a classe mixin `PluginUiMixin` com métodos auxiliares de interface compartilhados (mensagens, barra de progresso e gravação em GeoPackage).
- **`aon.py`**: Módulo independente de GUI para a Aba 3 (AoN Delaunay).
- **`traffic/`**: Subpacote dedicado ao cálculo de capacidade (HCM rodoviário e classe funcional urbana) e alocação viária real (`traffic/` continua sem widget, desacoplando o motor de cálculo da UI).
- **`traffic/vdf.py`**: Funções de atraso volume-tempo por arco (BPR, cônica de Spiess e Akçelik) e suas derivadas analíticas `dt/dv` em Python puro, consumidas uniformemente pelos métodos iterativos, multiclasse, ODME, skims e camadas de saída.
- **`traffic/sue.py`**: Carregamento estocástico logit de Dial (1971) por ordem de fechamento do Dijkstra com acumulação log-sum-exp e equilíbrio estocástico do usuário (SUE) fechado por MSA.
- **`traffic/movimentos.py`**: Expansão seletiva de nós com controle de interseção ou regras explícitas (`de_link` → `para_link`), classificação angular de movimentos, penalidades fixas e atraso dependente do fluxo opcional por aproximação Akçelik em arcos virtuais (`scope='movimento'`).
- **`traffic/restricoes_osm.py`**: Leitor em Python puro de relações `type=restriction` em arquivos OSM XML (`.osm`/`.xml`) ou Overpass JSON (`.json`) e casamento geométrico (`via` + ângulos de `from`/`to`) para gerar regras de proibição compatíveis com `movimentos.expandir`.
- **`traffic/merge.py`**: Funções em Python puro para limpeza de linhas (descarte de trechos planejados e duplicatas), união ordenada de esquemas de atributos e costura topológica de pontas soltas (`costura_extremidades`).
- **`traffic/malha_gisbr.py`**: Orquestra o download via GISBR, reprojeção para CRS métrico, recorte territorial, subtração geométrica de sobreposição (`subtrai_sobreposicao`) e gravação da malha unificada.

---

### Os dois painéis de macrossimulação

A macrossimulação tem dois painéis acopláveis, **sem duplicar código** (#31):

- **Base comum `TrafficAssignmentPanel`** (`traffic_panel.py`): carrega a mesma `traffic_panel_base.ui` e concentra todo o código de interface. O plugin não a instancia. O atributo de classe `ESCOPO` (`'rodoviario'` ou `'urbano'`) decide o que existe, o que é lido e como as tabelas são nomeadas.
- **`HighwayPanel`** (`ESCOPO = 'rodoviario'`, *Macrossimulação (Rodoviário)*) e **`UrbanPanel`** (`ESCOPO = 'urbano'`, *Macrossimulação (Urbano)*): só definem o escopo e o título da janela.
- **Contexto de tradução**: `tr()` da base usa sempre o contexto `'TrafficAssignmentPanel'`, o mesmo nome da classe onde o `pylupdate` extrai as chamadas `self.tr(...)`; sem isso, as subclasses procurariam os contextos `'HighwayPanel'`/`'UrbanPanel'`, que o `.ts` não tem.
- **Controles exclusivos do urbano** (`URBAN_ONLY_WIDGETS`): tipo de malha, tabela de classes, conectores por zona, classes proibidas para conector, controle de interseção, conversões, restrições OSM, atraso Akçelik de aproximação, contração, importação e exportação GMNS. No rodoviário ficam ocultos (`_apply_escopo`); no urbano, o tipo de malha também fica oculto e fixo em `osm`, e as fontes oficiais SNV/DER (`HIGHWAY_ONLY_WIDGETS`) não aparecem.
- **Parâmetros exclusivos do urbano** (`URBAN_PARAM_KEYS`: `classe_funcional`, `funcao_atraso`, `conica_alpha`, `akcelik_j`, `akcelik_t`): no rodoviário essas linhas não são criadas, então não entram em sobrescritas, padrões nem no mapa de campos.
- **Gate de leitura por escopo, não por visibilidade**: o auxiliar `_urbano()` condiciona cada leitura exclusiva do urbano, que devolve um valor neutro no rodoviário (tipo de malha `oficial`, 1 conector por zona, nenhuma classe proibida, nenhuma interseção, conversão, restrição OSM ou atraso Akçelik, sem contração e sem exportação GMNS). Um valor deixado num widget oculto nunca chega à rede.
- **Prefixo `urb_`**: `_nome_tabela(base)` devolve `base` no rodoviário e `urb_` + `base` no urbano, e é idempotente (nomes derivados, como `_resumo`, `_movimentos`, `_skim` e `_sl`, herdam o prefixo da tabela base).
- **Motor inalterado**: `traffic/` não mudou. Um teste (`test/test_urban_panel.py`) exige que o `UrbanPanel` reproduza, com tolerância de 1e-6, os fluxos por arco de `test/data/referencia_painel_urbano.json`, gerados por `scripts/gera_referencia_painel_urbano.py` com o painel anterior à separação.
- **Plugin** (`desirelines.py`): duas ações (menu e botão da barra), `traffic_panel` e `urban_panel`, o mesmo `_toggle_panel(attr, cls)` para os dois, e `unload` remove os dois painéis.

Guias de uso: [Rodoviário](guias/alocacao-rodovias.md) e [Urbano](guias/alocacao-urbana.md).

## 2. Fronteira entre Lógica Pura e PyQGIS

O código do plugin é dividido em duas categorias segundo a dependência da API do QGIS (`qgis.core` e `qgis.PyQt`):

### 2.1 Módulos Python Puro (sem dependência do QGIS)
Estes módulos não importam nenhum componente do QGIS e podem ser executados/testados em qualquer ambiente Python 3:

- **`traffic/hcm.py`**: Cálculos das equações de capacidade do HCM (capacidades de pista simples, pista dupla, multilane e freeway).
- **`traffic/graph.py`**: Implementação do grafo direcionado próprio usando estruturas nativas do Python (`heapq`, `dict`).
- **`traffic/network.py`**: Construtor do grafo viário e cálculo dos conectores entre centroides e nós da rede.
- **`traffic/params.py`**: Regras de parsing de parâmetros HCM/urbanos (incluindo `classe_funcional` e parâmetros de VDF) e atribuição de proveniência (`src_*`).
- **`traffic/vdf.py`**: Funções de atraso volume-tempo por arco (BPR, cônica e Akçelik) e suas derivadas `dt/dv`.
- **`traffic/assignment.py`**: Algoritmos de alocação determinística AoN, MSA, Frank-Wolfe (FW), CFW e BFW.
- **`traffic/sue.py`**: Alocação estocástica de Dial (logit por ordem de fechamento do Dijkstra) e equilíbrio SUE por MSA.
- **`traffic/movimentos.py`**: Expansão seletiva de interseções com proibições, penalidades de conversão e atraso opcional por aproximação Akçelik em arcos virtuais (`scope='movimento'`).
- **`traffic/restricoes_osm.py`**: Interpretação de relações OSM `type=restriction` (XML e Overpass JSON) e casamento geométrico aos arcos da malha.
- **`traffic/osm_urbano.py`**: Converte os arcos topológicos do GISBR e as tags do payload Overpass em feições aceitas por `build_network` (`lanes` por sentido, `maxspeed` em km/h, `oneway`/`junction`) e consolida interseções complexas em nó único (`consolidar_intersecoes`).
- **`traffic/contracao.py`**: Funde cadeias de nós de grau 2 em arcos contraídos (`contrair`) e devolve os fluxos por arco original (`expandir_fluxos`).
- **`traffic/gmns.py`**: Leitura (`ler_gmns`) e escrita (`escrever_gmns`) de redes GMNS com a biblioteca `csv` da stdlib.
- **`traffic/merge.py`**: Limpeza de geometrias e trechos planejados, eliminação de duplicatas exatas, unificação de esquemas e costura topológica de pontas soltas (snap nó-nó e divisões em T por projeção ortogonal).

### 2.2 Módulos com Dependência PyQGIS
Estes módulos utilizam classes do QGIS (`QgsVectorLayer`, `QgsFeature`, `QgsGraphAnalyzer`, etc.) e exigem o ambiente QGIS inicializado:

- **`aon.py`**: Utiliza processamento nativo do QGIS (`native:delaunaytriangulation`, `native:polygonstolines`, etc.) e `QgsGraphAnalyzer` para a rede sintética.
- **`traffic/outputs.py`**: Constrói as camadas vetoriais de saída e aplica a simbologia graduada por `vc`.
- **`traffic/gisbr_bridge.py`**: Faz chamadas via `processing.run('gisbr:...')` ou importa módulos internos do GISBR.
- **`traffic/malha_osm.py`**: Orquestra o download Overpass pelos módulos do GISBR (`gisbr.core.connectors.osm` e `gisbr.core.osm_topologia`), o cache do payload, a reprojeção métrica e a camada `malha_osm_*`.
- **`traffic/malha_gisbr.py`**: Orquestra chamadas aos conectores do GISBR, indexação espacial (`QgsSpatialIndex`), reprojeção métrica e corte de sobreposições com `QgsGeometry`.
- **`desirelines_dialog.py` / `traffic_panel.py` / `ui_common.py` / `desirelines.py`**: Interagem diretamente com os widgets Qt e a interface do usuário.

---

## 3. Como Rodar a Suíte de Testes

A suíte de testes do repositório reside em `test/` e é executada via `pytest`.

### Execução Recomendada

Da raiz do repositório, execute:

```bash
QT_QPA_PLATFORM=offscreen python3 -m pytest test -q
```

### Por que a variável `QT_QPA_PLATFORM=offscreen` é obrigatória?

Os testes que importam componentes do QGIS ou do PyQt precisam inicializar uma instância de `QApplication` (definida em `test/utilities.py:get_qgis_app()`). Em ambientes sem servidor X/Wayland ativo (como ambientes CI, servidores VPS ou terminais SSH):

- Sem `QT_QPA_PLATFORM=offscreen`, o Qt tenta abrir um display gráfico, falha e encerra o processo Python imediatamente com **core dump** / **segmentation fault**.
- Com `QT_QPA_PLATFORM=offscreen`, o plugin de renderização em memória do Qt é ativado, permitindo que a suíte execute completamente sem interface gráfica.

> **Nota**: O comando `make test` executa apenas uma verificação rápida de sintaxe Python (`ast.parse`) e não substitui a suíte completa do `pytest`.

---

## 4. Empacotamento e Deploy

O empacotamento do plugin para publicação é automatizado pelo `qgis-plugin-ci`.

### Fluxo de Build

1. **Configuração**: Definida no arquivo `.qgis-plugin-ci` na raiz do projeto:
   ```yaml
   plugin_path: desire_lines
   github_organization_slug: d-camargo
   project_slug: desire_lines
   ```
2. **Geração do ZIP**:
   ```bash
   make package
   ```
   Este comando executa `qgis-plugin-ci package $(VERSION) --disable-submodule-update` e salva o artefato resultante na pasta `dist/desire_lines-<versão>.zip`.
3. **Filtros de Exportação**: O arquivo `.gitattributes` utiliza a diretiva `export-ignore` para garantir que arquivos de desenvolvimento (`docs/`, `test/`, `examples/`, `Makefile`, etc.) fiquem de fora do pacote de produção.
4. **Nome do Pacote**: O diretório raiz dentro do arquivo ZIP publicado **deve obrigatoriamente se chamar `desire_lines`**, batendo exatamente com o id cadastrado em `plugins.qgis.org`.

---

## 5. Registro Condensado das Decisões de Arquitetura (D1–D20)

As decisões de arquitetura a seguir orientaram o desenvolvimento do módulo de alocação de tráfego viário (`desire_lines/traffic/`):

- **D1 — HCM-CALC é referência, não dependência**: O HCM-CALC é um aplicativo Windows sem licença livre declarada; os algoritmos do HCM foram reimplementados em Python puro e os exemplos do HCM-CALC são usados apenas como referência nos testes unitários. O subpacote `traffic/` continua sem widget.
- **D2 — Escopo HCM rodoviário restrito ao SNV/DER**: Cobre trechos de pista simples (HCM cap. 15) e pista dupla/multilane/freeway (cap. 12); exclui interseções semaforizadas e cruzamentos urbanos devido à ausência desses dados na base rodoviária oficial.
- **D3 — LOS por faixas de `v/c` (aproximação declarada)**: O Nível de Serviço (LOS de A a F) é determinado por faixas da razão volume/capacidade (`v/c`) para diagnóstico rápido de gargalos, já que a base nacional não fornece a densidade exata do HCM.
- **D4 — Grafo próprio em Python (`heapq`), não `QgsGraph`**: O `QgsGraph` cria arestas por segmento geométrico sem vínculo com os links da feição, o que impediria recalcular o custo do link a cada iteração do MSA; o grafo próprio em Python resolve isso e suporta malhas de até ~50.000 arcos.
- **D5 — Arcos direcionados (um por sentido)**: Cada trecho rodoviário é representado por dois arcos direcionados independentes (A→B e B→A, com geometrias invertidas), permitindo fluxos, capacidades e custos direcionais.
- **D6 — GISBR como dependência opcional com checagem em runtime**: A dependência foi tirada do metadado porque o QGIS compara o nome exato (`GisBR` no repositório × `GISBR` no metadado instalado) e pedia a instalação sempre. O GISBR é opcional: o plugin verifica em runtime (`gisbr_bridge.is_available()`) e não pede para instalá-lo quando ele já existe. Sem o GISBR, aparece uma janela ao carregar o plugin sugerindo a instalação, com botão para o Gerenciador de Complementos e a opção "Não mostrar novamente" (o aviso na aba de alocação continua e desabilita suavemente o download de rede se o GISBR não estiver instalado).
- **D7 — Parâmetros HCM com proveniência e padrões documentados**: Aplica a hierarquia (campo oficial → padrão documentado → sobrescrita do usuário) e grava a origem de cada parâmetro nos campos `src_*` para total auditabilidade.
- **D8 — Código em subpacote isolado `traffic/`**: Lógica de alocação e cálculo de capacidade concentrada em `desire_lines/traffic/` sem dependência de widgets de interface gráfica (`traffic/` continua sem widget), facilitando testes e manutenção.
- **D9 — Botões de ação separados (Calcular capacidade vs. Alocar)**: Permite que a capacidade operacional HCM seja calculada e inspecionada na tabela de atributos antes de rodar os algoritmos de alocação.
- **D10 — AoN exposto como método de primeira classe**: O método All-or-Nothing (AoN) é exposto ao usuário como opção de primeira classe para análises preliminares em redes grandes, além de ser a etapa base de cada iteração do MSA.
- **D11 — Escopo dual (rodoviário HCM + urbano macroscópico) e marcação `escopo='urbano'` (A5)**: O motor combina o cálculo rodoviário do HCM 6ª Edição (caps. 12 e 15, para arcos sem classe funcional urbana) com a **macrossimulação urbana em nível de planejamento estratégico, suportada sobre a malha OSM** montada via GISBR (D17), numa região de qualquer tamanho que o grafo comporte (D18). Ela é feita por mecanismos composáveis: capacidade e velocidade de fluxo livre por classe funcional urbana, com tabela editável pelo usuário (D16), VDFs por arco incluindo cônica e Akçelik (D13), SUE logit de Dial (D14), expansão seletiva de interseções com proibições (incluindo importação OSM `type=restriction`), penalidades fixas e atraso de interseção opcional por aproximação Akçelik (D15), conectores urbanos com vários pontos de ancoragem por zona e classes proibidas (D19) e importação/exportação GMNS (D20). Arcos urbanos recebem `escopo='urbano'`; travessias urbanas em malhas rodoviárias (SNV/DER) sem `classe_funcional` nem `capacidade` informada continuam no grafo com a aproximação rodoviária declarada e aviso no log. Permanecem explicitamente fora de escopo: HCM urbano operacional/analítico (caps. 16–22: programação semafórica, verde efetivo $g/C$, capacidade analítica por movimento e conflito com fluxo oposto, rotatórias e *weaving*), formação/propagação de filas (*spillback*) e DTA, transporte coletivo/divisão modal e microssimulação.
- **D12 — Junção geométrica com precedência e costura topológica (D3/D4)**: A união entre malha federal (DNIT/SNV) e bases estaduais (DER) adota precedência federal, aparando trechos estaduais sobrepostos (interseção ≥ 100 m dentro de buffer de 20 m) e costurando pontas soltas a nós ou dividindo links em T a até 30 m de distância, sem ligar cruzamentos em desnível (viadutos). As feições recebem atributos de rastreabilidade (`fonte` e `ajuste`).
- **D13 — Funções de atraso (VDF) por arco (`traffic/vdf.py`, A1)**: Cada arco escolhe sua função volume-atraso via parâmetro `funcao_atraso` (`bpr` no padrão, `conica` de Spiess 1990 com $\alpha > 1$, ou `akcelik` de Akçelik 1991 com $J \ge 0$ e período $T > 0$ h), com derivadas analíticas $dt/dv$ usadas como curvatura $H_a$ no CFW e no BFW. O módulo em Python puro é consumido uniformemente por MSA, FW, CFW, BFW, SUE, multiclasse, ODME, skims e camadas de saída, mantendo BPR (`0,15`, `4,0`) como padrão para retrocompatibilidade total.
- **D14 — Equilíbrio Estocástico do Usuário (SUE) por carregamento logit de Dial (`traffic/sue.py`, A2)**: Carregamento probabilístico de Dial (1971, sem enumeração de rotas) fechado iterativamente por MSA (Sheffi & Powell, 1982) com parâmetro de dispersão $\theta > 0$ em $1/\text{min}$ (padrão `1,0`). A eficiência dos arcos usa a ordem de fechamento do Dijkstra (`rank[i] < rank[j]`), coincidindo com $d(i) < d(j)$ sob custos positivos e garantindo um DAG topológico mesmo com arcos de custo zero (conectores e movimentos sem penalidade), com acumulação *log-sum-exp* para estabilidade numérica e parada por gap relativo de fluxo ($\sum |y_a - x_a| / \sum x_a$). Restrito a classe única; ODME e *select-link* recusam SUE explicitamente por não haver registro de pesos AoN.
- **D15 — Expansão seletiva de interseções (`traffic/movimentos.py`, A3)**: Proibições de conversão (`de_link` → `para_link`, com `penalidade_s` vazia ⇒ proibido) e penalidades fixas por controle (`sem_controle`, `pare`, `rotatoria`, `semaforo`, `preferencial` — classificados por ângulo de deflexão em `frente`/`direita`/`esquerda`/`retorno`) ou regra explícita dividem **apenas os nós** com controle efetivo ou regra válida em nós virtuais de chegada/saída ligados por arcos virtuais (`scope='movimento'`, `length=0`, `t0=penalidade_s/60`, `bpr_alpha=0`). Movimentos proibidos são omitidos, `arc_id` dos arcos reais é preservado e conectores de centróide ficam livres. Movimentos não entram na camada de links e são publicados em `<tabela>_movimentos` (com `atraso_intersecoes_veic_h` no `_resumo`). A seletividade evita a multiplicação de ~5× nos arcos e ~8× nos nós medida no pior caso (100 % dos nós expandidos em ~50 000 arcos).
- **D16 — Capacidade e padrões por classe funcional urbana (`traffic/params.py` / `traffic/network.py`, A4)**: Reconhece as 9 classes funcionais urbanas da hierarquia OSM `highway` (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `unclassified`, `residential`, `living_street`, `service`, normalizando `*_link` para a classe base) via `classe_funcional` (`classe_funcional`, `highway`, `fclass`, `hierarquia`, `classe_via`). Quando reconhecida e `capacidade` não é informada (`0`), calcula $C = C_{\text{faixa}}(\text{classe}) \times \text{lanes}$ e marca `escopo='urbano'` em vez do HCM rodoviário; `lanes`, `vel_livre` e `capacidade > 0` da camada, do complemento ou do usuário sempre prevalecem. A velocidade de fluxo livre padrão de cada classe segue o limite do CTB (Lei nº 9.503/1997, art. 61, § 1º, I); a capacidade por faixa é o padrão de macromodelo do plugin, **sem fonte nacional publicada** (pendência declarada em [Métodos §13](referencia/metodos.md#13-capacidade-por-classe-funcional-urbana)). Os valores da tabela entram com proveniência `padrao` (D7); o usuário pode substituí-los por um CSV (`classe,lanes,vel_livre,cap_faixa`, células vazias mantêm o padrão), e o valor vindo do CSV entra com proveniência `usuario`.
- **D17 — Malha urbana OSM via GISBR e consolidação de interseções (`traffic/malha_osm.py` + `traffic/osm_urbano.py`)**: A malha OSM é uma **opção exclusiva** do painel (*Tipo de malha* = `Urbana OSM (Overpass)`); ela **não se soma** à SNV/DER, porque o OSM já traz as rodovias e somar as duas duplicaria vias (com `osm` selecionado, a lista de fontes oficiais fica desabilitada). O plugin não usa o pipeline por município do GISBR nem a verificação geométrica dele: chama direto as peças puras `gisbr.core.connectors.osm.fetch_overpass_json` (uma consulta Overpass por limite) e `gisbr.core.osm_topologia.constroi_arcos`. O payload tem cache local (`~/.cache/desire-lines/osm`, chave = hash do bbox, validade de 30 dias). `lanes`, `maxspeed` e `oneway` saem das **tags do way no payload**, não do arco do GISBR: `highway` → `classe_funcional`; `lanes` por sentido (`lanes:forward`/`lanes:backward`, ou `ceil(lanes/2)` em mão dupla); `maxspeed` em km/h (`mph` convertido; valor não numérico, como `BR:urban`, vira nulo). Campo ausente fica **nulo**, e a cascata de parâmetros (D7) cai no padrão da classe com proveniência `padrao`; valor do OSM entra como `oficial`. A contagem de vias sem `lanes`/`maxspeed` vai para a mensagem final e para o log. Depois do filtro dos arcos veiculares pelo polígono do limite, `consolidar_intersecoes` une (union-find) nós de junção (grau não dirigido ≥ 3) ligados por arco de até 20 m (valor fixo no painel), com guarda de diâmetro do grupo ≤ 2 × raio para não encadear uma avenida de trechos curtos; o grupo vira um nó no centroide, os arcos internos saem e as pontas dos externos vão para o centroide. A saída é a tabela `malha_osm_<recorte>` no GeoPackage de saída, em CRS métrico (UTM da região ou SIRGAS 2000 / Brazil Albers), com `link_id`, `osm_way_id`, `fonte`, `name`, `classe_funcional`, `lanes`, `vel_livre` e `mao_unica`. Sem os módulos do GISBR (versão antiga), o botão fica desabilitado e a mensagem diz para atualizar o GisBR (`gisbr_bridge.osm_disponivel()`).
- **D18 — Grafo enxuto e contração exata de nós de grau 2 (`traffic/graph.py` + `traffic/contracao.py`)**: O D4 continua valendo (grafo próprio em Python, sem `QgsGraph`), mas o `graph.py` passou a mapear nós para inteiros, com adjacência e custos em listas planas e buffers reutilizados no Dijkstra, sem mudar a API pública; `anchor_centroids` usa índice em grade espacial para achar o link mais próximo. Sobre isso, `contracao.contrair` funde cadeias `a→n→b` num arco único, com `length` e `t0` somados, geometria concatenada e a lista dos `arc_id` originais. A contração é **exata por construção**, e só ocorre quando todas as condições valem: o nó não é protegido (âncora de centroide ou ponta de arco virtual); tem exatamente dois vizinhos, em passagem pura de mão única ou dupla; todos os arcos incidentes são reais (fora de `VIRTUAL_SCOPES`); e os arcos fundidos têm **mesma capacidade, mesma função de atraso e mesmos parâmetros**, com função proporcional a `t0` (BPR ou cônica). Como $\sum t_i(v) = (\sum t_{0,i})\,\phi(v/c)$ nesse caso, caminhos mínimos, função de Beckmann, gap e busca linear são idênticos aos da malha original; os fluxos são **expandidos para os arcos originais antes de qualquer saída**. **Akçelik nunca é contraída** (a parcela de atraso aditiva não é proporcional a `t0`). A contração vale **só para a alocação** (AoN, MSA, FW, CFW e BFW, em classe única e multiclasse) e para o modelo gravitacional; **SUE, ODME, calibração, *select link* e skims rodam na malha original** (o SUE, com aviso no log). O checkbox *Contrair nós de grau 2* vem ligado por padrão, e o resumo `<tabela>_resumo` registra `arcos_antes` e `arcos_depois`. Medições em [Métodos §5](referencia/metodos.md#5-envelope-de-desempenho-decisao-d4).
- **D19 — Conectores urbanos (`traffic/network.py`, `anchor_centroids`)**: `anchor_centroids` ganhou `n_conectores` e `classes_proibidas`, cujos padrões (`1` e vazio) reproduzem exatamente o resultado anterior. Com `classes_proibidas`, links cuja `classe_funcional` normalizada (nome exato, com ou sem `_link`, ou classe base) esteja no conjunto não recebem âncora; zona sem link elegível vai para o relatório de não conectadas, nunca liga longe em silêncio. Com `n_conectores = k > 1`, a zona ancora nos `k` links elegíveis mais próximos (links e nós de âncora distintos), com **peso igual**, e a demanda é **dividida por sub-zonas**: o conector `i` da zona `z` tem nó virtual próprio `(CONNECTOR_LINK_ID, z, i)` e `expandir_od_conectores` expande cada par OD em `demanda / (k_o × k_d)` por par de sub-zonas, conservando o total. As saídas por zona são reagregadas por `agregar_por_zona` (média ponderada nos skims, soma no *select link*). **ODME exige `k = 1`**: o painel avisa e bloqueia. Para redes urbanas, recomenda-se proibir `motorway,trunk,motorway_link,trunk_link` como classes de conector.
- **D20 — GMNS (`traffic/gmns.py`)**: Importa `node.csv` + `link.csv` (+ `movement.csv` opcional) e exporta a rede e o resultado, só com a stdlib (`csv`) e sem usar nem copiar código do osm2gmns (GPL-3): só o formato dos arquivos é adotado, e um teste usa uma fixture real do osm2gmns em `test/data/gmns_osm2gmns/`. Cada link GMNS é direcionado e vira uma feição de mão única; `free_speed` (km/h) → `vel_livre`; `lanes` → `lanes`; `capacity` é **veíc/h por faixa** (convenção GMNS) e vira `capacidade` = `capacity × lanes` (veíc/h por sentido). A classe vem de `facility_type`/`link_type_name` **textual** (classe OSM reconhecida); um `link_type` numérico não é interpretado. Links cujo `allowed_uses` não inclui `auto` são descartados e contados; sem `geometry` (WKT), usa-se a reta entre os nós. `movement.csv` vira regras de proibição/penalidade da D15. Os parâmetros vindos do arquivo têm proveniência `usuario`, mas isso depende da propriedade de camada `desire_lines/origem = gmns`, gravada **no projeto QGIS e não no GeoPackage**: reabrir só o GPKG num projeto novo volta a `oficial` (limitação declarada). A importação (GMNS é WGS84) reprojeta de EPSG:4326 para um CRS métrico (UTM da zona ou SIRGAS 2000 / Brazil Albers, mesma regra da malha OSM) e grava as camadas `malha_gmns_<pasta>` e, havendo `movement.csv`, `regras_gmns_<pasta>`. A exportação (opção *Exportar GMNS*, após a alocação) grava `node.csv` e `link.csv` com `volume`, `vc`, `escopo` e `t0` como colunas extras na pasta `<nome do GeoPackage>_gmns_<tabela>`; ela **inclui os pedaços de link criados pelas âncoras de centroides** (sufixo `_p<k>` no id) e **não exporta regras de conversão**.
