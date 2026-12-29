<p align="center">
  <img src="Desire_Lines.jpeg" alt="Desire Lines" width="100%">
</p>

<p align="center"><a href="README.md">English</a> · <b>Português (Brasil)</b></p>

# Desire Lines

Da matriz origem/destino às linhas de desejo e à demanda alocada, dentro do QGIS.

**[Versões e histórico](https://desirelines.dcamargo.com.br/changelog/)** · QGIS 3.0 a 4.x · Qt5 e Qt6 · GPL-2.0-or-later

📖 Documentação: https://desirelines.dcamargo.com.br

## O que faz

O Desire Lines é um plugin do QGIS para análise de demanda de transporte a partir de uma matriz Origem/Destino (OD). Com a matriz e uma camada de zonas de tráfego, ele gera centroides, linhas de desejo e demanda alocada, sobre uma rede sintética de vizinhança, sobre a malha rodoviária real (capacidade pelo HCM 6ª edição) ou sobre a malha urbana do OpenStreetMap. Foi feito para planejadores de transporte, não para programadores, e cada etapa grava uma tabela no mesmo GeoPackage de saída.

O plugin tem um diálogo principal com três abas e dois painéis acopláveis:

1. **Matriz OD**: importa a matriz OD (CSV) e a camada de zonas de tráfego, e gera os centroides.
2. **Linhas de desejo**: desenha uma reta por par OD entre os centroides, com espessura proporcional ao fluxo e estilo graduado (Natural Breaks) que você pode editar em Simbologia.
3. **AoN (Delaunay)**: alocação Tudo-ou-Nada (All-or-Nothing) sobre uma rede sintética de Delaunay entre os centroides, com separação opcional por sentido (`flow_ab` / `flow_ba`). O SRC métrico é escolhido automaticamente (UTM, ou SIRGAS 2000 / Brazil Albers, EPSG:10857, para áreas extensas).
4. **Macrossimulação (Rodoviário)** (painel acoplável): alocação sobre a malha rodoviária real (redes DNIT/SNV e DERs estaduais via GISBR, ou camada própria), com capacidade por sentido pelo HCM 6ª edição (cap. 15 pista simples, cap. 12 pista dupla e autoestrada) e tempo de viagem pela BPR.
5. **Macrossimulação (Urbano)** (painel acoplável): alocação sobre a malha viária do OpenStreetMap (via GISBR), camada própria ou pasta GMNS, com capacidade e velocidade livre por classe funcional (hierarquia `highway` do OSM), funções de atraso por arco (BPR, cônica de Spiess ou Akçelik), controle de interseções, conversões proibidas e penalizadas, restrições de conversão do OSM e vários conectores por zona. As tabelas levam o prefixo `urb_`.

Os dois painéis compartilham o mesmo motor e as mesmas ferramentas:

- **Métodos**: Tudo-ou-Nada, equilíbrio determinístico por MSA, Frank-Wolfe, Frank-Wolfe conjugado (CFW) ou biconjugado (BFW, o padrão), validados com o benchmark de equilíbrio do usuário de Sioux Falls, e equilíbrio estocástico do usuário (SUE, logit de Dial). A execução mostra o progresso e pode ser cancelada.
- **Saída**: volume, capacidade, v/c, nível de serviço (LOS) aproximado por faixa de v/c, tempo, atraso, método, escopo e a procedência de cada parâmetro. Nenhum parâmetro é assumido em silêncio: cada um tem um padrão documentado, que pode ser alterado globalmente ou por campo da camada.
- **Demanda**: matrizes horárias, diárias ou de um período de várias horas, alocação multiclasse em unidades de carro de passeio (UCP) com preset para as matrizes da PNT (leves, pesados I e pesados II) e modelo de demanda gravitacional com realimentação opcional pela alocação.
- **Calibração**: comparação com contagens (GEH, também por classe) e estimação da matriz OD (ODME).
- **Análise**: *select link*, skims, indicadores de sistema e layout de impressão de várias folhas que compara um cenário base e um proposto.

## Instalação

### Pelo repositório de plugins do QGIS

No QGIS, vá em **Complementos → Gerenciar e Instalar Complementos**, procure por "Desire Lines" e instale. O QGIS avisa quando sai versão nova.

### Onde ele aparece

O plugin adiciona um único botão na barra de ferramentas, com uma seta de menu: o ícone abre o diálogo Desire Lines, e o menu da seta oferece Desire Lines, Macrossimulação (Rodoviário) e Macrossimulação (Urbano). Ele também está em **Vetor → Desire Lines**.

![Botão do Desire Lines na barra de ferramentas e entrada no menu Vetor](https://github.com/user-attachments/assets/69aaddac-a9c1-4cee-a3cb-c3fb0cbf7148)

### GISBR (opcional)

O [GISBR](https://github.com/d-camargo/gisbr) só é necessário para baixar a malha rodoviária oficial e a malha viária do OpenStreetMap. Sem ele, um diálogo sugere instalá-lo (com a opção "Não mostrar novamente"). As três abas funcionam normalmente, e os dois painéis continuam funcionando com uma camada de rede já carregada no projeto. Só o download fica desativado.

### SciPy (opcional)

A alocação usa o motor compilado de caminhos mínimos do SciPy quando ele está disponível no Python do QGIS; sem ele, usa um motor mais lento em Python puro e avisa no log como instalar.

## Escopo

A macrossimulação atende **rodovias rurais e interurbanas** (capacidade pelo HCM 6ª edição, caps. 12 e 15) e **redes viárias urbanas em nível macroscópico** (como malhas OSM ou municipais) para planejamento estratégico, combinando capacidade e velocidade livre padrão por classe funcional urbana (`classe_funcional`), funções de atraso por arco (BPR, cônica de Spiess e Akçelik), equilíbrio estocástico logit de Dial (SUE) e expansão seletiva de interseções com proibições e penalidades de conversão e atraso opcional por aproximação dependente do fluxo (Akçelik) (`<camada>_movimentos`).

Para redes urbanas e metropolitanas, o painel urbano baixa a **malha viária do OpenStreetMap via GISBR** (alternativa à malha oficial SNV/DER, sem somar a ela), consolidando interseções complexas em nós únicos. As velocidades livres por classe seguem o Código de Trânsito Brasileiro (CTB, art. 61, § 1º, I); a capacidade por faixa é o padrão do plugin, sem fonte nacional publicada, e ambas podem ser substituídas por uma tabela de classes em CSV (proveniência `usuario`). Cada zona pode ter vários conectores, com classes proibidas para conector, e cadeias de nós de grau 2 são contraídas de forma exata antes da alocação (SUE, ODME, calibração, *select link* e skims usam a malha original; a ODME exige um conector por zona). Redes no formato **GMNS** (`node.csv`/`link.csv`) podem ser importadas, e a malha e o resultado, exportados. Veja a [documentação](https://desirelines.dcamargo.com.br) para métodos, tempos de execução e estado da calibração.

> [!WARNING]
> Permanecem explicitamente **fora de escopo**: HCM urbano operacional/analítico (caps. 16–22: programação semafórica, verde efetivo g/C, rotatórias e *weaving*), propagação de filas (*spillback*) e alocação dinâmica (DTA), transporte coletivo / divisão modal e microssimulação veicular. Travessias urbanas em malhas rodoviárias sem `classe_funcional` nem `capacidade` informada continuam marcadas com `escopo = 'urbano'` e aviso no log.

## Primeiros passos com dados de exemplo

A pasta `examples/` traz dois conjuntos de dados prontos para uso:

- `examples/RMSP`: Região Metropolitana de São Paulo, tabela da pesquisa OD 2017 e GeoPackage das zonas.
- `examples/Microrregioes_MG`: microrregiões de Minas Gerais, matriz OD e GeoPackage.

Para um passo a passo completo, veja o tutorial: https://desirelines.dcamargo.com.br/guias/exemplos/

## Desenvolvimento

```bash
make deploy            # cria link simbólico de desire_lines/ no perfil padrão do QGIS
make deploy-flatpak    # idem, para o QGIS em Flatpak
make undeploy          # remove o link simbólico
make undeploy-flatpak  # remove o link simbólico (Flatpak)
```

Depois do deploy, recarregue o plugin com o Plugin Reloader.

## No blog

Posts sobre o plugin em dcamargo.com.br, do mais recente ao mais antigo:

- [Sioux Falls e o Frank-Wolfe: alocação de equilíbrio no Desire Lines](https://www.dcamargo.com.br/2026/10/30/desire-lines-frank-wolfe-sioux-falls.html) (30/10/2026)
- [Matriz Origem e Destino: como ler a tabela e quando empilhar os dados](https://www.dcamargo.com.br/2026/10/27/matriz-origem-e-destino-como-ler-a-tabela-e-quando-empilhar.html) (27/10/2026)
- [Desire Lines 0.3.2: interface em português e compatibilidade com QGIS 4.x (Qt6)](https://www.dcamargo.com.br/2026/07/14/desire-lines-pt-br-qt6-qgis4.html) (14/07/2026)
- [Desire Lines 0.2.0: Alocação AoN sobre redes Delaunay e melhorias de usabilidade no QGIS](https://www.dcamargo.com.br/2026/06/03/desire-lines-aon-delaunay-qgis.html) (03/06/2026)
- [Plugin Desire Lines disponível no repositório oficial do QGIS](https://www.dcamargo.com.br/2026/05/21/plugin-desire-lines-oficial-qgis.html) (21/05/2026)

## Documentação e suporte

- Documentação: https://desirelines.dcamargo.com.br
- Issues: https://github.com/d-camargo/desire_lines/issues
- Histórico de versões: [site da documentação](https://desirelines.dcamargo.com.br/changelog/) (em inglês: [CHANGELOG.md](CHANGELOG.md); ambos gerados de `desire_lines/metadata.txt`)

## Licença

GPL-2.0-or-later, veja [LICENSE](LICENSE). Autor: Diego Camargo.
