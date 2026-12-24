# Fluxos do Brasil

Painel que mostra o que sai e entra no Brasil: por onde passa, de que estado vem, quanto vale, quanto pesa e onde há mais roubo de carga. Usa só dados públicos e oficiais.

## Ver o painel

Abra `painel/index.html` no navegador. Não precisa instalar nada.

## Atualizar os dados

O MDIC publica números novos no começo de cada mês. Para trazer:

```
python3 coletar.py
```

Leva alguns minutos e só exige o Python 3.10 ou mais novo. O programa busca os dados na [API do Comex Stat](https://api-comexstat.mdic.gov.br/docs), confere cada soma com o total oficial e refaz `painel/dados.js`. Se algo não bater, ele para e deixa o painel como estava.

As respostas ficam guardadas em `dados_brutos/`, uns 90 MB por atualização. Essa pasta não vai para o repositório e pode ser apagada quando quiser.

## O que está em cada pasta

| Caminho | Para que serve |
|---|---|
| `painel/` | A página: `index.html`, `estilo.css`, `app.js` e os dados prontos |
| `coletar.py` | O comando de atualização |
| `coletor/produtos.py` | Grupos de produtos, por código NCM |
| `coletor/locais.csv` | Portos, aeroportos e fronteiras, com coordenadas e códigos da Receita |
| `coletor/roubo_carga.csv` | Roubos de carga por estado, de 2007 a 2021 |
| `coletor/api.py`, `comex.py`, `montagem.py` | Busca, soma e formato do arquivo do painel |
| `coletor/geografia.py` | Gera o contorno do mapa (só se a malha mudar) |
| `testes/` | `python3 -m unittest`, funciona sem internet |

Para criar um grupo de produtos, acrescente uma linha em `produtos.py`. Se a Receita abrir uma unidade nova, `coletar.py` avisa e basta incluir o código em `locais.csv`.

## Fontes

- **Exportação e importação:** [Comex Stat](https://comexstat.mdic.gov.br/), do MDIC. Valores FOB, em dólar.
- **Roubos de carga:** Anuário Brasileiro de Segurança Pública, pela [Base dos Dados](https://basedosdados.org/). O último ano ali é 2021.
- **Mapa:** malha dos estados do IBGE e países vizinhos da Natural Earth.

## O que ele não mostra

- **Comércio só entre estados.** Está em notas fiscais, protegidas por sigilo.
- **Cargas individuais.** Não há transportadora, rota nem horário. O menor recorte por local é a soma de um ano.
- **O caminho percorrido.** As linhas ligam o centro do estado ao ponto de saída.
- **Cargas sensíveis em destaque.** Armas, explosivos, papel-moeda e material radioativo ficam em "Demais produtos" de propósito.

Na exportação, o estado é onde o produto foi feito. Na importação, é para onde a carga vai. A sede da empresa que vendeu ou comprou não conta. O ponto de saída ou de entrada é a unidade da Receita Federal que registrou a passagem, uma aproximação do porto ou aeroporto.
