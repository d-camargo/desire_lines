# Fixture GMNS gerada pelo osm2gmns (saída real)

`node.csv` (182 nós) e `link.csv` (240 links) são a saída **sem edição** do
osm2gmns sobre um recorte do OpenStreetMap no centro de Belo Horizonte (MG).
Usada em `test/test_gmns.py` (`TestFixtureOsm2gmns`) para validar `traffic/gmns.py`
contra o formato que a ferramenta de fato produz.

## Procedência

| Item | Valor |
|---|---|
| Dados | OpenStreetMap, API `https://api.openstreetmap.org/api/0.6/map` |
| bbox (oeste,sul,leste,norte) | `-43.9420,-19.9400,-43.9340,-19.9330` |
| Data do download | 2026-12-08 |
| Ferramenta | osm2gmns 1.0.1 (PyPI), Python 3.11, venv temporário fora do repositório |
| Chamada | `net = osm2gmns.getNetFromFile('bh.osm', mode_types='auto')`; `osm2gmns.outputNetToCSV(net, output_folder=...)` |
| Edição posterior | nenhuma (os dois CSV são copiados como saíram) |

O recorte `.osm` bruto não é versionado (1,3 MB); para regenerar, baixe o
mesmo bbox e rode a chamada acima. O mapa do OSM muda, então um novo download pode
diferir desta fixture.

## Licenças

- **Dados: ODbL 1.0** — © OpenStreetMap contributors
  (<https://www.openstreetmap.org/copyright>). Os CSV são trabalho derivado de dados
  OSM (base de dados derivada) e permanecem sob ODbL, com atribuição.
- **osm2gmns** é GPL-3.0-or-later (metadados do pacote). **Nenhum código dele está
  neste repositório**: só o formato dos arquivos de saída foi lido. O plugin lê e escreve
  CSV com a `csv` da stdlib.

## Conteúdo observado (para quem for ler os testes)

- Todos os links são direcionados (`directed=1`, `dir_flag=1`); vias de dois sentidos
  aparecem como dois links.
- `facility_type` traz a classe OSM (`primary`, `secondary`, `tertiary`, `residential`);
  `link_type` é um código numérico próprio do osm2gmns (3 a 6) e não é interpretado.
- `allowed_uses` é `auto` em todos os links.
- `free_speed` (km/h) vem vazio em 149 links, `lanes` em 37 e `capacity` em todos os
  240: o plugin completa com o padrão por classe (proveniência `padrao`).
- A saída vem sem `movement.csv`.
- `geometry` em WGS84 (graus); o importador exige um CRS métrico (`transformar`).
- Boa parte das vias é de mão única e o recorte corta ruas na borda: só 103 dos 182 nós
  formam a maior componente fortemente conexa, e é nela que o teste ancora os 4
  centroides.
