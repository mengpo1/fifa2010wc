# Étape B2 — C2.1 et stderr : analyse et proposition distincte

> Mandat : [ticket #32, commentaire 7254346243](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7254346243)
> (« le défaut C2.1/stderr est à analyser et proposer séparément, pas de changement
> silencieux de run »). **Proposition seulement** :
> - ni `run` ni `address_compare.parse_log` ne sont modifiés ;
> - les critères de PB-2 ne changent pas.
>
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue.

## 1. Le constat, sur l'essai réel [V]

Le résumé de `run` pour `b2-run-20261128T194208Z` donnait :
- `codegen` sorti avec 1 ;
- 0 appel non résolu, 0 erreur *millicode*, 0 erreur de configuration ;
- `validation_failed False`, et C2.1 non atteint.

La raison n'y figurait pas. Le diagnostic l'a trouvée sur stderr : `millicode-config`, au
stade `analysis` (`docs/J2_B2_MILLICODE.md`). Deux faits l'expliquent.

- **La raison ne va que sur stderr.** `rexglue codegen` écrit la raison d'un échec dans
  la ligne « Failed: » de stderr (`main.cpp:146-153`). Le journal ne reçoit que
  `Analysis failed for '<module>'` (`project_recompiler.cpp:549`).
- **`parse_log` ne lit que le journal, et seulement les formats de la validation.**
  `tools/address_compare.py` y compte :
  - les appels non résolus ;
  - les appels à l'intérieur d'une suite millicode, hors de ses entrées
    (`phase_validate.cpp:130-133`) ;
  - les erreurs d'entrées de configuration ;
  - le résumé `Validation failed`.

  Le refus d'une entrée posée **sur** une entrée millicode vient de `Register`
  (`phase_register.cpp:698-704`). Il n'est dans aucun de ces formats.

Les zéros sont donc justes au sens de `parse_log`, mais ils ne mesurent rien : la
validation du module 1 n'a pas eu lieu. `c21_met False` reste vrai, puisque `codegen` est
sorti avec 1. Aucune fausse réussite n'est possible, mais le résumé ne dit pas pourquoi.

## 2. Le défaut latent déjà signalé [V, sources ; non observé]

Le résumé `Validation failed: N unresolved calls, M millicode errors` est le message
d'erreur que `ValidateGraph` renvoie (`phase_validate.cpp:197-200`). Il ne va donc que sur
stderr, alors que le détail des erreurs va dans le journal (`analyze.cpp:100-130`).

Pour un essai qui échouerait à la validation, `parse_log` trouverait des erreurs sans
résumé, et refuserait le journal comme partiel (`address_compare.py:194-196`). Le
résultat serait `codegen-log-refused` : C2.1 serait « non mesuré », non compté. C'est
prudent, mais cela perd la mesure.

## 3. Proposition

Trois changements, à arbitrer ensemble ou séparément. Chacun touche le comportement
validé de `run`.

| Code | Changement | Effet | Ce qui ne change pas |
|---|---|---|---|
| **S-1** | `run` lit `codegen.stderr` par le classificateur du diagnostic (`codegen_diagnosis`, lecture `RunFolder`) | Le résumé reçoit trois faits fixes : `codegen_reason` (un identifiant de la liste), `codegen_stage` et `failure_line`. Jamais le texte | Les constats, le code de sortie, la décision de PB-2 |
| **S-2** | C2.1 dit s'il a été **mesuré** : `c21_measured` est vrai seulement si chaque module a atteint `Validate` (compteurs de phases sur un stderr complet), ou si `codegen` est sorti avec 0 | Des zéros sans mesure s'affichent `not measured`, au lieu de `0` | `c21_met` reste faux dès que `codegen` sort avec 1 |
| **S-3** | `parse_log` reçoit en plus la ligne « Failed: » de stderr, et y lit le résumé `Validation failed` quand le journal n'en a pas | Un échec à la validation est **compté** (N, M), et non plus refusé ; les comptes du journal doivent toujours concorder avec ce résumé | Le refus d'un journal vide, coupé ou d'un format inconnu |

**Conséquences** :
- les faits nouveaux entrent dans les listes fixes du résumé (`SUMMARY_FACTS`), avec
  leurs validateurs ;
- les tests de `run` et de `address_compare` sont à étendre sur synthétique : refus en
  `Register`, échec en `Validate` avec et sans résumé sur stderr, stderr coupé ou absent ;
- un résumé produit par la version actuelle reste lisible : les faits nouveaux y sont
  simplement absents.

**Ordre suggéré** : S-1 et S-2 d'abord, qui n'ajoutent que des faits ; S-3 ensuite, qui
change ce que `parse_log` accepte.

## 4. Ce qui ne dépend pas de cette proposition

- Le diagnostic donne déjà la raison et le stade, en lecture seule, après coup
  (`docs/J2_B2_DIAGNOSIS.md`).
- Le refus `millicode-config` et ses options sont traités à part
  (`docs/J2_B2_MILLICODE.md` §7).
- Rien ici n'autorise une nouvelle génération.
