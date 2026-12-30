# Modelo de site para estúdio de Pilates

A pasta `site` é o que vai para o ar. A pasta `ferramentas` fica só com você.

## Trocar de cliente

1. Copie a pasta `site` inteira com o nome do cliente.
2. Abra `index.html` em um editor de texto e altere os campos do bloco `SITE`, no começo do arquivo: regime, url, nome, slogan, endereço, telefone, cores, horários, equipe e empresa. Mude `demo` para `false`.
3. Coloque as fotos do cliente em uma pasta, com os nomes `hero`, `m1` a `m4`, `reformer`, `cadillac`, `chair`, `barrel`, `e1`, `e2`, `e3` e `p1`. Depois rode:
   `python ferramentas/fotos.py pasta-das-fotos site/assets/img`
   Todas saem com o mesmo tratamento de cor e nos tamanhos certos. Precisa de Python com Pillow (`pip install pillow`).
4. Atualize as descrições das fotos em `SITE.fotos.alt`.
5. Abra o `index.html` no Chrome e confira a página.
6. No fim do endereço, acrescente `?gerar` e tecle Enter. O Chrome baixa um `index.html` novo. Coloque-o no lugar do antigo.
7. Arraste a pasta `site` para o Netlify.

**Por que o passo 6 existe.** O WhatsApp e o Google leem o arquivo antes de o JavaScript rodar. O `?gerar` grava o nome, os textos e a imagem do cliente direto no arquivo. Sem ele, a página abre certa, mas o preview no WhatsApp mostra os dados antigos.

O `?gerar` também confere as regras. No regime `fisioterapia`, ele não gera o arquivo se encontrar "grátis", "gratuito", "cortesia", "desconto", "aula", "aluno" ou preço em reais, nem se faltar o CREFITO de alguém. No regime `educacao_fisica`, exige o CREF.

## Antes de publicar

- `url` precisa ser o endereço final do site. A imagem do preview do WhatsApp depende dele. A demonstração está com `https://eixo-pilates-demo.netlify.app`: use esse nome no Netlify ou troque o campo e rode o `?gerar`.
- As fotos da demonstração são de banco de imagens (veja `ferramentas/CREDITOS.md`). Troque as que têm gente, principalmente o retrato da equipe.
- Avaliações: use só as reais, copiadas do Google. No regime `fisioterapia`, o nome do autor só aparece com `autorizado: true`, que exige autorização por escrito. Confirme a regra atual com o CREFITO-3.
- Sem avaliações e com `demo: false`, a seção "O que dizem" some. O exemplo aparece só na demonstração.
- Vídeo: coloque o arquivo em `assets/video` e preencha `video`. Até 700 KB, de 6 a 10 segundos, sem som.

## Conferir depois de publicar

- Preview do WhatsApp: mande o link para você mesmo. Se aparecer uma versão antiga, acrescente `?v=2` ao link.
- Dados para o Google: cole o endereço em validator.schema.org.
