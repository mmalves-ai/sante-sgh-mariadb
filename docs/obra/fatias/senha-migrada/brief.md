# Brief: senha migrada (aceitar a senha do sistema de origem e exigir troca na entrada)

Decisão do dono (07/12/2026): na migração, o usuário entra com a senha que já usava no sistema de origem e, ao
entrar, é obrigado a escolher uma nova. Hoje nenhum usuário migrado tem credencial (`credencial_usuario` = 0) e o
produto só confere Argon2id (`packages/dominio-acesso/src/cifra-plataforma.ts`, `conferirSenha`); credencial em
outro algoritmo é recusada sem conferir (`redefinicaoObrigatoria` em
`apps/api/src/modulos/acesso/identidade/porta-identidade-propria.ts`).

Fatos medidos na origem (só agregados; nunca leia valores de senha, sal ou hash):
- TBUSERS: 1.087 usuários. 924 com `SENHA` de 40 hex maiúsculos (SHA-1) e `SALT` alfanumérico de 20,
  `SENHA_CRIPTOGRAFADA='T'`. 53 com 'T' e `SENHA` vazia; 110 com 'F' e `SENHA`/`SALT` nulos.
- TBHISTSENHA (5.105): `USUARIO`, `DATA_HORA`, `SENHA` (40), `SALT`. A última linha do histórico é igual à senha
  atual em 919 de 919 casos. Já vai ao destino `historico_senha` pelo mapa (`conector/mapa/tabelas.tsv`).
- A fórmula exata do SHA-1 não foi confirmada. Candidatas (do `new-sgh`, só leitura:
  `/home/mmalves/workspace/redesante/new-sgh/packages/legado/src/acesso/credencial.ts`): sha1(senha),
  sha1(salt+senha), sha1(senha+salt), sha1(UPPER(senha)), sha1(salt+UPPER(senha)), bytes CP1252, hex sem caixa.

Desenho proposto (a conferir pela sua leitura; aponte o que quebra):
- Conector: etapa depois do mapa (padrão de `conector/sante_conector/acesso_migrado.py`) grava, para usuário
  migrado SEM credencial própria, uma credencial "legada" em `credencial_usuario`: o hex do SHA-1 da origem
  EMBRULHADO em Argon2id (nunca o SHA-1 solto), o sal da origem guardado à parte, `regravar_no_login=1`,
  `origem='migracao'`, troca obrigatória. No Sincronizar, se a senha mudou na origem e a credencial ainda é a
  legada, atualiza; se o usuário já trocou no produto, não mexe.
- API: no login, credencial legada confere pelas candidatas (ou só pela fixada num parâmetro), registra o NOME da
  candidata que casou, regrava em Argon2id e força a troca da senha antes de liberar o uso.

Raiz do trabalho: `/home/mmalves/workspace/redesante/sante-sgh-wt/senha-migrada` (worktree do main). Só leitura
nesta rodada: não edite nada fora da sua saída.

Saída: grave em `docs/obra/fatias/senha-migrada/saida/<tema>.md` um mapa objetivo para quem vai implementar:
arquivo:linha de cada ponto a mudar, o que muda, os testes existentes a estender (nome do arquivo), restrições do
DDL (CHECK, ENUM, tamanho de coluna, valores aceitos) e riscos concretos. Sem prosa longa. Devolva até 6 linhas.

Regras do projeto que valem aqui: nada de dado real de pessoa em saída (só contagens); nada de senha, sal ou hash em
log, trilha ou resposta; regra de negócio no domínio; a decisão do cliente no produto vence a origem no
Sincronizar; nomes de negócio em português, sem nome do sistema de origem no produto.

ECONOMIA (regras): leitura em poucos comandos (grep e sed por trecho), saída em arquivo, devolução curta, no máximo
40 ferramentas.
