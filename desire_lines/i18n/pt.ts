<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1">
<context>
    <name>DesireLines</name>
    <message>
        <location filename="../desirelines.py" line="296"/>
        <source>&amp;Desire Lines</source>
        <translation>&amp;Desire Lines</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="183"/>
        <source>Desire Lines</source>
        <translation>Desire Lines</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="190"/>
        <source>Macro-simulation (Highway)</source>
        <translation>Macrossimulação (Rodoviário)</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="229"/>
        <source>Desire Lines — GISBR</source>
        <translation>Desire Lines — GISBR</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="230"/>
        <source>Other plugin features remain available without it.</source>
        <translation>Outras funções do plugin continuam disponíveis sem ele.</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="234"/>
        <source>Open Plugin Manager</source>
        <translation>Abrir Gerenciador de Complementos</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="238"/>
        <source>Not now</source>
        <translation>Agora não</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="243"/>
        <source>Don&apos;t show again</source>
        <translation>Não mostrar novamente</translation>
    </message>
</context>
<context>
    <name>DesireLinesDialog</name>
    <message>
        <location filename="../desirelines_dialog.py" line="140"/>
        <source>Layer {!r} not found. {}</source>
        <translation>Camada {!r} não encontrada. {}</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="184"/>
        <source>Select a CSV matrix file first.</source>
        <translation>Selecione primeiro um arquivo CSV de matriz.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="190"/>
        <source>pandas is required for wide-to-long conversion. Install it in the QGIS Python environment and reload the plugin.</source>
        <translation>O pandas é necessário para a conversão de formato largo para longo. Instale-o no ambiente Python do QGIS e recarregue o plugin.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="226"/>
        <source>Select a vector file first.</source>
        <translation>Selecione primeiro um arquivo vetorial.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="231"/>
        <source>Layer failed to load!</source>
        <translation>Falha ao carregar a camada!</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="315"/>
        <source>Invalid layer or field name: {!r}. Use letters (including accents), digits, spaces, underscores, dots or hyphens — no quotes or semicolons.</source>
        <translation>Nome de camada ou campo inválido: {!r}. Use letras (inclusive acentuadas), dígitos, espaços, sublinhados, pontos ou hífens — sem aspas ou ponto e vírgula.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="355"/>
        <source>Generating desire lines…</source>
        <translation>Gerando linhas de desejo…</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="434"/>
        <source>Need at least 3 valid centroids to build a Delaunay network.</source>
        <translation>São necessários pelo menos 3 centroides válidos para construir uma rede de Delaunay.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="446"/>
        <source>source CRS is already metric</source>
        <translation>o SRC de origem já é métrico</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="448"/>
        <source>auto UTM zone {} (EPSG:{})</source>
        <translation>zona UTM automática {} (EPSG:{})</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="451"/>
        <source>Brazil Albers (EPSG:{})</source>
        <translation>Albers Brasil (EPSG:{})</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="454"/>
        <source>could not determine a metric CRS automatically; reproject the centroids to a metric system (UTM) and try again</source>
        <translation>não foi possível determinar um SRC métrico automaticamente; reprojete os centroides para um sistema métrico (UTM) e tente novamente</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="486"/>
        <source>No OD pairs matched the centroid ids. Check that Origin, Destination and Traffic ID refer to the same id scheme.</source>
        <translation>Nenhum par OD correspondeu aos ids dos centroides. Verifique se Origem, Destino e ID de Tráfego usam o mesmo esquema de id.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="493"/>
        <source>Allocating (AoN over Delaunay)…</source>
        <translation>Alocando (AoN sobre Delaunay)…</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="513"/>
        <source>{} unreachable (disconnected graph)</source>
        <translation>{} inacessível(is) (grafo desconectado)</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="516"/>
        <source>{} matrix rows had unknown ids</source>
        <translation>{} linha(s) da matriz com ids desconhecidos</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="518"/>
        <source>{} skipped</source>
        <translation>{} ignorado(s)</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="520"/>
        <source>AoN done: {} pairs allocated over {} edges using {}{}</source>
        <translation>AoN concluído: {} pares alocados em {} arestas usando {}{}</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="161"/>
        <source>The matrix file {} has no data rows.</source>
        <translation>O arquivo da matriz {} não tem linhas de dados.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="166"/>
        <source>Could not split the matrix into columns using the delimiter {!r}. Header read: {!r}. Save the CSV with &quot;;&quot; &quot;,&quot; or TAB as the delimiter.</source>
        <translation>Não foi possível separar a matriz em colunas usando o delimitador {!r}. Cabeçalho lido: {!r}. Salve o CSV com &quot;;&quot; &quot;,&quot; ou TAB como delimitador.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="171"/>
        <source>In a wide (square) matrix the first column must hold the origin zones and be named OD (found {!r}).</source>
        <translation>Na matriz larga (quadrada) a primeira coluna deve conter as zonas de origem e se chamar OD (encontrado {!r}).</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog.py" line="176"/>
        <source>Non-numeric value {!r} in the matrix (row {}, column {!r}).</source>
        <translation>Valor não numérico {!r} na matriz (linha {}, coluna {!r}).</translation>
    </message>
</context>
<context>
    <name>DesireLinesDialogBase</name>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="338"/>
        <source>Desire Lines</source>
        <translation>Gerar Linhas de Desejo</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="29"/>
        <source>Origin/Destination Matrix</source>
        <translation>Matriz Origem/Destino</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="42"/>
        <source>Origin/Destination Matrix (csv format)</source>
        <translation>Matriz Origem/Destino (formato csv)</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="54"/>
        <source>Read CSV</source>
        <translation>Ler CSV</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="61"/>
        <source>Travel Demand Matrix format</source>
        <translation>Formato da Matriz de Demanda de Viagens</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="90"/>
        <source>Traffic zone (shp or gpkg format)</source>
        <translation>Zona de tráfego (formato shp ou gpkg)</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="102"/>
        <source>Read Vector</source>
        <translation>Ler Vetor</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="124"/>
        <source>…or assign an existing traffic-zones layer from the project (leave empty to use the imported file above):</source>
        <translation>…ou selecione uma camada de zonas de tráfego já existente no projeto (deixe em branco para usar o arquivo importado acima):</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="139"/>
        <source>Add Centroids to Traffic Zones</source>
        <translation>Adicionar Centroides às Zonas de Tráfego</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="168"/>
        <source>Output GeoPackage</source>
        <translation>GeoPackage de Saída</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="386"/>
        <source>Matrix</source>
        <translation>Matriz</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="400"/>
        <source>Centroids</source>
        <translation>Centroides</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="420"/>
        <source>Origin</source>
        <translation>Origem</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="434"/>
        <source>Traffic ID</source>
        <translation>ID de Tráfego</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="454"/>
        <source>Destination</source>
        <translation>Destino</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="292"/>
        <source>Value to Desire Lines</source>
        <translation>Valor para Linhas de Desejo</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="361"/>
        <source>AoN (Delaunay)</source>
        <translation>AoN (Delaunay)</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="370"/>
        <source>All-or-Nothing allocation over a simplified Delaunay network built on the zone centroids. The whole flow of each OD pair follows its single least-cost path. This is a topological abstraction of demand over zone neighbourhood — not a real road-network loading.</source>
        <translation>Alocação Tudo-ou-Nada (AoN) sobre uma rede de Delaunay simplificada, construída a partir dos centroides das zonas. Todo o fluxo de cada par OD segue seu único caminho de menor custo. É uma abstração topológica da demanda sobre a vizinhança das zonas — não é um carregamento real da rede viária.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="471"/>
        <source>Value (flow)</source>
        <translation>Valor (fluxo)</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="483"/>
        <source>Keep both travel directions per segment as separate fields (flow_ab = volume along the drawn A→B direction, flow_ba = the reverse). Unchecked: a single flow field with the combined total.</source>
        <translation>Manter os dois sentidos de viagem por segmento como campos separados (flow_ab = volume no sentido A→B do traçado, flow_ba = o sentido inverso). Desmarcado: um único campo de fluxo com o total combinado.</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="486"/>
        <source>Split by direction (flow_ab / flow_ba)</source>
        <translation>Dividir por sentido (flow_ab / flow_ba)</translation>
    </message>
    <message>
        <location filename="../desirelines_dialog_base.ui" line="527"/>
        <source>Allocate (AoN)</source>
        <translation>Alocar (AoN)</translation>
    </message>
</context>
<context>
    <name>DesireLinesTrafficPanel</name>
    <message>
        <location filename="../traffic_panel_base.ui" line="14"/>
        <source>Desire Lines — Macro-simulation (Highway)</source>
        <translation>Desire Lines — Macrossimulação (Rodoviário)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="21"/>
        <source>The GisBR plugin is required to download the official highway network.</source>
        <translation>O plugin GisBR é necessário para baixar a malha rodoviária oficial.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="31"/>
        <source>Scope: rural/interurban highways (HCM ch. 12 and 15). Urban stretches are flagged escopo='urbano' — urban capacity follows a different procedure and is out of scope.</source>
        <translation>Escopo: rodovias rurais/interurbanas (HCM cap. 12 e 15). Trechos urbanos são marcados com escopo='urbano' — a capacidade em área urbana segue outro procedimento e está fora do escopo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="69"/>
        <source>Network</source>
        <translation>Rede</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="75"/>
        <source>Use an existing layer</source>
        <translation>Usar uma camada existente</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="85"/>
        <source>Highway layer</source>
        <translation>Camada da malha rodoviária</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="95"/>
        <source>Link id field (optional)</source>
        <translation>Campo de id do link (opcional)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="109"/>
        <source>Download via GisBR (official SNV/DER network)</source>
        <translation>Baixar via GisBR (malha oficial SNV/DER)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="116"/>
        <source>State (UF)</source>
        <translation>Estado (UF)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="304"/>
        <source>Assignment</source>
        <translation>Alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="310"/>
        <source>OD matrix</source>
        <translation>Matriz OD</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="320"/>
        <source>Origin</source>
        <translation>Origem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="330"/>
        <source>Destination</source>
        <translation>Destino</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="340"/>
        <source>Demand (veh/h)</source>
        <translation>Demanda (veíc/h)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="350"/>
        <source>Centroids</source>
        <translation>Centroides</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="360"/>
        <source>Traffic id</source>
        <translation>Id de tráfego</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="370"/>
        <source>Max connector (m)</source>
        <translation>Conector máx. (m)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="478"/>
        <source>Connectors per zone</source>
        <translation>Conectores por zona</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="482"/>
        <source>Connectors between each centroid and the network (decision 6). With more than one, the zone anchors at up to that many distinct points and its demand splits evenly across the sub-zones (CONNECTOR_LINK_ID, z, i); ODME is not supported with more than one.</source>
        <translation>Conectores entre cada centróide e a malha (decisão 6). Com mais de um, a zona ancora em até esse número de pontos distintos e sua demanda se divide igualmente entre as sub-zonas (CONNECTOR_LINK_ID, z, i); a ODME não é suportada com mais de um.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="503"/>
        <source>Classes forbidden for connector</source>
        <translation>Classes proibidas para conector</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="507"/>
        <source>e.g. motorway, motorway_link</source>
        <translation>ex.: motorway, motorway_link</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="511"/>
        <source>Functional classes (comma, semicolon or space separated) that cannot receive a centroid connector, e.g. motorway, motorway_link. Empty: every link is eligible.</source>
        <translation>Classes funcionais (separadas por vírgula, ponto e vírgula ou espaço) que não podem receber conector de centróide, ex.: motorway, motorway_link. Vazio: todo link é elegível.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="445"/>
        <source>Method</source>
        <translation>Método</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="456"/>
        <source>All-or-Nothing (no capacity restraint)</source>
        <translation>All-or-Nothing (sem restrição de capacidade)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="461"/>
        <source>Equilibrium MSA + BPR</source>
        <translation>Equilíbrio MSA + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="484"/>
        <source>Iterations</source>
        <translation>Iterações</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="504"/>
        <source>Gap tolerance</source>
        <translation>Tolerância de gap</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="270"/>
        <source>Compute capacity</source>
        <translation>Calcular capacidade</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="573"/>
        <source>Assign</source>
        <translation>Alocar</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="195"/>
        <source>HCM parameters (default, or override globally / by field)</source>
        <translation>Parâmetros HCM (padrão, ou sobrescritos globalmente / por campo)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="130"/>
        <source>Download area</source>
        <translation>Área de download</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="140"/>
        <source>Region</source>
        <translation>Região</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="466"/>
        <source>Equilibrium Frank-Wolfe + BPR</source>
        <translation>Equilíbrio Frank-Wolfe + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="150"/>
        <source>Sources</source>
        <translation>Fontes</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="160"/>
        <source>Download network</source>
        <translation>Baixar malha</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="43"/>
        <source>Output GeoPackage</source>
        <translation>GeoPackage de saída</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="185"/>
        <source>Capacity</source>
        <translation>Capacidade</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="597"/>
        <source>Calibration</source>
        <translation>Calibração</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="607"/>
        <source>Calibration with traffic counts (GEH)</source>
        <translation>Calibração com contagens de tráfego (GEH)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="613"/>
        <source>Assignment layer</source>
        <translation>Camada de alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="623"/>
        <source>Count posts</source>
        <translation>Postos de contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="633"/>
        <source>Count field</source>
        <translation>Campo da contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="643"/>
        <source>Post id field</source>
        <translation>Campo de id do posto</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="653"/>
        <source>Max. snapping distance</source>
        <translation>Distância máxima de casamento</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="676"/>
        <source>Model → count factor</source>
        <translation>Fator modelo → contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="769"/>
        <source>Calibrate</source>
        <translation>Calibrar</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="203"/>
        <source>Complementary data (optional)</source>
        <translation>Dados complementares (opcional)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="209"/>
        <source>Complementary layer</source>
        <translation>Camada complementar</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="226"/>
        <source>Max. distance</source>
        <translation>Distância máxima</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="245"/>
        <source> m</source>
        <translation> m</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="393"/>
        <source>Connector speed (km/h)</source>
        <translation>Velocidade do conector (km/h)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="419"/>
        <source>Connector capacity (veh/h)</source>
        <translation>Capacidade do conector (veic/h)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="550"/>
        <source>Assignment parameters (BPR, free flow and topology)</source>
        <translation>Parâmetros de alocação (BPR, fluxo livre e topologia)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="776"/>
        <source>Export calibrated OD matrix</source>
        <translation>Exportar matriz OD calibrada</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="779"/>
        <source>OD matrix of the Assignment tab multiplied by the factor of the last calibration. With MSA/Frank-Wolfe the assigned volumes are not exactly proportional to the demand — re-run the assignment to check.</source>
        <translation>Matriz OD da aba Alocação multiplicada pelo fator da última calibração. Com MSA/Frank-Wolfe os volumes alocados não são exatamente proporcionais à demanda — rode a alocação de novo para conferir.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="705"/>
        <source>OD matrix estimation (ODME)</source>
        <translation>Estimação da matriz OD (ODME)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="711"/>
        <source>Outer iterations (re-assignment)</source>
        <translation>Iterações externas (realocação)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="731"/>
        <source>Gradient iterations per assignment</source>
        <translation>Iterações de gradiente por alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="786"/>
        <source>Estimate OD matrix (ODME)</source>
        <translation>Estimar matriz OD (ODME)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="789"/>
        <source>Adjusts the Assignment-tab OD matrix so that assigned volumes match the counts (Spiess gradient). Empty cells stay empty and pairs that cross no count post are unchanged. Writes table matriz_od_odme and layer alocacao_odme.</source>
        <translation>Ajusta a matriz OD da aba Alocação para que os volumes alocados se aproximem das contagens (gradiente de Spiess). Células vazias continuam vazias e pares que não passam por nenhum posto não mudam. Grava a tabela matriz_od_odme e a camada alocacao_odme.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="530"/>
        <source>Scenario name (optional)</source>
        <translation>Nome do cenário (opcional)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="537"/>
        <source>e.g. base, proposed</source>
        <translation>ex.: base, proposto</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="540"/>
        <source>Appended to the output table name (alocacao_&lt;method&gt;_&lt;name&gt;), so several scenarios can live in the same GeoPackage.</source>
        <translation>Acrescentado ao nome da tabela de saída (alocacao_&lt;método&gt;_&lt;nome&gt;), para que vários cenários convivam no mesmo GeoPackage.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="813"/>
        <source>Scenarios</source>
        <translation>Cenários</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="823"/>
        <source>Scenario comparison</source>
        <translation>Comparação de cenários</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="829"/>
        <source>Base layer</source>
        <translation>Camada base</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="839"/>
        <source>Base name</source>
        <translation>Nome da base</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="870"/>
        <source>empty = layer name</source>
        <translation>vazio = nome da camada</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="853"/>
        <source>Proposed layer</source>
        <translation>Camada proposta</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="863"/>
        <source>Proposed name</source>
        <translation>Nome do proposto</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="877"/>
        <source>Rows in the largest-changes sheet</source>
        <translation>Linhas na folha de maiores variações</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="915"/>
        <source>Compare and build layout</source>
        <translation>Comparar e montar layout</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="918"/>
        <source>Compares the two assignment layers arc by arc (same arc_id) and builds a 5-sheet print layout.</source>
        <translation>Compara as duas camadas de alocação arco a arco (mesmo arc_id) e monta um layout de impressão de 5 folhas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="471"/>
        <source>Equilibrium conjugate Frank-Wolfe (CFW) + BPR</source>
        <translation>Equilíbrio Frank-Wolfe conjugado (CFW) + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="476"/>
        <source>Equilibrium biconjugate Frank-Wolfe (BFW) + BPR</source>
        <translation>Equilíbrio Frank-Wolfe biconjugado (BFW) + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="609"/>
        <source>OSM turn restrictions (.osm / Overpass .json)</source>
        <translation>Restrições de conversão OSM (.osm / Overpass .json)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="616"/>
        <source>Optional OSM XML (.osm/.xml) or Overpass JSON (.json) file. Only type=restriction relations with a &apos;via&apos; node are read (multi-arc &apos;via&apos; ways are ignored with a warning). User turn rules take precedence over OSM restrictions.</source>
        <translation>Arquivo opcional OSM XML (.osm/.xml) ou Overpass JSON (.json). Apenas relações type=restriction com nó &apos;via&apos; são lidas (vias &apos;via&apos; com múltiplos arcos são ignoradas com aviso). As regras de conversão do usuário têm precedência sobre as restrições do OSM.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="623"/>
        <source>Flow-dependent intersection delay (Akçelik approach)</source>
        <translation>Atraso dependente do fluxo em interseções (aproximação Akçelik)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="629"/>
        <source>Adds a flow-dependent Akçelik approach delay arc per arriving link at controlled intersections (in addition to fixed turn penalties). Default approach capacity / J: semaforo 900 veh/h (J=0.8), pare 450 veh/h (J=0.8), preferencial 700 veh/h (J=0.4), rotatoria 1200 veh/h (J=0.4); sem_controle has no approach arc. Override per intersection with columns &apos;cap_aprox&apos; (or &apos;capacidade_aprox&apos;) and &apos;j_aprox&apos; (or &apos;akcelik_j&apos;).</source>
        <translation>Adiciona um arco de atraso de aproximação Akçelik dependente do fluxo por link de chegada em interseções controladas (além das penalidades fixas de conversão). Capacidade padrão de aproximação / J: semaforo 900 veíc/h (J=0,8), pare 450 veíc/h (J=0,8), preferencial 700 veíc/h (J=0,4), rotatoria 1200 veíc/h (J=0,4); sem_controle não recebe arco de aproximação. Sobrescreva por interseção com as colunas &apos;cap_aprox&apos; (ou &apos;capacidade_aprox&apos;) e &apos;j_aprox&apos; (ou &apos;akcelik_j&apos;).</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="116"/>
        <source>Network type</source>
        <translation>Tipo de malha</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="123"/>
        <source>Choose between the official SNV/DER highway network or the urban OpenStreetMap (Overpass) street network.</source>
        <translation>Escolha entre a malha rodoviária oficial SNV/DER ou a malha viária urbana do OpenStreetMap (Overpass).</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="220"/>
        <source>Class table (CSV)</source>
        <translation>Tabela de classes (CSV)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="227"/>
        <source>Optional CSV file with columns classe,lanes,vel_livre,cap_faixa (comma or semicolon separated) to override default lanes, free-flow speed and capacity per lane by urban functional class.</source>
        <translation>Arquivo CSV opcional com as colunas classe,lanes,vel_livre,cap_faixa (separado por vírgula ou ponto e vírgula) para sobrescrever os padrões de faixas, velocidade de fluxo livre e capacidade por faixa por classe funcional urbana.</translation>
    </message>
</context>
<context>
    <name>TrafficAssignmentPanel</name>
    <message>
        <location filename="../traffic_panel.py" line="251"/>
        <source>no</source>
        <translation>não</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="251"/>
        <source>yes</source>
        <translation>sim</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1647"/>
        <source>Could not fetch the highway network from GisBR: {}</source>
        <translation>Falha ao obter a malha rodoviária do GisBR: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1750"/>
        <source>Could not clip the network to the study area ({}); using the full mesh.</source>
        <translation>Não foi possível recortar a malha pela área de estudo ({}); usando a malha completa.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1783"/>
        <source>The highway network is empty after clipping.</source>
        <translation>A malha rodoviária ficou vazia após o recorte.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1794"/>
        <source>{} of {} arcs dropped for null or invalid capacity.</source>
        <translation>{} de {} arcos descartados por capacidade nula ou inválida.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1799"/>
        <source>No arc has a valid capacity; check the HCM parameters.</source>
        <translation>Nenhum arco tem capacidade válida; revise os parâmetros HCM.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1828"/>
        <source>No centroid could be connected to the highway network (nearest node farther than {:.0f} m).</source>
        <translation>Nenhum centróide pôde ser conectado à malha rodoviária (nó mais próximo além de {:.0f} m).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2011"/>
        <source>{} urban arc(s): HCM highway capacity does not apply to urban crossings — read those with care</source>
        <translation>{} arco(s) urbano(s): a capacidade HCM rodoviária não se aplica a travessias urbanas — leia esses trechos com ressalva</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2186"/>
        <source>Computing HCM capacity…</source>
        <translation>Calculando capacidade HCM…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2209"/>
        <source>Capacity computed for {} directed arcs — {}</source>
        <translation>Capacidade calculada para {} arcos direcionados — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2247"/>
        <source>The centroids layer has no usable geometry.</source>
        <translation>A camada de centróides não tem geometria utilizável.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2359"/>
        <source>Assigning traffic ({})…</source>
        <translation>Alocando tráfego ({})…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2321"/>
        <source>No OD pair matches the connected centroids. Check that Origin, Destination and Traffic id use the same id scheme.</source>
        <translation>Nenhum par OD corresponde aos centróides conectados. Verifique se Origem, Destino e Id de tráfego usam o mesmo esquema de identificação.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2420"/>
        <source>Traffic assignment failed: {}</source>
        <translation>Falha ao executar a alocação de tráfego: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2433"/>
        <source>gap: n/a — AoN does not feed capacity back into cost, so v/c above 1 diagnoses overload, not equilibrium</source>
        <translation>gap: n/a — o AoN não realimenta a capacidade no custo, então v/c acima de 1 é diagnóstico de sobrecarga, não equilíbrio</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2445"/>
        <source>final gap: {:.4f} in {} iteration(s)</source>
        <translation>gap final: {:.4f} em {} iteração(ões)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2967"/>
        <source>{} matrix rows had unknown ids</source>
        <translation>{} linha(s) da matriz com ids desconhecidos</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2450"/>
        <source>{} pairs unreachable (disconnected network)</source>
        <translation>{} pares inalcançáveis (rede desconexa)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2468"/>
        <source>{} done: {} pairs allocated over {} arcs — {}</source>
        <translation>{} concluído: {} pares alocados sobre {} arcos — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="135"/>
        <source>Centroid extent (+ radius)</source>
        <translation>Extensão dos centroides (+ raio)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="135"/>
        <source>Whole state</source>
        <translation>UF inteira</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="135"/>
        <source>Metropolitan area</source>
        <translation>Região Metropolitana</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="135"/>
        <source>Micro-region</source>
        <translation>Microrregião</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="135"/>
        <source>Meso-region</source>
        <translation>Mesorregião</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="135"/>
        <source>Health macro-region</source>
        <translation>Macrorregião de saúde</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2059"/>
        <source>Could not obtain region extent: {}</source>
        <translation>Não foi possível obter a extensão da região: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1711"/>
        <source>Could not reproject the highway network to a metric CRS: {}</source>
        <translation>Falha ao reprojetar a malha rodoviária para um CRS métrico: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1716"/>
        <source>Highway network reprojected from {} to {} for metric computations.</source>
        <translation>Malha rodoviária reprojetada de {} para {} para os cálculos métricos.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1662"/>
        <source>The {} layer is labelled {} (projected, metres) but its coordinates look like degrees. Set the layer CRS to the geographic one (e.g. EPSG:4326 or EPSG:4674) and run again.</source>
        <translation>A camada {} está rotulada {} (projetado, metros), mas as coordenadas parecem graus. Defina o SRC da camada como o geográfico (ex.: EPSG:4326 ou EPSG:4674) e rode de novo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1670"/>
        <source>The {} layer is labelled {} (geographic, degrees) but its coordinates are out of the longitude/latitude range. Set the layer CRS to the projected one the coordinates are in and run again.</source>
        <translation>A camada {} está rotulada {} (geográfico, graus), mas as coordenadas estão fora da faixa de longitude/latitude. Defina o SRC da camada como o projetado em que as coordenadas estão e rode de novo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1685"/>
        <source>highway network</source>
        <translation>malha rodoviária</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1699"/>
        <source>centroids</source>
        <translation>centroides</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1833"/>
        <source>{} centroid(s) not connected to the highway network (nothing within {:.0f} m): zones {}.</source>
        <translation>{} centroide(s) não conectado(s) à malha rodoviária (nada a até {:.0f} m): zonas {}.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1841"/>
        <source>{} connector(s) longer than {:.0f} m: zones {}. Check the centroids or the network clip.</source>
        <translation>{} conector(es) com mais de {:.0f} m: zonas {}. Confira os centroides ou o recorte da malha.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1849"/>
        <source>Zones {} are anchored to the same network node; trips between them use only the connectors.</source>
        <translation>As zonas {} estão ancoradas no mesmo nó da malha; as viagens entre elas usam só os conectores.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1856"/>
        <source>Zones {} are anchored to the same highway link ({}).</source>
        <translation>As zonas {} estão ancoradas no mesmo trecho rodoviário ({}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1863"/>
        <source>{} centroid(s) anchored to the nearest node because the nearest link was ambiguous: zones {}.</source>
        <translation>{} centroide(s) ancorado(s) no nó mais próximo porque o trecho mais próximo era ambíguo: zonas {}.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2091"/>
        <source>Could not download the highway network: {}</source>
        <translation>Não foi possível baixar a malha rodoviária: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2113"/>
        <source>Highway network downloaded: {} segment(s) from {} source(s) into {}</source>
        <translation>Malha rodoviária baixada: {} trecho(s) de {} fonte(s) em {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2120"/>
        <source> — per-source report in the Message Log</source>
        <translation> — relatório por fonte no Registro de Mensagens</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2125"/>
        <source>{}: {} segment(s) kept ({} downloaded, {} outside the area, {} removed whole, {} trimmed, {:.0f} m removed)</source>
        <translation>{}: {} trecho(s) mantido(s) ({} baixado(s), {} fora da área, {} removido(s) por inteiro, {} aparado(s), {:.0f} m removidos)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2047"/>
        <source>Could not obtain the boundary of the area: {}</source>
        <translation>Não foi possível obter o limite da área: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2064"/>
        <source>Desire Lines — downloading the highway network ({})</source>
        <translation>Desire Lines — baixando malha rodoviária ({})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2074"/>
        <source>Downloading the highway network in the background…</source>
        <translation>Baixando a malha rodoviária em segundo plano…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2088"/>
        <source>Download cancelled</source>
        <translation>Download cancelado</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2099"/>
        <source>Could not load the downloaded network from {}</source>
        <translation>Não foi possível carregar a malha baixada de {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2117"/>
        <source> — {} removed as duplicates, {} trimmed, {} stitched</source>
        <translation> — {} removido(s) por duplicidade, {} aparado(s), {} costurado(s)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2141"/>
        <source>Stitching: {} node-to-node, {} T</source>
        <translation>Costura: {} nó-nó, {} T</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2173"/>
        <source>Phase times: download {}, merge {:.1f}s, stitch {:.1f}s, layer {:.1f}s (total {:.1f}s)</source>
        <translation>Tempos por fase: download {}, junção {:.1f}s, costura {:.1f}s, camada {:.1f}s (total {:.1f}s)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3145"/>
        <source>Calibrating assignment…</source>
        <translation>Calibrando alocação…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3860"/>
        <source>No valid count posts found.</source>
        <translation>Nenhum posto de contagem válido encontrado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3190"/>
        <source>without a link within {} m</source>
        <translation>sem trecho a até {} m</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3988"/>
        <source>met</source>
        <translation>atendido</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3988"/>
        <source>not met</source>
        <translation>não atendido</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3200"/>
        <source>Calibration: {n} posts{sem_link} — A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse} — DNIT criterion (≥60% A, ≥95% A+B): {status} (factor {factor})</source>
        <translation>Calibração: {n} postos{sem_link} — A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse} — critério DNIT (≥60% A, ≥95% A+B): {status} (fator {factor})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3176"/>
        <source>Calibration failed: {}</source>
        <translation>Falha na calibração: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4020"/>
        <source>{} count posts ignored (null, non-numeric or negative count)</source>
        <translation>{} postos de contagem ignorados (contagem nula, não numérica ou negativa)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3223"/>
        <source>Post {}: count {}, modeled {}, GEH {:.2f}</source>
        <translation>Posto {}: contagem {}, modelado {}, GEH {:.2f}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="217"/>
        <source>Parameter</source>
        <translation>Parâmetro</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="218"/>
        <source>Value where there is no data</source>
        <translation>Valor onde não há dado</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="272"/>
        <source>Fix</source>
        <translation>Fixar</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="220"/>
        <source>Layer field</source>
        <translation>Campo da camada</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1996"/>
        <source>parameters: {} official, {} complementary, {} default, {} set by the user</source>
        <translation>parâmetros: {} oficiais, {} complementares, {} padrão, {} definidos pelo usuário</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2008"/>
        <source>{} links with complementary data</source>
        <translation>{} trechos com dado complementar</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2148"/>
        <source>HCM fields filled from the official data: {}</source>
        <translation>Campos do HCM preenchidos pelo dado oficial: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2155"/>
        <source>HCM fields filled with default values (no data in the source): {}</source>
        <translation>Campos do HCM preenchidos com valor padrão (sem dado na fonte): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="345"/>
        <source>Shared with the Capacity/Assignment tab: it feeds both the HCM base capacity and the free-flow time.</source>
        <translation>Compartilhado com a aba Capacidade/Alocação: alimenta a capacidade-base do HCM e o tempo de fluxo livre.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3239"/>
        <source>Export calibrated OD matrix</source>
        <translation>Exportar matriz OD calibrada</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3239"/>
        <source>CSV files (*.csv)</source>
        <translation>Arquivos CSV (*.csv)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3262"/>
        <source>Could not export calibrated OD matrix: {}</source>
        <translation>Não foi possível exportar a matriz OD calibrada: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3268"/>
        <source>Calibrated OD matrix exported to {}: {} pair(s) (factor {})</source>
        <translation>Matriz OD calibrada exportada para {}: {} par(es) (fator {})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3272"/>
        <source>{} row(s) ignored (null or non-numeric demand)</source>
        <translation>{} linha(s) ignorada(s) (demanda nula ou não numérica)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3809"/>
        <source>Model → count factor must be positive.</source>
        <translation>O fator modelo → contagem deve ser positivo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3815"/>
        <source>Estimating OD matrix (ODME)…</source>
        <translation>Estimando matriz OD (ODME)…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3886"/>
        <source>No count post matched the highway network within {:.0f} m.</source>
        <translation>Nenhum posto de contagem casou com a malha rodoviária a até {:.0f} m.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3937"/>
        <source>ODME failed: {}</source>
        <translation>Falha no ODME: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4425"/>
        <source>ODME does not support multiple connectors per zone: set "Connectors per zone" back to 1 on the Assignment tab.</source>
        <translation>ODME não suporta vários conectores por zona: volte "Conectores por zona" para 1 na aba Alocação.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3976"/>
        <source> ({} excluded)</source>
        <translation> ({} excluído(s))</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3980"/>
        <source>{} matrix rows ignored (unknown ids or invalid demand)</source>
        <translation>{} linha(s) da matriz ignorada(s) (ids desconhecidos ou demanda inválida)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="88"/>
        <source>New link</source>
        <translation>Trecho novo</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="90"/>
        <source>Removed link</source>
        <translation>Trecho removido</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="92"/>
        <source>No change</source>
        <translation>Sem variação</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="94"/>
        <source>Worse LOS</source>
        <translation>LOS piorou</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="96"/>
        <source>Better LOS</source>
        <translation>LOS melhorou</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="98"/>
        <source>Same LOS</source>
        <translation>LOS igual</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="106"/>
        <source>Network length</source>
        <translation>Extensão da rede</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="108"/>
        <source>Vehicle-kilometres</source>
        <translation>Veículos·km (veíc·km)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="110"/>
        <source>Vehicle-hours</source>
        <translation>Veículos·hora (veíc·h)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="112"/>
        <source>Vehicle-hours of delay</source>
        <translation>Atraso total (veíc·h)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="114"/>
        <source>Average speed</source>
        <translation>Velocidade média</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="116"/>
        <source>Length with v/c &gt; 1</source>
        <translation>Extensão com v/c &gt; 1</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="118"/>
        <source>Maximum v/c</source>
        <translation>v/c máximo</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="294"/>
        <source>Desire Lines {0} — {1}</source>
        <translation>Desire Lines {0} — {1}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="297"/>
        <source>Sheet {0}/{1}</source>
        <translation>Folha {0}/{1}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="345"/>
        <source>Indicator</source>
        <translation>Indicador</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="345"/>
        <source>Unit</source>
        <translation>Unidade</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="417"/>
        <source>Base</source>
        <translation>Base</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="418"/>
        <source>Proposed</source>
        <translation>Proposto</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Δ</source>
        <translation>Δ</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Δ%</source>
        <translation>Δ%</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="365"/>
        <source>LOS</source>
        <translation>LOS</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="365"/>
        <source>Base (km)</source>
        <translation>Base (km)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="365"/>
        <source>Proposed (km)</source>
        <translation>Proposto (km)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="365"/>
        <source>Δ (km)</source>
        <translation>Δ (km)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="375"/>
        <source>n/a</source>
        <translation>n/d</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="404"/>
        <source>Layer: {0}</source>
        <translation>Camada: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="404"/>
        <source>Method: {0}</source>
        <translation>Método: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="404"/>
        <source>Iterations: {0}</source>
        <translation>Iterações: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="404"/>
        <source>Final gap: {0}</source>
        <translation>Gap final: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="404"/>
        <source>Links: {0}</source>
        <translation>Arcos: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="419"/>
        <source>New links: {0}</source>
        <translation>Trechos novos: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="419"/>
        <source>Removed links: {0}</source>
        <translation>Trechos removidos: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="427"/>
        <source>Volumes are in the unit of the OD matrix (peak-hour veh/h).</source>
        <translation>Os volumes estão na unidade da matriz OD (veíc/h de pico).</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="429"/>
        <source>Differences smaller than the convergence error (gap) are not conclusive.</source>
        <translation>Diferenças menores que o erro de convergência (gap) não são conclusivas.</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="436"/>
        <source>Warning: the scenarios were assigned with different methods; the comparison may be misleading.</source>
        <translation>Atenção: os cenários foram alocados com métodos diferentes; a comparação pode induzir a erro.</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="441"/>
        <source>Warning: an all-or-nothing (AoN) assignment ignores congestion and has no equilibrium; interpret the differences with care.</source>
        <translation>Atenção: a alocação tudo-ou-nada (AoN) ignora a congestão e não tem equilíbrio; interprete as diferenças com cautela.</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="445"/>
        <source>Notes</source>
        <translation>Observações</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="458"/>
        <source>Base: {0}</source>
        <translation>Base: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="458"/>
        <source>Proposed: {0}</source>
        <translation>Proposto: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="470"/>
        <source>v/c (LOS)</source>
        <translation>v/c (LOS)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="496"/>
        <source>Volume change</source>
        <translation>Variação de volume</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="506"/>
        <source>LOS change</source>
        <translation>Variação de LOS</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="520"/>
        <source>Change</source>
        <translation>Mudança</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="520"/>
        <source>Links</source>
        <translation>Arcos</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="520"/>
        <source>km</source>
        <translation>km</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Link</source>
        <translation>Trecho</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Dir.</source>
        <translation>Sentido</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Base vol.</source>
        <translation>Vol. base</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Proposed vol.</source>
        <translation>Vol. proposto</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Base v/c</source>
        <translation>v/c base</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>Proposed v/c</source>
        <translation>v/c proposto</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="546"/>
        <source>LOS base→proposed</source>
        <translation>LOS base→proposto</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="588"/>
        <source>The scenario layout requires QGIS 3.12 or newer.</source>
        <translation>O layout de cenários exige o QGIS 3.12 ou mais novo.</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="613"/>
        <source>Base: {0} × Proposed: {1}</source>
        <translation>Base: {0} × Proposto: {1}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="617"/>
        <source>Summary</source>
        <translation>Resumo</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="618"/>
        <source>Base × Proposed: v/c</source>
        <translation>Base × Proposto: v/c</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="619"/>
        <source>Volume change (Proposed − Base)</source>
        <translation>Variação de volume (Proposto − Base)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="620"/>
        <source>Level-of-service change</source>
        <translation>Variação do nível de serviço</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="621"/>
        <source>Largest changes</source>
        <translation>Maiores variações</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2453"/>
        <source>veh·h: {}; veh·km: {}</source>
        <translation>veíc·h: {}; veíc·km: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3024"/>
        <source>Choose the base and the proposed assignment layers.</source>
        <translation>Escolha as camadas de alocação base e proposta.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3029"/>
        <source>The base and the proposed layers must be different.</source>
        <translation>As camadas base e proposta devem ser diferentes.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3041"/>
        <source>Layer &quot;{}&quot; is not an assignment layer: {}</source>
        <translation>A camada &quot;{}&quot; não é uma camada de alocação: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3048"/>
        <source>Could not match the arcs: {}</source>
        <translation>Não foi possível casar os arcos: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3059"/>
        <source>Δ volume — {}</source>
        <translation>Δ volume — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3060"/>
        <source>LOS change — {}</source>
        <translation>Variação de LOS — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3095"/>
        <source>Scenarios — {}</source>
        <translation>Cenários — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3111"/>
        <source>Comparison saved, but the layout was not built: {}</source>
        <translation>Comparação salva, mas o layout não foi montado: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3119"/>
        <source>Scenario comparison failed: {}</source>
        <translation>A comparação de cenários falhou: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3129"/>
        <source>Comparison done: Δveh·h {}; Δveh·km {}; {} new and {} removed link(s); layout &quot;{}&quot;</source>
        <translation>Comparação concluída: Δveíc·h {}; Δveíc·km {}; {} trecho(s) novo(s) e {} removido(s); layout &quot;{}&quot;</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2438"/>
        <source>gap target not reached: final gap {} &gt; {} after {} iteration(s) — increase the iterations</source>
        <translation>gap-alvo não atingido: gap final {} &gt; {} após {} iteração(ões) — aumente as iterações</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="460"/>
        <source>Demand classes</source>
        <translation>Classes de demanda</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="465"/>
        <source>Empty table: single class (the demand field above). One row per class: multiclass equilibrium in PCE (passenger-car equivalents).</source>
        <translation>Tabela vazia: classe única (o campo de demanda acima). Uma linha por classe: equilíbrio multiclasse em UCP (unidades de carro de passeio).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="473"/>
        <source>Field</source>
        <translation>Campo</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2759"/>
        <source>PCE</source>
        <translation>UCP</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="473"/>
        <source>Heavy</source>
        <translation>Pesado</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="479"/>
        <source>PCE (UCP) is the passenger-car equivalent of one vehicle of the class. All classes share one cost: BPR on the total flow in PCE.</source>
        <translation>UCP é a unidade de carro de passeio equivalente a um veículo da classe. Todas as classes compartilham um só custo: BPR sobre o fluxo total em UCP.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="485"/>
        <source>Add class</source>
        <translation>Adicionar classe</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="486"/>
        <source>Remove class</source>
        <translation>Remover classe</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="487"/>
        <source>PNT preset</source>
        <translation>Preset PNT</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="488"/>
        <source>PNT = Pesquisa Nacional de Tráfego. Fills the three PNT classes (L, P_I, P_II) with the DNIT PCE values, the unit veh/day (AADT) and K = 0.10 (inferred from the DNIT capacity table). Editable.</source>
        <translation>PNT = Pesquisa Nacional de Tráfego. Preenche as três classes da PNT (L, P_I, P_II) com as UCP do DNIT, a unidade veíc/dia (VMDa) e K = 0,10 (inferido da tabela de capacidades do DNIT). Editável.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="507"/>
        <source>Matrix unit</source>
        <translation>Unidade da matriz</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="509"/>
        <source>veh/h (peak hour)</source>
        <translation>veíc/h (hora de pico)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="510"/>
        <source>veh/day (AADT)</source>
        <translation>veíc/dia (VMDa)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="512"/>
        <source>Peak-hour factor K</source>
        <translation>Fator de hora de pico K</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="518"/>
        <source>Peak-hour demand = K × daily/period demand (0 &lt; K ≤ 1). Required with veh/day or veh/period; 0 means &quot;not informed&quot; and blocks the run.</source>
        <translation>Demanda na hora de pico = K × demanda diária/do período (0 &lt; K ≤ 1). Obrigatório com veíc/dia ou veíc/período; 0 significa &quot;não informado&quot; e bloqueia a execução.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="724"/>
        <source>required</source>
        <translation>obrigatório</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="964"/>
        <source>Demand classes: row {0} has no field selected.</source>
        <translation>Classes de demanda: a linha {0} não tem campo selecionado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="968"/>
        <source>Demand classes: field &apos;{1}&apos; is used more than once (row {0}).</source>
        <translation>Classes de demanda: o campo '{1}' é usado mais de uma vez (linha {0}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="974"/>
        <source>Demand classes: row {0} (&apos;{1}&apos;) needs a PCE greater than zero.</source>
        <translation>Classes de demanda: a linha {0} ('{1}') precisa de UCP maior que zero.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1012"/>
        <source>The matrix unit is veh/day: set the peak-hour factor K (0 &lt; K ≤ 1) before running.</source>
        <translation>A unidade da matriz é veíc/dia: informe o fator de hora de pico K (0 &lt; K ≤ 1) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1124"/>
        <source>classes (PCE): {}</source>
        <translation>classes (UCP): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1126"/>
        <source>capacity in PCE/h (heavy vehicles enter through the PCE, without the HCM f_HV)</source>
        <translation>capacidade em UCP/h (os pesados entram pela UCP, sem o f_HV do HCM)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1108"/>
        <source>matrix unit: veh/day (AADT), K = {:g}</source>
        <translation>unidade da matriz: veíc/dia (VMDa), K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1134"/>
        <source>for daily counts use calibration factor 1/K = {:g}</source>
        <translation>para contagens diárias use o fator de calibração 1/K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1142"/>
        <source>PNT preset (DNIT)</source>
        <translation>preset PNT (DNIT)</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="387"/>
        <source>Matrix unit: {0}</source>
        <translation>Unidade da matriz: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="390"/>
        <source>Peak-hour factor K: {0}</source>
        <translation>Fator de hora de pico K: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="402"/>
        <source>Classes (PCE): {0}</source>
        <translation>Classes (UCP): {0}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="495"/>
        <source>Import class matrices (XLSX/CSV)…</source>
        <translation>Importar matrizes por classe (XLSX/CSV)…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="497"/>
        <source>Reads wide zone × zone matrices, one per class: an XLSX (each sheet with O/D in A1 is a class) or several CSV files (the file name is the class). Writes the long table matriz_od_classes to the output GeoPackage and fills the class table.</source>
        <translation>Lê matrizes largas zona × zona, uma por classe: um XLSX (cada aba com O/D em A1 é uma classe) ou vários CSV (o nome do arquivo é a classe). Grava a tabela longa matriz_od_classes no GeoPackage de saída e preenche a tabela de classes.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="834"/>
        <source>Import class matrices</source>
        <translation>Importar matrizes por classe</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="834"/>
        <source>Matrices (*.xlsx *.csv)</source>
        <translation>Matrizes (*.xlsx *.csv)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="842"/>
        <source>Choose either a single XLSX (one class per sheet) or one or more CSV files (one class per file).</source>
        <translation>Escolha um único XLSX (uma classe por aba) ou um ou mais CSV (uma classe por arquivo).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="846"/>
        <source>Reading class matrices…</source>
        <translation>Lendo as matrizes por classe…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="856"/>
        <source>Two CSV files have the same name: the file name is the class.</source>
        <translation>Dois CSV têm o mesmo nome: o nome do arquivo é a classe.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="862"/>
        <source>Could not read the matrices: {}</source>
        <translation>Não foi possível ler as matrizes: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="866"/>
        <source>The matrices have no OD pair with demand.</source>
        <translation>As matrizes não têm nenhum par OD com demanda.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="873"/>
        <source>Could not write the table: {}</source>
        <translation>Não foi possível gravar a tabela: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="894"/>
        <source>{} class(es), {} OD pairs, table matriz_od_classes</source>
        <translation>{} classe(s), {} pares OD, tabela matriz_od_classes</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="896"/>
        <source>totals: {}</source>
        <translation>totais: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="897"/>
        <source>intrazonal totals (ignored by the assignment): {}</source>
        <translation>totais intrazonais (ignorados pela alocação): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="900"/>
        <source>PNT preset applied (PCE, unit veh/day, K)</source>
        <translation>preset PNT aplicado (UCP, unidade veíc/dia, K)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="902"/>
        <source>fill the PCE of each class before assigning (no PNT preset match)</source>
        <translation>preencha a UCP de cada classe antes de alocar (nomes não casam com o preset PNT)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="908"/>
        <source>zones missing in some classes (treated as 0): {}</source>
        <translation>zonas ausentes em algumas classes (tratadas como 0): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="914"/>
        <source>non-numeric cells ignored: {}</source>
        <translation>células não numéricas ignoradas: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="916"/>
        <source>Imported — {}</source>
        <translation>Importado — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1149"/>
        <source>Counts by class (multiclass ODME)</source>
        <translation>Contagens por classe (ODME multiclasse)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1154"/>
        <source>One row per count field. Tick the classes the count covers (e.g. heavy counts = P_I + P_II; total = all classes). The aggregation is never inferred.</source>
        <translation>Uma linha por campo de contagem. Marque as classes que a contagem cobre (p. ex. pesados = P_I + P_II; total = todas as classes). A agregação nunca é deduzida.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1165"/>
        <source>Count field</source>
        <translation>Campo de contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1165"/>
        <source>Classes</source>
        <translation>Classes</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1173"/>
        <source>Maps each numeric field of the count-posts layer to the demand classes it covers. A total count is a row with all classes ticked.</source>
        <translation>Associa cada campo numérico da camada de postos de contagem às classes de demanda que ele cobre. Uma contagem total é uma linha com todas as classes marcadas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1179"/>
        <source>Add count field</source>
        <translation>Adicionar campo de contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1181"/>
        <source>Add a count field row and tick the demand classes it covers.</source>
        <translation>Adiciona uma linha de campo de contagem para marcar as classes de demanda que ela cobre.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1183"/>
        <source>Remove</source>
        <translation>Remover</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1185"/>
        <source>Remove the selected count field row (or the last one).</source>
        <translation>Remove a linha de campo de contagem selecionada (ou a última).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1224"/>
        <source>Select classes…</source>
        <translation>Selecionar classes…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1285"/>
        <source>Counts by class: add at least one count field row for multiclass ODME.</source>
        <translation>Contagens por classe: adicione pelo menos uma linha de campo de contagem para o ODME multiclasse.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1301"/>
        <source>Counts by class: row {0} has no count field selected.</source>
        <translation>Contagens por classe: a linha {0} não tem campo de contagem selecionado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1306"/>
        <source>Counts by class: field &apos;{1}&apos; is used more than once (row {0}).</source>
        <translation>Contagens por classe: o campo '{1}' é usado mais de uma vez (linha {0}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1313"/>
        <source>Counts by class: row {0} (&apos;{1}&apos;) has no class ticked.</source>
        <translation>Contagens por classe: a linha {0} ('{1}') não tem nenhuma classe marcada.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3364"/>
        <source>counts compared as peak-hour volumes (factor 1); for daily counts use 1/K = {:g}</source>
        <translation>contagens comparadas como volumes de hora de pico (fator 1); para contagens diárias use 1/K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3374"/>
        <source>matrix unit: veh/h (peak hour), factor = {:g}</source>
        <translation>unidade da matriz: veíc/h (hora de pico), fator = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3691"/>
        <source>{field} ({classes}): %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}%</source>
        <translation>{field} ({classes}): %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}%</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3730"/>
        <source>{} post(s) without a link within {:.0f} m</source>
        <translation>{} posto(s) sem trecho a até {:.0f} m</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3751"/>
        <source>ODME ({method}, multiclass): {n_obs} observation(s) in {n_outer} outer iteration(s) — {per_row} — total: %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% — trips: {trips} — DNIT criterion: {status}{extra}</source>
        <translation>ODME ({method}, multiclasse): {n_obs} observação(ões) em {n_outer} iteração(ões) externa(s) — {per_row} — total: %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% — viagens: {trips} — critério DNIT: {status}{extra}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3776"/>
        <source>Count field &apos;{}&apos;: {} post(s) without a valid value (skipped)</source>
        <translation>Campo de contagem '{}': {} posto(s) sem valor válido (ignorado(s))</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3993"/>
        <source>ODME ({method}): {n_used} post(s){excluded} in {n_outer} outer iteration(s) — %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% · trips {t_b:.1f} → {t_a:.1f}{t_delta} — DNIT criterion: {status}{unmatched}{unit}</source>
        <translation>ODME ({method}): {n_used} posto(s){excluded} em {n_outer} iteração(ões) externa(s) — %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% · viagens {t_b:.1f} → {t_a:.1f}{t_delta} — critério DNIT: {status}{unmatched}{unit}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="682"/>
        <source>Save skim matrix (time and distance)</source>
        <translation>Exportar skims (tempo e distância entre zonas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="686"/>
        <source>Writes the zone × zone skim table (&lt;table&gt;_skim) with congested time, free-flow time and distance to the output GeoPackage.</source>
        <translation>Grava a tabela de skims zona × zona (&lt;tabela&gt;_skim) com tempo congestionado, tempo em fluxo livre e distância no GeoPackage de saída.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2458"/>
        <source>skim: {} ({} pairs, {} unreachable)</source>
        <translation>skims: {1} pares ({2} inalcançáveis) → {0}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2462"/>
        <source>skim: {} ({} pairs)</source>
        <translation>skims: {1} pares → {0}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="693"/>
        <source>Select link analysis</source>
        <translation>Análise select-link</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="696"/>
        <source>Select one or more arcs on the assignment layer (or posts on the count-posts layer) to decompose the traffic crossing them into arc flows, OD submatrix and desire lines.</source>
        <translation>Selecione um ou mais arcos na camada de alocação (ou postos na camada de postos de contagem) para decompor o tráfego que passa por eles em fluxos nos arcos, submatriz OD e linhas de desejo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2513"/>
        <source>Select at least one arc on the assignment layer or one post on the count-posts layer before running select-link analysis.</source>
        <translation>Selecione ao menos um arco na camada de alocação ou um posto na camada de postos de contagem antes de executar a análise select-link.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2534"/>
        <source>Running select-link analysis ({})…</source>
        <translation>Executando análise select-link ({})…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2596"/>
        <source>Layer &quot;{}&quot; has no arc_id field and cannot be used for select-link analysis.</source>
        <translation>A camada &quot;{}&quot; não tem campo arc_id e não pode ser usada na análise select-link.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2614"/>
        <source>None of the selected arcs match the current highway network.</source>
        <translation>Nenhum dos arcos selecionados corresponde à malha rodoviária atual.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2629"/>
        <source>The selected count posts have no usable geometry.</source>
        <translation>Os postos de contagem selecionados não têm geometria utilizável.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2658"/>
        <source>No selected count post matched the highway network within {:.0f} m.</source>
        <translation>Nenhum posto de contagem selecionado casou com a malha rodoviária a até {:.0f} m.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2748"/>
        <source>Select-link analysis failed: {}</source>
        <translation>Falha na análise select-link: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2759"/>
        <source>veh</source>
        <translation>veíc</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2762"/>
        <source>Select link ({method}): {n_arcs} arc(s), {n_pairs} OD pair(s), selected demand {dem:.1f} {unit} — layers: {arcs_tbl}, {matrix_tbl}, {desire_tbl}</source>
        <translation>Select-link ({method}): {n_arcs} arco(s), {n_pairs} par(es) OD, demanda selecionada {dem:.1f} {unit} — camadas: {arcs_tbl}, {matrix_tbl}, {desire_tbl}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="511"/>
        <source>veh/period (N hours)</source>
        <translation>veíc/período (N horas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="521"/>
        <source>Period (N hours)</source>
        <translation>Período (N horas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="529"/>
        <source>Duration N of the matrix period, in hours (N &gt; 0). Required with veh/period; 0 means &quot;not informed&quot; and blocks the run.</source>
        <translation>Duração N do período da matriz, em horas (N &gt; 0). Obrigatório com veíc/período; 0 significa &quot;não informado&quot; e bloqueia a execução.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="532"/>
        <source>Two-way matrix (apply directional split D)</source>
        <translation>Matriz nos dois sentidos (aplicar divisão direcional D)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="536"/>
        <source>Tick when the OD matrix holds two-way demand and must be multiplied by the directional factor D (0.5 ≤ D ≤ 1).</source>
        <translation>Marque quando a matriz OD contiver demanda nos dois sentidos e precisar ser multiplicada pela divisão direcional D (0,5 ≤ D ≤ 1).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="539"/>
        <source>Directional factor D</source>
        <translation>Divisão direcional D</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="547"/>
        <source>Directional factor D (0.5 ≤ D ≤ 1). Required when the matrix is two-way; 0 means &quot;not informed&quot; and blocks the run.</source>
        <translation>Divisão direcional D (0,5 ≤ D ≤ 1). Obrigatória quando a matriz é nos dois sentidos; 0 significa &quot;não informado&quot; e bloqueia a execução.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="562"/>
        <source>Use 1/f from matrix unit</source>
        <translation>Usar 1/f da unidade da matriz</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="565"/>
        <source>Sets the Model → count factor to 1/f (f = K × D from the matrix unit and two-way settings) so peak-hour modelled flows compare against counts in the matrix unit.</source>
        <translation>Define o fator modelo → contagem como 1/f (f = K × D da unidade da matriz e da opção de dois sentidos) para comparar os fluxos modelados de hora de pico com contagens na unidade da matriz.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1001"/>
        <source>The matrix unit is veh/period: set the period duration N (N &gt; 0 hours) before running.</source>
        <translation>A unidade da matriz é veíc/período: informe a duração do período N (N &gt; 0 horas) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1016"/>
        <source>The matrix unit is veh/period: set the peak-hour factor K (0 &lt; K ≤ 1) before running.</source>
        <translation>A unidade da matriz é veíc/período: informe o fator de hora de pico K (0 &lt; K ≤ 1) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1026"/>
        <source>The matrix is marked as two-way: set the directional factor D (0.5 ≤ D ≤ 1) before running.</source>
        <translation>A matriz está marcada como nos dois sentidos: informe a divisão direcional D (0,5 ≤ D ≤ 1) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1050"/>
        <source>Model → count factor set to 1/f = {:g} ({}).</source>
        <translation>Fator modelo → contagem definido como 1/f = {:g} ({}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1111"/>
        <source>matrix unit: veh/period (N hours), N = {:g} h, K = {:g}</source>
        <translation>unidade da matriz: veíc/período (N horas), N = {:g} h, K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1115"/>
        <source>matrix unit: veh/h (peak hour)</source>
        <translation>unidade da matriz: veíc/h (hora de pico)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1117"/>
        <source>D = {:g}</source>
        <translation>D = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1138"/>
        <source>for counts in the matrix unit use calibration factor 1/f = {:g}</source>
        <translation>para contagens na unidade da matriz use o fator de calibração 1/f = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3359"/>
        <source>factor = {:g}</source>
        <translation>fator = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3369"/>
        <source>counts compared as peak-hour volumes (factor 1); for counts in the matrix unit use 1/f = {:g}</source>
        <translation>contagens comparadas como volumes de hora de pico (fator 1); para contagens na unidade da matriz use 1/f = {:g}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="394"/>
        <source>Directional factor D: {0}</source>
        <translation>Divisão direcional D: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="398"/>
        <source>Total conversion factor: {0}</source>
        <translation>Fator de conversão total: {0}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3737"/>
        <source>{field}: {n} post(s) left out of the fit (covered by finer counts)</source>
        <translation>{field}: {n} posto(s) fora do ajuste (cobertos por contagens mais detalhadas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="585"/>
        <source>Demand model (gravity)</source>
        <translation>Modelo de demanda (gravitacional)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="590"/>
        <source>Single class only. Calibrates the impedance parameter on the observed OD matrix (mean travel time) and redistributes the demand with double-constrained balancing (Furness).</source>
        <translation>Somente classe única. Calibra o parâmetro de impedância na matriz OD observada (tempo médio de viagem) e redistribui a demanda com balanceamento de dupla restrição (Furness).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="597"/>
        <source>Impedance function</source>
        <translation>Função de impedância</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="600"/>
        <source>Exponential</source>
        <translation>Exponencial</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="601"/>
        <source>Power</source>
        <translation>Potência</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="602"/>
        <source>Gamma</source>
        <translation>Gama</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="603"/>
        <source>Shape exponent a</source>
        <translation>Expoente de forma a</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="610"/>
        <source>Shape exponent a of the gamma function c^-a · exp(-β·c). Only beta is calibrated.</source>
        <translation>Expoente de forma a da função gama c^-a · exp(-β·c). Somente o beta é calibrado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="618"/>
        <source>Production field</source>
        <translation>Campo de produção</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="621"/>
        <source>Attraction field</source>
        <translation>Campo de atração</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="630"/>
        <source>Numeric field of the centroids layer, in the unit of the OD matrix. Empty: uses the margins of the observed matrix.</source>
        <translation>Campo numérico da camada de centroides, na unidade da matriz OD. Vazio: usa as margens da matriz observada.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="638"/>
        <source>Feedback with assignment</source>
        <translation>Realimentação com a alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="642"/>
        <source>Repeats distribution and assignment (MSA on the matrices) until the matrix stops changing. Beta stays fixed.</source>
        <translation>Repete distribuição e alocação (MSA sobre as matrizes) até a matriz parar de mudar. O beta fica fixo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="647"/>
        <source>Max iterations</source>
        <translation>Iterações máximas</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="652"/>
        <source>Tolerance</source>
        <translation>Tolerância</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="659"/>
        <source>Relative difference between successive matrices.</source>
        <translation>Diferença relativa entre matrizes sucessivas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="666"/>
        <source>Run gravity model</source>
        <translation>Rodar modelo gravitacional</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="668"/>
        <source>Assigns the observed matrix, calibrates beta, redistributes the demand and writes the table matriz_od_gravidade (same unit as the input matrix) to the output GeoPackage.</source>
        <translation>Aloca a matriz observada, calibra o beta, redistribui a demanda e grava a tabela matriz_od_gravidade (mesma unidade da matriz de entrada) no GeoPackage de saída.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2794"/>
        <source>field &apos;{}&apos; has an empty, non-numeric or negative value for zone {}</source>
        <translation>o campo &apos;{}&apos; tem valor vazio, não numérico ou negativo na zona {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2812"/>
        <source>The gravity model supports a single demand class only: remove the rows of the &quot;Demand classes&quot; table.</source>
        <translation>O modelo gravitacional aceita somente classe única de demanda: remova as linhas da tabela &quot;Classes de demanda&quot;.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2834"/>
        <source>Running gravity model…</source>
        <translation>Rodando o modelo gravitacional…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2853"/>
        <source>The observed matrix has no positive inter-zone demand.</source>
        <translation>A matriz observada não tem demanda positiva entre zonas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2912"/>
        <source>Gravity model failed: {}</source>
        <translation>Falha no modelo gravitacional: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2926"/>
        <source>calibration did not converge after {} iteration(s)</source>
        <translation>a calibração não convergiu após {} iteração(ões)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2931"/>
        <source>Furness did not converge: margin error {} after {} iteration(s)</source>
        <translation>Furness não convergiu: erro de margem {} após {} iteração(ões)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2938"/>
        <source>feedback: converged in {} iteration(s) (difference {})</source>
        <translation>realimentação: convergiu em {} iteração(ões) (diferença {})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2944"/>
        <source>feedback did not converge: difference {} &gt;= {} after {} iteration(s) — increase the iterations</source>
        <translation>a realimentação não convergiu: diferença {} &gt;= {} após {} iteração(ões) — aumente as iterações</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2951"/>
        <source>attractions scaled to the total of the productions</source>
        <translation>atrações escaladas ao total das produções</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2956"/>
        <source>origin</source>
        <translation>origem</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2956"/>
        <source>destination</source>
        <translation>destino</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2963"/>
        <source>zones without any reachable pair (left out): {}</source>
        <translation>zonas sem nenhum par alcançável (ficaram de fora): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2969"/>
        <source>{}; output matrix in the same unit</source>
        <translation>{}; matriz de saída na mesma unidade</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2971"/>
        <source>table: {} ({} pairs)</source>
        <translation>tabela: {} ({} pares)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2973"/>
        <source>Gravity model ({func}): beta = {beta}; mean travel time observed {obs} min, modelled {mod} min; Furness: {it} iteration(s) — {notes}</source>
        <translation>Modelo gravitacional ({func}): beta = {beta}; tempo médio de viagem observado {obs} min, modelado {mod} min; Furness: {it} iteração(ões) — {notes}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1793"/>
        <source>{}: could not reproject coordinates from EPSG:4326 to {}: {}</source>
        <translation>{}: não foi possível reprojetar as coordenadas de EPSG:4326 para {}: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1839"/>
        <source>Could not read OSM turn restrictions file &apos;{}&apos;: {}</source>
        <translation>Não foi possível ler o arquivo de restrições de conversão OSM &apos;{}&apos;: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="145"/>
        <source>Official highway (SNV/DER)</source>
        <translation>Rodoviária oficial (SNV/DER)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="146"/>
        <source>Urban OSM (Overpass)</source>
        <translation>Urbana OSM (Overpass)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1501"/>
        <source>The installed GisBR version does not support urban OSM download. Update the GisBR plugin.</source>
        <translation>A versão instalada do plugin GisBR não suporta o download da malha urbana OSM. Atualize o plugin GisBR.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2489"/>
        <source>Desire Lines — downloading the OSM urban network ({})</source>
        <translation>Desire Lines — baixando malha urbana OSM ({})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2493"/>
        <source>Downloading the OSM urban network in the background…</source>
        <translation>Baixando a malha urbana OSM em segundo plano…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2529"/>
        <source>Could not download the OSM urban network: {}</source>
        <translation>Não foi possível baixar a malha urbana OSM: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2559"/>
        <source>OSM urban network downloaded: {feicoes} segment(s) into {table} — consolidation: nodes {nos_antes} → {nos_depois}, arcs {arcos_antes} → {arcos_depois}; missing attributes: {sem_lanes} without lanes, {sem_maxspeed} without maxspeed</source>
        <translation>Malha urbana OSM baixada: {feicoes} trecho(s) em {table} — consolidação: nós {nos_antes} → {nos_depois}, arcos {arcos_antes} → {arcos_depois}; atributos ausentes: {sem_lanes} sem lanes, {sem_maxspeed} sem maxspeed</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2577"/>
        <source>OSM consolidation (radius {:.0f} m): nodes {} → {}, arcs {} → {} ({} cluster(s))</source>
        <translation>Consolidação OSM (raio {:.0f} m): nós {} → {}, arcos {} → {} ({} grupo(s))</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2588"/>
        <source>OSM attributes: {} segment(s), {} without lanes, {} without maxspeed</source>
        <translation>Atributos OSM: {} trecho(s), {} sem lanes, {} sem maxspeed</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2596"/>
        <source>OSM phase times: download {:.1f}s, topology {:.1f}s, filter {:.1f}s, consolidation {:.1f}s, layer {:.1f}s (total {:.1f}s)</source>
        <translation>Tempos por fase OSM: download {:.1f}s, topologia {:.1f}s, filtro {:.1f}s, consolidação {:.1f}s, camada {:.1f}s (total {:.1f}s)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="507"/>
        <source>Could not read class table &apos;{}&apos;: {}</source>
        <translation>Não foi possível ler a tabela de classes &apos;{}&apos;: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Contract degree-2 nodes</source>
        <translation>Contrair nós de grau 2</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Merges chains of degree-2 nodes before allocating, with the same flows per original arc. Only AoN/MSA/FW/CFW/BFW in Assignment and in the gravity model; SUE, ODME, calibration, select link and skims use the original network.</source>
        <translation>Funde cadeias de nós de grau 2 antes de alocar, com os mesmos fluxos por arco original. Vale só para AoN/MSA/FW/CFW/BFW na Alocação e no modelo gravitacional; SUE, ODME, calibração, select link e skims usam a malha original.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Degree-2 node contraction skipped: SUE runs on the original network.</source>
        <translation>Contração de nós de grau 2 ignorada: o SUE roda na malha original.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Degree-2 node contraction applies to the allocation only; ODME, calibration, select link and skims use the original network.</source>
        <translation>A contração de nós de grau 2 vale só para a alocação; ODME, calibração, select link e skims usam a malha original.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>contraction: {} → {} arcs</source>
        <translation>contração: {} → {} arcos</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Import GMNS…</source>
        <translation>Importar GMNS…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Reads node.csv and link.csv (and movement.csv, if any) of a GMNS folder, writes the network to the output GeoPackage and selects it as the highway layer. Coordinates must be WGS84 degrees; they are reprojected to the metric CRS of the study area.</source>
        <translation>Lê node.csv e link.csv (e movement.csv, se houver) de uma pasta GMNS, grava a malha no GeoPackage de saída e a seleciona como camada de rodovias. As coordenadas devem estar em graus WGS84; são reprojetadas para o CRS métrico da área de estudo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Export GMNS</source>
        <translation>Exportar GMNS</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>After the assignment, writes the network and the result as GMNS (node.csv, link.csv with volume and vc) in the folder &lt;GeoPackage name&gt;_gmns_&lt;table&gt;, next to the output GeoPackage.</source>
        <translation>Após a alocação, grava a malha e o resultado como GMNS (node.csv, link.csv com volume e vc) na pasta &lt;nome do GeoPackage&gt;_gmns_&lt;tabela&gt;, ao lado do GeoPackage de saída.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>GMNS folder (node.csv, link.csv)</source>
        <translation>Pasta GMNS (node.csv, link.csv)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Could not read the GMNS folder: {}</source>
        <translation>Não foi possível ler a pasta GMNS: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>The GMNS folder has no node with coordinates.</source>
        <translation>A pasta GMNS não tem nenhum nó com coordenadas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>The GMNS node coordinates are not WGS84 degrees (longitude/latitude); reproject node.csv and link.csv to EPSG:4326 and import again.</source>
        <translation>As coordenadas dos nós GMNS não são graus WGS84 (longitude/latitude); reprojete node.csv e link.csv para EPSG:4326 e importe de novo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Could not determine a metric CRS for the GMNS network.</source>
        <translation>Não foi possível determinar um CRS métrico para a malha GMNS.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Could not read the GMNS network: {}</source>
        <translation>Não foi possível ler a malha GMNS: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>No GMNS link was imported ({} read, {} discarded by allowed_uses, {} without nodes/geometry).</source>
        <translation>Nenhum link GMNS foi importado ({} lidos, {} descartados por allowed_uses, {} sem nós/geometria).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>Could not load the imported network from {}</source>
        <translation>Não foi possível carregar a malha importada de {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>GMNS import failed: {}</source>
        <translation>Falha na importação GMNS: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>GMNS imported: {nos} node(s), {links} link(s) into {table}; discarded: {permit} by allowed_uses, {geom} without nodes/geometry, {dup} with duplicate id; turn rules: {lidas} read, {desc} discarded</source>
        <translation>GMNS importado: {nos} nó(s), {links} link(s) em {table}; descartados: {permit} por allowed_uses, {geom} sem nós/geometria, {dup} com id duplicado; regras de conversão: {lidas} lidas, {desc} descartadas</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source> ({} rule(s) into {})</source>
        <translation> ({} regra(s) em {})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>CRS: coordinates reprojected from EPSG:4326 to {}</source>
        <translation>CRS: coordenadas reprojetadas de EPSG:4326 para {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1"/>
        <source>GMNS: {} ({} links)</source>
        <translation>GMNS: {} ({} links)</translation>
    </message>
</context>
</TS>
