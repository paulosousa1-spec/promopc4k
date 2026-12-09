# PromoPC 4K

Monitor gratuito de computadores desktop para jogos AAA em 4K, com orçamento máximo de **1.400 €**.

## Fontes e validação

- **Compensa** é a fonte principal para descobrir computadores, comparar lojas, consultar o preço total indicado com portes e ver histórico de preços.
- **Bing RSS** é uma fonte secundária para descobrir páginas adicionais; uma pista de pesquisa nunca é tratada automaticamente como promoção.
- Para os computadores que cumprem o patamar 4K, o coletor segue até três ligações de loja e tenta confirmar na página do vendedor o modelo da GPU, o preço atual e o estado de stock.
- O JSON distingue o preço indicado pelo comparador do preço lido na página da loja e distingue o stock indicado pelo comparador do stock verificado na loja.
- Se a loja bloquear o acesso, não mostrar o preço ou não permitir confirmar o modelo, o preço/stock ficam por confirmar e não podem gerar alerta.

## Critério 4K

A lista principal inclui apenas torres com GPU de nível mínimo 8: RTX 5070 Ti, RTX 4070 Ti SUPER, RTX 4080/5080, RX 9070 XT, RX 7900 XT/XTX ou equivalentes reconhecidos pelo coletor. São opções de entrada para 4K com ajustes/upscaling ou superiores. GPUs como RTX 5060, RTX 5060 Ti e RTX 5070 ficam fora da lista principal, mesmo que tenham preço baixo, por não corresponderem ao objetivo 4K AAA definido.

## Quando é recomendada uma promoção

Um alerta só é recomendado quando:
1. O preço atual foi lido na página da loja;
2. A loja indica o produto disponível;
3. O total indicado pelo comparador está dentro de 1.400 €;
4. O histórico do comparador indica mínimo histórico, bom preço ou preço pelo menos 5% abaixo da média de 90 dias.

Mesmo assim, confirmar portes finais, vendedor, configuração e disponibilidade no checkout antes de comprar.

## Atualização e limitações

- GitHub Actions executa a recolha duas vezes por dia, às 08:00 e 20:00 UTC.
- A recolha é gratuita e depende de páginas públicas; algumas lojas bloqueiam pedidos automatizados.
- Não existe garantia de cobertura total nem de alertas em tempo real. A aplicação lê os dados publicados quando atualiza.
- Histórico insuficiente ou bloqueios são assinalados como informação por confirmar; não se inventam preços, descontos ou stock.
