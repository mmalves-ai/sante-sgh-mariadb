"""Checagem de sintaxe dos .py que entram no commit (30/11): lê a versão PREPARADA (git show :arquivo), não a da árvore.
Com `git commit --only` o índice é temporário e o gancho o vê (GIT_INDEX_FILE). Causa: o commit E1 1529456e1 da
carga-memoria entrou com IndentationError no paralelo.py (trechos montados num índice com o deslocamento de outro
agente), e a checagem dos .ts não cobria Python. Só compila (compile(), sem executar nem importar)."""
import subprocess
import sys

arqs = [f for f in subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"],
                                  capture_output=True, check=True).stdout.decode().split("\0") if f.endswith(".py")]
erros = []
for f in arqs:
    t = subprocess.run(["git", "show", ":" + f], capture_output=True, check=True).stdout
    try:
        compile(t, f, "exec")
    except SyntaxError as e:  # IndentationError e TabError são SyntaxError
        erros.append("%s:%s: %s" % (f, e.lineno, e.msg))
if erros:
    print("pre-commit: sintaxe Python na versão preparada:", file=sys.stderr)
    for e in erros:
        print("  " + e, file=sys.stderr)
    sys.exit(1)
