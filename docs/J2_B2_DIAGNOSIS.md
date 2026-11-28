# Étape B2 — diagnostic de l'échec du premier essai réel

> Mandat de l'orchestrateur : [ticket #32, commentaire 7244754494](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7244754494).
> **Diagnostic rétrospectif local, en lecture seule**, sur le dossier d'exécution que le
> porteur a gardé. Il ne relance aucune génération, ne modifie aucune configuration
> privée et ne supprime aucune preuve.
> - L'outil est la commande `diagnose` existante de `.#b2-codegen`, étendue pour B2.
> - Il ne présume pas de la cause : il dit à **quel stade** `codegen` s'est arrêté, jamais
>   **pourquoi**. C-a et G-3 ne sont pas remis en cause (D-021).
> - D-007, D-018, D-019, D-020 et D-021 restent en vigueur ; R-01 reste ouvert ; PB-2
>   n'est pas franchi.
>
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue. Les références
> `fichier:ligne` désignent les sources de ReXGlue v0.11.0 construites par le flake.

## 1. Ce que l'on sait de l'échec

Seuls les chiffres du résumé publié par l'orchestrateur, après CP-5 :
- B2 version 1, moteur version 7, `main` à `181317c`, exécution du 2026-11-28 à
  19:42:08 UTC ;
- code de sortie de l'outil 1, constats `codegen-failed` et `c21-not-met` ;
- `codegen` sort avec 1 ;
- 0 fichier généré, 0 `codegen.stamp` valide sur 2, pas de `codegen.d` ;
- 0 appel non résolu, 0 erreur *millicode*, 0 erreur de configuration,
  `validation_failed False` : C2.1 n'est pas atteint, la génération est incomplète ;
- sonde 30 sur 30, preuve reconnue, `preflight` et `postflight` sans constat ;
- `game/` et la configuration inchangés, manifeste non réécrit ;
- aucun changement de montage, aucun *core dump*, aucune nouvelle correspondance CP-3.

**Ces zéros ne prouvent pas que l'analyse a été atteinte** (§5.2). La cause est inconnue
[I].

## 2. Ce que couvrait déjà `diagnose`, et ce qui est ajouté

`diagnose --run-folder <dossier>` existe depuis B1 (PR #33). Il est en lecture seule, et
ne donne que des catégories fixes. Il couvre :
- les sorties des deux plantages synthétiques de la répétition et de la sonde ;
- les faits des étapes `sandbox` et `core-probe` de `report.json`.

**Il ne regarde pas les sorties de `codegen`.** Plutôt qu'une nouvelle commande, le
moteur gagne un point d'extension : chaque profil peut ajouter ses lignes au diagnostic
(`Profile.diagnose_lines`).
- B1 n'en ajoute aucune : son diagnostic est inchangé, et ses tests passent.
- B2 y ajoute le diagnostic de `codegen` (§4), pour un dossier `b2-run-…`. Pour un dossier
  `b2-rehearse-…`, il dit seulement qu'il n'y a pas de sortie de `codegen`.
- `diagnose` refuse le dossier d'un autre profil.

## 3. Comment `rexglue codegen` sort avec le code 1

### 3.1 Où vont les messages [V, sources ; V, essais synthétiques]

- **Le journal** (`--log-file`, `codegen.log`) reçoit chaque message de niveau `info` ou
  plus (`main.cpp:59-83`). Format observé :
  `AAAA-MM-JJ HH:MM:SS.mmm <niveau> <catégorie> t<fil> <message>`, niveau `I`, `W` ou
  `E`.
- **stderr** (`codegen.stderr`) reçoit les mêmes messages sans préfixe
  (`ui/ui.cpp:116-120`), et en plus :
  - la bannière, puis l'en-tête du projet, une fois le manifeste lu
    (`codegen_command.cpp:109-125`) ;
  - « Recompiling <projet> », puis l'avancement : une fiche par binaire chargé, et
    `start`, `phase`, `done` par module (`ui/progress.cpp`) ;
  - **la raison de l'échec**, « Failed: <raison> (after <durée>s) »
    (`main.cpp:146-153`, `ui/ui.cpp:198-204`). **Elle n'est que sur stderr**, jamais
    dans le journal.
- **stdout** (`codegen.stdout`) est resté vide dans tous les essais.
- Un journal impossible à créer **ne fait pas échouer** `codegen` : la raison reste sur
  stderr.

### 3.2 Les stades, dans l'ordre d'exécution

| Stade | Ce qui se passe | Raisons de sortie 1 (identifiants du diagnostic) | Sources | Essai synthétique |
|---|---|---|---|---|
| `start` | Bannière, journal | Aucune propre : la raison suivante dit le stade | `main.cpp:95-143` | — |
| `manifest` | Lecture du manifeste et des configurations, en cascade, et leur validation | `not-a-manifest`, `manifest-load` | `codegen_command.cpp:59-100, 185-196`, `manifest.cpp:68-160`, `config.cpp:95-520` | [V] Fichier sans `[project]` ; inclusion absente ; adresse de fonction non alignée |
| `inputs` | Cibles, dossiers de sortie, crochets, module d'entrée, `game_root` | `unknown-target`, `shared-output`, `hook-claimed`, `entry-not-found`, `game-root`, `entry-outside-root`, `no-tool-app` | `project_recompiler.cpp:224-332` | [V] Module d'entrée absent |
| `runtime` | Démarrage de l'application : bibliothèques, mémoire de l'invité | `runtime-load`, `entry-other` | `tool_runtime.cpp:58-80`, `title_state.cpp:186-202, 602-620`, `memory.cpp:220-430` | — [I] |
| `modules` | Chargement du module d'entrée, puis de chaque module | `entry-vfs-not-found`, `entry-load` (avec le nom du statut), `shim-heap`, `dll-not-found`, `dll-outside-root`, `dll-load`, `filesystem-module`, `xex-header` | `title_state.cpp:470-485, 636-648`, `user_module.cpp:110-180`, `xex_module.cpp:80-270`, `project_recompiler.cpp:358-427` | [V] En-tête qui n'est pas un XEX (`NOT_IMPLEMENTED`) ; en-tête XEX2 invalide (`UNSUCCESSFUL`) |
| `config-image` | Les entrées de la configuration confrontées aux images chargées | `entries-outside-image`, `config-after-shared` | `project_recompiler.cpp:428-456` | — [I] |
| `analysis` | Phases `Register`, `Scan`, `Discover`, `GapFill`, `Merge`, `Validate` | `millicode-config`, `pdata`, `validation` | `analyze.cpp:24-77`, `phase_register.cpp:695-760`, `phase_validate.cpp:193-200` | — [I], formats tirés des sources |
| `write` | Phase `Write`, tampons, registre | `write-blocked`, `write` | `codegen_writer.cpp:268, 442-492`, `project_recompiler.cpp:562-703` | — [I] |
| `finish` | « Codegen summary », « Done in » | — (code 0) | `codegen_command.cpp:83`, `ui/ui.cpp:190-196` | — |

Une raison qui ne correspond à aucun identifiant est `unknown`. Plusieurs lignes
« Failed: » donnent `several`.

## 4. Ce que dit le diagnostic

Des noms fixes et des nombres, rien d'autre :

| Ligne | Contenu |
|---|---|
| `codegen exit status` | Le code de l'étape `codegen` de `report.json` |
| `codegen.stdout`, `codegen.stderr`, `codegen.log` | État du fichier (`absent`, `unreadable`, `empty`, `text`, `partial` si la dernière ligne est coupée, `large` au-delà de 64 Mio lus), nombre de lignes, lignes qui ne sont pas de l'UTF-8 |
| `app log files` | Nombre de journaux `rexglue_NNN.log` du dossier |
| `log levels` | Nombre de lignes du journal par niveau, et lignes d'un autre format |
| `log errors by family`, `log warnings by family` | Lignes `E` et `W` du journal, par famille de messages des sources : `manifest`, `runtime`, `modules`, `analysis`, `write`, `unclassified` |
| `stderr lines by family` | Les mêmes familles, sur stderr, quel que soit le niveau |
| `stderr markers` | Bannière, en-tête du projet, « Recompiling », bibliothèques chargées, mémoire de l'invité, fiches de binaire, début et fin de module, phases de projet, « Done in » |
| `analysis phases` | Lignes `phase` par nom de phase, `other` pour un autre nom |
| `failure lines`, `failure reason` | Nombre de lignes « Failed: » ; l'identifiant de la raison, son stade, et pour un module le **nom** du statut (`NOT_IMPLEMENTED`…), jamais son code |
| `codegen summary lines` | Lignes « Codegen summary » du journal |
| `binaries loaded` | Fiches de binaire sur stderr, sur le nombre de binaires du manifeste |
| `stage reached` | Le dernier stade dont stderr montre le début |
| `stage of the failure` | Le stade de la raison ; sans raison reconnue, celui de la première erreur du journal (ou de stderr sans journal) ; sinon `unknown` |

**Garanties de non-divulgation** [V, tests §7] :
- aucune ligne n'est recopiée ;
- aucun chemin, aucune adresse, aucun code de statut, aucun nom de module ou de projet,
  aucune empreinte : seuls des identifiants de la liste fixe et des entiers ;
- les fichiers sont lus sans suivre de lien, 64 Mio au plus chacun ; un lien ou un dossier
  est `unreadable`, jamais lu ;
- `diagnose` n'écrit rien et ne lance rien.

## 5. Ce que le diagnostic ne dit pas

### 5.1 Ses propres limites

- **Le stade, pas la cause.** « modules » dit que le chargement d'un module a échoué, pas
  pourquoi.
- **Les familles viennent de la lecture des sources** : un message absent de ces familles
  est `unclassified`, et une raison inconnue est `unknown`. Elles ne sont pas exhaustives
  [I].
- **Trois stades d'échec ont été observés** sur des projets synthétiques : `manifest`,
  `inputs` et `modules`, avec deux statuts. Le stade `runtime` y a été atteint, sans
  échec. Les autres formats viennent des sources, et ne sont essayés qu'avec des sorties
  synthétiques.
- Une raison coupée garde son stade, mais pas un statut perdu.
- Les messages réels du porteur sont inconnus [I]. Le diagnostic les classe sur sa
  machine ; seul son résultat, après CP-5, en sort.

### 5.2 Limites du parseur de C2.1 (`address_compare.parse_log`)

- Il ne connaît que les formats de l'**analyse** : erreurs d'appel, *millicode*, erreurs
  d'entrée de configuration, diagnostics des entrées.
- Un message d'un stade antérieur (manifeste, modules, mémoire) ne correspond à aucun de
  ses formats, et n'est ni compté ni refusé.
- Donc « 0 appel non résolu, `validation_failed False` » dans le résumé de B2 **ne
  prouve pas que l'analyse a été atteinte**, comme le note le mandat.
- De plus [V, lecture des sources, non observé] : le résumé « Validation failed: N
  unresolved calls, M millicode errors » est le message d'erreur que l'analyse renvoie
  (`phase_validate.cpp:197-200`). Il n'est donc écrit que sur stderr, dans la ligne
  « Failed: » (§3.1), alors que le détail des erreurs va dans le journal
  (`analyze.cpp:100-130`). Pour un essai qui échouerait à la validation, `parse_log`
  refuserait le journal comme partiel : C2.1 serait « non mesuré » au lieu de compté.
  C'est un défaut prudent, pas une fausse réussite.
- **Proposé, non fait** : faire lire à `run` le résumé de stderr pour C2.1, et faire
  figurer le stade atteint dans son résumé. Le comportement de `run`, validé, n'est pas
  changé ici ; le diagnostic compte déjà les erreurs d'analyse du journal, et lit la raison
  sur stderr.

## 6. Procédure pour le porteur

Sur sa machine, depuis `main` une fois cette PR fusionnée, sans `sudo`, sans relancer de
génération :

1. Construire l'outil :

   ```bash
   B="$(nix build --no-link --print-out-paths .#b2-codegen)/bin/fifa2010wc-b2-codegen"
   ```

2. Lancer le diagnostic sur le dossier de l'essai du 2026-11-28 :

   ```bash
   "$B" --repo "$PWD" diagnose --run-folder b2-run-<date de l'essai>
   ```

   Il lit `codegen.stdout`, `codegen.stderr`, `codegen.log`, `state.json` et
   `report.json` de ce dossier. Il n'écrit rien, ne lance rien et ne supprime rien.
3. Relire la sortie (CP-5), puis la transmettre : elle ne contient que des noms fixes et
   des nombres.
4. Ne rien relancer, ne rien corriger à la main : la suite dépend de la revue.

## 7. Essais sans données du jeu

- **Sorties réelles sur synthétique** [V] : le vrai `rexglue codegen` a été lancé sur des
  projets synthétiques, sans aucune donnée du jeu, pour relever les formats du §3.1 et les
  cas du §3.2 :
  - manifeste sans `[project]` ;
  - inclusion absente ;
  - adresse de fonction non alignée ;
  - module d'entrée absent ;
  - fichier qui n'est pas un XEX ;
  - en-tête XEX2 invalide ;
  - journal impossible à créer.
- **Tests** (`tools/test_b2_codegen.py`, `DiagnoseTest`, 7 tests), sur des sorties
  synthétiques à ces formats, avec des chemins, des adresses et des valeurs sentinelles qui
  ne doivent jamais apparaître :
  - chaque stade d'échec nommé, avec sa raison et son statut ;
  - marqueurs, phases et familles comptés ;
  - un succès lu comme `finish` ;
  - sorties absentes, coupées, non UTF-8, d'un autre format, raison inconnue, plusieurs
    raisons, rien du tout ;
  - un lien et un dossier non lus ;
  - dossier de répétition, dossiers d'un autre profil refusés ;
  - lecture bornée.
- **Contrôle Nix `b2-codegen-selftest`** : après le vrai `codegen`, qui échoue sur les
  modules synthétiques, la commande empaquetée `diagnose` doit donner
  `entry-load (stage modules), status NOT_IMPLEMENTED`, `stage reached runtime`, ne
  montrer ni chemin, ni adresse, ni nom, ni valeur, et ne rien écrire.
- **Les tests de B1** passent : son diagnostic est inchangé.

## 8. Ce qui suit

- Le diagnostic, transmis après CP-5, dira le stade de l'échec. **Aucune conclusion
  n'est tirée ici.**
- Selon le stade, l'orchestrateur pourra mandater un examen ciblé : la configuration
  consommée pour `manifest` ou `config-image`, le chargement d'un module pour `modules`,
  la mémoire pour `runtime`, l'analyse pour `analysis`. Chacun demandera son propre
  mandat, sans génération nouvelle d'ici là.
