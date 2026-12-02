"""Ajuste fino (fine-tuning) do modelo da OpenAI com o conjunto do dataset.py (passo 3).

  python ajuste_fino.py --usuario alex                 sobe o treino/validação mais recentes de dados_treino/ e cria o job
  python ajuste_fino.py --usuario alex --epocas 2      fixa as épocas (padrão: a OpenAI escolhe)
  python ajuste_fino.py --usuario alex --status        situação dos jobs (o último, ou --job ID) e o modelo gerado
  python ajuste_fino.py --usuario alex --cancelar ID   cancela um job

Depois que o job termina, comparar com a rodada de prova (mesmos 90 casos do painel, fora do treino):
  python testar.py --repetir 2026-12-01T16:44:22 --modelo ft:gpt-4.1-mini-...:ceo-revisao:XXXX --usuario alex
O treino usa o system COMPLETO (o mesmo do agente), então o modelo ajustado roda sem mudar nada no código.
Os arquivos enviados já saem mascarados/pseudonimizados do dataset.py (LGPD). Tem custo na conta da OpenAI.
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import agente

SAIDA = agente.BASE / "dados_treino"
JOBS = SAIDA / "jobs.jsonl"
MODELO_BASE = "gpt-4.1-mini-2025-04-14"


def _ultimo(prefixo):
    arqs = sorted(SAIDA.glob(f"{prefixo}_*.jsonl"))
    return arqs[-1] if arqs else None


def _registrar(info):
    with open(JOBS, "a", encoding="utf-8") as f:
        f.write(json.dumps(info, ensure_ascii=False) + "\n")


def _jobs_locais():
    if not JOBS.exists():
        return []
    return [json.loads(l) for l in JOBS.read_text(encoding="utf-8").splitlines() if l.strip()]


def mostrar(client, job_id):
    j = client.fine_tuning.jobs.retrieve(job_id)
    print(f"job {j.id} | {j.status} | base {j.model} | modelo gerado: {j.fine_tuned_model or '-'}")
    if getattr(j, "trained_tokens", None):
        print(f"  tokens treinados: {j.trained_tokens:,}".replace(",", "."))
    if j.error and getattr(j.error, "message", None):
        print(f"  erro: {j.error.message}")
    ev = client.fine_tuning.jobs.list_events(job_id, limit=8)
    for e in reversed(ev.data):
        print(f"  {datetime.fromtimestamp(e.created_at):%d/%m %H:%M} {e.message}")
    return j


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--usuario", default=None, help="chave de IA de quem roda (precisa ser OpenAI)")
    ap.add_argument("--treino", type=Path, default=None)
    ap.add_argument("--validacao", type=Path, default=None)
    ap.add_argument("--modelo", default=MODELO_BASE)
    ap.add_argument("--epocas", type=int, default=None)
    ap.add_argument("--sufixo", default="ceo-revisao")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--job", default=None)
    ap.add_argument("--cancelar", default=None)
    a = ap.parse_args()

    cfg = agente.ler_cfg()
    client = agente.criar_client(cfg, a.usuario)
    if cfg["agente"]["provider"] != "openai":
        sys.exit(f"Ajuste fino só pela OpenAI; a chave de '{a.usuario}' é {cfg['agente']['provider']}.")

    if a.cancelar:
        client.fine_tuning.jobs.cancel(a.cancelar)
        mostrar(client, a.cancelar)
        return
    if a.status:
        ids = [a.job] if a.job else [j["job"] for j in _jobs_locais()[-1:]]
        if not ids:
            sys.exit("Nenhum job registrado em dados_treino/jobs.jsonl.")
        for i in ids:
            mostrar(client, i)
        return

    treino = a.treino or _ultimo("treino")
    valid = a.validacao or _ultimo("validacao")
    if not treino:
        sys.exit("Sem arquivo de treino em dados_treino/: rode antes o dataset.py.")
    print(f"Treino: {treino.name} ({sum(1 for _ in open(treino, encoding='utf-8'))} exemplos)")
    f_tr = client.files.create(file=open(treino, "rb"), purpose="fine-tune")
    f_va = None
    if valid and valid.exists():
        print(f"Validação: {valid.name} ({sum(1 for _ in open(valid, encoding='utf-8'))} exemplos)")
        f_va = client.files.create(file=open(valid, "rb"), purpose="fine-tune")

    hp = {"n_epochs": a.epocas} if a.epocas else {}
    kw = dict(model=a.modelo, training_file=f_tr.id, suffix=a.sufixo)
    if f_va:
        kw["validation_file"] = f_va.id
    if hp:
        kw["method"] = {"type": "supervised", "supervised": {"hyperparameters": hp}}
    for tent in range(10):  # o arquivo precisa ser processado antes do job
        try:
            job = client.fine_tuning.jobs.create(**kw)
            break
        except Exception as e:
            if "not ready" in str(e).lower() or "processing" in str(e).lower():
                time.sleep(10)
                continue
            raise
    else:
        sys.exit("Os arquivos não ficaram prontos na OpenAI; tente de novo em alguns minutos.")
    _registrar({"job": job.id, "criado": datetime.now().isoformat(timespec="seconds"), "base": a.modelo,
                "treino": treino.name, "validacao": valid.name if f_va else None, "epocas": a.epocas,
                "arquivos": [f_tr.id] + ([f_va.id] if f_va else [])})
    print(f"Job criado: {job.id} ({job.status}). Acompanhe com: python ajuste_fino.py --usuario "
          f"{a.usuario or ''} --status".replace("  ", " "))


if __name__ == "__main__":
    main()
