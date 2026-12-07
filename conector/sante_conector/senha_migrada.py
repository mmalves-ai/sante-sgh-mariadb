"""Senha migrada: o usuário entra com a senha que usava na origem e escolhe uma nova na entrada (dono, 07/12/2026).

A origem guarda o SHA-1 (40 hex) da senha com um sal de texto (SALT) e marca a senha cifrada (SENHA_CRIPTOGRAFADA).
O conector NUNCA guarda esse SHA-1 solto: guarda o argon2id do hex minúsculo do SHA-1 (o "embrulho",
`sha1_argon2id`, PHC com os parâmetros do produto, m=65536, t=3, p=1), com o sal da origem à parte. A API confere a
senha digitada pela fórmula da origem contra o embrulho, regrava em argon2id puro e exige a troca na entrada
(`packages/dominio-acesso/src/identidade/senha-migrada.ts`).

Roda depois da carga do mapa, em toda execução (importar e Sincronizar), no banco do cliente, logo depois de
`acesso_migrado`. Regras, por usuário migrado (`conector_origem` TBUSERS -> usuario):
1. Sem credencial e com senha cifrada válida na origem: grava a credencial embrulhada (`senha_gravada`), com a troca
   obrigatória, `regravar_no_login`, `origem='migracao'` e a data da última troca da origem.
2. Credencial excluída pelo cliente: não mexe (`senha_excluida_pelo_cliente`).
3. Credencial do sistema (algoritmo que não é o embrulho, ou alterada por outra conta que não a de migração): não
   mexe (`senha_do_sistema_mantida`). A troca, a redefinição e a regravação do 1º login gravam argon2id puro.
4. Credencial embrulhada desta etapa:
   - a senha mudou na origem (a última troca da origem, pelo histórico ou pela data da senha, é mais nova que a da
     credencial): reembrulha (`senha_atualizada`), com trava otimista pela versão e pelo algoritmo (o login que
     regravou primeiro vence);
   - a data da origem não decide (sem data, ou só o dia, sem hora, no mesmo dia da credencial ou antes): confere o
     resumo da origem contra o embrulho (`senha_conferida`); diferente, reembrulha (`senha_atualizada`);
   - a origem ficou sem senha (redefinição na origem), ou passou a uma senha que não vira credencial (legível, fora do
     formato, sal ilegível): a linha da etapa sai (DELETE físico, `senha_removida`, além da pendência; a chave única
     por usuário impediria o sistema de gravar outra);
   - senão: nada (`senha_inalterada`).
5. Sem senha na origem (vazia ou nula): nada; entra pela senha provisória do administrador ou pelo convite
   (`sem_senha_origem`). Senha marcada como não cifrada mas preenchida: pendência média `senha_legivel_na_origem`
   (nunca gravada). Resumo fora do formato de 40 hex: pendência média `senha_hash_invalido`. Sal fora do CP1252:
   pendência média `sal_origem_ilegivel`.
6. O histórico (`historico_senha`) é do mapa e não é tocado aqui: reescrever a linha depois do mapa parece edição do
   cliente em todo Sincronizar (`edicao_no_destino`). Embrulhá-lo pede a coluna só da criação no motor do mapa
   (pendência registrada em docs/obra/decisoes-tomadas.md).
7. Corrida com o sistema (senha provisória, login que regravou): o sistema vence, sem erro (`corrida_com_login`).

Só contagens e chaves técnicas saem daqui: nunca senha, resumo, sal ou embrulho em log, pendência ou retorno.
"""
import datetime
from concurrent.futures import ThreadPoolExecutor

from .carga import chave_txt
from .publicar_modelos import conta_migracao

TABELA = "TBUSERS"
ALGORITMO = "sha1_argon2id"
TABELAS_DESTINO = ("usuario", "credencial_usuario")
# Os parâmetros do produto (packages/dominio-acesso/src/cifra-plataforma.ts, ARGON2_PADRAO).
ARGON2 = dict(time_cost=3, memory_cost=65536, parallelism=1, hash_len=32, salt_len=16)
TRABALHADORES = 4
ERROS = []


# ---------------------------------------------------------------- formatos

def hex_da_origem(v):
    """O resumo da origem normalizado para o embrulho (40 hex minúsculos), '' para vazio, None fora do formato."""
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray)):
        try:
            v = bytes(v).rstrip(b" \x00").decode("ascii")
        except UnicodeDecodeError:
            return None
    t = str(v).strip().lower()
    if not t:
        return ""
    return t if len(t) == 40 and all(ch in "0123456789abcdef" for ch in t) else None


def sal_da_origem(v):
    """O sal como texto (bytes CP1252 da origem); '' sem sal; None se não decodifica."""
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray)):
        try:
            return bytes(v).rstrip(b"\x00").decode("cp1252")
        except UnicodeDecodeError:
            return None
    return str(v)


def ms(d):
    """Data no milissegundo (o DATETIME(3) do destino): a comparação não vê troca onde só a precisão mudou."""
    if d is None:
        return None
    if isinstance(d, datetime.date) and not isinstance(d, datetime.datetime):
        d = datetime.datetime(d.year, d.month, d.day)
    return d.replace(microsecond=d.microsecond // 1000 * 1000, tzinfo=None)


def embrulhar(hex40):
    """O PHC argon2id do hex do SHA-1 (o hex só existe dentro desta chamada)."""
    from argon2 import PasswordHasher
    return PasswordHasher(**ARGON2).hash(hex40)


def confere(phc, hex40):
    """O embrulho guardado é o deste resumo? (o hex só existe dentro desta chamada)"""
    from argon2 import PasswordHasher
    from argon2.exceptions import Argon2Error
    try:
        return PasswordHasher(**ARGON2).verify(phc, hex40)
    except (Argon2Error, ValueError, TypeError):
        return False


def _embrulhar_todos(hexes):
    with ThreadPoolExecutor(max_workers=TRABALHADORES) as ex:  # o argon2 solta o GIL
        return list(ex.map(embrulhar, hexes))


def _conferir_todos(pares):
    with ThreadPoolExecutor(max_workers=TRABALHADORES) as ex:
        return list(ex.map(lambda p: confere(*p), pares))


# ---------------------------------------------------------------- origem

def ler_origem(lt):
    """{chave do usuário: (senha bruta, sal bruto, cifrada, data da última troca)}; None se a origem não tem as
    colunas (só o tipo do erro fica em ERROS). Bytes crus (charset NONE, CP1252), como a chave do L3."""
    try:
        linhas = lt.consultar(
            "SELECT CAST(NOME AS VARCHAR(31) CHARACTER SET OCTETS), CAST(SENHA AS VARCHAR(100) CHARACTER SET OCTETS),"
            " CAST(SALT AS VARCHAR(100) CHARACTER SET OCTETS), SENHA_CRIPTOGRAFADA, DATA_ULTIMA_ALTERACAO_SENHA"
            " FROM TBUSERS")
    except Exception as e:  # noqa: BLE001 - versão da origem sem as colunas: só o tipo do erro
        ERROS.append(type(e).__name__)
        return None
    hist = {}
    try:
        for u, d in lt.consultar("SELECT CAST(USUARIO AS VARCHAR(31) CHARACTER SET OCTETS), MAX(DATA_HORA)"
                                 " FROM TBHISTSENHA GROUP BY 1"):
            if u is not None and d is not None:
                hist[chave_txt(u)] = d
    except Exception as e:  # noqa: BLE001 - sem o histórico: vale a data da senha
        ERROS.append(type(e).__name__)
    saida = {}
    for nome, senha, sal, cifrada, data in linhas:
        if nome is None:
            continue
        k = chave_txt(nome)
        datas = [ms(x) for x in (hist.get(k), data) if x is not None]
        cif = cifrada.strip().upper() == "T" if isinstance(cifrada, str) else bool(cifrada)
        saida[k] = (senha, sal, cif, max(datas) if datas else None)
    return saida


# ---------------------------------------------------------------- decisão (pura)

def da_etapa(cred, conta):
    """A credencial é a embrulhada desta etapa, viva e nunca alterada por outra conta."""
    return (cred["algoritmo"] == ALGORITMO and cred["excluido_em"] is None
            and cred["alterado_por"] in (None, conta))


def _so_o_dia(d):
    """A data da origem sem hora (DATE): a troca pode ter sido a qualquer hora desse dia."""
    return d.hour == 0 and d.minute == 0 and d.second == 0 and d.microsecond == 0


def decidir(usuarios, origem, creds, conta):
    """usuarios {chave: id}; origem de ler_origem; creds {id do usuário: credencial}. Devolve as ações (com o hex só
    em memória) e as contagens. `conferir`: a data não decide; o executor confere o resumo contra o embrulho."""
    inserir, atualizar, remover, conferir, pend = [], [], [], [], []
    cont = {}

    def soma(k):
        cont[k] = cont.get(k, 0) + 1

    for chave, uid in sorted(usuarios.items()):
        o = origem.get(chave)
        bruta, sal_b, cifrada, data = o if o else (None, None, False, None)
        data = ms(data)
        hexo = hex_da_origem(bruta)
        cred = creds.get(uid)
        preenchida = hexo is None or bool(hexo)
        sal = sal_da_origem(sal_b) if hexo else ""
        regra = ("senha_legivel_na_origem" if preenchida and not cifrada  # nunca gravada: a legível não vira credencial
                 else "senha_hash_invalido" if hexo is None else "sal_origem_ilegivel" if sal is None else None)
        if regra:
            pend.append((chave, regra, "media"))
            if cred is not None and da_etapa(cred, conta):  # a senha antiga não continua valendo
                remover.append((cred["id"], cred["versao"]))
                soma("senha_removida")
            continue
        if cred is None:
            if hexo:
                inserir.append((uid, hexo, sal or None, data))
                soma("senha_gravada")
            else:
                soma("sem_senha_origem")
        elif cred["excluido_em"] is not None:
            soma("senha_excluida_pelo_cliente")
        elif not da_etapa(cred, conta):
            soma("senha_do_sistema_mantida")
        elif not hexo:
            remover.append((cred["id"], cred["versao"]))
            soma("senha_removida")
        elif data is not None and (cred["senha_alterada_em"] is None or data > ms(cred["senha_alterada_em"])) \
                and not (_so_o_dia(data) and cred["senha_alterada_em"] is not None
                         and data.date() == ms(cred["senha_alterada_em"]).date()):
            atualizar.append((cred["id"], cred["versao"], hexo, sal or None, data))
            soma("senha_atualizada")
        elif data is None or _so_o_dia(data):
            conferir.append((cred["id"], cred["versao"], hexo, sal or None, data, cred["resumo_senha"]))
        else:
            soma("senha_inalterada")
    return inserir, atualizar, remover, conferir, pend, cont


# ---------------------------------------------------------------- banco do cliente

def _q(c, sql, args=()):
    c.execute(sql, args)
    return c.fetchall()


def _tem(c):
    n = _q(c, "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE()"
              " AND TABLE_NAME = 'credencial_usuario' AND COLUMN_NAME = 'sal_origem'")[0][0]
    m = _q(c, "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN"
              " (%s)" % ",".join(["%s"] * len(TABELAS_DESTINO)), TABELAS_DESTINO)[0][0]
    return n == 1 and m == len(TABELAS_DESTINO)


def _pend(c, ctl, eid, chave, regra, gravidade, cont):
    k = "usuario:%s:%s" % (regra, gravidade)  # mesmo formato do resumo da carga: entidade:regra:gravidade
    cont["pendencias"][k] = cont["pendencias"].get(k, 0) + 1
    if ctl and eid:
        c.execute("INSERT INTO `%s`.pendencia (execucao_id, tabela_origem, chave_original, regra, gravidade, criado_em)"
                  " VALUES (%%s,%%s,%%s,%%s,%%s,CURRENT_TIMESTAMP(3))" % ctl, (eid, TABELA, chave, regra, gravidade))


def executar(conn, ctl, origem=None, execucao_id=None, commit=True, origem_falhou=False):
    """Toda a etapa; devolve só contagens. `origem` vem de `ler_origem` (None: nada a decidir).
    `origem_falhou`: a leitura foi tentada e falhou (pendência alta, nunca silêncio)."""
    cont = {"pendencias": {}}
    with conn.cursor() as c:
        if not _tem(c):
            return {"pulado": "banco sem a credencial embrulhada (migração 99zx)"}
        conta, _ = conta_migracao(c)
        if origem is None:
            if origem_falhou:
                _pend(c, ctl, execucao_id, None, "senha_origem_ilegivel", "alta", cont)
            cont["origem_ausente"] = ["TBUSERS.SENHA"]
            if commit:
                conn.commit()
            return cont
        usuarios = {k: int(i) for k, i in _q(
            c, "SELECT co.chave_original, u.id FROM `%s`.conector_origem co JOIN usuario u ON u.id = co.id_destino"
               " AND u.excluido_em IS NULL WHERE co.tabela_origem = 'TBUSERS' AND co.entidade_destino = 'usuario'"
               " AND co.excluido_em IS NULL" % ctl)}
        creds = {}
        for uid, cid, alg, alt_em, exc, alt_por, versao, resumo in _q(
                c, "SELECT usuario_id, id, algoritmo, senha_alterada_em, excluido_em, alterado_por, versao,"
                   " CASE WHEN algoritmo = %s THEN resumo_senha END FROM credencial_usuario", (ALGORITMO,)):
            creds[int(uid)] = dict(id=int(cid), algoritmo=alg, senha_alterada_em=alt_em, excluido_em=exc,
                                   alterado_por=int(alt_por) if alt_por is not None else None, versao=int(versao),
                                   resumo_senha=resumo)
        inserir, atualizar, remover, conferir, pend, decis = decidir(usuarios, origem, creds, conta)
        # A data não decidiu: o resumo da origem contra o embrulho guardado (só nas linhas desta etapa).
        iguais = _conferir_todos([(x[5], x[2]) for x in conferir])
        for x, igual in zip(conferir, iguais):
            if igual:
                decis["senha_inalterada"] = decis.get("senha_inalterada", 0) + 1
            else:
                atualizar.append(x[:5])
                decis["senha_atualizada"] = decis.get("senha_atualizada", 0) + 1
        if conferir:
            decis["senha_conferida"] = len(conferir)
        cont.update(decis)
        cont["usuarios_migrados"] = len(usuarios)
        for chave, regra, grav in pend:
            _pend(c, ctl, execucao_id, chave, regra, grav, cont)
        phcs = _embrulhar_todos([x[1] for x in inserir] + [x[2] for x in atualizar])
        perdidas = 0
        for (uid, _, sal, data), phc in zip(inserir, phcs[:len(inserir)]):
            # A senha provisória que o administrador deu entre a leitura e aqui vence (chave única por usuário).
            n = c.execute(
                "INSERT INTO credencial_usuario (usuario_id, algoritmo, resumo_senha, sal_origem, senha_alterada_em,"
                " troca_obrigatoria, tentativas_invalidas, origem, regravar_no_login, criado_em, criado_por)"
                " VALUES (%s,%s,%s,%s,COALESCE(%s,CURRENT_TIMESTAMP(3)),1,0,'migracao',1,CURRENT_TIMESTAMP(3),%s)"
                " ON DUPLICATE KEY UPDATE id = id",
                (uid, ALGORITMO, phc, sal, data, conta))
            perdidas += 1 - min(n, 1)
        for (cid, versao, _, sal, data), phc in zip(atualizar, phcs[len(inserir):]):
            n = c.execute(
                "UPDATE credencial_usuario SET resumo_senha = %s, sal_origem = %s,"
                " senha_alterada_em = COALESCE(%s, CURRENT_TIMESTAMP(3)),"
                " tentativas_invalidas = 0, ultima_tentativa_invalida_em = NULL, alterado_em = CURRENT_TIMESTAMP(3),"
                " alterado_por = %s, versao = versao + 1 WHERE id = %s AND versao = %s AND algoritmo = %s",
                (phc, sal, data, conta, cid, versao, ALGORITMO))
            perdidas += 1 - n
        for cid, versao in remover:
            n = c.execute("DELETE FROM credencial_usuario WHERE id = %s AND versao = %s AND algoritmo = %s",
                          (cid, versao, ALGORITMO))
            perdidas += 1 - n
        if perdidas:  # o login regravou no meio: a decisão do sistema vence, sem erro
            cont["corrida_com_login"] = perdidas
        # Conferência: nenhuma credencial embrulhada sem o PHC do argon2id.
        cont["embrulhadas"] = _q(c, "SELECT COUNT(*) FROM credencial_usuario WHERE algoritmo = %s AND excluido_em"
                                    " IS NULL", (ALGORITMO,))[0][0]
    if commit:
        conn.commit()
    return cont
