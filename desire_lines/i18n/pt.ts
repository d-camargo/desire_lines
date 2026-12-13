<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1">
<context>
    <name>DesireLines</name>
    <message>
        <location filename="../desirelines.py" line="318"/>
        <source>&amp;Desire Lines</source>
        <translation>&amp;Desire Lines</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="185"/>
        <source>Desire Lines</source>
        <translation>Desire Lines</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="192"/>
        <source>Macro-simulation (Highway)</source>
        <translation>Macrossimulação (Rodoviário)</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="240"/>
        <source>Desire Lines — GISBR</source>
        <translation>Desire Lines — GISBR</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="241"/>
        <source>Other plugin features remain available without it.</source>
        <translation>Outras funções do plugin continuam disponíveis sem ele.</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="245"/>
        <source>Open Plugin Manager</source>
        <translation>Abrir Gerenciador de Complementos</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="249"/>
        <source>Not now</source>
        <translation>Agora não</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="254"/>
        <source>Don&apos;t show again</source>
        <translation>Não mostrar novamente</translation>
    </message>
    <message>
        <location filename="../desirelines.py" line="200"/>
        <source>Macro-simulation (Urban)</source>
        <translation>Macrossimulação (Urbano)</translation>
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
        <location filename="../traffic_panel.py" line="5250"/>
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
        <source>Scope: rural/interurban highways (HCM ch. 12 and 15). Urban stretches are flagged escopo=&apos;urbano&apos; — urban capacity follows a different procedure and is out of scope.</source>
        <translation>Escopo: rodovias rurais/interurbanas (HCM cap. 12 e 15). Trechos urbanos são marcados com escopo=&apos;urbano&apos; — a capacidade em área urbana segue outro procedimento e está fora do escopo.</translation>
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
        <location filename="../traffic_panel_base.ui" line="130"/>
        <source>State (UF)</source>
        <translation>Estado (UF)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="340"/>
        <source>Assignment</source>
        <translation>Alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="346"/>
        <source>OD matrix</source>
        <translation>Matriz OD</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="356"/>
        <source>Origin</source>
        <translation>Origem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="366"/>
        <source>Destination</source>
        <translation>Destino</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="376"/>
        <source>Demand (veh/h)</source>
        <translation>Demanda (veíc/h)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="386"/>
        <source>Centroids</source>
        <translation>Centroides</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="396"/>
        <source>Traffic id</source>
        <translation>Id de tráfego</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="406"/>
        <source>Max connector (m)</source>
        <translation>Conector máx. (m)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="481"/>
        <source>Connectors per zone</source>
        <translation>Conectores por zona</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="497"/>
        <source>Connectors between each centroid and the network (decision 6). With more than one, the zone anchors at up to that many distinct points and its demand splits evenly across the sub-zones (CONNECTOR_LINK_ID, z, i); ODME is not supported with more than one.</source>
        <translation>Conectores entre cada centróide e a malha (decisão 6). Com mais de um, a zona ancora em até esse número de pontos distintos e sua demanda se divide igualmente entre as sub-zonas (CONNECTOR_LINK_ID, z, i); a ODME não é suportada com mais de um.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="504"/>
        <source>Classes forbidden for connector</source>
        <translation>Classes proibidas para conector</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="511"/>
        <source>e.g. motorway, motorway_link</source>
        <translation>ex.: motorway, motorway_link</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="514"/>
        <source>Functional classes (comma, semicolon or space separated) that cannot receive a centroid connector, e.g. motorway, motorway_link. Empty: every link is eligible.</source>
        <translation>Classes funcionais (separadas por vírgula, ponto e vírgula ou espaço) que não podem receber conector de centróide, ex.: motorway, motorway_link. Vazio: todo link é elegível.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="521"/>
        <source>Method</source>
        <translation>Método</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="532"/>
        <source>All-or-Nothing (no capacity restraint)</source>
        <translation>All-or-Nothing (sem restrição de capacidade)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="537"/>
        <source>Equilibrium MSA + BPR</source>
        <translation>Equilíbrio MSA + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="565"/>
        <source>Iterations</source>
        <translation>Iterações</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="585"/>
        <source>Gap tolerance</source>
        <translation>Tolerância de gap</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="306"/>
        <source>Compute capacity</source>
        <translation>Calcular capacidade</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="738"/>
        <source>Assign</source>
        <translation>Alocar</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="209"/>
        <source>HCM parameters (default, or override globally / by field)</source>
        <translation>Parâmetros HCM (padrão, ou sobrescritos globalmente / por campo)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="144"/>
        <source>Download area</source>
        <translation>Área de download</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="154"/>
        <source>Region</source>
        <translation>Região</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="542"/>
        <source>Equilibrium Frank-Wolfe + BPR</source>
        <translation>Equilíbrio Frank-Wolfe + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="164"/>
        <source>Sources</source>
        <translation>Fontes</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="174"/>
        <source>Download network</source>
        <translation>Baixar malha</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="43"/>
        <source>Output GeoPackage</source>
        <translation>GeoPackage de saída</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="199"/>
        <source>Capacity</source>
        <translation>Capacidade</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="762"/>
        <source>Calibration</source>
        <translation>Calibração</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="772"/>
        <source>Calibration with traffic counts (GEH)</source>
        <translation>Calibração com contagens de tráfego (GEH)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="778"/>
        <source>Assignment layer</source>
        <translation>Camada de alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="788"/>
        <source>Count posts</source>
        <translation>Postos de contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="798"/>
        <source>Count field</source>
        <translation>Campo da contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="808"/>
        <source>Post id field</source>
        <translation>Campo de id do posto</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="818"/>
        <source>Max. snapping distance</source>
        <translation>Distância máxima de casamento</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="841"/>
        <source>Model → count factor</source>
        <translation>Fator modelo → contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="934"/>
        <source>Calibrate</source>
        <translation>Calibrar</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="239"/>
        <source>Complementary data (optional)</source>
        <translation>Dados complementares (opcional)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="245"/>
        <source>Complementary layer</source>
        <translation>Camada complementar</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="262"/>
        <source>Max. distance</source>
        <translation>Distância máxima</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="281"/>
        <source> m</source>
        <translation> m</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="429"/>
        <source>Connector speed (km/h)</source>
        <translation>Velocidade do conector (km/h)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="455"/>
        <source>Connector capacity (veh/h)</source>
        <translation>Capacidade do conector (veic/h)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="715"/>
        <source>Assignment parameters (BPR, free flow and topology)</source>
        <translation>Parâmetros de alocação (BPR, fluxo livre e topologia)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="941"/>
        <source>Export calibrated OD matrix</source>
        <translation>Exportar matriz OD calibrada</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="944"/>
        <source>OD matrix of the Assignment tab multiplied by the factor of the last calibration. With MSA/Frank-Wolfe the assigned volumes are not exactly proportional to the demand — re-run the assignment to check.</source>
        <translation>Matriz OD da aba Alocação multiplicada pelo fator da última calibração. Com MSA/Frank-Wolfe os volumes alocados não são exatamente proporcionais à demanda — rode a alocação de novo para conferir.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="870"/>
        <source>OD matrix estimation (ODME)</source>
        <translation>Estimação da matriz OD (ODME)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="876"/>
        <source>Outer iterations (re-assignment)</source>
        <translation>Iterações externas (realocação)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="896"/>
        <source>Gradient iterations per assignment</source>
        <translation>Iterações de gradiente por alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="951"/>
        <source>Estimate OD matrix (ODME)</source>
        <translation>Estimar matriz OD (ODME)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="954"/>
        <source>Adjusts the Assignment-tab OD matrix so that assigned volumes match the counts (Spiess gradient). Empty cells stay empty and pairs that cross no count post are unchanged. Writes table matriz_od_odme and layer alocacao_odme.</source>
        <translation>Ajusta a matriz OD da aba Alocação para que os volumes alocados se aproximem das contagens (gradiente de Spiess). Células vazias continuam vazias e pares que não passam por nenhum posto não mudam. Grava a tabela matriz_od_odme e a camada alocacao_odme.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="640"/>
        <source>Scenario name (optional)</source>
        <translation>Nome do cenário (opcional)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="647"/>
        <source>e.g. base, proposed</source>
        <translation>ex.: base, proposto</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="650"/>
        <source>Appended to the output table name (alocacao_&lt;method&gt;_&lt;name&gt;), so several scenarios can live in the same GeoPackage.</source>
        <translation>Acrescentado ao nome da tabela de saída (alocacao_&lt;método&gt;_&lt;nome&gt;), para que vários cenários convivam no mesmo GeoPackage.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="978"/>
        <source>Scenarios</source>
        <translation>Cenários</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="988"/>
        <source>Scenario comparison</source>
        <translation>Comparação de cenários</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="994"/>
        <source>Base layer</source>
        <translation>Camada base</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="1004"/>
        <source>Base name</source>
        <translation>Nome da base</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="1035"/>
        <source>empty = layer name</source>
        <translation>vazio = nome da camada</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="1018"/>
        <source>Proposed layer</source>
        <translation>Camada proposta</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="1028"/>
        <source>Proposed name</source>
        <translation>Nome do proposto</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="1042"/>
        <source>Rows in the largest-changes sheet</source>
        <translation>Linhas na folha de maiores variações</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="1080"/>
        <source>Compare and build layout</source>
        <translation>Comparar e montar layout</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="1083"/>
        <source>Compares the two assignment layers arc by arc (same arc_id) and builds a 5-sheet print layout.</source>
        <translation>Compara as duas camadas de alocação arco a arco (mesmo arc_id) e monta um layout de impressão de 5 folhas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="547"/>
        <source>Equilibrium conjugate Frank-Wolfe (CFW) + BPR</source>
        <translation>Equilíbrio Frank-Wolfe conjugado (CFW) + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="552"/>
        <source>Equilibrium biconjugate Frank-Wolfe (BFW) + BPR</source>
        <translation>Equilíbrio Frank-Wolfe biconjugado (BFW) + BPR</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="685"/>
        <source>OSM turn restrictions (.osm / Overpass .json)</source>
        <translation>Restrições de conversão OSM (.osm / Overpass .json)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="692"/>
        <source>Optional OSM XML (.osm/.xml) or Overpass JSON (.json) file. Only type=restriction relations with a &apos;via&apos; node are read (multi-arc &apos;via&apos; ways are ignored with a warning). User turn rules take precedence over OSM restrictions.</source>
        <translation>Arquivo opcional OSM XML (.osm/.xml) ou Overpass JSON (.json). Apenas relações type=restriction com nó &apos;via&apos; são lidas (vias &apos;via&apos; com múltiplos arcos são ignoradas com aviso). As regras de conversão do usuário têm precedência sobre as restrições do OSM.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="699"/>
        <source>Flow-dependent intersection delay (Akçelik approach)</source>
        <translation>Atraso dependente do fluxo em interseções (aproximação Akçelik)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="705"/>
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
    <message>
        <location filename="../traffic_panel_base.ui" line="557"/>
        <source>SUE (logit, Dial)</source>
        <translation>SUE (logit, Dial)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="611"/>
        <source>θ (1/min)</source>
        <translation>θ (1/min)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="633"/>
        <source>Logit dispersion parameter θ (1/min) for Dial SUE (&gt; 0). Larger values concentrate flow on the shortest route; smaller values spread flow across efficient routes.</source>
        <translation>Parâmetro de dispersão logit θ (1/min) do SUE de Dial (&gt; 0). Valores maiores concentram o fluxo no caminho mais curto; valores menores espalham o fluxo entre as rotas eficientes.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="657"/>
        <source>Intersection control (points, field controle)</source>
        <translation>Controle de interseção (pontos, campo controle)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="664"/>
        <source>Optional point layer with a &apos;controle&apos; field (sem_controle, pare, rotatoria, semaforo, preferencial). Only intersections with a control or turn rule are expanded; leave empty for no expansion.</source>
        <translation>Camada de pontos opcional com um campo &apos;controle&apos; (sem_controle, pare, rotatoria, semaforo, preferencial). Só são expandidas as interseções com controle ou regra de conversão; deixe vazio para não expandir.</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="671"/>
        <source>Prohibited/penalized turns (de_link, para_link, penalidade_s)</source>
        <translation>Conversões proibidas/penalizadas (de_link, para_link, penalidade_s)</translation>
    </message>
    <message>
        <location filename="../traffic_panel_base.ui" line="678"/>
        <source>Optional table or layer of turn rules with &apos;de_link&apos; and &apos;para_link&apos;, plus &apos;penalidade_s&apos; (seconds; empty or absent prohibits the turn) or &apos;proibido&apos; (boolean). Leave empty for no turn rules.</source>
        <translation>Tabela ou camada opcional de regras de conversão com &apos;de_link&apos; e &apos;para_link&apos;, mais &apos;penalidade_s&apos; (segundos; vazio ou ausente proíbe a conversão) ou &apos;proibido&apos; (booleano). Deixe vazio para não ter regras de conversão.</translation>
    </message>
</context>
<context>
    <name>TrafficAssignmentPanel</name>
    <message>
        <location filename="../traffic_panel.py" line="392"/>
        <source>no</source>
        <translation>não</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="392"/>
        <source>yes</source>
        <translation>sim</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2245"/>
        <source>Could not fetch the highway network from GisBR: {}</source>
        <translation>Falha ao obter a malha rodoviária do GisBR: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2354"/>
        <source>Could not clip the network to the study area ({}); using the full mesh.</source>
        <translation>Não foi possível recortar a malha pela área de estudo ({}); usando a malha completa.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2391"/>
        <source>The highway network is empty after clipping.</source>
        <translation>A malha rodoviária ficou vazia após o recorte.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2402"/>
        <source>{} of {} arcs dropped for null or invalid capacity.</source>
        <translation>{} de {} arcos descartados por capacidade nula ou inválida.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2407"/>
        <source>No arc has a valid capacity; check the HCM parameters.</source>
        <translation>Nenhum arco tem capacidade válida; revise os parâmetros HCM.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2451"/>
        <source>No centroid could be connected to the highway network (nearest node farther than {:.0f} m).</source>
        <translation>Nenhum centróide pôde ser conectado à malha rodoviária (nó mais próximo além de {:.0f} m).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2693"/>
        <source>{} urban arc(s): HCM highway capacity does not apply to urban crossings — read those with care</source>
        <translation>{} arco(s) urbano(s): a capacidade HCM rodoviária não se aplica a travessias urbanas — leia esses trechos com ressalva</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3202"/>
        <source>Computing HCM capacity…</source>
        <translation>Calculando capacidade HCM…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3226"/>
        <source>Capacity computed for {} directed arcs — {}</source>
        <translation>Capacidade calculada para {} arcos direcionados — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3335"/>
        <source>The centroids layer has no usable geometry.</source>
        <translation>A camada de centróides não tem geometria utilizável.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3465"/>
        <source>Assigning traffic ({})…</source>
        <translation>Alocando tráfego ({})…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3416"/>
        <source>No OD pair matches the connected centroids. Check that Origin, Destination and Traffic id use the same id scheme.</source>
        <translation>Nenhum par OD corresponde aos centróides conectados. Verifique se Origem, Destino e Id de tráfego usam o mesmo esquema de identificação.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3571"/>
        <source>Traffic assignment failed: {}</source>
        <translation>Falha ao executar a alocação de tráfego: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3589"/>
        <source>gap: n/a — AoN does not feed capacity back into cost, so v/c above 1 diagnoses overload, not equilibrium</source>
        <translation>gap: n/a — o AoN não realimenta a capacidade no custo, então v/c acima de 1 é diagnóstico de sobrecarga, não equilíbrio</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3601"/>
        <source>final gap: {:.4f} in {} iteration(s)</source>
        <translation>gap final: {:.4f} em {} iteração(ões)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4158"/>
        <source>{} matrix rows had unknown ids</source>
        <translation>{} linha(s) da matriz com ids desconhecidos</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3606"/>
        <source>{} pairs unreachable (disconnected network)</source>
        <translation>{} pares inalcançáveis (rede desconexa)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3630"/>
        <source>{} done: {} pairs allocated over {} arcs — {}</source>
        <translation>{} concluído: {} pares alocados sobre {} arcos — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="244"/>
        <source>Centroid extent (+ radius)</source>
        <translation>Extensão dos centroides (+ raio)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="244"/>
        <source>Whole state</source>
        <translation>UF inteira</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="244"/>
        <source>Metropolitan area</source>
        <translation>Região Metropolitana</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="244"/>
        <source>Micro-region</source>
        <translation>Microrregião</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="244"/>
        <source>Meso-region</source>
        <translation>Mesorregião</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="244"/>
        <source>Health macro-region</source>
        <translation>Macrorregião de saúde</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2983"/>
        <source>Could not obtain region extent: {}</source>
        <translation>Não foi possível obter a extensão da região: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2315"/>
        <source>Could not reproject the highway network to a metric CRS: {}</source>
        <translation>Falha ao reprojetar a malha rodoviária para um CRS métrico: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2320"/>
        <source>Highway network reprojected from {} to {} for metric computations.</source>
        <translation>Malha rodoviária reprojetada de {} para {} para os cálculos métricos.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2266"/>
        <source>The {} layer is labelled {} (projected, metres) but its coordinates look like degrees. Set the layer CRS to the geographic one (e.g. EPSG:4326 or EPSG:4674) and run again.</source>
        <translation>A camada {} está rotulada {} (projetado, metros), mas as coordenadas parecem graus. Defina o SRC da camada como o geográfico (ex.: EPSG:4326 ou EPSG:4674) e rode de novo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2274"/>
        <source>The {} layer is labelled {} (geographic, degrees) but its coordinates are out of the longitude/latitude range. Set the layer CRS to the projected one the coordinates are in and run again.</source>
        <translation>A camada {} está rotulada {} (geográfico, graus), mas as coordenadas estão fora da faixa de longitude/latitude. Defina o SRC da camada como o projetado em que as coordenadas estão e rode de novo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2289"/>
        <source>highway network</source>
        <translation>malha rodoviária</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2990"/>
        <source>centroids</source>
        <translation>centroides</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2456"/>
        <source>{} centroid(s) not connected to the highway network (nothing within {:.0f} m): zones {}.</source>
        <translation>{} centroide(s) não conectado(s) à malha rodoviária (nada a até {:.0f} m): zonas {}.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2464"/>
        <source>{} connector(s) longer than {:.0f} m: zones {}. Check the centroids or the network clip.</source>
        <translation>{} conector(es) com mais de {:.0f} m: zonas {}. Confira os centroides ou o recorte da malha.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2472"/>
        <source>Zones {} are anchored to the same network node; trips between them use only the connectors.</source>
        <translation>As zonas {} estão ancoradas no mesmo nó da malha; as viagens entre elas usam só os conectores.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2479"/>
        <source>Zones {} are anchored to the same highway link ({}).</source>
        <translation>As zonas {} estão ancoradas no mesmo trecho rodoviário ({}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2486"/>
        <source>{} centroid(s) anchored to the nearest node because the nearest link was ambiguous: zones {}.</source>
        <translation>{} centroide(s) ancorado(s) no nó mais próximo porque o trecho mais próximo era ambíguo: zonas {}.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3038"/>
        <source>Could not download the highway network: {}</source>
        <translation>Não foi possível baixar a malha rodoviária: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3126"/>
        <source>Highway network downloaded: {} segment(s) from {} source(s) into {}</source>
        <translation>Malha rodoviária baixada: {} trecho(s) de {} fonte(s) em {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3133"/>
        <source> — per-source report in the Message Log</source>
        <translation> — relatório por fonte no Registro de Mensagens</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3138"/>
        <source>{}: {} segment(s) kept ({} downloaded, {} outside the area, {} removed whole, {} trimmed, {:.0f} m removed)</source>
        <translation>{}: {} trecho(s) mantido(s) ({} baixado(s), {} fora da área, {} removido(s) por inteiro, {} aparado(s), {:.0f} m removidos)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2971"/>
        <source>Could not obtain the boundary of the area: {}</source>
        <translation>Não foi possível obter o limite da área: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3003"/>
        <source>Desire Lines — downloading the highway network ({})</source>
        <translation>Desire Lines — baixando malha rodoviária ({})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3007"/>
        <source>Downloading the highway network in the background…</source>
        <translation>Baixando a malha rodoviária em segundo plano…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3032"/>
        <source>Download cancelled</source>
        <translation>Download cancelado</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3045"/>
        <source>Could not load the downloaded network from {}</source>
        <translation>Não foi possível carregar a malha baixada de {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3130"/>
        <source> — {} removed as duplicates, {} trimmed, {} stitched</source>
        <translation> — {} removido(s) por duplicidade, {} aparado(s), {} costurado(s)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3154"/>
        <source>Stitching: {} node-to-node, {} T</source>
        <translation>Costura: {} nó-nó, {} T</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3186"/>
        <source>Phase times: download {}, merge {:.1f}s, stitch {:.1f}s, layer {:.1f}s (total {:.1f}s)</source>
        <translation>Tempos por fase: download {}, junção {:.1f}s, costura {:.1f}s, camada {:.1f}s (total {:.1f}s)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4336"/>
        <source>Calibrating assignment…</source>
        <translation>Calibrando alocação…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5073"/>
        <source>No valid count posts found.</source>
        <translation>Nenhum posto de contagem válido encontrado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4383"/>
        <source>without a link within {} m</source>
        <translation>sem trecho a até {} m</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5202"/>
        <source>met</source>
        <translation>atendido</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5202"/>
        <source>not met</source>
        <translation>não atendido</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4393"/>
        <source>Calibration: {n} posts{sem_link} — A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse} — DNIT criterion (≥60% A, ≥95% A+B): {status} (factor {factor})</source>
        <translation>Calibração: {n} postos{sem_link} — A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse} — critério DNIT (≥60% A, ≥95% A+B): {status} (fator {factor})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4369"/>
        <source>Calibration failed: {}</source>
        <translation>Falha na calibração: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5234"/>
        <source>{} count posts ignored (null, non-numeric or negative count)</source>
        <translation>{} postos de contagem ignorados (contagem nula, não numérica ou negativa)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4416"/>
        <source>Post {}: count {}, modeled {}, GEH {:.2f}</source>
        <translation>Posto {}: contagem {}, modelado {}, GEH {:.2f}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="358"/>
        <source>Parameter</source>
        <translation>Parâmetro</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="359"/>
        <source>Value where there is no data</source>
        <translation>Valor onde não há dado</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="413"/>
        <source>Fix</source>
        <translation>Fixar</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="361"/>
        <source>Layer field</source>
        <translation>Campo da camada</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2678"/>
        <source>parameters: {} official, {} complementary, {} default, {} set by the user</source>
        <translation>parâmetros: {} oficiais, {} complementares, {} padrão, {} definidos pelo usuário</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2690"/>
        <source>{} links with complementary data</source>
        <translation>{} trechos com dado complementar</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3161"/>
        <source>HCM fields filled from the official data: {}</source>
        <translation>Campos do HCM preenchidos pelo dado oficial: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3168"/>
        <source>HCM fields filled with default values (no data in the source): {}</source>
        <translation>Campos do HCM preenchidos com valor padrão (sem dado na fonte): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="486"/>
        <source>Shared with the Capacity/Assignment tab: it feeds both the HCM base capacity and the free-flow time.</source>
        <translation>Compartilhado com a aba Capacidade/Alocação: alimenta a capacidade-base do HCM e o tempo de fluxo livre.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4432"/>
        <source>Export calibrated OD matrix</source>
        <translation>Exportar matriz OD calibrada</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4432"/>
        <source>CSV files (*.csv)</source>
        <translation>Arquivos CSV (*.csv)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4455"/>
        <source>Could not export calibrated OD matrix: {}</source>
        <translation>Não foi possível exportar a matriz OD calibrada: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4461"/>
        <source>Calibrated OD matrix exported to {}: {} pair(s) (factor {})</source>
        <translation>Matriz OD calibrada exportada para {}: {} par(es) (fator {})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4465"/>
        <source>{} row(s) ignored (null or non-numeric demand)</source>
        <translation>{} linha(s) ignorada(s) (demanda nula ou não numérica)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5022"/>
        <source>Model → count factor must be positive.</source>
        <translation>O fator modelo → contagem deve ser positivo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5028"/>
        <source>Estimating OD matrix (ODME)…</source>
        <translation>Estimando matriz OD (ODME)…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5099"/>
        <source>No count post matched the highway network within {:.0f} m.</source>
        <translation>Nenhum posto de contagem casou com a malha rodoviária a até {:.0f} m.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5151"/>
        <source>ODME failed: {}</source>
        <translation>Falha no ODME: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4991"/>
        <source>ODME does not support multiple connectors per zone: set &quot;Connectors per zone&quot; back to 1 on the Assignment tab.</source>
        <translation>ODME não suporta vários conectores por zona: volte &quot;Conectores por zona&quot; para 1 na aba Alocação.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5190"/>
        <source> ({} excluded)</source>
        <translation> ({} excluído(s))</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5194"/>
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
        <location filename="../traffic_panel.py" line="3609"/>
        <source>veh·h: {}; veh·km: {}</source>
        <translation>veíc·h: {}; veíc·km: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4215"/>
        <source>Choose the base and the proposed assignment layers.</source>
        <translation>Escolha as camadas de alocação base e proposta.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4220"/>
        <source>The base and the proposed layers must be different.</source>
        <translation>As camadas base e proposta devem ser diferentes.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4232"/>
        <source>Layer &quot;{}&quot; is not an assignment layer: {}</source>
        <translation>A camada &quot;{}&quot; não é uma camada de alocação: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4239"/>
        <source>Could not match the arcs: {}</source>
        <translation>Não foi possível casar os arcos: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4250"/>
        <source>Δ volume — {}</source>
        <translation>Δ volume — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4251"/>
        <source>LOS change — {}</source>
        <translation>Variação de LOS — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4286"/>
        <source>Scenarios — {}</source>
        <translation>Cenários — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4302"/>
        <source>Comparison saved, but the layout was not built: {}</source>
        <translation>Comparação salva, mas o layout não foi montado: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4310"/>
        <source>Scenario comparison failed: {}</source>
        <translation>A comparação de cenários falhou: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4320"/>
        <source>Comparison done: Δveh·h {}; Δveh·km {}; {} new and {} removed link(s); layout &quot;{}&quot;</source>
        <translation>Comparação concluída: Δveíc·h {}; Δveíc·km {}; {} trecho(s) novo(s) e {} removido(s); layout &quot;{}&quot;</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3594"/>
        <source>gap target not reached: final gap {} &gt; {} after {} iteration(s) — increase the iterations</source>
        <translation>gap-alvo não atingido: gap final {} &gt; {} após {} iteração(ões) — aumente as iterações</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="631"/>
        <source>Demand classes</source>
        <translation>Classes de demanda</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="636"/>
        <source>Empty table: single class (the demand field above). One row per class: multiclass equilibrium in PCE (passenger-car equivalents).</source>
        <translation>Tabela vazia: classe única (o campo de demanda acima). Uma linha por classe: equilíbrio multiclasse em UCP (unidades de carro de passeio).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="644"/>
        <source>Field</source>
        <translation>Campo</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3936"/>
        <source>PCE</source>
        <translation>UCP</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="644"/>
        <source>Heavy</source>
        <translation>Pesado</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="650"/>
        <source>PCE (UCP) is the passenger-car equivalent of one vehicle of the class. All classes share one cost: BPR on the total flow in PCE.</source>
        <translation>UCP é a unidade de carro de passeio equivalente a um veículo da classe. Todas as classes compartilham um só custo: BPR sobre o fluxo total em UCP.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="656"/>
        <source>Add class</source>
        <translation>Adicionar classe</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="657"/>
        <source>Remove class</source>
        <translation>Remover classe</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="658"/>
        <source>PNT preset</source>
        <translation>Preset PNT</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="663"/>
        <source>PNT = Pesquisa Nacional de Tráfego. Fills the three PNT classes (L, P_I, P_II) with the DNIT PCE values, matrix unit veh/day (AADT), capacity unit veh/h and K = 0.10 (cap/h ÷ cap/day ratio inferred from DNIT Table 3.1; not a DNIT model parameter). With daily capacities on the layer, switch Capacity unit to veh/day instead. Editable.</source>
        <translation>PNT = Pesquisa Nacional de Tráfego. Preenche as três classes da PNT (L, P_I, P_II) com as UCP do DNIT, unidade da matriz veíc/dia (VMDa), unidade da capacidade veíc/h e K = 0,10 (razão cap/h ÷ cap/dia inferida da Tabela 3.1 do DNIT; não é parâmetro do modelo do DNIT). Com capacidades diárias na camada, troque Unidade da capacidade para veíc/dia. Editável.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="678"/>
        <source>Matrix unit</source>
        <translation>Unidade da matriz</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="680"/>
        <source>veh/h (peak hour)</source>
        <translation>veíc/h (hora de pico)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="681"/>
        <source>veh/day (AADT)</source>
        <translation>veíc/dia (VMDa)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="683"/>
        <source>Peak-hour factor K</source>
        <translation>Fator de hora de pico K</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="689"/>
        <source>Peak-hour demand = K × daily/period demand (0 &lt; K ≤ 1). Required with veh/day or veh/period; 0 means &quot;not informed&quot; and blocks the run.</source>
        <translation>Demanda na hora de pico = K × demanda diária/do período (0 &lt; K ≤ 1). Obrigatório com veíc/dia ou veíc/período; 0 significa &quot;não informado&quot; e bloqueia a execução.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="928"/>
        <source>required</source>
        <translation>obrigatório</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1170"/>
        <source>Demand classes: row {0} has no field selected.</source>
        <translation>Classes de demanda: a linha {0} não tem campo selecionado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1174"/>
        <source>Demand classes: field &apos;{1}&apos; is used more than once (row {0}).</source>
        <translation>Classes de demanda: o campo &apos;{1}&apos; é usado mais de uma vez (linha {0}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1180"/>
        <source>Demand classes: row {0} (&apos;{1}&apos;) needs a PCE greater than zero.</source>
        <translation>Classes de demanda: a linha {0} (&apos;{1}&apos;) precisa de UCP maior que zero.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1218"/>
        <source>The matrix unit is veh/day: set the peak-hour factor K (0 &lt; K ≤ 1) before running.</source>
        <translation>A unidade da matriz é veíc/dia: informe o fator de hora de pico K (0 &lt; K ≤ 1) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1330"/>
        <source>classes (PCE): {}</source>
        <translation>classes (UCP): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1332"/>
        <source>capacity in PCE/h (heavy vehicles enter through the PCE, without the HCM f_HV)</source>
        <translation>capacidade em UCP/h (os pesados entram pela UCP, sem o f_HV do HCM)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1314"/>
        <source>matrix unit: veh/day (AADT), K = {:g}</source>
        <translation>unidade da matriz: veíc/dia (VMDa), K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1340"/>
        <source>for daily counts use calibration factor 1/K = {:g}</source>
        <translation>para contagens diárias use o fator de calibração 1/K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1348"/>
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
        <location filename="../traffic_panel.py" line="666"/>
        <source>Import class matrices (XLSX/CSV)…</source>
        <translation>Importar matrizes por classe (XLSX/CSV)…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="668"/>
        <source>Reads wide zone × zone matrices, one per class: an XLSX (each sheet with O/D in A1 is a class) or several CSV files (the file name is the class). Writes the long table matriz_od_classes to the output GeoPackage and fills the class table.</source>
        <translation>Lê matrizes largas zona × zona, uma por classe: um XLSX (cada aba com O/D em A1 é uma classe) ou vários CSV (o nome do arquivo é a classe). Grava a tabela longa matriz_od_classes no GeoPackage de saída e preenche a tabela de classes.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1038"/>
        <source>Import class matrices</source>
        <translation>Importar matrizes por classe</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1038"/>
        <source>Matrices (*.xlsx *.csv)</source>
        <translation>Matrizes (*.xlsx *.csv)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1046"/>
        <source>Choose either a single XLSX (one class per sheet) or one or more CSV files (one class per file).</source>
        <translation>Escolha um único XLSX (uma classe por aba) ou um ou mais CSV (uma classe por arquivo).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1050"/>
        <source>Reading class matrices…</source>
        <translation>Lendo as matrizes por classe…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1060"/>
        <source>Two CSV files have the same name: the file name is the class.</source>
        <translation>Dois CSV têm o mesmo nome: o nome do arquivo é a classe.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1066"/>
        <source>Could not read the matrices: {}</source>
        <translation>Não foi possível ler as matrizes: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1070"/>
        <source>The matrices have no OD pair with demand.</source>
        <translation>As matrizes não têm nenhum par OD com demanda.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1079"/>
        <source>Could not write the table: {}</source>
        <translation>Não foi possível gravar a tabela: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1100"/>
        <source>{} class(es), {} OD pairs, table matriz_od_classes</source>
        <translation>{} classe(s), {} pares OD, tabela matriz_od_classes</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1102"/>
        <source>totals: {}</source>
        <translation>totais: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1103"/>
        <source>intrazonal totals (ignored by the assignment): {}</source>
        <translation>totais intrazonais (ignorados pela alocação): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1106"/>
        <source>PNT preset applied (PCE, unit veh/day, K)</source>
        <translation>preset PNT aplicado (UCP, unidade veíc/dia, K)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1108"/>
        <source>fill the PCE of each class before assigning (no PNT preset match)</source>
        <translation>preencha a UCP de cada classe antes de alocar (nomes não casam com o preset PNT)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1114"/>
        <source>zones missing in some classes (treated as 0): {}</source>
        <translation>zonas ausentes em algumas classes (tratadas como 0): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1120"/>
        <source>non-numeric cells ignored: {}</source>
        <translation>células não numéricas ignoradas: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1122"/>
        <source>Imported — {}</source>
        <translation>Importado — {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1355"/>
        <source>Counts by class (multiclass ODME)</source>
        <translation>Contagens por classe (ODME multiclasse)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1360"/>
        <source>One row per count field. Tick the classes the count covers (e.g. heavy counts = P_I + P_II; total = all classes). The aggregation is never inferred.</source>
        <translation>Uma linha por campo de contagem. Marque as classes que a contagem cobre (p. ex. pesados = P_I + P_II; total = todas as classes). A agregação nunca é deduzida.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1371"/>
        <source>Count field</source>
        <translation>Campo de contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1371"/>
        <source>Classes</source>
        <translation>Classes</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1379"/>
        <source>Maps each numeric field of the count-posts layer to the demand classes it covers. A total count is a row with all classes ticked.</source>
        <translation>Associa cada campo numérico da camada de postos de contagem às classes de demanda que ele cobre. Uma contagem total é uma linha com todas as classes marcadas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1385"/>
        <source>Add count field</source>
        <translation>Adicionar campo de contagem</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1387"/>
        <source>Add a count field row and tick the demand classes it covers.</source>
        <translation>Adiciona uma linha de campo de contagem para marcar as classes de demanda que ela cobre.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1389"/>
        <source>Remove</source>
        <translation>Remover</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1391"/>
        <source>Remove the selected count field row (or the last one).</source>
        <translation>Remove a linha de campo de contagem selecionada (ou a última).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1430"/>
        <source>Select classes…</source>
        <translation>Selecionar classes…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1491"/>
        <source>Counts by class: add at least one count field row for multiclass ODME.</source>
        <translation>Contagens por classe: adicione pelo menos uma linha de campo de contagem para o ODME multiclasse.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1507"/>
        <source>Counts by class: row {0} has no count field selected.</source>
        <translation>Contagens por classe: a linha {0} não tem campo de contagem selecionado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1512"/>
        <source>Counts by class: field &apos;{1}&apos; is used more than once (row {0}).</source>
        <translation>Contagens por classe: o campo &apos;{1}&apos; é usado mais de uma vez (linha {0}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1519"/>
        <source>Counts by class: row {0} (&apos;{1}&apos;) has no class ticked.</source>
        <translation>Contagens por classe: a linha {0} (&apos;{1}&apos;) não tem nenhuma classe marcada.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4557"/>
        <source>counts compared as peak-hour volumes (factor 1); for daily counts use 1/K = {:g}</source>
        <translation>contagens comparadas como volumes de hora de pico (fator 1); para contagens diárias use 1/K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4567"/>
        <source>matrix unit: veh/h (peak hour), factor = {:g}</source>
        <translation>unidade da matriz: veíc/h (hora de pico), fator = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4886"/>
        <source>{field} ({classes}): %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}%</source>
        <translation>{field} ({classes}): %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}%</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4925"/>
        <source>{} post(s) without a link within {:.0f} m</source>
        <translation>{} posto(s) sem trecho a até {:.0f} m</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4946"/>
        <source>ODME ({method}, multiclass): {n_obs} observation(s) in {n_outer} outer iteration(s) — {per_row} — total: %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% — trips: {trips} — DNIT criterion: {status}{extra}</source>
        <translation>ODME ({method}, multiclasse): {n_obs} observação(ões) em {n_outer} iteração(ões) externa(s) — {per_row} — total: %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% — viagens: {trips} — critério DNIT: {status}{extra}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4971"/>
        <source>Count field &apos;{}&apos;: {} post(s) without a valid value (skipped)</source>
        <translation>Campo de contagem &apos;{}&apos;: {} posto(s) sem valor válido (ignorado(s))</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5207"/>
        <source>ODME ({method}): {n_used} post(s){excluded} in {n_outer} outer iteration(s) — %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% · trips {t_b:.1f} → {t_a:.1f}{t_delta} — DNIT criterion: {status}{unmatched}{unit}</source>
        <translation>ODME ({method}): {n_used} posto(s){excluded} em {n_outer} iteração(ões) externa(s) — %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · A+B {ab_b:.1f}% → {ab_a:.1f}% · viagens {t_b:.1f} → {t_a:.1f}{t_delta} — critério DNIT: {status}{unmatched}{unit}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="853"/>
        <source>Save skim matrix (time and distance)</source>
        <translation>Exportar skims (tempo e distância entre zonas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="857"/>
        <source>Writes the zone × zone skim table (&lt;table&gt;_skim) with congested time, free-flow time and distance to the output GeoPackage.</source>
        <translation>Grava a tabela de skims zona × zona (&lt;tabela&gt;_skim) com tempo congestionado, tempo em fluxo livre e distância no GeoPackage de saída.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3620"/>
        <source>skim: {} ({} pairs, {} unreachable)</source>
        <translation>skims: {1} pares ({2} inalcançáveis) → {0}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3624"/>
        <source>skim: {} ({} pairs)</source>
        <translation>skims: {1} pares → {0}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="897"/>
        <source>Select link analysis</source>
        <translation>Análise select-link</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="900"/>
        <source>Select one or more arcs on the assignment layer (or posts on the count-posts layer) to decompose the traffic crossing them into arc flows, OD submatrix and desire lines.</source>
        <translation>Selecione um ou mais arcos na camada de alocação (ou postos na camada de postos de contagem) para decompor o tráfego que passa por eles em fluxos nos arcos, submatriz OD e linhas de desejo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3684"/>
        <source>Select at least one arc on the assignment layer or one post on the count-posts layer before running select-link analysis.</source>
        <translation>Selecione ao menos um arco na camada de alocação ou um posto na camada de postos de contagem antes de executar a análise select-link.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3705"/>
        <source>Running select-link analysis ({})…</source>
        <translation>Executando análise select-link ({})…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3769"/>
        <source>Layer &quot;{}&quot; has no arc_id field and cannot be used for select-link analysis.</source>
        <translation>A camada &quot;{}&quot; não tem campo arc_id e não pode ser usada na análise select-link.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3787"/>
        <source>None of the selected arcs match the current highway network.</source>
        <translation>Nenhum dos arcos selecionados corresponde à malha rodoviária atual.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3802"/>
        <source>The selected count posts have no usable geometry.</source>
        <translation>Os postos de contagem selecionados não têm geometria utilizável.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3831"/>
        <source>No selected count post matched the highway network within {:.0f} m.</source>
        <translation>Nenhum posto de contagem selecionado casou com a malha rodoviária a até {:.0f} m.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3925"/>
        <source>Select-link analysis failed: {}</source>
        <translation>Falha na análise select-link: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3936"/>
        <source>veh</source>
        <translation>veíc</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3939"/>
        <source>Select link ({method}): {n_arcs} arc(s), {n_pairs} OD pair(s), selected demand {dem:.1f} {unit} — layers: {arcs_tbl}, {matrix_tbl}, {desire_tbl}</source>
        <translation>Select-link ({method}): {n_arcs} arco(s), {n_pairs} par(es) OD, demanda selecionada {dem:.1f} {unit} — camadas: {arcs_tbl}, {matrix_tbl}, {desire_tbl}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="682"/>
        <source>veh/period (N hours)</source>
        <translation>veíc/período (N horas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="692"/>
        <source>Period (N hours)</source>
        <translation>Período (N horas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="700"/>
        <source>Duration N of the matrix period, in hours (N &gt; 0). Required with veh/period; 0 means &quot;not informed&quot; and blocks the run.</source>
        <translation>Duração N do período da matriz, em horas (N &gt; 0). Obrigatório com veíc/período; 0 significa &quot;não informado&quot; e bloqueia a execução.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="703"/>
        <source>Two-way matrix (apply directional split D)</source>
        <translation>Matriz nos dois sentidos (aplicar divisão direcional D)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="707"/>
        <source>Tick when the OD matrix holds two-way demand and must be multiplied by the directional factor D (0.5 ≤ D ≤ 1).</source>
        <translation>Marque quando a matriz OD contiver demanda nos dois sentidos e precisar ser multiplicada pela divisão direcional D (0,5 ≤ D ≤ 1).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="710"/>
        <source>Directional factor D</source>
        <translation>Divisão direcional D</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="718"/>
        <source>Directional factor D (0.5 ≤ D ≤ 1). Required when the matrix is two-way; 0 means &quot;not informed&quot; and blocks the run.</source>
        <translation>Divisão direcional D (0,5 ≤ D ≤ 1). Obrigatória quando a matriz é nos dois sentidos; 0 significa &quot;não informado&quot; e bloqueia a execução.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="733"/>
        <source>Use 1/f from matrix unit</source>
        <translation>Usar 1/f da unidade da matriz</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="736"/>
        <source>Sets the Model → count factor to 1/f (f = K × D from the matrix unit and two-way settings) so peak-hour modelled flows compare against counts in the matrix unit.</source>
        <translation>Define o fator modelo → contagem como 1/f (f = K × D da unidade da matriz e da opção de dois sentidos) para comparar os fluxos modelados de hora de pico com contagens na unidade da matriz.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1207"/>
        <source>The matrix unit is veh/period: set the period duration N (N &gt; 0 hours) before running.</source>
        <translation>A unidade da matriz é veíc/período: informe a duração do período N (N &gt; 0 horas) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1222"/>
        <source>The matrix unit is veh/period: set the peak-hour factor K (0 &lt; K ≤ 1) before running.</source>
        <translation>A unidade da matriz é veíc/período: informe o fator de hora de pico K (0 &lt; K ≤ 1) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1232"/>
        <source>The matrix is marked as two-way: set the directional factor D (0.5 ≤ D ≤ 1) before running.</source>
        <translation>A matriz está marcada como nos dois sentidos: informe a divisão direcional D (0,5 ≤ D ≤ 1) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1256"/>
        <source>Model → count factor set to 1/f = {:g} ({}).</source>
        <translation>Fator modelo → contagem definido como 1/f = {:g} ({}).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1317"/>
        <source>matrix unit: veh/period (N hours), N = {:g} h, K = {:g}</source>
        <translation>unidade da matriz: veíc/período (N horas), N = {:g} h, K = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1321"/>
        <source>matrix unit: veh/h (peak hour)</source>
        <translation>unidade da matriz: veíc/h (hora de pico)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1323"/>
        <source>D = {:g}</source>
        <translation>D = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1344"/>
        <source>for counts in the matrix unit use calibration factor 1/f = {:g}</source>
        <translation>para contagens na unidade da matriz use o fator de calibração 1/f = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4552"/>
        <source>factor = {:g}</source>
        <translation>fator = {:g}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4562"/>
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
        <location filename="../traffic_panel.py" line="4932"/>
        <source>{field}: {n} post(s) left out of the fit (covered by finer counts)</source>
        <translation>{field}: {n} posto(s) fora do ajuste (cobertos por contagens mais detalhadas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="756"/>
        <source>Demand model (gravity)</source>
        <translation>Modelo de demanda (gravitacional)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="761"/>
        <source>Single class only. Calibrates the impedance parameter on the observed OD matrix (mean travel time) and redistributes the demand with double-constrained balancing (Furness).</source>
        <translation>Somente classe única. Calibra o parâmetro de impedância na matriz OD observada (tempo médio de viagem) e redistribui a demanda com balanceamento de dupla restrição (Furness).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="768"/>
        <source>Impedance function</source>
        <translation>Função de impedância</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="771"/>
        <source>Exponential</source>
        <translation>Exponencial</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="772"/>
        <source>Power</source>
        <translation>Potência</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="773"/>
        <source>Gamma</source>
        <translation>Gama</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="774"/>
        <source>Shape exponent a</source>
        <translation>Expoente de forma a</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="781"/>
        <source>Shape exponent a of the gamma function c^-a · exp(-β·c). Only beta is calibrated.</source>
        <translation>Expoente de forma a da função gama c^-a · exp(-β·c). Somente o beta é calibrado.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="789"/>
        <source>Production field</source>
        <translation>Campo de produção</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="792"/>
        <source>Attraction field</source>
        <translation>Campo de atração</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="801"/>
        <source>Numeric field of the centroids layer, in the unit of the OD matrix. Empty: uses the margins of the observed matrix.</source>
        <translation>Campo numérico da camada de centroides, na unidade da matriz OD. Vazio: usa as margens da matriz observada.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="809"/>
        <source>Feedback with assignment</source>
        <translation>Realimentação com a alocação</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="813"/>
        <source>Repeats distribution and assignment (MSA on the matrices) until the matrix stops changing. Beta stays fixed.</source>
        <translation>Repete distribuição e alocação (MSA sobre as matrizes) até a matriz parar de mudar. O beta fica fixo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="818"/>
        <source>Max iterations</source>
        <translation>Iterações máximas</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="823"/>
        <source>Tolerance</source>
        <translation>Tolerância</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="830"/>
        <source>Relative difference between successive matrices.</source>
        <translation>Diferença relativa entre matrizes sucessivas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="837"/>
        <source>Run gravity model</source>
        <translation>Rodar modelo gravitacional</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="839"/>
        <source>Assigns the observed matrix, calibrates beta, redistributes the demand and writes the table matriz_od_gravidade (same unit as the input matrix) to the output GeoPackage.</source>
        <translation>Aloca a matriz observada, calibra o beta, redistribui a demanda e grava a tabela matriz_od_gravidade (mesma unidade da matriz de entrada) no GeoPackage de saída.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3971"/>
        <source>field &apos;{}&apos; has an empty, non-numeric or negative value for zone {}</source>
        <translation>o campo &apos;{}&apos; tem valor vazio, não numérico ou negativo na zona {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3989"/>
        <source>The gravity model supports a single demand class only: remove the rows of the &quot;Demand classes&quot; table.</source>
        <translation>O modelo gravitacional aceita somente classe única de demanda: remova as linhas da tabela &quot;Classes de demanda&quot;.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4012"/>
        <source>Running gravity model…</source>
        <translation>Rodando o modelo gravitacional…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4031"/>
        <source>The observed matrix has no positive inter-zone demand.</source>
        <translation>A matriz observada não tem demanda positiva entre zonas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4103"/>
        <source>Gravity model failed: {}</source>
        <translation>Falha no modelo gravitacional: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4117"/>
        <source>calibration did not converge after {} iteration(s)</source>
        <translation>a calibração não convergiu após {} iteração(ões)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4122"/>
        <source>Furness did not converge: margin error {} after {} iteration(s)</source>
        <translation>Furness não convergiu: erro de margem {} após {} iteração(ões)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4129"/>
        <source>feedback: converged in {} iteration(s) (difference {})</source>
        <translation>realimentação: convergiu em {} iteração(ões) (diferença {})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4135"/>
        <source>feedback did not converge: difference {} &gt;= {} after {} iteration(s) — increase the iterations</source>
        <translation>a realimentação não convergiu: diferença {} &gt;= {} após {} iteração(ões) — aumente as iterações</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4142"/>
        <source>attractions scaled to the total of the productions</source>
        <translation>atrações escaladas ao total das produções</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4147"/>
        <source>origin</source>
        <translation>origem</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4147"/>
        <source>destination</source>
        <translation>destino</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4154"/>
        <source>zones without any reachable pair (left out): {}</source>
        <translation>zonas sem nenhum par alcançável (ficaram de fora): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4160"/>
        <source>{}; output matrix in the same unit</source>
        <translation>{}; matriz de saída na mesma unidade</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4162"/>
        <source>table: {} ({} pairs)</source>
        <translation>tabela: {} ({} pares)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4164"/>
        <source>Gravity model ({func}): beta = {beta}; mean travel time observed {obs} min, modelled {mod} min; Furness: {it} iteration(s) — {notes}</source>
        <translation>Modelo gravitacional ({func}): beta = {beta}; tempo médio de viagem observado {obs} min, modelado {mod} min; Furness: {it} iteração(ões) — {notes}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2014"/>
        <source>{}: could not reproject coordinates from EPSG:4326 to {}: {}</source>
        <translation>{}: não foi possível reprojetar as coordenadas de EPSG:4326 para {}: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2060"/>
        <source>Could not read OSM turn restrictions file &apos;{}&apos;: {}</source>
        <translation>Não foi possível ler o arquivo de restrições de conversão OSM &apos;{}&apos;: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="238"/>
        <source>Official highway (SNV/DER)</source>
        <translation>Rodoviária oficial (SNV/DER)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="238"/>
        <source>Urban OSM (Overpass)</source>
        <translation>Urbana OSM (Overpass)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1673"/>
        <source>The installed GisBR version does not support urban OSM download. Update the GisBR plugin.</source>
        <translation>A versão instalada do plugin GisBR não suporta o download da malha urbana OSM. Atualize o plugin GisBR.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2995"/>
        <source>Desire Lines — downloading the OSM urban network ({})</source>
        <translation>Desire Lines — baixando malha urbana OSM ({})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2999"/>
        <source>Downloading the OSM urban network in the background…</source>
        <translation>Baixando a malha urbana OSM em segundo plano…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3036"/>
        <source>Could not download the OSM urban network: {}</source>
        <translation>Não foi possível baixar a malha urbana OSM: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3065"/>
        <source>OSM urban network downloaded: {feicoes} segment(s) into {table} — consolidation: nodes {nos_antes} → {nos_depois}, arcs {arcos_antes} → {arcos_depois}; missing attributes: {sem_lanes} without lanes, {sem_maxspeed} without maxspeed</source>
        <translation>Malha urbana OSM baixada: {feicoes} trecho(s) em {table} — consolidação: nós {nos_antes} → {nos_depois}, arcos {arcos_antes} → {arcos_depois}; atributos ausentes: {sem_lanes} sem lanes, {sem_maxspeed} sem maxspeed</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3082"/>
        <source>OSM consolidation (radius {:.0f} m): nodes {} → {}, arcs {} → {} ({} cluster(s))</source>
        <translation>Consolidação OSM (raio {:.0f} m): nós {} → {}, arcos {} → {} ({} grupo(s))</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3093"/>
        <source>OSM attributes: {} segment(s), {} without lanes, {} without maxspeed</source>
        <translation>Atributos OSM: {} trecho(s), {} sem lanes, {} sem maxspeed</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3101"/>
        <source>OSM phase times: download {:.1f}s, topology {:.1f}s, filter {:.1f}s, consolidation {:.1f}s, layer {:.1f}s (total {:.1f}s)</source>
        <translation>Tempos por fase OSM: download {:.1f}s, topologia {:.1f}s, filtro {:.1f}s, consolidação {:.1f}s, camada {:.1f}s (total {:.1f}s)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="602"/>
        <source>Could not read class table &apos;{}&apos;: {}</source>
        <translation>Não foi possível ler a tabela de classes &apos;{}&apos;: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="864"/>
        <source>Contract degree-2 nodes</source>
        <translation>Contrair nós de grau 2</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="868"/>
        <source>Merges chains of degree-2 nodes before allocating, with the same flows per original arc. Only AoN/MSA/FW/CFW/BFW in Assignment and in the gravity model; SUE, ODME, calibration, select link and skims use the original network.</source>
        <translation>Funde cadeias de nós de grau 2 antes de alocar, com os mesmos fluxos por arco original. Vale só para AoN/MSA/FW/CFW/BFW na Alocação e no modelo gravitacional; SUE, ODME, calibração, select link e skims usam a malha original.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2515"/>
        <source>Degree-2 node contraction skipped: SUE runs on the original network.</source>
        <translation>Contração de nós de grau 2 ignorada: o SUE roda na malha original.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2525"/>
        <source>Degree-2 node contraction applies to the allocation only; ODME, calibration, select link and skims use the original network.</source>
        <translation>A contração de nós de grau 2 vale só para a alocação; ODME, calibração, select link e skims usam a malha original.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3582"/>
        <source>contraction: {} → {} arcs</source>
        <translation>contração: {} → {} arcos</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="877"/>
        <source>Import GMNS…</source>
        <translation>Importar GMNS…</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="879"/>
        <source>Reads node.csv and link.csv (and movement.csv, if any) of a GMNS folder, writes the network to the output GeoPackage and selects it as the highway layer. Coordinates must be WGS84 degrees; they are reprojected to the metric CRS of the study area.</source>
        <translation>Lê node.csv e link.csv (e movement.csv, se houver) de uma pasta GMNS, grava a malha no GeoPackage de saída e a seleciona como camada de rodovias. As coordenadas devem estar em graus WGS84; são reprojetadas para o CRS métrico da área de estudo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="886"/>
        <source>Export GMNS</source>
        <translation>Exportar GMNS</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="889"/>
        <source>After the assignment, writes the network and the result as GMNS (node.csv, link.csv with volume and vc) in the folder &lt;GeoPackage name&gt;_gmns_&lt;table&gt;, next to the output GeoPackage.</source>
        <translation>Após a alocação, grava a malha e o resultado como GMNS (node.csv, link.csv com volume e vc) na pasta &lt;nome do GeoPackage&gt;_gmns_&lt;tabela&gt;, ao lado do GeoPackage de saída.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2751"/>
        <source>GMNS folder (node.csv, link.csv)</source>
        <translation>Pasta GMNS (node.csv, link.csv)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2758"/>
        <source>Could not read the GMNS folder: {}</source>
        <translation>Não foi possível ler a pasta GMNS: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2763"/>
        <source>The GMNS folder has no node with coordinates.</source>
        <translation>A pasta GMNS não tem nenhum nó com coordenadas.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2769"/>
        <source>The GMNS node coordinates are not WGS84 degrees (longitude/latitude); reproject node.csv and link.csv to EPSG:4326 and import again.</source>
        <translation>As coordenadas dos nós GMNS não são graus WGS84 (longitude/latitude); reprojete node.csv e link.csv para EPSG:4326 e importe de novo.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2778"/>
        <source>Could not determine a metric CRS for the GMNS network.</source>
        <translation>Não foi possível determinar um CRS métrico para a malha GMNS.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2794"/>
        <source>Could not read the GMNS network: {}</source>
        <translation>Não foi possível ler a malha GMNS: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2799"/>
        <source>No GMNS link was imported ({} read, {} discarded by allowed_uses, {} without nodes/geometry).</source>
        <translation>Nenhum link GMNS foi importado ({} lidos, {} descartados por allowed_uses, {} sem nós/geometria).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2837"/>
        <source>Could not load the imported network from {}</source>
        <translation>Não foi possível carregar a malha importada de {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2870"/>
        <source>GMNS import failed: {}</source>
        <translation>Falha na importação GMNS: {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2881"/>
        <source>GMNS imported: {nos} node(s), {links} link(s) into {table}; discarded: {permit} by allowed_uses, {geom} without nodes/geometry, {dup} with duplicate id; turn rules: {lidas} read, {desc} discarded</source>
        <translation>GMNS importado: {nos} nó(s), {links} link(s) em {table}; descartados: {permit} por allowed_uses, {geom} sem nós/geometria, {dup} com id duplicado; regras de conversão: {lidas} lidas, {desc} descartadas</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2892"/>
        <source> ({} rule(s) into {})</source>
        <translation> ({} regra(s) em {})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2894"/>
        <source>CRS: coordinates reprojected from EPSG:4326 to {}</source>
        <translation>CRS: coordenadas reprojetadas de EPSG:4326 para {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3616"/>
        <source>GMNS: {} ({} links)</source>
        <translation>GMNS: {} ({} links)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1850"/>
        <source>Intersection control layer &apos;{}&apos; has no &apos;controle&apos; field; ignored.</source>
        <translation>A camada de controle de interseção &apos;{}&apos; não tem o campo &apos;controle&apos;; ignorada.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1880"/>
        <source>Intersection control feature #{} has empty geometry; ignored.</source>
        <translation>A feição #{} do controle de interseção tem geometria vazia; ignorada.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1955"/>
        <source>Turns layer &apos;{}&apos; is missing required &apos;de_link&apos;/&apos;para_link&apos; fields; ignored.</source>
        <translation>A camada de conversões &apos;{}&apos; não tem os campos obrigatórios &apos;de_link&apos;/&apos;para_link&apos;; ignorada.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3451"/>
        <source>SUE (logit, Dial) supports a single demand class only: remove the rows of the &quot;Demand classes&quot; table or choose another method.</source>
        <translation>O SUE (logit, Dial) aceita uma única classe de demanda: remova as linhas da tabela &quot;Classes de demanda&quot; ou escolha outro método.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3586"/>
        <source>θ = {:g} 1/min</source>
        <translation>θ = {:g} 1/min</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3613"/>
        <source>movements: {} (intersection delay: {} veh·h)</source>
        <translation>movimentos: {} (atraso nas interseções: {} veíc·h)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3664"/>
        <source>Select-link analysis does not support SUE (logit, Dial): choose AoN, MSA, FW, CFW or BFW.</source>
        <translation>A análise de select link não suporta SUE (logit, Dial): escolha AoN, MSA, FW, CFW ou BFW.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4982"/>
        <source>ODME does not support SUE (logit, Dial): choose AoN, MSA, FW, CFW or BFW on the Assignment tab.</source>
        <translation>O ODME não suporta SUE (logit, Dial): escolha AoN, MSA, FW, CFW ou BFW na aba Alocação.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5261"/>
        <source>Desire Lines — Macro-simulation (Urban)</source>
        <translation>Desire Lines — Macrossimulação (Urbano)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4447"/>
        <source>Unknown demand class(es): {}</source>
        <translation>Classe(s) de demanda desconhecida(s): {}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4557"/>
        <source>{field} ({classes}): {n} post(s) · A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse}</source>
        <translation>{field} ({classes}): {n} posto(s) · A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4581"/>
        <source>{field}: {n} post(s) excluded from total summary (covered by finer counts)</source>
        <translation>{field}: {n} posto(s) excluído(s) do resumo total (cobertos por contagens mais detalhadas)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4593"/>
        <source>Calibration (multiclass): {n} observation(s) — {per_row} — total: A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse} — DNIT criterion (≥60% A, ≥95% A+B): {status} (factor {factor}){extra}</source>
        <translation>Calibração (multiclasse): {n} observação(ões) — {per_row} — total: A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse} — critério DNIT (≥60% A, ≥95% A+B): {status} (fator {factor}){extra}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4628"/>
        <source>Post {} ({}): count {}, modeled {}, GEH {:.2f}</source>
        <translation>Posto {} ({}): contagem {}, modelado {}, GEH {:.2f}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="710"/>
        <source>Capacity unit</source>
        <translation>Unidade da capacidade</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="714"/>
        <source>veh/h</source>
        <translation>veíc/h</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="2503"/>
        <source>{0} link(s) without informed capacity (capacity unit veh/day, no HCM fallback): {1}</source>
        <translation>{0} link(s) sem capacidade informada (unidade da capacidade veíc/dia, sem fallback HCM): {1}</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="716"/>
        <source>Unit of the link capacity column. With veh/day, the OD matrix must also be veh/day, peak-hour factor K is ignored, and every link must have an informed capacity (no HCM fallback).</source>
        <translation>Unidade da coluna de capacidade dos links. Com veíc/dia, a matriz OD também precisa estar em veíc/dia, o fator de hora de pico K é ignorado e todo link precisa ter capacidade informada (sem fallback HCM).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1242"/>
        <source>The capacity unit is veh/day: set the matrix unit to veh/day (AADT) before running.</source>
        <translation>A unidade da capacidade é veíc/dia: defina a unidade da matriz como veíc/dia (VMDa) antes de executar.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1247"/>
        <source>The capacity unit is veh/day: disable &quot;Flow-dependent intersection delay (Akçelik approach)&quot; before running (approach capacities are hourly).</source>
        <translation>A unidade da capacidade é veíc/dia: desmarque &quot;Atraso dependente do fluxo em interseções (aproximação Akçelik)&quot; antes de executar (as capacidades de aproximação são horárias).</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1379"/>
        <source>matrix unit: veh/day (AADT), capacity unit: veh/day (no K)</source>
        <translation>unidade da matriz: veíc/dia (VMDa), unidade da capacidade: veíc/dia (sem K)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1410"/>
        <source>capacity in PCE/day (heavy vehicles enter through the PCE, without the HCM f_HV)</source>
        <translation>capacidade em UCP/dia (os pesados entram pela UCP, sem o f_HV do HCM)</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="1830"/>
        <source>Sets the Model → count factor to 1/f (f = D from the two-way setting) so daily modelled flows compare against counts in the matrix unit.</source>
        <translation>Define o fator modelo → contagem como 1/f (f = D da opção de dois sentidos) para comparar os fluxos modelados diários com contagens na unidade da matriz.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4901"/>
        <source>counts compared as daily volumes (factor 1); for counts in the matrix unit use 1/f = {:g}</source>
        <translation>contagens comparadas como volumes diários (fator 1); para contagens na unidade da matriz use 1/f = {:g}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="412"/>
        <source>Capacity unit: {0}</source>
        <translation>Unidade da capacidade: {0}</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="456"/>
        <source>Volumes are in veh/day (AADT).</source>
        <translation>Os volumes estão em veíc/dia (VMDa).</translation>
    </message>
    <message>
        <location filename="../scenario_layout.py" line="471"/>
        <source>Warning: the scenarios have different capacity units (veh/h vs veh/day); the volumes are not comparable.</source>
        <translation>Atenção: os cenários têm unidades de capacidade diferentes (veíc/h vs veíc/dia); os volumes não são comparáveis.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3558"/>
        <source>SciPy is not available in the QGIS Python environment; the assignment uses the pure-Python shortest path (heapq), which is slow and runs on a single core. To enable the compiled engine, install SciPy and restart QGIS. Windows (OSGeo4W Shell): python -m pip install scipy. QGIS Flatpak: flatpak run --command=python3 org.qgis.qgis -m pip install --user scipy{} (the Flatpak has no pip3, only python3 -m pip). Other Linux/macOS: python3 -m pip install --user scipy (or the python3-scipy package of your distribution).</source>
        <translation>O SciPy não está disponível no ambiente Python do QGIS; a alocação usa o caminho mínimo em Python puro (heapq), que é lento e roda em um único núcleo. Para habilitar o motor compilado, instale o SciPy e reinicie o QGIS. Windows (OSGeo4W Shell): python -m pip install scipy. QGIS Flatpak: flatpak run --command=python3 org.qgis.qgis -m pip install --user scipy{} (no Flatpak não existe pip3, só python3 -m pip). Demais Linux/macOS: python3 -m pip install --user scipy (ou o pacote python3-scipy da distribuição).</translation>
    </message>
    <message>
        <location filename="../ui_common.py" line="156"/>
        <source>Cancel</source>
        <translation>Cancelar</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3721"/>
        <source>Cancelled by the user.</source>
        <translation>Cancelado pelo usuário.</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3616"/>
        <source>Assignment ({})</source>
        <translation>Alocação ({})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3861"/>
        <source>Select link ({})</source>
        <translation>Select-link ({})</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="3994"/>
        <source>select link</source>
        <translation>select-link</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4175"/>
        <source>Gravity model</source>
        <translation>Modelo gravitacional</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4248"/>
        <source>Gravity model · feedback</source>
        <translation>Modelo gravitacional · realimentação</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="4995"/>
        <source>ODME</source>
        <translation>ODME</translation>
    </message>
    <message>
        <location filename="../traffic_panel.py" line="5013"/>
        <source>ODME · initial assignment</source>
        <translation>ODME · alocação inicial</translation>
    </message>
</context>
</TS>
