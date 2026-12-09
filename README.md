# PromoPC 4K

Monitor gratuito de computadores desktop para jogos AAA em 4K, com limite de orçamento de **1.400 €**.

## Como funciona

- Fonte principal: Compensa, que agrega lojas portuguesas, preço total com portes, stock e histórico quando disponível.
- Fonte secundária: Bing RSS, apenas para descobrir páginas adicionais; uma pista não é automaticamente uma oferta.
- O coletor valida o modelo da GPU e só inclui na lista principal computadores de torre/desktop.
- A lista principal exige GPU com nível mínimo 8: RTX 5070 Ti, RTX 4070 Ti SUPER, RTX 4080/5080, RX 9070 XT, RX 7900 XT/XTX ou equivalentes reconhecidos pelo coletor.
- GPUs orientadas sobretudo a 1080p/1440p (por exemplo RTX 5060, 5060 Ti e RTX 5070) ficam excluídas da lista principal, mesmo que o preço pareça baixo.
- O alerta só é recomendado quando o preço está dentro do orçamento, o comparador indica stock e existe indicação de preço mínimo histórico/bom preço.
- Preços e stock podem mudar. Confirmar sempre configuração, vendedor, portes finais e disponibilidade na loja antes de comprar.

## Atualização

GitHub Actions executa a pesquisa duas vezes por dia (08:00 e 20:00 UTC) e atualiza `dados/ofertas.json`. Também pode ser executada manualmente no separador Actions.

## Limitações

- A recolha é gratuita e depende de páginas públicas e da disponibilidade das fontes.
- Algumas lojas bloqueiam pedidos automatizados; o comparador reduz essa dependência, mas não garante cobertura de todas as lojas ou de todas as promoções.
- Não existe garantia de alertas em tempo real. A aplicação lê os dados publicados quando atualiza.
- Histórico insuficiente é identificado como tal; não se inventam descontos nem preços anteriores.
