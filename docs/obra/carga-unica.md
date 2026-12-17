# Carga única de 0 a 100% (requisito do dono, 28/11/2026)

> "Quando formos fazer em produção, o instalador criará uma cópia do banco de produção MariaDB vazio e o botão 'Iniciar
> Carga' deve funcionar de 0 a 100% sem perda de dados e sem retomadas ou voltas." (dono, 28/11/2026, por meio da Sessão
> de Construção)

Esta obra vem depois da `recusas-fase3`. O seu critério de pronto passa a ser o **critério de pronto da importação**.

## Critério de pronto
- **Ensaio do zero:** um cliente novo, vazio, criado pelo mesmo comando do instalador ("criar novo cliente"), com a base
  completa da ProntoCardio.
- **Uma execução só:** um clique em **Iniciar Carga**, sem intervenção, até 100%. Fica proibido:
  - pausa manual, container parado ou reinício de serviço;
  - continuação, `CONECTOR_ADIAR` ou segunda passada;
  - "Reprocessar recusadas".
- **Sem perda de dados:** no fim, a conferência origem × destino fecha por tabela. Só fica fora o redundante ou o lixo
  provado por contagem, com a prova registrada.
- **Ponto de conclusão (dono, 17/12/2026, para não virar ciclo sem fim).** Nem toda linha da origem precisa entrar:
  muitas são dispensáveis, e algumas têm erro que só caberia num banco com as relações deformadas (ADR 0002: o modelo
  não se deforma para aceitar a linha antiga). O ensaio está **concluído** quando:
  1. a execução é única (acima) e a conferência dá **0 entidades divergentes**;
  2. **toda linha que ficou fora** está numa classe conhecida (filtrada com prova pela regra do mapa, ou recusa por
     regra nomeada), com a contagem, o que ela é em termos da área hospitalar e o **dano de seguir sem ela**, na lista
     [`linhas-fora-da-carga.md`](linhas-fora-da-carga.md);
  3. **toda prova de "não copiar"** confere, ou a falha tem causa registrada (defeito da prova corrigido, ou informação
     ausente com o dano avaliado).
  - Linha fora com dano **nenhum ou baixo** não reabre o ensaio: fica na lista de entrega.
  - Só reabre o que tiver dano **alto**: informação clínica, financeira ou legal que o hospital usa e que se perderia.
  - Um achado novo no ensaio vira item da lista com o dano avaliado, não um novo ciclo de ensaios.
- **Memória medida:** o pico do conector e o do MariaDB cabem no hardware de produção do cliente e vão para a
  documentação do instalador, com o teto de cada um.

## O que muda (na causa, no motor)
1. **O gravador nasce limpo.**
   - **Hoje:** o gravador nasce do fork do coordenador e herda o estado inteiro dele, que vai sendo copiado página a
     página pela contagem de referências.
   - **Muda:** o gravador nasce por `spawn` ou `forkserver` e recebe só o de-para das tabelas de que a sua tabela
     depende, lido do banco.
   - **Prova:** medida de memória com 6 gravadores.
2. **Memória por tabela tem teto.**
   - Ordenação em disco: feito em 401a1899.
   - Compactar e liberar ao fim da tabela: feito em e0db01f0.
   - O de-para de tabela muito grande (dezenas de milhões) vai para estrutura compacta, em disco ou em array, em vez de
     dicionário Python de ~650 B por linha.
   - **Meta:** pico do conector abaixo do teto documentado, com a maior tabela (33 M).
3. **Ordem das ondas: pai antes do filho, sempre.**
   - Nenhuma `pai_pendente` estrutural.
   - O verificador `test_c3_pai_antes` cobre todas as referências do mapa, inclusive as compostas e as encadeadas.
   - A PREVOLPAC e a prescrição entram no fluxo normal.
4. **Recusa só com prova.** Cada recusa que ainda aparecer no ensaio é analisada e corrigida, com o mesmo método da
   fase 3, até zerar. Exceção: redundante ou lixo provado.
5. **Pausa responde sob pressão.** O batimento e a pausa continuam vivos durante a junção da onda. A pausa não é usada
   no ensaio, mas a tela tem de responder.
6. **Reemissão e releitura de pendências.** Numa carga do zero não há cadeia, então isso não pesa no ensaio. Fica
   corrigido para o sincronismo:
   - releitura só desde a última execução completa (R3b);
   - recusada sem janela (e0db01f0).

## Sequência
1. **Fase 3 no ar.** Push com a ci-sim VERDE, migrações aplicadas e serviço com o commit exato.
2. **Ensaio 1**, num cliente novo `ensaio_pc1`, com o código da fase 3.
   - Mede: memória (pico do conector e do MariaDB), tempo e recusas por tabela e regra.
   - Se a memória passar do teto, o vigia para o ensaio, que conta como medição, não como entrega.
3. **Obra de motor** (itens 1 a 3 e 5): gravador limpo, de-para compacto, ordem garantida. Cada item com teste e
   medida.
4. **Análise e correção das recusas que restarem** no ensaio, pelo método da fase 3: fatia por script, analista,
   verificador adversarial, construtor e revisor.
5. **Ensaio 2 e seguintes, até o critério de pronto.** Cada ensaio é uma execução única, sem intervenção.
6. **Documentação do instalador:** teto de memória do conector e do MariaDB, tempo medido e requisito de disco.

## O que acontece com o `cliente_prontocardio` (decisão do dono, 28/11 18h40)
- **Sem Reprocessar:** a execução 32 fica pausada como está, e a obra vai direto ao ensaio do zero.
- **Base de navegação:** o cliente do ensaio que passar no critério de pronto passa a ser a base de navegação.
- **Sequência revista:**
  1. Fase 3 no ar.
  2. Obra de motor: itens 1, 2, 3 e 5.
  3. Ensaio 1, que já busca o critério de pronto.
  4. Recusas que restarem.
  5. Ensaio 2.
- **Previsão:** 01/12.

## Disco e memória dos ensaios (Sessão de Construção, 28/11)
- **Disco:** havia 468 GB livres. O `cliente_prontocardio` ocupa 43,6 GB, sem contar o controle e as pendências.
  - Antes de cada ensaio, estime o tamanho; o `ensaio_pc1` completo deve ficar em ~80 GB.
  - Ensaio anterior: apagar só depois de olhar o alvo e registrar as contagens. Não acumular bancos de ensaio.
  - Abaixo de 130 GB livres, avisar.
- **Memória:** o ensaio mede o conector junto com o MariaDB já ajustado (buffer pool de 8 GB, decisão 69).
  - O teto documentado para produção é a SOMA dos dois.
  - Também vai documentado o mínimo de RAM do servidor do cliente.
