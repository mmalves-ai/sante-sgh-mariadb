# Senha migrada: o lado do conector

Raiz: `sante-sgh-wt/senha-migrada`. Lido em 07/12/2026, só leitura.

## 1. O que existe hoje (fatos do código)

| Ponto | Arquivo:linha | Fato |
|---|---|---|
| Usuário (L3) | `conector/sante_conector/carga.py:56-57`, `:1594-1630` | `TBUSERS` lê só NOME, ID_TBUSERS, STATUS, CPF, E_MAIL, BLOQUEADO, DT_NASC, NOMEC. Grava `usuario` com `exige_troca_senha=True`, `origem='migracao'`. Não grava `credencial_usuario`. O hash da linha (`h`) **não inclui SENHA/SALT**, então o L3 do Sincronizar não percebe a troca de senha na origem. **Não acrescente SENHA ao L3**: toda troca marcaria o usuário como "alterada". |
| Destino declarado | `conector/mapa/tabelas.tsv:3` | Lista `credencial_usuario` como destino de TBUSERS, mas nenhum código do conector grava nela (`grep credencial_usuario conector/sante_conector` = 0). |
| Colunas na origem | `conector/mapa/colunas.tsv:7,18,19,26` | `SENHA VARCHAR(100)`, `SENHA_CRIPTOGRAFADA CHAR(1)`, `DATA_ULTIMA_ALTERACAO_SENHA DATE`, `SALT VARCHAR(100)`. Nenhuma está em `segredos-origem.tsv`. |
| Histórico | `conector/mapa/tabelas.tsv:1162`, `conector/mapa/declarado/colunas.d/L5-03.tsv:97-106` | TBHISTSENHA (L5) vai a `historico_senha`. `hash_senha` = **SHA-1 em hex minúsculo, SOLTO** (`#senha_hash:SENHA:sha1`, normalizado por `continuidade.hash_importado`). `algoritmo` = `sha1_sal_externo` com SALT, `sha1` sem. `operacao='alteracao'`, `forma_troca='migracao'`. `dados` = retrato JSON com o SALT. `ocorrido_em` = DATA_HORA. |
| Padrão da etapa | `conector/sante_conector/acesso_migrado.py` (todo), `motor.py:449-466`, `cli.py:64-95` | Roda depois do mapa, a cada importação e Sincronizar. Tem uma função pura `decidir`, gravação com `conta_migracao(c)`, falha mostrada só pelo tipo (`acesso_migrado_falhou:alta`) e reparo pela linha de comando `acesso-migrado`. |
| Conta restrita | `conector/sante_conector/controle.py:12-13`, `:365-375` | `PRIVS_CLIENTE` dá SELECT, INSERT, UPDATE, DELETE e ALTER sobre o banco do cliente inteiro, sem limite por coluna. **Basta para gravar `credencial_usuario`; nada a mudar.** |
| Argon2id na imagem | `conector/Dockerfile:9` | `argon2-cffi==23.1.0` já está instalado. O `pyproject.toml:6` não lista o pacote, e os testes usam `skipUnless(_tem("argon2"))` (`testes/test_carga_mapa_r5.py:98`). |
| Gerador existente | `conector/sante_conector/continuidade.py:160-165` | `PasswordHasher().hash(s)` usa o padrão da biblioteca, **p=4** (RFC 9106 low-mem: m=65536, t=3, p=4, hash 32, sal 16). O Node usa **p=1** (`packages/dominio-acesso/src/cifra-plataforma.ts:21`). O formato PHC é compatível: a regex `:51` aceita p≤99 e base64 sem `=`. Mesmo assim, fixe `PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1, hash_len=32, salt_len=16)` para ficar igual ao `ARGON2_PADRAO`. |

## 2. DDL de `credencial_usuario` (o que o banco aceita)

`db/migracoes/02_ADM/01_tabelas.sql:750-773` e `02_ADM/40_tabelas.sql:5-9`:
- `usuario_id` NOT NULL, **UNIQUE** (`uq_credencial_usuario_usuario`), FK para `usuario`. Uma linha por usuário, **inclusive a excluída logicamente**.
- `algoritmo VARCHAR(20)` CHECK IN ('argon2id','bcrypt','scrypt','md5','sha1','sha256','sha512').
- `resumo_senha VARCHAR(255)` NOT NULL. O PHC argon2id tem cerca de 97 caracteres.
- `senha_alterada_em DATETIME(3)` NOT NULL. `troca_obrigatoria` BOOLEAN. `origem` CHECK IN ('sistema','migracao','integracao').
- `regravar_no_login` BOOLEAN NOT NULL DEFAULT 0. CHECK `algoritmo='argon2id' OR regravar_no_login OR algoritmo IN ('bcrypt','scrypt')`.
- **Não existe coluna para o sal da origem.** O `historico_senha.algoritmo` (VARCHAR(30)) não tem CHECK. `forma_troca` CHECK inclui 'migracao'.

## 3. Mudanças propostas

### 3.1 Migração nova (mudança compartilhada, primeiro e por um agente só)

Arquivo `db/migracoes/02_ADM/99zx_credencial_senha_origem_tabelas.sql`, idempotente como `99zw_historico_senha_migrado_tabelas.sql`:
- `ADD COLUMN IF NOT EXISTS sal_origem VARCHAR(100) NULL`, com o comentário "Sal da senha do sistema de origem (não é segredo); só na credencial embrulhada".
- `DROP CONSTRAINT IF EXISTS ck_credencial_usuario_algoritmo` e recriar com **'sha1_argon2id'** acrescentado (13 caracteres, cabe em 20).
- `ADD CONSTRAINT ck_credencial_usuario_sal_origem CHECK (sal_origem IS NULL OR algoritmo = 'sha1_argon2id')`.
- `ADD CONSTRAINT ck_credencial_usuario_embrulhada CHECK (algoritmo <> 'sha1_argon2id' OR (regravar_no_login AND troca_obrigatoria))`.

**Por que um algoritmo próprio, e não 'argon2id' com `regravar_no_login=1`:**
- A API atual trata `algoritmo<>'argon2id'` como "a redefinir" e recusa sem conferir (`porta-identidade-propria.ts:88,94,120`). A credencial nova fica fechada até a API nova subir.
- Com 'argon2id', o login atual chamaria `conferirSenha(senha, resumo)` e falharia calado, e a gestão mostraria a senha como "forte".
- A regra de não reutilizar (`porta-senha.ts:208`) leria a credencial como argon2id comum.

### 3.2 Forma da linha que o conector grava (INSERT)

| coluna | valor |
|---|---|
| usuario_id | id do migrado (`conector_origem` TBUSERS→usuario, como em `acesso_migrado.py:198-201`) |
| politica_senha_id | NULL |
| algoritmo | `'sha1_argon2id'` |
| resumo_senha | PHC argon2id (m=65536, t=3, p=1, hash 32, sal aleatório de 16) **de `hex(SHA-1)` em minúsculas, como texto UTF-8**. Normalize com `continuidade.hash_importado(SENHA,'sha1')`. O SHA-1 nunca é gravado solto. |
| sal_origem | SALT da origem, lido como OCTETS e decodificado em ASCII (20 alfanuméricos). Não ASCII: não grava e deixa a pendência `sal_origem_ilegivel` (média). Sem SALT: NULL, e a API tenta as candidatas sem sal. |
| senha_alterada_em | MAX(TBHISTSENHA.DATA_HORA) do usuário. Se não houver, DATA_ULTIMA_ALTERACAO_SENHA. Senão, `CURRENT_TIMESTAMP(3)`. |
| troca_obrigatoria | 1 |
| expira_em | NULL |
| tentativas_invalidas | 0 |
| origem | `'migracao'` |
| regravar_no_login | 1 |
| criado_em / criado_por | `CURRENT_TIMESTAMP(3)` / `conta_migracao(c)` |

**Quem recebe:**
- Recebe quem tem `SENHA_CRIPTOGRAFADA='T'` e SENHA de 40 hex. O esperado no ensaio é **924**.
- SENHA vazia ou nula (53 com 'T' e 110 com 'F') fica sem credencial e entra na contagem `sem_senha_origem`, sem pendência, porque o caminho do convite e da senha provisória continua.
- 'F' com texto legível: fora desta base. Gera a pendência `senha_legivel_na_origem` (média) e nada é gravado. Nunca em claro.
- Formato que não seja de 40 hex: pendência `senha_hash_invalido` (média), igual à do mapa.

### 3.3 Onde codificar

- `conector/sante_conector/acesso_migrado.py`, ou um módulo irmão `senha_migrada.py` com a mesma estrutura:
  - `ler_senhas(lt)`: SELECT com `CAST(... CHARACTER SET OCTETS)` de NOME, SENHA, SALT, SENHA_CRIPTOGRAFADA e DATA_ULTIMA_ALTERACAO_SENHA de TBUSERS, mais `SELECT USUARIO, MAX(DATA_HORA) FROM TBHISTSENHA GROUP BY USUARIO`. Erro: só o tipo vai a ERROS.
  - `decidir_senhas(...)`: função pura.
  - `executar_senhas(conn, ctl, origem, execucao_id, commit)`.
- `conector/sante_conector/motor.py:449-466`: segundo bloco `try` logo depois do `acesso_migrado`, com o mesmo tratamento: `cc.rollback()`, a pendência `usuario:senha_migrada_falhou:alta` e só o tipo do erro.
- `conector/sante_conector/cli.py:64-95`: incluir a etapa no reparo `acesso-migrado`, para os clientes já carregados (os 1.086 do ensaio).
- `conector/sante_conector/continuidade.py:160-165`: `argon2id(s, parametros=ARGON2_PRODUTO)` com p=1 explícito, numa constante única.

### 3.4 Sincronizar: como reconhecer quem já trocou no produto (função pura)

Estados da linha existente em `credencial_usuario` do usuário:
1. **Nenhuma linha** e a origem tem SHA-1 válido: INSERT (contagem `senha_origem_gravada`).
2. **Linha excluída** (`excluido_em` NOT NULL): não mexe (`senha_excluida_pelo_cliente`). A UNIQUE impede um INSERT novo.
3. **Do produto**: `algoritmo <> 'sha1_argon2id'` OU `alterado_por NOT IN (NULL, conta)` OU `origem <> 'migracao'`. Não mexe (`senha_do_produto_mantida`). A troca pelo produto (`porta-senha.ts:160-169`) grava `algoritmo='argon2id'` por `tx.alterar`, então o critério 1 já basta. O `alterado_por` cobre a gravação de uma credencial por outra conta.
4. **Ainda embrulhada desta etapa**, com a origem mudada: UPDATE `resumo_senha`, `sal_origem`, `senha_alterada_em`, `tentativas_invalidas=0`, `alterado_em`, `alterado_por=conta` e `versao=versao+1`. A condição `WHERE id=? AND versao=? AND algoritmo='sha1_argon2id'` é otimista contra a regravação simultânea no login (contagem `senha_origem_atualizada`).
   - **"Origem mudou"**: MAX(TBHISTSENHA.DATA_HORA) é maior que `senha_alterada_em`. Se o usuário não tem histórico, o teste passa a ser `PasswordHasher.verify(resumo, sha1hex)` falhar ou `sal_origem` ser diferente do SALT. O verify custa cerca de 0,1 s, só nesses casos.
   - Não se guarda SHA-1 nem resumo rápido dele no `conector_ctl` para comparar: seria o segredo equivalente solto.
5. **Embrulhada, e a origem ficou sem senha** (redefinição na origem): DELETE físico da linha da etapa, que o produto nunca tocou, e contagem `senha_origem_removida`. A exclusão lógica bloquearia, pela UNIQUE, o `tx.incluir` do produto (`porta-senha.ts:169` só procura `excluido_em IS NULL`).

## 4. Testes a estender

- `conector/testes/test_acesso_migrado.py`, classe `Puro` (linhas 18-92): casos de `decidir_senhas` para os estados 1 a 5, origem vazia, 'F', formato inválido e sal não ASCII.
- A classe `Banco` (linha 126): somar `credencial_usuario` às `TABS` (o DDL passa a incluir o ALTER da 99zx) e estender a `_Origem` falsa (linha 114) com SENHA, SALT e TBHISTSENHA sintéticos. Conferir as contagens, que nenhuma linha tenha SHA-1 solto (`resumo_senha LIKE '$argon2id$%'`) e que a troca feita pelo produto seja mantida no Sincronizar.
- `conector/testes/test_carga_mapa_r5.py:98`: padrão `skipUnless(argon2)` para a parte que gera o PHC.
- **Vetor cruzado Python→Node:** um PHC gerado pelo argon2-cffi com p=1 sobre um hex de teste, fixado num spec do `packages/dominio-acesso` (`cifra-plataforma`), e `conferirSenha(hex, phc)` tem de dar `true`. É a prova de que o Node confere o que o conector gravou.
- `conector/sante_conector/sintetica_d/l5_03.py:266`: já gera TBHISTSENHA sintético. Ampliar para TBUSERS com SENHA e SALT falsos, se a carga sintética de ponta a ponta for usada.

## 5. Riscos concretos

1. **SHA-1 solto já no destino:** `historico_senha.hash_senha` recebe hoje 5.105 SHA-1 em hex, com o sal em `dados`. A última linha do histórico é igual à senha atual em 919 de 919 casos, então o embrulho da credencial perde o sentido enquanto o histórico guardar o mesmo resumo rápido. Corrigir junto: no mapa (`L5-03.tsv:99-101`), embrulhar em argon2id (`algoritmo='sha1_argon2id'`) ou gravar NULL, que a `99zw_historico_senha_migrado` já permite para `forma_troca='migracao'`. Nos clientes já carregados, reprocessar `historico_senha` pelo reparo. A regra de não reutilizar (`porta-senha.ts:214`) só lê argon2id, então ela não perde nada.
2. **CHECK novo e a API:** ao regravar ou trocar a senha, a API **tem de** gravar `algoritmo='argon2id'`, `regravar_no_login=0` e `sal_origem=NULL` (`porta-senha.ts:160-167` não limpa essas colunas hoje). Sem isso, a troca falha no `ck_credencial_usuario_sal_origem`. Os dois lados têm de subir juntos, com a migração antes.
3. **Parâmetro p divergente:** sem fixar p=1, o conector grava p=4. O Node confere (lê p do PHC), mas fica fora do padrão do produto e custa mais memória por thread.
4. **Custo:** argon2id com 64 MiB e t=3 leva de 60 a 150 ms por usuário. Os 924 usuários somam de 1 a 2,5 min na primeira carga e no reparo. No Sincronizar, só as linhas mudadas. **Medir no contêiner** antes do ensaio.
5. **Caixa e codificação:** o argon2 embrulha o hex em minúsculas. A API tem de calcular cada candidata e normalizar para hex minúsculo antes de `conferirSenha`. A senha digitada precisa ir para bytes CP1252 em algumas candidatas: é do lado da API, mas a forma de entrada (hex minúsculo em UTF-8) é contrato dos dois lados.
6. **Usuário recusado no L3** (login duplicado, sem nome): fica sem `conector_origem` e não recebe credencial. Correto, mas a contagem tem de fechar: 924 elegíveis = gravadas + sem usuário no destino.
7. **Nada de valor em log:** ERROS e pendências levam só a regra e a chave do usuário, como em `acesso_migrado._pend`. A exceção registra só `type(e).__name__`.
