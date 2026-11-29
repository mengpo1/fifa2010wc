# Étape B2 — le refus `millicode-config` : recherche, localisation, options

> Mandat de l'orchestrateur : [ticket #32, commentaire 7254346243](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7254346243).
> **Recherche ciblée**, sans accès aux données privées ni aux fichiers du jeu :
> - audit des sources épinglées de ReXGlue v0.11.0 et de celles de la base du projet A ;
> - lecture, sans exécution, du dépôt public du projet A, au commit de C-a ;
> - une extension, en lecture seule, du diagnostic de B2, essayée sur synthétique seulement.
>
> **Rien n'est corrigé.** Aucune entrée n'est supprimée, aucune configuration privée n'est
> modifiée, le SDK ne change pas, `run` n'est pas relancé et rien n'est fusionné. Les
> options du §7 sont proposées pour un arbitrage, **aucune n'est appliquée**.
>
> D-007, D-018, D-019, D-020 et D-021 restent en vigueur ; C-a et G-3 sont inchangés ;
> R-01 reste ouvert ; PB-2 n'est pas franchi.
>
> **Suite** (2026-11-29) : la corrélation réelle est établie, et le porteur a choisi
> **M-1** (D-022). Son outil et sa procédure : `docs/J2_B2_M1.md`.
>
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue. Les références
> `fichier:ligne` sans préfixe désignent les sources de ReXGlue v0.11.0 du flake ;
> `bd833a2:` désigne la base du SDK du projet A. Aucune adresse du projet A ne figure ici
> (CP-7) : seulement des comptes.

## 1. Ce que l'on sait de l'échec

Diagnostic du porteur sur `b2-run-20261128T194208Z`, après CP-5, publié par
l'orchestrateur :
- `codegen` sort avec 1 ; stderr complet, 41 lignes ; journal de 11 lignes, dont une
  erreur ;
- une seule ligne « Failed: », complète, reconnue : `millicode-config`, stade `analysis` ;
  aucun stade présumé ;
- 2 fiches de binaire sur 2, mémoire de l'invité réservée ;
- `module-start` 2, `Register` 2, puis `Scan`, `Discover`, `GapFill`, `Merge` et
  `Validate` 1 chacune, `Write` 0 ; ni fin de module, ni résumé ;
- aucun code généré.

## 2. La condition exacte du refus [V, sources]

### 2.1 Ce que ReXGlue appelle millicode

Le compilateur de la XEX sauve et restaure les registres non volatils par des routines
partagées, comme `__savegprlr_14` et `__restgprlr_14`. Une routine est une suite
d'entrées, une par registre, et chaque entrée est un point d'appel.

`DetectMillicodeRuns` (`src/codegen/phase_register.cpp:524-576`) :
- parcourt les sections exécutables, mot par mot ;
- reconnaît six types de suites : sauvegarde et restauration des registres généraux, des
  flottants et des vecteurs (`phase_register.cpp:387-510`) ;
- valide une suite entière : chaque entrée, puis la fin (`blr`, et pour les registres
  généraux `stw`/`lwz r12` et `mtlr`) ;
- pour les registres généraux, ajoute l'entrée de `r13` quand le mot qui précède celle de
  `r14` la porte (`phase_register.cpp:499-505`) ;
- pour les vecteurs, reconnaît aussi la suite étendue de `v64` à `v127` ;
- garde la première suite de chaque classe, au plus huit.

Chaque entrée de registre devient une fonction marquée millicode, d'autorité `kHelper`
(`phase_register.cpp:682-692`).

### 2.2 Le refus

Juste après, pour chaque entrée de `config.functions` (`phase_register.cpp:698-704`) :
- si une fonction millicode est déjà à son adresse, l'analyse s'arrête sur l'erreur
  `function 0x<adresse> is millicode, which no config entry may replace` ;
- c'est une erreur de validation, renvoyée sans être journalisée. Elle ne va que sur
  stderr, dans la ligne « Failed: » (`main.cpp:146-153`) ;
- le journal reçoit seulement `Analysis failed for '<module>'`, au niveau erreur
  (`project_recompiler.cpp:549`).

**Seule la première entrée en cause est signalée.** `config.functions` est une
`std::unordered_map` (`src/codegen/config.h:208`) : l'ordre du parcours n'est ni celui des
adresses, ni celui des fichiers. D'autres entrées peuvent être en cause [I].

Le refus ne vise qu'une **égalité exacte** avec l'adresse d'une entrée de registre. Une
entrée placée ailleurs à l'intérieur d'une suite n'est pas refusée à ce stade.

### 2.3 Les entrées concernées

Seules les entrées de `[functions]` le sont, quels que soient leurs champs : simple début
(*seed*), `size`, `end`, `parent` (morceau de fonction) ou `share_registers`.
- **D'où elles viennent** (`config.cpp:221-263`, `425-486`, `534-600` ;
  `manifest.cpp:53-150`) :
  - la table du binaire dans le manifeste, et ses inclusions, en cascade. Les inclusions
    sont chargées d'abord, en profondeur, puis la table elle-même ; à adresse égale, la
    dernière chargée l'emporte (`config.cpp:465`) ;
  - la couche partagée, au premier niveau du manifeste : ses entrées ne sont fusionnées
    dans un binaire que si leur adresse tombe dans son image, sans écraser les siennes
    (`config.cpp:578-600`).
- **Lecture de la clé** : `std::stoul(clé, 16)` après un `0x` facultatif
  (`config.cpp:27-37`). Une clé sans préfixe, avec des zéros en tête ou au-delà de
  32 bits peut donc désigner la même adresse.
- **Ne sont pas concernées** : les entrées que le chargement refuse déjà. C'est le cas
  d'une clé illisible, d'une valeur qui n'est pas une table, de `size` et `end` ensemble,
  ou d'un `end` qui n'est pas au-delà de l'adresse.
- **Ni les autres tables** : `switch_tables`, `midasm_hook`, `setjmp_address`,
  `longjmp_address`, les cales.

### 2.4 Ce qu'il ne faut pas confondre

- Les « millicode errors » du résumé `Validation failed` sont d'une autre nature. Ce sont
  des appels qui tombent à l'intérieur d'une suite, hors de ses entrées
  (`phase_validate.cpp:84-86`, `130-133`, `197-200`). C'est ce que compte C2.1.
- `--force` (`generate_despite_errors`, `main.cpp:134`) changerait ce refus en
  avertissement (`project_recompiler.cpp:544-550`). B2 ne l'utilise jamais.

## 3. Quel module a échoué [V, sources et compteurs publiés]

- Les modules sont analysés dans l'ordre du manifeste, le point d'entrée d'abord, et tous
  avant toute écriture (`project_recompiler.cpp:212-218`, `531-552`). Le premier échec
  arrête tout.
- L'analyse de chaque module commence par `Register` (`analyze.cpp:31-35`).
- Avec `module-start` 2, `Register` 2 et `Validate` 1 : le point d'entrée a passé toutes
  ses phases, et **le refus vient du `Register` du second module, le module 1 du
  manifeste**.
- **Conséquence** : aucune entrée consommée pour le point d'entrée n'est à une entrée
  millicode de celui-ci.

Le diagnostic étendu (§5) le confirme par la ligne du journal, sans afficher le nom.

## 4. Lien avec C-a et la version du SDK du projet A

### 4.1 Faits [V]

- **Base du SDK du projet A.** Le projet A épingle ReXGlue `bd833a2`, du 2026-10-01
  (`patches/rexglue-sdk/README.md`, `tools/setup_sdk.ps1`). Ses huit correctifs du SDK
  ne touchent ni ces routines ni l'autorité des fonctions.
- **Détection à `bd833a2`.** `detectSaveRestoreHelpers` (`bd833a2:phase_register.cpp:356-416`)
  reconnaît le premier mot de l'entrée de `r14` de chaque type. Les entrées de `r14` à
  `r31`, et de `v64` à `v127`, deviennent des fonctions d'autorité `HELPER`
  (`bd833a2:phase_register.cpp:511-546`). Il n'y a pas d'entrée pour `r13`.
- **Une entrée de configuration à la même adresse** :
  - à `bd833a2`, elle était ajoutée ensuite avec l'autorité `CONFIG`
    (`bd833a2:phase_register.cpp:548-560`). Elle est plus forte (5 contre 3 :
    `bd833a2:include/rex/codegen/function_types.h:71-79`) et elle **remplaçait la routine
    sans un mot** (`bd833a2:function_graph.cpp:736-760`) ;
  - à v0.11.0, la même entrée est **refusée**.
- **La configuration C-a** (comptes seulement, dépôt public au commit `498d18a`) : toutes
  ses entrées `[functions]` sont de simples débuts, `name = "sub_<leur adresse>"`, sans
  autre champ.

  | Fichier | Binaire | Entrées | Dont après le repère `# --- autofix ---` |
  |---|---|---|---|
  | `config/codegen_options.toml` | les deux | 0 | — |
  | `config/default.toml` | point d'entrée | 1 | 1 |
  | `config/default_pointers.toml` | point d'entrée | 659 | 0 |
  | `config/fifadllzf.toml` | module 1 | 13 | 13 |
  | `config/fifadllzf_pointers.toml` | module 1 | 17 024 | 0 |

- **Leur origine** (scripts publics du projet A, lus, jamais exécutés) :
  - `tools/autofix_codegen.py` relance `codegen` et ajoute, sous le repère, un début pour
    chaque cible de branchement « target not in any function » ;
  - `tools/find_code_pointers.py` produit les listes de pointeurs : des mots de données et
    des paires `lis`/`addi` qui pointent dans du code hors de `.pdata`, précédé d'une fin
    de fonction.
- **Le projet A n'a pas bougé** depuis `498d18a` (`git ls-remote`, 2026-11-29) : aucune
  version de sa configuration ne vise v0.11.0.
- **G-3 n'y est pour rien** : il ne retire que la ligne `function_table_base` de
  `default.toml`, et laisse `[functions]` intact.

### 4.2 Hypothèses [H], non tranchées ici

La configuration de C-a a été produite pour un SDK qui acceptait ces entrées. Ce n'est
pas une incompatibilité de C-a en soi, mais un changement de règle entre `bd833a2` et
v0.11.0. Deux mécanismes donnent la même erreur :
- **H1** : un début ajouté par l'autofix à l'entrée de `r13`, que `bd833a2` ne connaissait
  pas, et que v0.11.0 reconnaît désormais ;
- **H2** : un début, autofix ou pointeur, à une entrée de `r14` à `r31`, accepté en silence
  par `bd833a2`.

Les trancher demande le binaire. Le diagnostic étendu dit seulement la provenance de
l'entrée signalée : section autofix, liste de pointeurs, autre fichier ou couche partagée.

## 5. L'extension du diagnostic

Pour un échec `millicode-config`, `diagnose --run-folder b2-run-…` ajoute une
**corrélation** avec la configuration consommée. Pour toute autre raison, elle dit
seulement `not applicable`.

### 5.1 Ce qu'elle lit, et comment

- Dans le dossier de l'essai, déjà lus par le diagnostic :
  - l'adresse de la ligne « Failed: », gardée en mémoire et jamais affichée ;
  - le nom du module de la ligne `Analysis failed for` du journal, jamais affiché.
- Dans `project/`, en lecture seule :
  - le manifeste ;
  - ses inclusions, en cascade, dans l'ordre de ReXGlue.
- Tout passe par `ReadOnlyTree`, ajouté au moteur :
  - chaque dossier du chemin est ouvert depuis son parent, sans suivre de lien ;
  - seul un fichier ordinaire est lu, sans attente, 64 Mio au plus ;
  - une inclusion hors de `project/config/`, absolue, en lien, spéciale, absente,
    circulaire ou trop profonde n'est pas lue ; elle est comptée par catégorie.
- L'original de G-3 n'est lu par aucune inclusion, donc pas lu.
- **Les mêmes octets que l'essai** (revue [7255116476](https://github.com/mengpo1/fifa2010wc/pull/37#issuecomment-7255116476), point 2) :
  - l'inventaire de `project/config/` porte sur le dossier **ouvert depuis le même
    `ReadOnlyTree`** que les lectures, sans lien (`open_folder`, puis `survey_tree` sur
    ce descripteur) ;
  - il est pris **avant et après** les lectures ;
  - chaque fichier de configuration lu doit être l'entrée de cet inventaire, par son
    périphérique, son inode, sa taille, sa date de modification et l'empreinte des
    octets mêmes qui sont analysés ;
  - l'empreinte du manifeste est celle des octets analysés ;
  - les deux doivent être celles que l'essai a gardées dans `state.json`.

  Le résultat est `unchanged (manifest, inventory and files read)`,
  `changed since the run`, `changed while read`, ou `not known` avec sa raison. Une
  substitution entre l'inventaire et une lecture se voit donc. Les empreintes ne sont
  jamais affichées.
- `hash_module`, que l'inventaire utilise, ouvre désormais avec `O_NONBLOCK` et
  `O_NOCTTY`. Une entrée remplacée par une FIFO entre son relevé et sa lecture n'est
  donc plus attendue, et le contrôle d'identité la refuse. Sur un fichier ordinaire, rien
  ne change, pour `prepare` et `run` comme pour `diagnose`.

### 5.2 Ce qu'elle dit

| Ligne | Contenu |
|---|---|
| `address of the reason` | `read` ou `not read` ; `aligned` ou non ; la ligne « Failed: » d'origine si elle n'est pas complète |
| `configuration since run` | `unchanged (manifest, inventory and files read)`, `changed since the run`, `changed while read`, ou `not known` avec sa raison |
| `failing binary` | `entrypoint` ou `module N`, et sa base : la ligne du journal et les compteurs de phases qui concordent, l'une ou l'autre seule (les compteurs seuls : présumé), ou `not known` |
| `includes not read` | Seulement s'il y en a : comptes par catégorie |
| `<binaire> entries` | Par binaire : entrées consommées, par provenance (`binary table`, `include k`, `include k.j`…) ; après un repère autofix ; nommées `sub_<its address>` ; avec `size`, `end` ou `parent` ; clés non canoniques ; clés refusées |
| `shared entries` | Entrées de la couche partagée, fusionnées seulement dans l'image d'un module |
| `at the address` | Entrées à l'adresse de la raison, par binaire et dans la couche partagée |
| `entry N` | Pour chacune : binaire, provenance et profondeur, champs présents, nombre d'autres clés, forme du nom (`no name`, `a name of the form sub_<its address>`, `another name`), place par rapport au repère autofix, clé canonique ou non |
| `correlation with run` | `established`, ou `not established:` suivi des conditions qui manquent (ci-dessous) |
| `correlation` | Établie : une entrée, plusieurs (la dernière chargée est en vigueur), aucune ; la couche partagée n'écrase pas l'entrée du module. Non établie : seulement ce que les fichiers lus maintenant contiennent à l'adresse, « no conclusion on which entry the run consumed or which one was in effect ». Toujours suivi de « other entries at millicode addresses, if any, are not known » |

**Quand la corrélation est établie** (revue 7255116476, point 1). Il faut toutes ces
conditions :
- toutes les inclusions ont été lues ;
- la configuration est `unchanged` : les octets analysés sont ceux de l'essai ;
- la ligne « Failed: » est une seule ligne complète ;
- le binaire en cause est donné par la ligne du journal **et** par les compteurs de
  phases, qui concordent ;
- l'adresse n'est pas seulement dans la couche partagée, dont la fusion dépend de l'image.

Sinon, aucune conclusion d'unicité ni de priorité n'est donnée : seulement ce que
contiennent les fichiers lus maintenant.

**Jamais** : l'adresse, une clé, un nom de fonction, un chemin, une valeur ou une
empreinte. La provenance est une position dans les `includes`. On la rapporte au
manifeste public du projet A : pour le module 1, `include 2` est
`config/fifadllzf.toml` et `include 3` `config/fifadllzf_pointers.toml`.

### 5.3 Ses limites

- **Une seule entrée est signalée par essai** (§2.2). La corrélation porte sur celle-là ;
  les autres, s'il y en a, restent inconnues [I].
- Elle ne sait pas **à quelle routine ni à quel registre** l'adresse correspond : il
  faudrait le binaire (§4.2).
- Elle reproduit le chargement de ReXGlue d'après ses sources. Un écart de lecture des
  fichiers TOML entre `tomllib` et `toml++` n'est pas exclu [I] ; il se verrait par une
  corrélation `no consumed entry`.
- Si la configuration a changé depuis l'essai, ou n'est pas montrée identique, la
  corrélation n'est pas établie : elle ne dit que ce que les fichiers lus maintenant
  contiennent.
- L'identité porte sur `project/config/`, ouvert depuis le même descripteur que les
  lectures. Le dossier du projet lui-même est ouvert par son chemin, sans lien sur son
  dernier composant ; ses parents sont ceux que `prepare` contrôle (`private-tree`).
- La couche partagée est rapportée à part : la fusion dépend de l'image du module, non
  lue.

## 6. Procédure pour le porteur

Sur sa machine, depuis `main` une fois cette PR fusionnée, sans `sudo`, sans génération,
sans rien modifier :

1. Construire l'outil :

   ```bash
   B="$(nix build --no-link --print-out-paths .#b2-codegen)/bin/fifa2010wc-b2-codegen"
   ```

2. Relancer le diagnostic sur le même dossier :

   ```bash
   "$B" --repo "$PWD" diagnose --run-folder b2-run-20261128T194208Z
   ```

   Il lit le dossier de l'essai, le manifeste et les configurations qu'il inclut. Il
   n'écrit rien, ne lance rien et ne supprime rien.
3. Relire la sortie (CP-5), puis la transmettre : noms fixes, positions et nombres
   seulement.
4. Ne rien corriger : le choix d'une option (§7) demande un arbitrage, puis un mandat.

## 7. Options de résolution, pour arbitrage

**Aucune n'est appliquée.** Toute option qui modifie la copie privée, le SDK ou la
procédure demande un arbitrage, puis un nouveau mandat d'exécution de B2.

**Arbitrage** (2026-11-29, D-022) : **M-1 retenue**, pour la seule entrée que la
corrélation réelle désigne. Les autres options ne sont pas appliquées. Mise en œuvre :
`docs/J2_B2_M1.md`.

| Option | Ce qui serait fait | C-a | G-3 | C2.1 | Préalable |
|---|---|---|---|---|---|
| **M-0** | Rien de plus avant le résultat du diagnostic étendu (§6) | Inchangé | Inchangé | — | Aucun ; recommandé en premier |
| **M-1** | Dans la copie de test, retirer la seule entrée signalée, comme G-3 : original gardé, retrait d'une ligne vérifié octet pour octet | Deuxième dérogation documentée | Inchangé, mais le mécanisme de vérification s'étend à une liste de clés | Mesuré sur C-a moins *k* entrées | Corrélation `one consumed entry` ; un essai par entrée en cause, car une seule est signalée à la fois |
| **M-2** | Retirer une catégorie entière si la provenance la désigne : par exemple les 13 débuts autofix du module 1 | Dérogation plus large, mais en un seul essai pour cette catégorie | Inchangé | Des appels non résolus peuvent réapparaître : ils seraient mesurés, ce qui est informatif | Corrélation dans cette catégorie |
| **M-3** | Relever d'un coup toutes les entrées en cause, avec un outil local en lecture seule. Il comparerait les clés consommées aux entrées millicode du module | Inchangé tant que rien n'est retiré | Inchangé | Inchangé | Les adresses des entrées millicode. Deux sources possibles, chacune soumise à arbitrage : (a) le journal `debug` de ReXGlue (« Found … at … »), écart à L-a et nouvelle génération ; (b) un correctif du SDK qui les liste sans générer |
| **M-4** | Correctif du SDK, selon D-011 : ignorer, avec un avertissement, un simple début (sans `size`, `end` ni `parent`) posé sur une entrée millicode | Intact | Intact | Mesuré avec un SDK corrigé, écart à l'amont, à revoir ; proposition possible à l'amont | Nouveau correctif numéroté, revue, puis contrôle `sdk-patches` |
| **C-d** | Option déjà décrite (`J2_B2_COMPATIBILITY.md` §11.1) : sans les listes de pointeurs | Réduit | Inchangé | Ne dit plus rien des pointeurs du projet A ; utile seulement si l'entrée vient d'une liste de pointeurs | Arbitrage de C |
| *Écartée* | `--force` | — | — | Perd son sens : la validation est masquée ; B2 l'interdit | — |
| *Écartée* | Revenir à `bd833a2` | — | — | — | Contraire à D-011 et au mandat (pas de changement de SDK) |
| *Écartée* | Régénérer la configuration avec les outils du projet A | — | — | — | Demande `xeximage.py`, outil de déchiffrement, exclu |
| *Sans objet* | C-c, un commit plus récent du projet A | — | — | — | Il n'en existe pas (§4.1) |

Pour M-1 et M-2, un mécanisme sur le modèle de G-3 resterait vérifiable :
- l'original est conservé ;
- la copie est égale à l'original moins des lignes entières, de clés données, au premier
  niveau de `[functions]` ;
- `stage-config` et chaque `prepare` le contrôlent.

Sa forme est à arbitrer avant toute écriture.

## 8. Le défaut C2.1 et stderr

Il est analysé à part, dans `docs/J2_B2_C21_STDERR.md`. C'est une proposition seulement :
`run` n'est pas modifié ici.

## 9. Faits, indices, inconnues

| | Énoncé |
|---|---|
| **Fait** [V] | La condition du refus, les entrées concernées et le fait qu'une seule soit signalée (§2) |
| **Fait** [V] | Le refus vient du module 1, en `Register` (§3) |
| **Fait** [V] | `bd833a2` acceptait en silence une entrée de configuration à l'adresse d'une routine ; v0.11.0 la refuse, et connaît en plus l'entrée de `r13` (§4.1) |
| **Fait** [V] | La configuration de C-a ne contient que de simples débuts : 14 de l'autofix, 17 683 de pointeurs (§4.1) |
| **Indice** [H] | H1 (autofix, `r13`) ou H2 (un début sur `r14` à `r31`) (§4.2) |
| **Inconnue** [I] | L'adresse, la routine, le registre, l'entrée exacte, leur nombre |
| **Inconnue** [I] | La cause précise de chaque entrée en cause dans la production de C-a |

## 10. Essais sans données du jeu

- **Tests de B2** (`tools/test_b2_codegen.py`, `LocateTest`, 8 tests), sur des sorties aux
  formats des sources et des configurations synthétiques, aux adresses inventées :
  - l'entrée signalée est trouvée, sa provenance et son état donnés ;
  - plusieurs couches à la même adresse : inclusion imbriquée, section autofix, liste de
    pointeurs, autre binaire, couche partagée ; l'entrée en vigueur ;
  - clés lues comme `std::stoul` (sans préfixe, zéros en tête, au-delà de 32 bits) ;
    entrées refusées au chargement, non comptées ;
  - protections : liens, lien sur le chemin, FIFO sans écrivain, dossier, chemin hors de
    `config/`, absolu, absent ; manifeste en FIFO ; dossier du projet en lien. Rien n'est
    lu, ni attendu, ni modifié ;
  - configuration changée depuis l'essai, journal absent, ligne coupée, aucune entrée à
    l'adresse, empreintes absentes ;
  - aucune conclusion sans corrélation établie : inclusion non lue, ligne coupée avec le
    journal seul, journal et compteurs en désaccord, entrée seulement dans la couche
    partagée ;
  - l'identité des octets : la même empreinte, un manifeste changé, un arbre changé, un
    changement pendant la lecture, un autre inode, d'autres octets, un fichier hors de
    l'inventaire, une entrée spéciale, un dossier illisible, un manifeste non lu ; et de
    bout en bout, le même contenu sous un autre inode ;
  - les autres raisons ne sont pas corrélées.

  Chaque appel est borné par un délai. Aucune adresse, clé, nom de fichier ou de fonction,
  aucun chemin, aucune valeur ni empreinte n'apparaît, et rien n'est écrit.
- **Tests du moteur** (`tools/test_b1_extract.py`, `ReadOnlyTreeTest`, 3 tests) :
  - lecture composant par composant, sans lien ; refus de `..`, des chemins absolus et
    vides ;
  - un dossier ouvert depuis l'arbre, sans lien, donne le même inventaire que son
    chemin ; l'identité d'une lecture est celle que l'inventaire liste ;
  - FIFO non attendue, y compris par `hash_module`.
- **Contrôle Nix `b2-codegen-selftest`** : sur la sortie du vrai `codegen`, qui échoue
  au stade `modules`, la corrélation doit dire `not applicable`. Le vrai `codegen` ne
  peut pas atteindre `Register` sans un vrai binaire. Le format de la raison vient donc
  des sources (`phase_register.cpp:702`, `project_recompiler.cpp:549`).
