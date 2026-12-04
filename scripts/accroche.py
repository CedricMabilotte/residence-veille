#!/usr/bin/env python3
"""
accroche.py — Rattrapage du champ `analyse.accroche` (résumé d'une ligne).
Pour chaque fiche de appels/ (et archive/ avec --archive) sans `analyse.accroche`,
une question courte à Claude à partir de la fiche déjà extraite (pas de
re-scrape) ; le résultat est écrit dans la fiche. Les fiches extraites après le
2026-12-04 reçoivent ce champ directement à l'extraction (extract_opportunity.py).
Usage : python scripts/accroche.py [--archive] [--max N] [--dry-run]
Affiché ensuite sur le calendrier (generate_site.py) et dans le .ics.
"""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import claude_guard  # noqa: E402
from extract_opportunity import CLAUDE_MODEL, CLAUDE_FLAGS  # noqa: E402
PROMPT = """À partir de la fiche JSON d'une opportunité artistique ci-dessous, écris UNE ligne
de résumé (≤ 200 caractères), sans verbe en tête, sur ce modèle exact :
« <Nature du dispositif> de <organisme> pour <public visé>, offre : <ce qu'on obtient :
durée, lieu, hébergement, bourse ou dotation> ».
Exemple : « Dispositif d'aide à la mobilité de la Cité internationale des arts pour
artistes basés hors Île-de-France, offre : résidence à Paris de 3 mois (sept.-nov. 2027)
avec hébergement et bourse de 2 000 € par mois. »
Chiffres littéraux, aucun adjectif, aucune invention : si une information manque, omets-la.
Réponds UNIQUEMENT par un objet JSON : {{"accroche": "..."}}
FICHE :
{fiche}
"""
def _call_claude(prompt: str) -> dict:
    claude_guard.guard_before_call()
    r = subprocess.run(["claude", "-p", prompt, "--model", CLAUDE_MODEL] + CLAUDE_FLAGS,
                       capture_output=True, text=True, timeout=90, cwd="/tmp",
                       stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        claude_guard.check_result(r.stdout, r.stderr)
        raise RuntimeError(f"claude exit {r.returncode} — {r.stderr[:200]}")
    raw = r.stdout.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        raw = raw[4:] if raw.startswith("json") else raw
        raw = raw.rsplit("```", 1)[0]
    return json.loads(raw.strip())
def _compact(f: dict) -> dict:
    keep = {k: f.get(k) for k in ("type", "opportunite", "candidature", "eligibilite",
                                  "conditions_residence", "dotation", "analyse") if f.get(k)}
    return keep
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", action="store_true")
    ap.add_argument("--max", type=int, default=200)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    dirs = [ROOT / "appels"] + ([ROOT / "archive"] if a.archive else [])
    done = fail = 0
    for d in dirs:
        for p in sorted(d.rglob("*.yml")):
            if done + fail >= a.max:
                break
            f = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            an = f.get("analyse") or {}
            if an.get("accroche"):
                continue
            try:
                res = _call_claude(PROMPT.format(fiche=json.dumps(_compact(f), ensure_ascii=False)))
                acc = " ".join(str(res.get("accroche") or "").split())[:220]
                if not acc:
                    raise ValueError("accroche vide")
            except claude_guard.ClaudeSessionLimitError as e:
                print(f"  ✗ limite Claude atteinte : {e} — arrêt"); return 2
            except Exception as e:
                fail += 1; print(f"  ✗ {p.name} : {e}"); continue
            print(f"  ✓ {p.name} : {acc}")
            done += 1
            if not a.dry_run:
                f.setdefault("analyse", {})["accroche"] = acc
                p.write_text(yaml.safe_dump(f, allow_unicode=True, sort_keys=False, width=120),
                             encoding="utf-8")
    print(f"accroches : {done} écrites, {fail} échecs")
    return 0
if __name__ == "__main__":
    sys.exit(main())
