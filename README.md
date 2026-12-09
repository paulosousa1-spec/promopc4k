# PromoPC 4K

Monitor gratuito de computadores desktop para jogos AAA em 4K, com orçamento máximo de **1.400 €**.

## Fontes e validação

- **Compensa** é a fonte principal para descobrir computadores, comparar lojas, consultar o preço total indicado com portes e ver histórico de preços.
- **Bing RSS** é uma fonte secundária para descobrir páginas adicionais, com consultas específicas para PcComponentes, PCDIGA, Globaldata, Amazon.es, MediaMarkt Espanha, Worten, FNAC e Chip7; uma pista de pesquisa nunca é tratada automaticamente como promoção.
- Para os computadores que cumprem o patamar 4K, o coletor segue até três ligações de loja e tenta confirmar na página do vendedor o modelo da GPU, o preço atual e o estado de stock.
- O JSON distingue o preço indicado pelo comparador do preço lido na página da loja e distingue o stock indicado pelo comparador do stock verificado na loja.
- Se a loja bloquear o acesso, não mostrar o preço ou não permitir confirmar o modelo, o preço/stock ficam por confirmar e não podem gerar alerta.

## Critério 4K

Todos os computadores desktop detetados com GPU dedicada identificada são publicados, incluindo RTX 5070, RTX 5060 Ti e modelos abaixo do patamar 4K AAA. O campo `adequado_4k` classifica a adequação orientativa, mas não exclui produtos. A aplicação começa por mostrar todos os resultados; os filtros de orçamento, VRAM, RAM e adequação 4K são opcionais.

## Quando é recomendada uma promoção

Um alerta só é recomendado quando:
1. O preço atual foi lido na página da loja;
2. A loja indica o produto disponível;
3. O total indicado pelo comparador está dentro de 1.400 €;
4. O histórico do comparador indica mínimo histórico, bom preço ou preço pelo menos 5% abaixo da média de 90 dias.

Mesmo assim, confirmar portes finais, vendedor, configuração e disponibilidade no checkout antes de comprar.

## Atualização e limitações

- GitHub Actions executa a recolha duas vezes por dia, às 08:00 e 20:00 UTC.
- A recolha é gratuita e depende de páginas públicas; algumas lojas bloqueiam pedidos automatizados. O coletor publica todos os computadores identificados até ao limite de segurança de 150 candidatos por execução, e contabiliza quantos cumprem o patamar 4K e quantos ficam abaixo.
- Não existe garantia de cobertura total nem de alertas em tempo real. A aplicação lê os dados publicados quando atualiza.
- Histórico insuficiente ou bloqueios são assinalados como informação por confirmar; não se inventam preços, descontos ou stock.
