# Étape B2 — C2.1 et stderr : analyse et correction

> Analyse : [ticket #32, commentaire 7254346243](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7254346243)
> (« le défaut C2.1/stderr est à analyser et proposer séparément, pas de changement
> silencieux de run »).
>
> **Correction** : mandat du [commentaire 7257220285](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7257220285),
> dans une PR distincte de M-1. S-1, S-2 et S-3 sont mis en œuvre (§5), avec des essais
> synthétiques (§6) :
> - « non mesuré » se distingue désormais des zéros ;
> - la complétude se vérifie module par module ;
> - les critères de C2.1 et de PB-2 sont conservés ; C2.1 n'est atteint que s'il est
>   mesuré.
>
> Aucune génération n'est relancée. SDK v0.11.0, D-007, D-018 à D-022 (M-1), G-3, F-a,
> T-a et L-a restent en vigueur ; R-01 reste ouvert ; PB-2 n'est pas franchi.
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

Trois changements, proposés ensemble ou séparément ; le mandat les a demandés ensemble.
Chacun touche le comportement validé de `run`. Ce qui a été fait est au §5.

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

## 5. La correction

### 5.1 S-1 : la raison lue sur stderr

- `run` lit `codegen.stderr` par le classificateur de `diagnose` (`codegen_diagnosis`), à
  travers `RunFolder` : fichiers ordinaires seulement, lecture bornée, jamais d'attente.
- Une nouvelle étape du résumé, `codegen-reason`, porte trois faits, aux valeurs d'une
  liste fixe :
  - `codegen_reason` : l'identifiant de la raison (`millicode-config`, `entry-load`,
    `validation`…), ou `none`, `several`, `unknown` ;
  - `codegen_stage` : le stade lu sur une ligne « Failed: » complète, ou `unknown` ;
  - `failure_line` : `one, complete`, `none`, `several`, une ligne d'un stderr coupé…
- Le résumé l'écrit aussi en clair : `codegen reason (stderr): <raison>, stage <stade>,
  Failed line <état>`. Jamais le texte de la ligne, ni l'adresse qu'elle peut contenir.
- Les constats, le code de sortie et la décision de PB-2 ne changent pas.

### 5.2 S-2 : C2.1 mesuré, module par module

**La mesure** [V, sources] :
- ReXGlue analyse les modules l'un après l'autre (`project_recompiler.cpp:536-552`).
- Chaque phase de chaque module s'écrit sur stderr : `  phase  <module>: <phase>`
  (`ui/progress.cpp:124`). La première phase qui échoue arrête l'essai
  (`analyze.cpp:24-77`).
- La validation d'un module est donc **connue** dans deux cas seulement :
  - sa ligne `Validate` est suivie du début du module suivant, ou de l'écriture : sa
    validation a réussi ;
  - c'est le module en cours quand l'unique ligne « Failed: » complète, juste après sa
    ligne `Validate`, donne la raison `validation` : sa validation a échoué, avec ses
    comptes (S-3).
- Seulement sur un stderr **complet** : un stderr coupé peut avoir perdu un module.

**La séquence attendue, stricte** (revue de `4e4c72d`,
[PR #39, commentaire 7258486859](https://github.com/mengpo1/fifa2010wc/pull/39#issuecomment-7258486859),
R01 ; `measure_sequence`) :
- les modules attendus sont ceux du manifeste, dans son ordre, sous le nom que ReXGlue
  leur donne, le nom de fichier de leur `file_path` (`project_recompiler.cpp:458-460`).
  Les noms restent en mémoire et ne sont jamais affichés ;
- avant l'analyse : seulement les lignes des stades précédents (bannière, en-tête,
  modules chargés, informations des binaires) ;
- pour chaque module, dans l'ordre : `start`, puis `Register`, `Scan`, `Discover`,
  `GapFill`, `Merge` et `Validate`, chacune une fois, dans cet ordre ;
- puis, pour chaque module : `start`, `Write`, `done` ; puis les phases du projet ; puis
  `Done in` ;
- un échec termine l'essai : une seule ligne « Failed: », la dernière ligne de
  progression, dont la raison appartient au stade qu'elle interrompt (`validation` juste
  après `Validate`, une autre raison d'analyse dans une phase d'analyse, une raison
  d'écriture dans l'écriture, une raison d'un stade antérieur avant le premier module) ;
- code 0 sans ligne « Failed: » et avec la fin complète ; code 1 avec une ligne
  « Failed: ». Tout autre code ne mesure rien.

**Tout écart rend la séquence incohérente** (`stderr_sequence inconsistent`, constat
`codegen-stderr-inconsistent`), et **rien n'est mesuré** :
- des noms qui ne sont pas les noms attendus, même en même nombre ; un autre ordre ;
- une phase manquante, en double, inconnue ou hors d'ordre ;
- après une ligne `Validate`, autre chose que le début attendu : un marqueur d'un stade
  antérieur, un autre module ;
- une ligne « Failed: » suivie de progression, ou deux ;
- une raison d'un autre stade que celui qu'elle interrompt ;
- un code de sortie en contradiction avec la ligne « Failed: ».

**Les faits** de l'étape `c21` :
- `modules_measured` : le nombre de modules dont la validation est connue ;
- `c21_measured` : vrai seulement si c'est le cas de **tous** les modules du manifeste ;
- les comptes (`unresolved_calls`, `millicode_errors`, `config_errors`,
  `entry_diagnostics`, `validation_failed`) ne figurent que si au moins un module est
  mesuré, ou si une erreur est trouvée.

**Le résumé** :
- `C2.1 measured (the validation of every module known from a complete stderr): yes|no,
  N of M modules`. Depuis D-024, cette ligne s'intitule `validation measured (D-023, …)`,
  et une ligne `C2.1 measured` distincte exige aussi le compte complet des messages du
  constructeur (`J2_B2_C21_BUILDER.md` §4) ;
- mesuré : `expected 0, found N: match|DIFFERS`, comme avant ;
- en partie mesuré, avec des erreurs : `expected 0, found at least N in K of M modules:
  DIFFERS` ;
- sinon : `not measured`, avec `(0 in K of M modules)` si `K` modules sont mesurés.
  **Jamais un zéro non mesuré n'est écrit `found 0: match`.**

**Les constats** :
- `c21-not-met` : des erreurs trouvées, ou C2.1 mesuré mais non atteint (par exemple
  `codegen` sorti avec 1 après la validation) ;
- `c21-not-measured`, nouveau : rien n'est trouvé, mais la validation d'un module au
  moins n'est pas connue.

**Ce qui est plus strict qu'avant**, arbitré par le porteur : **S-2 renforcé** (D-023,
[PR #39, commentaire 7258506080](https://github.com/mengpo1/fifa2010wc/pull/39#issuecomment-7258506080)) :
- `c21_met` exige désormais `c21_measured`, en plus de tous les critères précédents :
  code 0, journal complet (§6.2 de `J2_B2_COMPATIBILITY.md`), aucun résumé « Validation
  failed », aucune erreur d'analyse ni de configuration.
- La proposition du §3 admettait aussi la mesure sur le seul code 0. Ce n'est pas
  retenu : le mandat demande une complétude par module. Après un code 0 sans les lignes
  `Validate` de chaque module sur un stderr complet, C2.1 est `not measured`, et B2 ne
  réussit pas.
- Aucun critère n'est assoupli.

**Les mêmes octets pour la mesure et S-3** (R02) :
- `run` lit le dossier de l'essai une seule fois, par `RunFolder` : fichiers ordinaires,
  sans lien, bornés, jamais attendus ;
- les octets du journal lus pour le diagnostic sont ceux que `parse_log` analyse (son
  argument `data`) et ceux du résumé « Codegen summary » de la complétude ; le chemin
  n'est jamais rouvert ;
- un journal absent, illisible, plus grand que la lecture bornée ou qui n'est pas UTF-8
  est refusé (`codegen-log-refused`) : C2.1 n'est pas mesuré.

### 5.3 S-3 : le résumé de stderr

- `address_compare.parse_log` reçoit, en option, les comptes du résumé « Validation
  failed: N unresolved calls, M millicode errors » lus sur **l'unique ligne « Failed: »
  complète** de stderr.
- Il en tient lieu quand le journal n'en a pas. Si le journal en a un aussi, les deux
  doivent être égaux.
- Les erreurs que le journal liste doivent toujours concorder avec ce résumé : un journal
  partiel reste refusé (`codegen-log-refused`).
- Inchangés : le refus d'un journal vide, coupé ou d'un format inconnu ; après un code 0,
  le refus de tout résumé d'échec. Sans l'option, `parse_log` se comporte comme avant.

## 6. Essais sans données du jeu

| Test | Ce qu'il montre |
|---|---|
| `test_unresolved_calls_fail_c21_and_stay_local` | Le résumé sur stderr seul, comme ReXGlue : les erreurs du journal sont comptées (S-3). Échec au premier module : le second n'est pas mesuré, `found at least`. Au dernier : tout est mesuré, `found N: DIFFERS` |
| `test_a_failure_before_validate_measures_nothing` | Le cas du premier essai réel, un refus en `Register` : raison `millicode-config`, stade `analysis` ; comptes `not measured`, jamais `found 0: match` ; constat `c21-not-measured`, et non `c21-not-met` ; aucune adresse dans le résumé |
| `test_the_summary_of_stderr_is_checked_against_the_log` | Même résumé dans le journal : accepté. Un autre : refusé. Un journal qui perd une erreur : refusé |
| `test_c21_is_measured_only_on_a_complete_stderr_for_every_module` | Code 0 et journal complet, mais stderr coupé, absent, ou un module sans sa ligne `Validate` : `not measured`, C2.1 non atteint, B2 non réussie |
| `test_a_failure_after_the_validation_is_measured` | Tous les modules validés, puis l'écriture échoue : C2.1 mesuré, zéros qui signifient quelque chose, non atteint car `codegen` sort avec 1 |
| `test_run_success` | Le succès : raison `none`, mesuré sur 2 modules sur 2, C2.1 atteint, B2 réussie |
| `test_the_sequence_of_the_sdk_is_measured` (`SequenceTest`) | Les séquences du SDK : succès ; refus en `Register` du second module ; validation échouée au premier, au dernier module ; écriture échouée ; échec avant l'analyse. Chacune cohérente, avec le nombre de modules mesurés |
| `test_anything_else_is_inconsistent` (`SequenceTest`) | 16 écarts, tous incohérents et sans mesure : autres noms en même nombre ; autre ordre ; `Validate` en double ; marqueur d'un stade antérieur après `Validate` ; phase manquante, inconnue ; « Failed: » après un code 0 ; pas de « Failed: » après un code 1 ; autre code ; progression après « Failed: » ; échec de validation en `Scan` ; refus de `Register` après `Validate` ; raison d'un stade antérieur pendant l'analyse ; autre module après la dernière validation ; pas de fin ; noms en double. Stderr coupé : non connu. Sans noms attendus, comme `diagnose` : non connu |
| `test_an_inconsistent_stderr_measures_nothing` | Par `run` : autres noms au bon compte, ou « Failed: » après un code 0 : `codegen-stderr-inconsistent`, `c21-not-measured`, B2 non réussie ; aucun nom dans le résumé |
| `test_the_summary_of_stderr_stands_for_the_one_the_log_lacks` (`test_address_compare.py`) | `parse_log` : résumé de stderr pris, erreurs en trop ou en moins refusées, autre résumé dans le journal refusé, résumé d'échec après un code 0 refusé |

Le faux `rexglue codegen` des tests écrit désormais un stderr aux formats de
`ui/progress.cpp` : modules, phases, ligne « Failed: ». Comme ReXGlue v0.11.0, il ne met
le résumé « Validation failed » que sur stderr.

Dans le contrôle Nix `b2-codegen-selftest`, le vrai `codegen` échoue au chargement des
modules synthétiques. Le résumé doit dire :
- `codegen reason (stderr): entry-load, stage modules, Failed line one, complete` ;
- `C2.1 measured …: no, 0 of 2 modules`, `unresolved calls: not measured`, constat
  `c21-not-measured` ;
- et aucun compte `expected 0, found 0`.
