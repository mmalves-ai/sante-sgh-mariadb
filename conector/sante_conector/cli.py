"""Ferramenta INTERNA de teste do motor (nunca é o fluxo do dono: esse é o painel da plataforma).

Saída: JSON só com metadados, contagens e hashes; nunca valores de linha.
  listar                                  .fdb da pasta autorizada, com aceite/motivo
  validar <relativo>                      caminho + cabeçalho
  sintetica <arquivo.fdb> [--versao N] [--mapa] [--fatias L5-01,...|lotes]  gera a imagem sintética do cliente de
                                                  exemplo (no trabalho); `--fatias lotes` junta todas as fatias dos
                                                  lotes de domínio (sintetica_d/l<lote>_<n>.py)
  registrar <relativo> [--modo snapshot|copia] [--sem-gstat] [--sha256] [--saida ARQ]
  medir-carga <relativo> --cliente C --tabelas T1,T2 [--limite N --limite-pais M --vezes 2 --saida /saida/A]
                                          velocidade da carga pelo mapa num recorte (medir_carga.py; só contagens)
  medir-adr9 <relativo>                   ADR 0009: contagens do extrator, do preço por médico e da ligação pelo nome
  ler-faixa <relativo> --tabela T [--inicio I --fim F]   linhas e hash agregado da faixa (sem valores)
  dicionario <relativo> --saida ARQ        dicionário de colunas (tabela|coluna|tipo|bytes|escala|obrigatória|subtipo),
                                          só metadado, para o gerador do mapa (tools/obra/gerar_mapa_conector.py)
  testes [--padrao 'test_*.py']           suíte unittest (precisa de --privileged e do MariaDB)
  conferir-fatia <fatia>                  carga dirigida pelo mapa da fatia na imagem sintética, conciliada duas
                                          vezes (sintetica_d/<fatia>.py; banco descartável cliente_cf<fatia>)
Fila e motor (L2; banco plataforma em CONECTOR_PLATAFORMA_BANCO):
  vincular <codigo> <relativo>            valida o .fdb, registra a origem ativa do cliente (evento conector_vinculo)
  enfileirar <codigo> importar|sincronizar [--confirmar-exclusao-em-massa] [--continuar]   põe na fila (409 se já há
                                          execução ativa; --continuar: retoma a última importação interrompida)
  cancelar <id>                           cancela execução ainda na fila
  pausar <id> [--admin N]                 pede a pausa de uma execução rodando (pausa_solicitada_em/_por; o motor para
                                          no próximo ponto seguro e termina em `pausada`)
  acesso-migrado <codigo> [--executar]    usuários migrados: vínculo com o estabelecimento e perfil do grupo da origem
                                          e a senha da origem embrulhada em argon2id (troca na entrada)
                                          (acesso_migrado.py; sem --executar só conta e desfaz). Reparo das cargas
                                          feitas antes da etapa; toda carga nova já a roda. Recusa com execução ativa
  testar-origem <codigo>                  origem de servidor do cliente: conecta, abre a transação SNAPSHOT READ e
                                          conta as tabelas ({ok, versaoServidor, ods, tabelas, mensagem}; sem dado)
  execucao <id>                           estado, etapa, % e contadores
  fila [--limite N]                       últimas execuções
  worker [--uma] [--espera S]             trabalhador (com --uma: no máximo uma execução; precisa do abridor)
  worker-separado [--uma] [--espera S]    abridor privilegiado sem rede + motor sem privilégio (o conector.sh usa)
  conta-motor --rede CIDR                 cria/renova a conta restrita do motor (feita pela root, fora do worker)
  migrar-controle <codigo>                migração idempotente do controle do cliente (índices da pendência e elos
                                          da cadeia de continuações, lidos da plataforma só para leitura)
  descartar-pendencias-copiadas <codigo> [--executar] [--lote N]   conta (sem --executar) ou apaga só as pendências
                                          das continuações que são duplicata exata de execução anterior da cadeia
"""
import argparse
import json
import os
import re
import sys
import time


def _json(obj, saida=None):
    txt = json.dumps(obj, indent=1, sort_keys=True, default=str)
    if saida:
        with open(saida, "w") as f:
            f.write(txt + "\n")
        uid = os.environ.get("CONECTOR_UID")
        if uid:
            os.chown(saida, int(uid), int(os.environ.get("CONECTOR_GID", uid)))
    else:
        print(txt)


PAUSAVEIS = ("abrindo", "lendo", "gravando", "conciliando")


def _acesso_migrado(codigo, executar):
    """Reparo (dono, 07/12/2026): a etapa `acesso_migrado` sobre um cliente já carregado, com a mesma conta da execução
    (usuário só destes dois bancos, criado e removido aqui) e a origem ativa de servidor lida numa transação SNAPSHOT
    READ, só a chave do usuário e a do grupo. Sem --executar: conta e desfaz. Só contagens saem."""
    import secrets
    from . import acesso_migrado, banco, controle, origem as orig, plataforma, senha_migrada
    conn = banco.conectar(banco.plataforma_banco())
    usuario = host = None
    try:
        with conn.cursor() as cur:
            cli = plataforma._cliente(cur, codigo, travar=False)
            cur.execute("SELECT COUNT(*) FROM conector_execucao WHERE cliente_ativo=%s", (cli["id"],))
            if cur.fetchone()[0]:
                _json({"ok": False, "mensagem": "há execução ativa do cliente; rode depois dela"}); return 3
            cur.execute("SELECT id FROM cliente_origem WHERE cliente_ativo=%s", (cli["id"],))
            r = cur.fetchone()
        org = orig.carregar_origem(conn, r[0]) if r else None
        ctl = controle.nome_ctl(codigo)
        host = controle.host_do_motor(conn)
        usuario = "sscon_acm_%s_%s" % (banco.ficha_plataforma(), secrets.token_hex(4))  # dois reparos não colidem
        senha = controle.criar_usuario(conn, usuario, cli["banco_nome"], ctl, host)
        origem, falhou, o_sm = None, False, None
        if isinstance(org, orig.OrigemServidor):
            with orig.abrir_leitor_servidor(org) as lt:
                origem = acesso_migrado.ler_origem(lt)
                o_sm = senha_migrada.ler_origem(lt)
            falhou = origem is None
        cc = banco.conectar(cli["banco_nome"], usuario=usuario, senha=senha, autocommit=False)
        try:
            res = acesso_migrado.executar(cc, ctl, origem=origem, execucao_id=None, commit=False,
                                          origem_falhou=falhou)
            # Mesma transação: a senha migrada (embrulhada) e o histórico de senhas embrulhado.
            res["senha_migrada"] = senha_migrada.executar(cc, ctl, origem=o_sm, execucao_id=None, commit=False,
                                                          origem_falhou=isinstance(org, orig.OrigemServidor) and o_sm is None)
            if executar:
                cc.commit()
            else:
                cc.rollback()
        finally:
            cc.close()
        res.update(ok=True, executado=bool(executar), origem_lida=origem is not None,
                   origem_tipo=type(org).__name__ if org else None)
        _json(res)
        return 0
    finally:
        if usuario:
            controle.remover_usuario(conn, usuario, host)
        conn.close()


def _pausar(conn, eid, admin_id=None):
    """Grava o pedido de pausa (idempotente: o primeiro pedido fica). Na fila não há o que pausar (use cancelar);
    em estado final, 409. Saída só com id, estado e o carimbo do pedido."""
    conn.begin()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado, pausa_solicitada_em FROM conector_execucao WHERE id=%s FOR UPDATE", (eid,))
            r = cur.fetchone()
            if not r:
                conn.rollback(); _json({"erro": 404, "motivo": "execução inexistente"}); return 3
            estado, pedido = r
            if estado == "fila":
                conn.rollback(); _json({"erro": 409, "motivo": "execução ainda na fila: use cancelar"}); return 3
            if estado not in PAUSAVEIS and estado != "pausando":
                conn.rollback(); _json({"erro": 409, "motivo": "execução em estado final (%s)" % estado}); return 3
            if pedido is None:
                cur.execute("UPDATE conector_execucao SET pausa_solicitada_em=UTC_TIMESTAMP(3),"
                            " pausa_solicitada_por=%s WHERE id=%s", (admin_id, eid))
                cur.execute("SELECT pausa_solicitada_em FROM conector_execucao WHERE id=%s", (eid,))
                pedido = cur.fetchone()[0]
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    _json({"execucao_id": eid, "estado": estado, "pausa_solicitada_em": pedido})
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="conector")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("listar")
    p = sub.add_parser("validar"); p.add_argument("relativo")
    p = sub.add_parser("sintetica"); p.add_argument("arquivo"); p.add_argument("--versao", type=int, default=1)
    p.add_argument("--mapa", action="store_true"); p.add_argument("--fatias", default="")
    p = sub.add_parser("registrar"); p.add_argument("relativo")
    p.add_argument("--modo", default="snapshot", choices=("snapshot", "copia")); p.add_argument("--sem-gstat", action="store_true")
    p.add_argument("--sha256", action="store_true"); p.add_argument("--saida")
    p = sub.add_parser("dicionario"); p.add_argument("relativo"); p.add_argument("--saida", required=True)
    p.add_argument("--modo", default="snapshot", choices=("snapshot", "copia"))
    p = sub.add_parser("ler-faixa"); p.add_argument("relativo"); p.add_argument("--tabela", required=True)
    p.add_argument("--inicio", type=int); p.add_argument("--fim", type=int); p.add_argument("--modo", default="snapshot", choices=("snapshot", "copia"))
    p = sub.add_parser("medir-adr9"); p.add_argument("relativo")
    p.add_argument("--modo", default="snapshot", choices=("snapshot", "copia"))
    p = sub.add_parser("medir-carga"); p.add_argument("relativo"); p.add_argument("--cliente", required=True)
    p.add_argument("--tabelas", required=True); p.add_argument("--limite", type=int, default=100000)
    p.add_argument("--limite-pais", type=int, default=10000); p.add_argument("--vezes", type=int, default=2)
    p.add_argument("--modo", default="snapshot", choices=("snapshot", "copia")); p.add_argument("--saida")
    p.add_argument("--perfil"); p.add_argument("--prever")
    p.add_argument("--recorte")  # diagnóstico da cadeia (diag_cadeia.py): L3, mapa e preco_origem num recorte em TSV
    p = sub.add_parser("testes"); p.add_argument("--padrao", default="test*.py")
    p = sub.add_parser("conferir-fatia"); p.add_argument("fatia")
    p = sub.add_parser("vincular"); p.add_argument("codigo"); p.add_argument("relativo")
    p.add_argument("--admin", type=int)
    p = sub.add_parser("enfileirar"); p.add_argument("codigo"); p.add_argument("tipo", choices=("importar", "sincronizar"))
    p.add_argument("--confirmar-exclusao-em-massa", action="store_true")
    p.add_argument("--continuar", action="store_true", help="continua a última importação interrompida (continuar.py)")
    p = sub.add_parser("cancelar"); p.add_argument("id", type=int)
    p = sub.add_parser("pausar"); p.add_argument("id", type=int); p.add_argument("--admin", type=int)
    p = sub.add_parser("testar-origem"); p.add_argument("codigo")
    p = sub.add_parser("acesso-migrado"); p.add_argument("codigo"); p.add_argument("--executar", action="store_true")
    p = sub.add_parser("execucao"); p.add_argument("id", type=int)
    p = sub.add_parser("fila"); p.add_argument("--limite", type=int, default=20)
    p = sub.add_parser("worker"); p.add_argument("--uma", action="store_true"); p.add_argument("--espera", type=float, default=5)
    sub.add_parser("worker-separado")
    p = sub.add_parser("migrar-controle"); p.add_argument("codigo")
    p = sub.add_parser("descartar-pendencias-copiadas"); p.add_argument("codigo")
    p.add_argument("--executar", action="store_true"); p.add_argument("--lote", type=int, default=50000)
    p = sub.add_parser("conta-motor"); p.add_argument("--rede", required=True)
    # rodada 5 (ADR 0006, item 3): semente do espelho padrão da base a partir da cópia da origem (uma vez)
    p = sub.add_parser("semear-espelho"); p.add_argument("relativo"); p.add_argument("--espelho", default="espelho")
    p.add_argument("--ressemear", action="append", default=[])  # M13: `catalogo` ou `catalogo:edicao` a semear de novo
    p.add_argument("--modo", default="snapshot", choices=("snapshot", "copia"))
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["worker-separado"]:
        from . import separado
        return separado.main(argv[1:])
    a = ap.parse_args(argv)

    if a.cmd in ("vincular", "enfileirar", "cancelar", "execucao", "fila"):
        from . import banco, caminho, plataforma
        conn = banco.conectar(banco.plataforma_banco())
        try:
            if a.cmd == "vincular":
                try:
                    return _json(plataforma.vincular_origem(conn, a.codigo, a.relativo, admin_id=a.admin))
                except plataforma.ExecucaoAtiva as e:
                    _json({"erro": 409, "motivo": str(e)}); return 3
                except (plataforma.PlataformaErro, caminho.OrigemRecusada) as e:
                    _json({"erro": 400, "motivo": str(e)}); return 3
            if a.cmd == "enfileirar":
                try:
                    eid = plataforma.enfileirar(conn, a.codigo, a.tipo,
                                                confirmar_exclusao_em_massa=a.confirmar_exclusao_em_massa,
                                                continuar=a.continuar)
                    return _json({"execucao_id": eid})
                except plataforma.ExecucaoAtiva as e:
                    _json({"erro": 409, "motivo": str(e)}); return 3
            if a.cmd == "cancelar":
                plataforma.cancelar(conn, a.id); return _json(plataforma.consultar(conn, a.id))
            if a.cmd == "execucao":
                return _json(plataforma.consultar(conn, a.id))
            return _json(plataforma.listar(conn, a.limite))
        except (plataforma.PlataformaErro, caminho.OrigemRecusada) as e:
            _json({"erro": 422, "motivo": str(e)}); return 3
        finally:
            conn.close()
    if a.cmd == "pausar":
        from . import banco
        conn = banco.conectar(banco.plataforma_banco())
        try:
            return _pausar(conn, a.id, a.admin)
        finally:
            conn.close()
    if a.cmd == "acesso-migrado":
        return _acesso_migrado(a.codigo, a.executar)
    if a.cmd == "testar-origem":
        from . import banco, origem as orig, plataforma
        try:
            conn = banco.conectar(banco.plataforma_banco())
        except Exception as e:  # noqa: BLE001 (sem texto do driver: pode ecoar parâmetros)
            _json({"ok": False, "versaoServidor": None, "ods": None, "tabelas": None,
                   "mensagem": "banco da plataforma inacessível (%s)" % type(e).__name__}); return 3
        try:
            with conn.cursor() as cur:
                cli = plataforma._cliente(cur, a.codigo, travar=False)
                cur.execute("SELECT id FROM cliente_origem WHERE cliente_ativo=%s", (cli["id"],))
                r = cur.fetchone()
            if not r:
                _json({"ok": False, "versaoServidor": None, "ods": None, "tabelas": None,
                       "mensagem": "cliente sem origem ativa"}); return 3
            res = orig.testar(orig.carregar_origem(conn, r[0]))
        except (plataforma.PlataformaErro, orig.OrigemErro) as e:
            res = {"ok": False, "versaoServidor": None, "ods": None, "tabelas": None, "mensagem": str(e)}
        except Exception as e:  # noqa: BLE001 (erro do driver da plataforma; sem texto: pode ecoar parâmetros)
            res = {"ok": False, "versaoServidor": None, "ods": None, "tabelas": None,
                   "mensagem": "falha ao ler a origem no banco da plataforma (%s)" % type(e).__name__}
        finally:
            conn.close()
        _json(res)
        return 0 if res["ok"] else 3
    if a.cmd == "migrar-controle":
        from . import banco, controle
        root, plat = banco.conectar(None, autocommit=False), banco.conectar(banco.plataforma_banco())
        try:
            return _json(controle.migrar(root, plat, a.codigo))
        finally:
            root.close(); plat.close()
    if a.cmd == "descartar-pendencias-copiadas":
        from . import banco, controle, descarte_pendencias as dp
        root = banco.conectar(None, autocommit=False)
        try:
            return _json(dp.descartar(root, controle.nome_ctl(a.codigo), executar=a.executar, lote=a.lote,
                                      progresso=dp.progresso_stderr()))
        finally:
            root.close()
    if a.cmd == "worker":
        from .trabalhador import Trabalhador
        t = Trabalhador()
        try:
            r = t.laco(uma=a.uma, espera=a.espera)
            if isinstance(r, dict):
                r["separacao"] = t.diagnostico()
            return _json(r)
        finally:
            t.fechar()

    if a.cmd == "conta-motor":
        from . import banco, controle
        conn = banco.conectar(None)
        try:
            plat = banco.plataforma_banco()
            return _json({"conta": controle.criar_conta_motor(conn, plat, os.environ.get("CONECTOR_MOTOR_SENHA"),
                                                              controle.host_da_rede(a.rede))})
        finally:
            conn.close()

    from . import caminho
    if a.cmd == "listar":
        return _json(caminho.listar_origens())
    if a.cmd == "validar":
        v = caminho.validar_origem(a.relativo); v.pop("absoluto")
        return _json(v)
    if a.cmd == "sintetica":
        from . import sintetica
        fatias = ([f for f in sintetica.fatias_disponiveis() if re.fullmatch(r"l\d+_\d+", f)]
                  if a.fatias == "lotes" else [f for f in a.fatias.split(",") if f])
        return _json(sintetica.gerar(a.arquivo, a.versao, mapa=a.mapa, fatias=fatias))
    if a.cmd == "conferir-fatia":
        from . import conferencia
        r = conferencia.conferir(a.fatia)
        _json(r)
        return 0 if r["ok"] else 1
    if a.cmd == "testes":
        import unittest
        r = unittest.main(module=None, argv=["conector", "discover", "-s", "/app/testes", "-t", "/app", "-p", a.padrao],
                          exit=False, verbosity=1)
        return 0 if r.result.wasSuccessful() else 1

    from . import abridor
    from .leitor import Leitor, hash_linha, hash_bloco
    origem = caminho.validar_origem(a.relativo)
    if a.cmd == "registrar":
        from . import imagem
        if a.sha256:
            origem["sha256"] = caminho.sha256_arquivo(origem["absoluto"])
        t0 = time.time()
        with abridor.abrir(origem["absoluto"], modo=a.modo) as ab:
            with Leitor(ab.dispositivo) as lt:
                reg = imagem.registrar(lt, origem, ab, progresso=True)
            if not a.sem_gstat:
                imagem.confrontar_gstat(reg, ab.dispositivo)
        reg["abertura"] = ab.resumo()
        reg["segundos_total"] = round(time.time() - t0, 1)
        return _json(reg, a.saida)
    if a.cmd == "dicionario":
        n = 0
        with abridor.abrir(origem["absoluto"], modo=a.modo) as ab, Leitor(ab.dispositivo) as lt, \
                open(a.saida, "w", encoding="utf-8") as f:
            for t in lt.tabelas():
                for c in lt.colunas(t):
                    f.write("%s|%s|%d|%d|%d|%d|%d\n" % (t, c["nome"], c["codigo_tipo"], c["bytes"], c["escala"],
                                                         1 if c["obrigatoria"] else 0, c["subtipo"]))
                    n += 1
        uid = os.environ.get("CONECTOR_UID")
        if uid:
            os.chown(a.saida, int(uid), int(os.environ.get("CONECTOR_GID", uid)))
        return _json({"colunas": n, "modo": ab.modo})
    if a.cmd == "semear-espelho":
        from . import banco, semente_espelho
        with abridor.abrir(origem["absoluto"], modo=a.modo) as ab, Leitor(ab.dispositivo) as lt:
            cx = banco.conectar(banco.nome_seguro(a.espelho), autocommit=False, multi=True)
            try:
                return _json(semente_espelho.semear(lt, cx, ressemear=a.ressemear))
            finally:
                cx.close()
    if a.cmd == "medir-carga":
        from . import banco, medir_carga
        with abridor.abrir(origem["absoluto"], modo=a.modo) as ab, Leitor(ab.dispositivo) as lt:
            if a.prever:  # previsão da carga completa: gravador,leitor em linhas/s e número de gravadores
                g, r, n = (float(x) for x in a.prever.split(","))
                return _json(medir_carga.prever(lt, g, r, int(n)), a.saida)
            if a.recorte:
                from . import diag_cadeia
                return _json(diag_cadeia.executar(lt, origem, banco.nome_seguro(a.cliente), a.recorte), a.saida)
            return _json(medir_carga.medir(lt, origem, banco.nome_seguro(a.cliente), a.tabelas.split(","), a.limite,
                                           a.limite_pais, a.vezes, a.perfil), a.saida)
    if a.cmd == "medir-adr9":
        from . import preco_origem
        with abridor.abrir(origem["absoluto"], modo=a.modo) as ab, Leitor(ab.dispositivo) as lt:
            return _json(preco_origem.medir(lt))
    if a.cmd == "ler-faixa":
        with abridor.abrir(origem["absoluto"], modo=a.modo) as ab:
            with Leitor(ab.dispositivo) as lt:
                pk = lt.chave_primaria(a.tabela)
                if len(pk) != 1:
                    raise SystemExit("ler-faixa exige PK inteira simples")
                ini, fim = a.inicio, a.fim
                if ini is None:
                    ini, mx = lt.limites(a.tabela, pk[0]); fim = (mx or 0) + 1
                nomes, it = lt.ler_faixa(a.tabela, pk[0], ini, fim)
                hs = [hash_linha(l) for l in it]
        return _json({"tabela": a.tabela, "pk": pk[0], "inicio": ini, "fim": fim, "linhas": len(hs),
                      "colunas": len(nomes), "hash_faixa": hash_bloco(hs), "modo": ab.modo})


if __name__ == "__main__":
    sys.exit(main() or 0)
