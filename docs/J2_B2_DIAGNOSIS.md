# Étape B2 — diagnostic de l'échec du premier essai réel

> Mandat de l'orchestrateur : [ticket #32, commentaire 7244754494](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7244754494).
> Revue : [PR #36, commentaire 7245422818](https://github.com/mengpo1/fifa2010wc/pull/36#issuecomment-7245422818)
> (R01 à R03 : lecture non bloquante, stade certain ou présumé, lecteurs du moteur).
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
- B1 n'en ajoute aucune. Ses lignes sont les mêmes, sauf pour un fichier qui n'est pas
  un fichier ordinaire ou un JSON inattendu (ci-dessous).
- B2 y ajoute le diagnostic de `codegen` (§4), pour un dossier `b2-run-…`. Pour un dossier
  `b2-rehearse-…`, il dit seulement qu'il n'y a pas de sortie de `codegen`.
- `diagnose` refuse le dossier d'un autre profil.

**Lecture du dossier, pour tous les profils** (R01 et R03 de la revue) : le moteur lit
tout ce que `diagnose` lit, B1 compris, par un même lecteur (`RunFolder`) :
- le dossier d'exécution est ouvert une fois, sans suivre de lien ; un lien à sa place est
  refusé (« no such run folder ») ;
- chaque fichier est lu relativement à ce dossier, et seulement s'il est un fichier
  ordinaire :
  - `lstat` avant l'ouverture ;
  - ouverture avec `O_NOFOLLOW`, `O_NONBLOCK` et `O_NOCTTY` ;
  - `fstat` après, sur le même inode ;
  - fermeture dans tous les cas.
- Un lien, même cassé, une FIFO sans écrivain, une socket, un périphérique ou un dossier
  est `not-regular` : il n'est ni lu, ni attendu, ni modifié ;
- chaque lecture est bornée : 64 Kio pour les sorties des plantages synthétiques, 64 Mio
  pour celles de `codegen`, pour `state.json` et pour `report.json` ;
- `state.json` et `report.json` sont lus en JSON, puis leurs types sont vérifiés avant
  tout usage. Un JSON trop profond, qui n'est pas de l'UTF-8 ou d'une autre structure
  donne une ligne fixe (`state invalid`, `report large`…). Chaque fait passe par les
  validateurs du résumé ; un validateur qui échoue rend `invalid` ;
- une erreur inattendue donne une seule ligne fixe, avec le seul nom de la classe
  d'erreur, et le code de sortie 1. Aucune trace d'appel n'est affichée : elle pourrait
  citer une valeur du dossier.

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
| `state`, `report` | Seulement si `state.json` ou `report.json` n'est pas lisible tel quel : `absent`, `unreadable`, `not-regular`, `large` ou `invalid` (lignes du moteur) |
| `codegen exit status` | Le code de l'étape `codegen` de `report.json` : un entier de -255 à 255, `absent` ou `invalid` |
| `codegen.stdout`, `codegen.stderr`, `codegen.log` | État du fichier (`absent`, `unreadable`, `not-regular`, `empty`, `text`, `partial` si la dernière ligne est coupée, `large` au-delà de 64 Mio lus), nombre de lignes, lignes qui ne sont pas de l'UTF-8 |
| `app log files` | Nombre de journaux `rexglue_NNN.log` du dossier |
| `log levels` | Nombre de lignes du journal par niveau, et lignes d'un autre format |
| `log errors by family`, `log warnings by family` | Lignes `E` et `W` du journal, par famille de messages des sources : `manifest`, `runtime`, `modules`, `analysis`, `write`, `unclassified` |
| `stderr lines by family` | Les mêmes familles, sur stderr, quel que soit le niveau |
| `stderr markers` | Bannière, en-tête du projet, « Recompiling », bibliothèques chargées, mémoire de l'invité, fiches de binaire, début et fin de module, phases de projet, « Done in » |
| `analysis phases` | Lignes `phase` par nom de phase, `other` pour un autre nom |
| `failure lines` | Nombre de lignes « Failed: » sur stderr |
| `failure line` | `one, complete` (une seule ligne, sur un stderr complet), `one, in a cut stderr`, `one, in a stderr larger than the scan`, `several`, `none`, ou `no readable stderr` |
| `failure reason` | L'identifiant de la raison, son stade, et pour un module le **nom** du statut (`NOT_IMPLEMENTED`…), jamais son code ; `unknown`, `several` ou `none` sinon |
| `codegen summary lines` | Lignes « Codegen summary » du journal |
| `binaries loaded` | Fiches de binaire sur stderr, sur le nombre de binaires de `state.json` ; `not known` sans stderr lisible, `expected not known` sans liste de binaires |
| `stage reached` | Une **borne inférieure** : `at least <stade>`, le dernier stade dont stderr montre le début ; `none seen` si stderr n'en montre aucun ; `not known` sans stderr lisible |
| `later stages` | Ce que vaut l'absence d'un marqueur plus tardif : `no marker of a later stage on a complete stderr`, `not excluded: stderr is cut`, `not excluded: stderr is larger than the scan`, `not known: no readable stderr` |
| `stage of the failure` | Le stade de la raison, **seulement** si elle est reconnue sur une seule ligne « Failed: » d'un stderr complet ; sinon `unknown` |
| `presumed stage` | Sinon, un **indice** : le stade d'une ligne « Failed: » d'un stderr incomplet ; ou celui du dernier message d'une famille connue sur stderr, si aucune progression ne le suit ; ou, sans stderr lisible, celui de la dernière erreur du journal. Toujours suivi de « a hint, not a proof ». `none` sinon, avec la raison : stade déjà lu sur la ligne « Failed: », ou chaque message d'une famille suivi d'une progression |
| dernière ligne | `stage <stade> (from the Failed line)`, `stage unknown (presumed <stade>: a hint, not a proof)` ou `stage unknown`, la raison, et « the cause is not known from these outputs » |

**Pourquoi trois catégories** (R02) : une erreur peut ne pas être fatale. Une erreur
précoce suivie d'une progression n'est donc jamais le stade de l'échec, ni même un
indice. Une ligne coupée ne prouve rien : elle ne donne qu'un indice. L'absence d'un
marqueur ne prouve la non-atteinte d'un stade que sur un stderr complet, et même alors
dans les limites des familles connues (§5.1).

**Garanties de non-divulgation** [V, tests §7] :
- aucune ligne n'est recopiée ;
- aucun chemin, aucune adresse, aucun code de statut, aucun nom de module ou de projet,
  aucune empreinte : seuls des identifiants de la liste fixe et des entiers ;
- les fichiers sont lus par `RunFolder` (§2) : jamais un lien, une FIFO, une socket, un
  périphérique ou un dossier, jamais au-delà de la borne ;
- `state.json` et `report.json` sont vérifiés avant usage ; une erreur inattendue ne montre
  aucune trace d'appel ;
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
- Une raison coupée ne donne qu'un **stade présumé**. Un statut perdu dans la coupure
  n'est pas deviné.
- **L'indice** n'est pas une preuve :
  - il repose sur l'ordre des lignes de stderr, où ReXGlue écrit aussi les messages
    d'information, sans leur niveau ;
  - un message d'information peut appartenir à une famille, et compter pour l'indice ;
  - sans stderr lisible, l'indice tiré du journal ne sait rien de l'ordre des erreurs par
    rapport à la progression.
- **Protections hors du périmètre de `diagnose`**, non changées ici :
  - les lecteurs de `run` et `resume` (`read_state`, et `output_kind` dans l'étape
    `core-probe`) lisent des fichiers que l'outil a créés lui-même pendant l'exécution ;
  - seul le dossier d'exécution est ouvert sans suivre de lien. Le dossier privé et
    `logs/` sont ceux que `prepare` contrôle (`private-tree`) ; `diagnose` ne les
    recontrôle pas ;
  - un périphérique est refusé par `lstat` avant toute ouverture. Seul un remplacement
    entre `lstat` et l'ouverture pourrait en ouvrir un, sans le lire et sans attendre
    (`O_NONBLOCK`, `O_NOCTTY`).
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
- **Tests de B2** (`tools/test_b2_codegen.py`, `DiagnoseTest`, 9 tests), sur des sorties
  synthétiques à ces formats, avec des chemins, des adresses et des valeurs sentinelles qui
  ne doivent jamais apparaître. Chaque appel est borné par un délai : une lecture qui
  attendrait échoue au lieu de bloquer.
  - chaque stade d'échec lu sur une ligne « Failed: » complète, avec sa raison et son
    statut ;
  - marqueurs, phases et familles comptés ;
  - un succès lu comme `at least finish`, sans stade d'échec ;
  - sorties absentes, coupées, non UTF-8, d'un autre format ; raison inconnue, plusieurs
    raisons, rien du tout :
    - stderr coupé : stade présumé seulement ;
    - pas de journal : le stade reste lu sur stderr ;
    - pas de stderr : stade atteint `not known`, indice tiré du journal ;
    - journal coupé : comptes gardés, indice seulement ;
  - une erreur précoce suivie d'une progression, puis un arrêt sans ligne « Failed: » :
    stade `unknown`, aucun indice ; une dernière erreur sans progression après elle :
    indice seulement ;
  - liens, liens cassés, FIFO sans écrivain, sockets et dossiers : `not-regular`, ni lus
    ni attendus, laissés tels quels ;
  - `state.json` et `report.json` de types inattendus : mots fixes ;
  - dossier de répétition, dossiers d'un autre profil refusés ;
  - lecture bornée : au-delà, `later stages` ne l'exclut pas.
- **Tests de B1** (`tools/test_b1_extract.py`, `DiagnoseTest`, 2 nouveaux tests) :
  - sorties, `state.json` et `report.json` en lien, lien cassé, FIFO, socket ou dossier :
    `not-regular`, sans attente et sans modification ;
  - JSON en liste, `steps` d'un autre type, pas du JSON, pas de l'UTF-8, trop profond,
    trop grand, vide ; étapes et faits de types inattendus : lignes fixes, jamais de trace
    d'appel ;
  - un dossier d'exécution qui est un lien est refusé.
- **Régression de B1** : ses autres tests de `diagnose` passent sans changement.
- **Avant la correction**, ces tests échouaient :
  - une FIFO bloquait `diagnose` jusqu'au délai de 60 s, pour B1 comme pour B2 ;
  - un JSON trop profond, des `steps` qui ne sont pas une liste ou un nom d'étape en
    liste donnaient une trace d'appel ;
  - une erreur précoce non fatale donnait `stage of the failure manifest`.
- **Contrôle Nix `b2-codegen-selftest`** : après le vrai `codegen`, qui échoue sur les
  modules synthétiques, la commande empaquetée `diagnose` doit donner :
  - `entry-load (stage modules), status NOT_IMPLEMENTED`, sur `one, complete` ;
  - `stage reached at least runtime` ;
  - `stage of the failure modules`, sans stade présumé.

  Elle ne doit montrer ni chemin, ni adresse, ni nom, ni valeur, et ne rien écrire.

## 8. Ce qui suit

- Le diagnostic, transmis après CP-5, dira le stade de l'échec. **Aucune conclusion
  n'est tirée ici.**
- Selon le stade, l'orchestrateur pourra mandater un examen ciblé : la configuration
  consommée pour `manifest` ou `config-image`, le chargement d'un module pour `modules`,
  la mémoire pour `runtime`, l'analyse pour `analysis`. Chacun demandera son propre
  mandat, sans génération nouvelle d'ici là.
- **Résultat sur l'essai réel** (2026-11-29) : stade `analysis`, raison `millicode-config`,
  sur une ligne « Failed: » complète. La recherche qui suit, et la corrélation en lecture
  seule avec la configuration consommée que le diagnostic y ajoute, sont dans
  `J2_B2_MILLICODE.md`.
- **Deuxième essai réel** (2026-11-29, après M-1) : `diagnose` classe aussi les constats
  `guard-written-outside` du postflight et la raison de `codegen-log-refused`, en
  catégories fixes (`J2_B2_RUN2_DIAGNOSIS.md`).
