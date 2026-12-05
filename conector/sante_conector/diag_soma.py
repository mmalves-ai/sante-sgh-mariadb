"""J-10: diagnóstico da soma de controle de uma entidade (só contagens, nunca valores). A conciliação compara a SOMA
dos resumos; aqui a comparação é chave a chave, para dizer se a divergência é da conta (registro adotado por várias
linhas cujo resumo guardado ficou velho depois de uma mescla não destrutiva: a conciliação já o trata, J-10) ou do
dado (o registro não é o resumo de nenhuma das suas linhas: perda ou mudança fora da carga).

- `grupos_sql(ctl, entidade)`: SQL de contagem dos registros de destino divididos por várias linhas (roda no cliente
  `mariadb` sem Python: `python3 -m sante_conector.diag_soma --sql <ctl> <entidade>... | docker exec -i ... mariadb`).
- `por_chave(c, p, i)`: com uma CargaMapa já planejada (`c.plano`), o resumo guardado no controle
  (`conector_origem.hash_destino`) contra o registro relido pelo mesmo `_destino_linhas` da conciliação.
- CLI completo (no ambiente do conector, com o banco): `python3 -m sante_conector.diag_soma <banco_cliente> <ctl>
  <TABELA_ORIGEM>:<destino> ...`.
Execução 48 (ensaio_pc14, 05/12): ver o docstring de CargaMapa._adotadas_conc."""
import sys

COLS = ("registros", "linhas", "registros_adotados", "linhas_adotadas", "registros_resumos_diferentes",
        "linhas_resumos_diferentes", "registros_varias_origens")


def grupos_sql(ctl, entidade):
    e = entidade.replace("'", "")
    return ("SELECT '%s', COUNT(*), SUM(n), SUM(n>1), SUM(IF(n>1,n,0)), SUM(h>1), SUM(IF(h>1,n,0)), SUM(t>1) FROM"
            " (SELECT id_destino, COUNT(*) n, COUNT(DISTINCT hash_destino) h, COUNT(DISTINCT tabela_origem) t FROM"
            " %s.conector_origem WHERE entidade_destino='%s' AND id_destino IS NOT NULL AND excluido_em IS NULL"
            " GROUP BY id_destino) x;" % (e, ctl, e))


def por_chave(c, p, i):
    """Contagens por chave da entidade `i` do plano `p`: iguais, diferentes (em registro adotado coerente, em adotado
    incoerente, sem adoção), só no destino e sem resumo guardado."""
    dt = p["destinos"][i]
    ent = c._nome_ent(p["tabela"], dt)
    principal = i == 0
    e, marca = (ent if principal else dt), "/" + dt
    guardado = {}
    for k, hd in c._linhas_fluxo("SELECT chave_original, hash_destino FROM %s.conector_origem WHERE tabela_origem=%%s"
                                 " AND entidade_destino=%%s AND id_destino IS NOT NULL AND excluido_em IS NULL"
                                 % c.ctl, (p["tabela"], e)):
        if not principal and k.endswith(marca):
            k = k[:-len(marca)]
        guardado[k] = bytes(hd).hex() if hd is not None else None
    import hashlib
    destino = {k: hashlib.sha256(txt.encode()).hexdigest()
               for k, txt, _, _ in c._destino_linhas(p, dt, ent, principal, fluxo=True)}
    grupo = dict(c._adotadas_conc(p, dt, ent, principal))
    por_reg = {}
    for k, rid in grupo.items():
        if k in destino and guardado.get(k):
            por_reg.setdefault(rid, []).append((k, guardado[k], destino[k]))
    coerente = {k for ms in por_reg.values() if c._grupo_coerente(ms) for k, _, _ in ms}
    r = dict.fromkeys(("chaves", "iguais", "dif_adotado_coerente", "dif_adotado_incoerente", "dif_sem_adocao",
                       "so_no_destino", "sem_resumo_guardado"), 0)
    for k, hx in destino.items():
        r["chaves"] += 1
        g = guardado.get(k, False)
        if g is False:
            r["so_no_destino"] += 1
        elif g is None:
            r["sem_resumo_guardado"] += 1
        elif g == hx:
            r["iguais"] += 1
        elif k in coerente:
            r["dif_adotado_coerente"] += 1
        elif k in grupo:
            r["dif_adotado_incoerente"] += 1
        else:
            r["dif_sem_adocao"] += 1
    return r


def main(argv):
    if argv and argv[0] == "--sql":
        print("\n".join(grupos_sql(argv[1], e) for e in argv[2:]))
        return 0
    from . import banco, carga_mapa, mapa
    cliente, ctl, alvos = argv[0], argv[1], [a.split(":", 1) for a in argv[2:]]
    cc = banco.conectar(cliente)
    try:
        c = carga_mapa.CargaMapa(None, cc, ctl, 0, 1, mapa.carregar_execucao())
        c.plano = carga_mapa.planejar(c.mapa_exec, {t for t, _ in alvos})
        for t, dt in alvos:
            p = next(x for x in c.plano if x["tabela"] == t)
            print(t, dt, por_chave(c, p, p["destinos"].index(dt)))
    finally:
        cc.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
