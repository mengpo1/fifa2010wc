# Rapport de la démarche D-025 — initialisation du jeu franchie, rendu atteint

> Démarche expérimentale accélérée D-025, exécutée par Remote Control sur la machine du
> porteur du 2026-11-30 au 2026-12-02, sur la branche `claude/j2-b5-host`.
> Ce rapport ne reprend que des nombres, des adresses, des noms de fonctions et des statuts :
> aucun corps de code généré, aucune ressource du jeu, aucun chemin du dossier privé
> (D-007, D-025, CP-5).
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue.

## 1. Résultat en une ligne

L'exécutable natif existe, démarre, charge les deux modules du jeu, **exécute l'intégralité de
l'initialisation du second module** — ses 5595 constructeurs, un par un, mesurés [V] —, ouvre
ses archives de données réelles, programme ses registres audio, crée son fil de rendu et
**présente des trames Vulkan** [V]. Il meurt ensuite au bout de 1,3 s sur une lecture à travers
un pointeur nul, dans ce fil de rendu, au même endroit à trois essais sur trois [V].
**L'initialisation du jeu est franchie ; le premier affichage significatif ne l'est pas
encore** : §11.

## 2. Ce qui a été exécuté, dans l'ordre

| Lot | Opération | Résultat |
|---|---|---|
| 2 | Première compilation réelle de l'hôte sur les 718 fichiers du deuxième essai | 359 objets sur 361 ; 10 erreurs, toutes `use of undeclared label` [V] |
| 3 | Overlay autofix depuis `codegen.log` du run 2 | 1010 amorces ; aucune des 10 erreurs n'est couverte [V] |
| 3 | Overlay depuis les diagnostics de compilation et les erreurs d'analyse | bornes, amorces, invariant de non-recouvrement |
| 2 | Correctifs SDK 0002 et 0003 | compilation **sans erreur** [V] |
| J3 | Premier démarrage | Vulkan, fenêtre, mémoire invitée, code invité exécuté [V] |
| J3 | Dérogation G-4 (D-026) | les deux modules chargent [V] |
| J3 | Correctif SDK 0004 | la boucle du démarrage disparaît ; messages du constructeur 632 → 269 [V] |
| J3 | Overlay retiré, correctif 0005 (diagnostic) | le jeu charge ses actifs et s'arrête sur une section critique à zéro [V] |

## 3. Génération retenue

La génération qui a d'abord fait compiler l'hôte, `b2-run-20261201T130305Z`, sortait 0 avec
718 fichiers, une validation sans erreur (`unresolved_calls 0`, `millicode_errors 0`,
`config_errors 0`) et **632** messages du constructeur contre 1801 au deuxième essai [V].

Les générations suivantes ont suivi les correctifs du SDK et le retrait de l'overlay : 269
messages avec l'overlay et le correctif 0004, 427 sans overlay [V]. C2.1 n'est tenue dans
aucune, ce que D-025 n'exige plus pour compiler.

Les sorties de chaque génération sont conservées à côté de la courante
(9 dossiers, 3,3 Gio au total, 1,3 Tio libres) [V] ; rien n'a été supprimé.

## 4. Compilation et binaires

- Hôte compilé sans erreur ni avertissement bloquant, `clang` 20.1.8, C++23, `-march=x86-64-v2`.
- Produits : l'exécutable `wc2010` (4,9 Mio) et la bibliothèque du module
  `libwc2010_fifadllzf.so` (95 Mio) [V].
- Dépendances dynamiques : 13 pour chacun, **aucune manquante**, aucune hors du magasin Nix
  ou du dossier de construction [V]. Le contrôle `tools/check_elf_deps.sh` refuse ce cas de
  figure, car il vise les binaires du SDK, dont les dépendances sont toutes dans le magasin :
  la vérification a été refaite à la main sur le même critère.

## 5. Les correctifs du SDK

Tous dans le mécanisme établi (`patches/rexglue-sdk/`, D-011, A2), avec leur besoin et
leur provenance en en-tête, leurs tests exécutés en `checkPhase`, et sans toucher un fichier
XEX ou cryptographique (O3, D-015 ; contrôle `sdk-patches`). `nix build .#rexglue-sdk` :
**2243 tests sur 2243** [V]. Les deux premiers font compiler, les deux suivants font
démarrer ; le détail de 0004 et 0005 est au §8.

- **0002** : les branchements de compteur (`bdz`, `bdnz` et leurs formes) ne classaient pas
  leur cible, contrairement à tous les autres chemins du constructeur.
- **0003** : `ClassifyTarget` résout la fonction d'un branchement par les plages des nœuds,
  qui se recouvrent ; le corps écrit n'est pas toujours celui de cette fonction, et un
  « label interne » désignait alors un label qu'aucun bloc du corps écrit ne porte.
  `ClassifyForEmission` ne garde ce classement que si un bloc de la fonction écrite contient
  la cible. **C'est ce correctif qui a supprimé toute la classe d'erreurs** [V].
  Ses trois tests figent le comportement mais **ne reproduisent pas** le recouvrement que
  montre le module du jeu : le harnais synthétique ne le produit pas. La preuve est la
  compilation de l'hôte.

## 6. La dérogation G-4 (D-026)

Mesuré au premier démarrage, journal au niveau *debug* : table de répartition de
`default.xex` `0x821F0000-0x82430CF8`, image de `fifadllzf.xex` `0x82300000-0x83B50000` —
recouvrement, et le chargement du module s'arrêtait sur `XEX image range … is in use`, suivi
de l'erreur de disque du jeu (`XamShowDirtyDiscErrorUI`).

Les deux tailles de code que l'étape 2 de `J2_A3_FUNCTION_TABLE.md` §7 attendait sont
relevées : `c_def = 0x11067C`, `c_dll = 0x1288DD4` [V]. Valeur retenue : **`0x86C10000`**,
celle du §7, valable quelles que soient ces tailles. Après application [V] :

- table de `default.xex` : `0x86C10000-0x86E50CF8` ;
- table de `fifadllzf.xex` : `0x83B50000-0x86081BA8` ;
- plus aucun recouvrement, et le module enregistre ses 99 681 fonctions.

La valeur héritée du projet A (`0x86100000`) n'est pas reprise, conformément au §7, bien que
le calcul montre qu'elle tiendrait aussi.

## 7. Ce que le jeu fait maintenant, et où il s'arrête

Après les correctifs 0003 et 0004, l'hôte compile **sans overlay** : les 1144 amorces que
l'autofix avait posées ne sont plus nécessaires, et sans elles le plantage intermittent du
démarrage disparaît (3 exécutions sur 3 propres contre 3 sur 3 en échec). L'overlay est donc
retiré du manifeste (fichiers conservés, `drop` réversible) [V].

Le jeu, lui, va bien plus loin [V] :

- il charge ses deux modules, puis **4 Mo** de données depuis ses archives ;
- il sonde ses fichiers de configuration (`d:\user.ini`, `d:\rna.ini`, …), absents, ce qui
  ne l'arrête pas ;
- il démarre **17 fils invités**, dont `Job Manager - Job Thread` (×4), `AssetStream::Load`,
  `AssetStream::Unpack`, `AssetStream::Translate` et `Filesystem` (×3).

Puis il s'immobilise, sans consommer de processeur. Le correctif 0005 (diagnostic) rend la
scène lisible :

| Sous-système | État mesuré |
|---|---|
| Fil principal ↔ `Filesystem` | **vivant** : 21 allers-retours de sémaphores, 5 lectures |
| `Job Manager` (4 fils) | **mort** : chacun attend un sémaphore jamais libéré ; scrutin par seconde |
| `AssetStream` (3 fils) | **en attente** d'un travail qui n'arrive pas |
| Fil principal | bloqué dans `RtlEnterCriticalSection` sur `0x839b0838` |

**La cause immédiate est chiffrée** : cette section est entrée avec `owner=0`, `recursion=0`
et surtout **`lock=0`**, alors que « libre » s'écrit `-1` dans ReXGlue. Elle est donc marquée
prise sans propriétaire : l'acquisition attend un événement que personne ne signalera. Or
cette adresse n'apparaît dans **aucune** initialisation de section du journal, par l'une ou
l'autre des deux fonctions du noyau, alors que le module en initialise bien d'autres dans la
même zone (un tableau régulier, de `0x839b04d0` à `0x839b063c`, pas de 0x1C) [V].

Une seconde forme du même défaut apparaît par intermittence : au lieu de s'immobiliser, le
fil 6 lit l'adresse invitée `0x4` dans `sub_8215BF50` du module d'entrée, c'est-à-dire
déréférence un pointeur nul. Les deux symptômes s'excluent dans une même exécution [V].

**Lecture** : une initialisation du jeu ne s'exécute pas, laissant derrière elle une section
critique à zéro et un pointeur nul. Les fonctions de la chaîne de plantage ne sont nommées
par aucune configuration du projet A : ce sont des fonctions découvertes.

### Ce que la suite du diagnostic a établi

- **Le blocage est déterministe** : `sub_8267BD20`, l'utilitaire d'entrée en section, est
  appelé **287 fois** à chaque exécution, et la 287ᵉ porte sur la section non initialisée [V].
  Seul le plantage, lui, est intermittent.
- **Le correctif 0004 est exonéré** : sans lui, le titre s'arrête aussitôt sur
  `Unresolved branch from 0x82682404 to 0x82682180`, trois fois sur trois [V]. C'est lui qui
  porte le jeu jusqu'au chargement des actifs.
- **L'ordonnancement est hors de cause** : ReXGlue ignore par défaut les priorités et les
  affinités des fils invités (`runtime.ignore_thread_priorities`, `…_affinities`), que le jeu
  pose 14 et 26 fois ; les honorer ne change ni les compteurs ni le blocage [V].
- **La zone de données est vierge** : lue tous les quatre octets sur 0x839b0400-0x839b0a00,
  elle donne 14 mots à `-1` — les 14 sections d'un tableau qu'une boucle initialise depuis
  `sub_828435F8` — et 347 à `0`, dont la nôtre [V].
- **Le chemin d'initialisation ne tourne jamais** : des six fonctions du module qui portent
  cette adresse en immédiat, `sub_8284A808` tourne une fois et `sub_826ED660` 52 fois, tandis
  que `sub_8284A890`, `sub_8284A950`, `sub_8388F780` et `sub_838D4468` ne tournent pas du
  tout ; le seul appelant de `sub_8284A890` est `sub_8284AB60`, qui ne tourne pas non plus [V].

Le jeu utilise donc ce sous-système sans l'avoir initialisé, de façon reproductible. Ce qui
aurait dû déclencher cette initialisation reste **[I]** : l'établir demande de lire le code
généré ou le code invité, que D-025 interdit à l'assistant. Le point d'entrée le plus court
pour le porteur : ce que fait `sub_8284A808` autour de `+0x19b`, où elle prend la section.

## 8. Outils ajoutés

`tools/b2_autofix.py` (24 tests) : trois sources d'amorces (messages du constructeur,
diagnostics de compilation, erreurs d'analyse), `bound` (fin exclusive sur la fonction qui
porte le branchement, trouvée par le marqueur du code généré ; seule son adresse sort de
l'outil), `normalize` (aucune borne n'enjambe un début configuré), `pin` et `forget` (ajouter
ou retirer une amorce nommément). Chaque écriture est comptée, réversible, et la sortie ne
tient que des nombres et des mots fixes.

`tools/private_project.py` (41 tests) : G-4, ses contrôles et `table-base --set | --restore`.

`app/src/wc2010_boot_probe.cpp` (option `WC2010_BOOT_PROBE`, jamais dans une construction
normale) : des crochets qui comptent, sans journaliser dans le fil invité, et qui rendent
compte à la fin du processus. C'est ainsi qu'a été établi que la boucle du démarrage tournait
2 milliards de fois avec une seule signature d'arguments.

**Correctifs du SDK 0004 et 0005** (en plus de 0002 et 0003) :

- **0004** : une seconde entrée dans un même corps garde les blocs qu'elle atteint sous
  elle. C'est le correctif qui a supprimé la boucle du démarrage ; ses tests reproduisent le
  cas et échouaient avant le changement. Messages du constructeur : 632 → 269.
- **0005**, diagnostic seul : les entrées et sorties de section critique (avec le compteur de
  verrou), les attentes d'objet, les signalements d'événement et de sémaphore, et
  l'initialisation avec compte de rotation. Niveau trace : une exécution normale n'écrit rien
  et aucun comportement ne change.

## 9. Ce que le harnais a relevé, et ce que cela vaut

- **`guard-written-outside`** : à chaque étape, des écritures hors du dossier privé, **toutes**
  du navigateur du porteur (`~/.cache/chromium`, `~/.config/chromium`) et du harnais de
  l'assistant (`~/.claude`) [V] ; aucune du codegen, aucune dans le dépôt, aucune liée au
  dossier privé. Le contrôle, pensé pour une machine au repos, se déclenche sur une session
  de bureau active : une répétition a dû être relancée jusqu'à tomber dans une fenêtre calme.
- **`guard-shm`** : un objet de mémoire invitée de 4,8 Gio laissé dans `/dev/shm` par un
  processus **tué par l'assistant** pendant un échantillonnage [V]. Constat juste : les sondes
  arrêtent désormais le jeu proprement et nettoient. Rien ne subsiste.
- **31 à 37 « contrôles incomplets »** par postflight : des dossiers du *home* sur un autre
  système de fichiers, non parcourus.
- `.claude/settings.local.json` a été ajouté au `.gitignore` du dépôt : le garde lit le dépôt
  sans le fichier d'exclusion global du porteur, et voyait ce fichier apparaître pendant une
  étape.

## 10. État laissé

- Dossier privé : overlay **nommé par le manifeste**, 5237 entrées (1153 des amorces de lot 3
  et 4084 de la moisson de J3), G-4 appliquée, G-5 posée dans
  `config/codegen_options.toml`, dernière sortie en place, binaires construits sans sonde,
  aucun objet dans `/dev/shm`, aucun processus du jeu.
- Dépôt : arbre propre, **aucune fusion sur `main`**.
- Réversible : `b2_autofix.py drop` (overlay), `private_project.py table-base --restore`
  (G-4), les trois lignes de `codegen_options.toml` remises à `true` (G-5), retrait des lignes
  de `nix/rexglue-sdk.nix` (correctifs SDK).

## 11. Extension J3 — la cause racine de l'initialisation manquante, et ce qu'elle a ouvert

### 11.1 Ce que l'analyse du code généré a établi [V]

La nouvelle autorisation (analyse locale du code généré et des instructions invitées) a permis
de remonter la chaîne complète. Les instructions PowerPC d'origine figurent en commentaire du
code engendré, ce qui rend la comparaison directe.

- La section critique sur laquelle le jeu s'immobilisait, `0x839B0838`, est le champ `+0x40`
  d'un objet global du module à `0x839B07F8`. Cinq fonctions forment cette adresse : trois la
  prennent, deux la relâchent, **aucune ne l'initialise**.
- `sub_8267BD20(section, &délai)` est le preneur de verrou du jeu : il lit le délai pointé, et
  `-1` y signifie attente infinie. Il renvoie la profondeur du verrou, à `cs+0x20` : `== 1`
  veut dire « premier détenteur », ce que `sub_8284A808` compare — la forme d'un garde
  « le premier appelant fait l'initialisation ».
- `sub_8388F780` **est** l'initialiseur de cette section (il l'appelle avec `sub_8267CC60`).
  Il n'a aucun appelant direct : c'est l'entrée **151** de la liste des constructeurs du
  module, que `_initterm` parcourt de `0x838E0010` à `0x838E5B28` (5830 entrées, dont 5595 de
  code), compteur en `r31` et borne en `r30`.
- Sondage de douze entrées : les n° 1 à 100 tournent, les n° 150 et au-delà jamais. Sondage
  des quarante-neuf intermédiaires avec leurs registres : le **n° 142**, `sub_8388F450`, rend
  `r30` et `r31` abîmés, donc le curseur passe la borne et **`_initterm` sort**. Les 5453
  constructeurs suivants ne tournent pas, dont celui qui initialise la section. Un compteur de
  verrou à zéro se lit « pris, par personne » : le jeu attendait un propriétaire qui
  n'existait pas.
- Cause dans ReXGlue : une amorce de la moisson de pointeurs (notre configuration, héritée du
  projet A) nomme une fonction à l'adresse de l'**épilogue** de `sub_8388F450` — celui qui
  restaure `r30` et `r31`. Arrivé au bout de ses bornes, le générateur demandait
  `EmitFunctionCall(block_end)`, un émetteur qui résout non pas l'adresse donnée mais l'arête
  d'appel enregistrée **à** cette adresse ; la première instruction de l'épilogue étant un
  appel, le corps écrit finissait par appeler cet appelé, épilogue sauté. **475 corps** du
  module finissaient ainsi, **318** sur un épilogue qui restaure un registre non volatil.

### 11.2 Les correctifs, et ce qu'ils ont débloqué

| Correctif | Objet | Mesure après |
|---|---|---|
| **0007** | un corps qui court au-delà de ses bornes **entre** dans la fonction qui commence là | les constructeurs passent de 142 à **2174** |
| **G-5** (D-027) | `ctr`, `xer`, `cr` quittent les variables locales : une chute traverse une frontière de fonction, et ce qu'une locale garde ne la traverse pas | les **5595** constructeurs tournent ; `DllMain` rend `TRUE` |
| **0008** | un branchement conditionnel vers une fonction connue **y entre**, par un saut en queue, au lieu d'écrire un appel fatal faute d'arête enregistrée | sites fatals du module : **215 → 1** ; messages du constructeur 269 → 26 |
| amorces | 4083 pointeurs de code de l'image, moissonnés dans le module chargé, qui désignent le milieu d'une fonction (86 574 valeurs distinctes relevées, dont 82 491 déjà des fonctions : la moisson est fiable à 96 %) | l'appel invalide à `0x82A30110` disparaît ; le jeu atteint son fil de rendu |
| **0004** révisé | un appel n'est pas un branchement : la cible d'un appel sous l'entrée déclarée reste une autre fonction, quoi qu'un branchement ait fait descendre le début du corps | la frontière « appel non résolu » disparaît |
| **0010** | un branchement d'un corps vers **sa propre base** est un saut interne, quelle que soit la fonction que la recherche par adresse désigne | sites fatals : **50 → 2** ; messages du constructeur : 52 → **4** |
| amorces, 2e passe | les 33 amorces que codegen refusait (des îlots de données, générées en souches vides) retirées ; 141 cibles réellement signalées ajoutées | diagnostics d'entrée **479 185 → 25** ; souches vides **33 → 0** |
| **0009** | diagnostic : le rapport de plantage dit l'état invité du fil (`r1`, `lr`, dernière cible indirecte) | les plantages suivants sont lisibles |

`nix build .#rexglue-sdk` passe toute la suite à chaque étape, les nouveaux cas compris.

### 11.3 Deux pièges de méthode, relevés en route [V]

Le fil `RenderThread` lit à travers un pointeur nul, champ `+0x170`, dans `sub_836601A8`
(chaîne `sub_8365FC78 → sub_82F70A78 → sub_82F6DEA8 → sub_82F6A908 → sub_82F6A880 →
sub_82F6A820 → sub_82F6A5D8 → sub_836601A8`). Déterministe : 3 essais sur 3, `r1` sain.

Deux pièges de méthode, corrigés et notés pour la suite :

- **les offsets du rapport de plantage sont décalés de `0x1000`** par rapport aux adresses
  virtuelles des symboles (le rapport soustrait la base du fichier, le segment exécutable de
  cette bibliothèque est `0x1000` plus loin). Deux séries de sentinelles posées d'après la
  mauvaise correspondance n'ont rien déclenché ;
- **un hook ne voit pas un appel que le compilateur hôte a inliné**. Les sondes qui comptent
  des entrées atteintes indirectement (la liste des constructeurs) sont fiables ; celles posées
  sur un appel direct du même voisinage peuvent rester muettes.

### 11.4 Le pointeur nul du fil de rendu, remonté niveau par niveau [V]

L'arbitrage J3-05 demandait la provenance réelle, le cycle de vie et l'état du pointeur. La
chaîne est désormais établie par mesure, du haut vers le bas :

1. **l'instruction fautive** : `tools/symbolize_crash.py` la nomme et la désassemble —
   `lwz rA,5312(r31)` puis `lwz rB,368(rA)` dans `sub_836601A8`. Le décalage de `0x1000`
   entre l'offset du rapport et l'adresse virtuelle est déduit des en-têtes de l'ELF ;
2. **l'état** : le rapport étendu dit `r31 = 0x3F7FFFF9` — un motif flottant — là où le
   prologue du corps avait posé `0x83AE0000`. Le corps lit donc `[0x3F8014B9]`, qui vaut zéro,
   puis `[0 + 368]` : d'où la faute à `0x170` ;
3. **l'appel fautif** : en instrumentant localement chaque appel indirect du module, l'appel
   vers `sub_836D68E8` reçoit `r31 = 0x83AE0000` et le rend abîmé ;
4. **pourquoi** : l'épilogue de `sub_836D68E8` est complet (`__restgprlr_24`), donc la zone où
   la millicode avait sauvé `r24-r31` a été écrasée ;
5. **par qui** : son appelé `sub_836D3C88` rend la main avec le **pointeur de pile déplacé de
   `0x190`** (400 octets) ;
6. **jusqu'où** : la même mesure, portée sur le pointeur de pile, descend jusqu'à
   `sub_8365B530` — qui alloue exactement `stwu r1,-400(r1)` ;
7. **la cause de fond** : la zone `0x8365B530-0x8365B700` est découpée en **dix fonctions** par
   des amorces de pointeurs. Huit de ces neuf coupures viennent de la configuration du projet A
   (C-a), une de la moisson de J3. Les morceaux s'appellent en queue les uns les autres, et
   **deux** d'entre eux seulement portent l'épilogue qui libère le cadre (`addi r1,r1,400`).
   Le chemin réellement emprunté quitte la zone par un autre morceau : le cadre reste ouvert,
   l'appelant rend la main 400 octets plus bas, la zone de sauvegarde de *son* appelant est
   écrasée, et `r31` y perd la base des données du module.

**Lecture** : une fonction coupée en morceaux partage un seul cadre de pile, et chacune de ses
sorties doit atteindre une libération. Ce n'est pas garanti aujourd'hui. Deux voies restent à
trancher : ne plus couper (ReXGlue connaît la notion de *chunk* rattaché à une fonction
parente, que notre configuration n'emploie pas), ou garantir que chaque sortie d'un morceau
atteigne la libération. Aucune n'est engagée : c'est une décision de structure.

### 11.5 Une condition d'exploitation à connaître [V]

Le contrôle `guard-written-outside`, désormais complet, voit **toutes** les écritures hors
dossier privé pendant une étape B2. Une génération dure environ huit minutes, et le cache du
navigateur du porteur y écrit : 31 à 41 trouvailles par run, toutes du navigateur, aucune du
codegen. Une trouvaille arrête B2 — c'est sa règle, et elle n'a pas été touchée. Conséquence
pratique : **une génération propre demande un bureau au repos** (navigateur fermé) le temps de
l'étape. C'est ce qui a empêché de chiffrer la variante « sans les coupures » du §11.5.

Second point, du même ordre : B2 **reprend** un run dont l'état est `complete` au lieu d'en
ouvrir un neuf, et ne republie alors rien. La chaîne doit donc repartir d'un run neuf, ce que
seule une répétition propre obtient.

### 11.6 Ce que le mécanisme de *chunks* fait réellement dans la version épinglée [V]

L'arbitrage J3-13 demandait de l'établir avant toute expérimentation. Lecture de
`rexglue-src` au commit épinglé (`a3e1d82`) :

| Point vérifié | Ce que fait v0.11.0 |
|---|---|
| Rattachement au parent | **aucun**. `phase_register.cpp` appelle `graph.AddFunction(adresse, taille, kConfig, true)` pour **chaque** entrée de `[functions]`, chunk ou non : un chunk devient une fonction à part entière |
| Bornage de la marche du parent | **il borne**. `BuildKnownFunctions` (`known_function.h`) retient tout nœud dont l'autorité n'est pas `kHelper` ; un chunk est `kConfig`, donc il est dans `known_functions`, donc `DiscoverBlocks` arrête la marche du parent dessus |
| `chunks_by_parent` | rempli par `phase_register.cpp`, **jamais relu** ailleurs : inerte |
| Cadre de pile commun | **non traité**. Rien dans le mécanisme ne partage un cadre ; chaque corps émis a le sien |
| Branchements internes | **non traités**. Un branchement d'un morceau vers un autre reste un branchement entre deux fonctions |
| Conservation des registres | seulement par `share_registers`, qui est une **autre** clé : elle garde les non volatils dans le contexte et fait synchroniser l'appelant. Sans effet ici, puisque notre configuration ne localise déjà ni `r1` ni `r14-r31` |
| Entrées indirectes | le nœud du chunk existe, donc une adresse de chunk reste résoluble par la table de répartition |
| Ce que `parent` apporte vraiment | trois choses, toutes de validation : l'entrée échappe au contrôle de **recouvrement** (`config.cpp`), à l'avertissement « n'est pas une entrée de fonction » (`phase_validate.cpp`), et sa plage est déclarée **non vacante** pour la fusion (`IsVacant`) |
| Interaction avec 0002-0010 | aucune des dix n'y touche. 0002 (branchements de compteur), 0003 et 0010 (classification à l'émission), 0004 (entrée au-dessus d'une boucle), 0007 et 0008 (chute et branchement conditionnel) opèrent toutes sur des nœuds de fonction, que le chunk soit marqué ou non |
| Harnais et invariants | `b2_autofix` écrit déjà `parent` (champ accepté par `private_project.autofix_check`), et l'exemption du contrôle de recouvrement est ce qui permet de déclarer un parent couvrant ses chunks sans que le manifeste soit refusé |

**Conséquence** : la voie 1 **n'est pas disponible telle quelle**. Marquer `parent` ne
rattache rien ; il faut en plus que le chunk cesse de borner la marche de son parent, et que
le parent soit déclaré sur toute l'étendue réelle. C'est un correctif de SDK, pas un réglage.

### 11.7 La fuite de cadre, nommée [V]

La zone que J3-14 délimite contient **une seule fonction réelle** : `0x8365B530-0x8365B7F8`,
0x2C8 octets, un seul prologue (`stwu r1,-400(r1)`), et **trois** points de libération
(`addi r1,r1,400`, en `0x8365B530`, `0x8365B660` et `0x8365B7B8`). Les amorces de pointeurs la
découpent en **seize** morceaux, qui s'appellent en queue les uns les autres.

Le morceau `0x8365B7B8` porte un `bdnz 0x8365b740`. `0x8365B740` n'est **pas** une entrée de
fonction : c'est une adresse intérieure du morceau voisin. Le générateur juge donc la cible
« hors fonction » et émet :

    if (ctx.ctr.u32 != 0) { /* branch to 0x8365B740 outside function */ return; }

**un retour muet**, sans l'épilogue et donc sans libérer les 400 octets. C'est la fuite
mesurée au §11.4. Le module en porte **49** de cette forme, dont cinq dans les deux familles
de la chaîne du plantage.

Ce constat ferme une porte : **aucune émission locale ne peut corriger ce site**. On ne saute
pas au milieu d'une autre fonction en C++, et la cible n'est pas une entrée de fonction, donc
ni `goto` ni appel en queue ne sont possibles. Le seul remède fidèle est que les morceaux
redeviennent **une** fonction — ce qui est exactement la voie 1, et ce qui la rend nécessaire
plutôt que préférable.

### 11.8 La voie 1, éprouvée sur deux zones [V]

**Ce que le correctif 0011 fait.** Un chunk ne borne plus la marche de son parent : les blocs du
parent traversent les morceaux, un branchement vers l'un d'eux devient une étiquette du parent,
et le cadre que le prologue du parent a alloué est celui que chaque chemin libère. Le nœud du
chunk subsiste, donc une entrée atteinte indirectement reste résoluble — aucune entrée n'est
retirée, ce qu'exige J3-14.

**Zone 1, `0x8365B530-0x8365B7F8`** (G-6). Déclarée : le parent sur son étendue réelle, ses
quatorze débuts intérieurs marqués chunks. Mesuré après génération :

| | Avant | Après |
|---|---|---|
| corps du parent | 61 lignes, 1 saut en queue sortant | **455 lignes**, 6 étiquettes internes, 0 sortant |
| `bdnz 0x8365b740` | `/* branch outside function */ return;` | **`goto loc_8365B740;`** |
| retours muets du module | 49 | **48** |
| morceaux encore enregistrés | 15 | **15** (aucune entrée perdue) |

**La preuve exigée par J3-14** : cinq sentinelles sur la chaîne du plantage
(`sub_8365B530`, `sub_8365A7E0`, `sub_836D3C88`, `sub_836D68E8`, `sub_836601A8`) pendant une
exécution complète. **Aucune** n'a vu `r1` changer, **aucune** n'a vu `r31` changer. Le cadre
est donc libéré par l'épilogue du jeu lui-même, et non compensé : le succès n'est pas la seule
disparition du plantage.

**Ce que cela a débloqué** : le jeu passe de **1,3 s à 34-36 s** d'exécution, charge sa
localisation (`fre_fr_upd.db`) et un `BigFile_CheckpointA`, et meurt ailleurs.

**Zone 2, `0x8369CA50-0x8369CBE0`**, choisie par l'outil de classification et non à la main.
L'audit y a nommé le propriétaire, six blocs internes à rattacher, et **deux voisins qu'un
appel direct nomme** — laissés fonctions, conformément à J3-14. Après génération : le corps
unifié fait 223 lignes avec **14 étiquettes internes**. Le point de mort n'a pas bougé pour
autant, ce qui est en soi un résultat : cette zone-là n'était pas la cause.

**La variante B n'a pas été exercée** : la variante C a réussi, et elle est strictement
meilleure — elle ne retire aucune entrée. Elle reste le repli si une zone résiste.

### 11.9 La méthode de classification des amorces [V]

`tools/seed_audit.py` répond, pour chaque début de fonction de la configuration, par une des six
familles de J3-16, avec sa preuve en une phrase : **îlot de données** (aucun corps engendré),
**vraie fonction** (son corps commence par un prologue), **épilogue partagé** (son corps ne fait
que restaurer et revenir), **entrée multiple** (un appel direct ou un mot des données la
nomme), **bloc interne** (rien ne l'appelle, et soit un branchement l'atteint, soit le corps
d'avant y court, à l'intérieur de l'étendue d'un début qui a un prologue), **indéterminé** —
signalé et laissé tel quel.

Elle reproduit depuis le seul code engendré l'analyse que la zone 1 avait demandée à la main :
une vraie fonction et quinze morceaux. 11 tests sur des arbres synthétiques, câblés dans
`nix flake check`.

**Ce que l'outil ne dit pas** [D] : il lit la configuration *courante*. Une fois une zone
rattachée, ses morceaux deviennent « indéterminés » parce que plus rien ne les atteint — l'audit
d'une zone doit donc être fait avant son rattachement. Et « rien ne l'appelle » repose sur les
appels directs et sur une moisson de pointeurs partielle : ce n'est pas une preuve d'absence.

### 11.10 La frontière d'alors, et ce qu'elle a appris [V]

Fil principal, lecture à l'adresse invitée `0x1A`, dans `sub_8369CA50 +0x59` — à l'intérieur du
corps unifié, donc **pas** une fuite de cadre. Registres au défaut : `r3 = 0x0E`, `r4 = 0x11`,
`r29 = 0x11`, `r30 = 0x04`, `r31 = 0xFFFFFFFF`, `r1` sain. L'instruction est un `lwz` à travers
un registre qui porte `0x0E` au lieu d'une adresse.

Le `lr` du rapport (`0x836BE1AC`) nomme l'appelant : `sub_836BDF50`, qui appelle
`sub_8369CA50(r3 = son r31, r4, r5)`. La première instruction du corps appelé est
`lwz r11,12(r8)` avec `r8 = r3` : **c'est le premier argument qui vaut `0x0E`**, donc le `r31`
de l'appelant. La fonction appelée juste avant, `sub_8369C860`, rend en `r3` un **compte**
accumulé par une boucle (`add r3,r9,r3`, puis `stw r10,52(r8)`), pas une adresse : `0x0E` est
une valeur plausible pour ce compte, et ce n'est donc pas elle qui est en cause.

**Ce point de mort n'est pas déterministe**, et c'est un fait neuf : sur trois essais, deux
donnent cette lecture à `0x1A` sur le fil principal (journal de 179 lignes), le troisième une
lecture à `0x04` sur un autre fil invité, plus tôt (123 lignes). Quatre sentinelles posées sur
la chaîne n'ont rien vu dans le run qui a pris la seconde route : ces fonctions n'y sont pas
entrées. Deux lectures possibles, non tranchées [D] : plusieurs défauts latents que le jeu
atteint maintenant qu'il tourne trente fois plus longtemps, ou une anomalie d'ordonnancement
que D-025 n'a jamais exclue. La méthode doit en tenir compte : à ce stade une mesure vaut sur
plusieurs essais, pas sur un.

### 11.11 Une référence expérimentale, et une correction de ma part [V]

J3-23 demandait dix exécutions comparables du binaire courant. Faites, enregistrées dans le
dossier privé (`baseline.json`, plus le binaire de référence lui-même) par
`scratchpad/baseline.py`, qui relève pour chaque essai la durée, le dernier jalon, le fil
fautif, l'offset de l'instruction, l'adresse invitée, les registres, la signature et l'empreinte
du binaire.

**Résultat : 10 essais sur 10 dans une seule famille**, signature identique, durées 35,0 à
37,1 s, jalon « archive de point de reprise » à chaque fois.

**Je corrige ce que j'avais écrit** : j'avais annoncé un point de mort « non déterministe » sur
la base de trois essais, dont un donnait une lecture à `0x04` sur un autre fil. Cet essai-là
portait une **sonde liée au binaire**. Avec le binaire de référence, aucune variation en dix
essais. La lecture à `0x04` est un effet de la sonde, pas une seconde frontière — et
l'enseignement de méthode vaut : une mesure se fait sur le binaire de référence, pas sur un
binaire instrumenté.

### 11.12 La corruption de r31, remontée jusqu'à sa cause [V]

J3-24 donnait la priorité à `sub_836BDF50`. Sa chaîne, mesurée :

1. son `r31` vient de son **premier argument**, écrit une fois (`mr r31,r3`) ;
2. une sentinelle dit que l'argument est **sain** (`0xBBCE61A0`) et que l'appelé
   `sub_8369C860` le reçoit en `r31` et le rend à **`0x0E`** ;
3. `sub_8369C860` sauvegarde `r30` et `r31` dans la zone rouge de son appelant, **n'appelle
   rien**, et restaure à sa seule sortie émise — la sauvegarde et la restauration sont bien
   écrites, et le créneau mémoire est **intact** après l'appel (sonde : `[r1-8]` garde
   `0xBBCE61A0`) ;
4. donc la restauration n'a pas été exécutée. Le corps a une **seconde sortie**, en son
   milieu : `REX_MUSTTAIL return sub_8369C978(...)`. Le chemin emprunté quitte le corps par
   là, passe dans `sub_8369C990` — qui porte un **retour muet** — et revient sans restaurer.

**Même classe que le §11.7**, troisième occurrence : une fonction réelle coupée en morceaux,
dont un morceau rend la main sans l'épilogue. Les deux morceaux ont été rattachés à
`sub_8369C860` (G-6, étendue déclarée jusqu'à `0x8369CA50`). Le corps unifié fait 280 lignes,
15 étiquettes internes, **zéro saut sortant, zéro retour muet**.

**Et le jeu ne meurt plus.** Trois essais sur trois : **152 s sans aucun plantage**, c'est-à-dire
jusqu'au bout du minuteur. 4824 constantes de texture poussées au GPU sur **2 min 28 de rendu
continu**, une seule erreur GPU — à la terminaison que provoque le minuteur —, aucune ligne
critique, aucun `E cpu`.

**Ce que cela ne dit pas** [D] : ce que l'écran montre. Le jeu signale 4824 fois une constante
de texture de « type invalide », toujours la même : l'image peut être incomplète ou noire. Je ne
peux pas en juger — regarder l'image du jeu, même localement, reviendrait à faire entrer une
donnée propriétaire dans le modèle (D-007). **C'est au porteur de regarder la fenêtre.**

### 11.13 Les 49 retours muets, classés [V]

J3-25. Les 49 occurrences vivent dans 35 corps distincts, et **49 sur 49 visent une adresse
*intérieure* à un autre corps** — jamais une entrée de fonction. Aucune n'est donc corrigible
par une émission locale : la conclusion structurelle du §11.7 vaut pour tout le module.

| Corps qui porte le retour muet | Nombre | Lecture |
|---|---|---|
| bloc interne | 27 | dans un corps dupliqué, que le rattachement de sa zone rend mort |
| indéterminé | 18 | à instruire avant toute action, par l'audit |
| **vraie fonction** | 4 (un seul corps, `sub_82A360A8` → `0x82A36218`) | le cas à risque : une vraie fonction peut y perdre son cadre sur un chemin vivant |

Aucune transformation massive n'est engagée. La pertinence de `sub_82A360A8` dans un chemin
réellement exécuté n'est pas mesurée [D].

### 11.14 Ordonnancement, et Xenia comme référence [V]

**Ordonnancement** (J3-26) : la frontière franchie ici n'y touche pas. Les dix essais de
référence donnent le même fil (`Main`), le même offset et la même adresse ; le défaut était un
cadre de pile perdu, pas une course. Les mécanismes de synchronisation du SDK restent tracés
par le correctif 0005 (sections critiques avec leur compteur, attentes d'objet, événements,
sémaphores) et n'ont rien signalé sur ce chemin. Ce qui reste ouvert de ce côté [D] : les fils
du gestionnaire de travaux, inertes au §7, et la variation sous sonde du §11.11.

**Xenia** (J3-27) : **praticable**. `nixpkgs#xenia-canary` existe pour Linux et se **télécharge**
(271 chemins, 261 Mio, aucune compilation). Le périmètre juridique est celui déjà validé : les
données du porteur restent locales, l'original n'est pas modifié, rien n'est publié. Deux
réserves à poser avant de s'en servir : il faudrait l'exécuter avec les dossiers de
configuration et de cache redirigés dans le dossier privé, sinon `guard-written-outside` le
signalera à juste titre ; et c'est un émulateur à traduction dynamique, donc une **référence de
comportement**, pas un oracle — l'ordre des initialisations y est comparable, les durées non.
Il n'a pas été employé : la frontière a cédé sans lui.

### 11.15 Ce qui reste ouvert

**[V]** mesuré, **[H]** hypothèse, **[D]** reste à démontrer.

| | État |
|---|---|
| Ce que l'écran affiche | **[D]**, et c'est le jalon attendu. Le jeu rend en continu ; la constante de texture « de type invalide », toujours la même, peut rendre l'image incomplète. Je ne dois pas regarder l'image (D-007) : au porteur de le dire |
| Le jeu passe-t-il au-delà de 152 s | **[D]** : tous les essais s'arrêtent sur le minuteur, pas sur un défaut |
| `sub_82A360A8`, seule vraie fonction portant un retour muet | **[D]** : sa présence sur un chemin exécuté n'est pas mesurée |
| Les 18 retours muets de corps indéterminés | **[D]** : à instruire par l'audit, un par un, avant toute action |
| Le correctif 0011 et G-6 | **expérimentaux**, conservés comme tels (J3-19). Le risque de la première version — un chunk cessant de borner *toutes* les fonctions — est levé : l'exclusion est désormais par parent déclaré |
| Les tests des correctifs | **[H]** sur l'exécution : le harnais du SDK vérifie le texte émis et ne peut pas le compiler-exécuter (`recompile-tests` exige un assembleur PowerPC). La preuve d'exécution reste la mesure sur le module |
| L'innocuité du correctif **0004** | **[D]**, inchangé |
| Les anomalies d'ordonnancement | **[D]** : hors cause sur cette frontière (§11.14), ouvertes ailleurs |
| Le coût en vitesse de G-5 | **[D]** : non mesuré |
| Xenia comme référence | **praticable, non employée** (§11.14) |

## 12. Extension J4 — le jeu affiche ses menus, et ce que la mesure dit de l'état réel

Mandat J4-01 à J4-10 (D-031). Les marques `[V]` (vérifié), `[H]` (hypothèse) et `[D]` (à
démontrer) ont le même sens qu'en §11.

### 12.1 Le jalon validé, et ce qu'il est [V]

Le porteur a vu, sur son écran : **menu principal visible, commandes apparemment
fonctionnelles, audio déformé, fluidité estimée à environ 10 images par seconde, message
d'erreur concernant l'accès au stockage pour la sauvegarde**. C'est le premier affichage
identifiable du jeu d'origine. Je n'ai pas regardé l'image et ne dois pas le faire : l'y faire
entrer serait une donnée propriétaire (D-007).

L'état exact est conservé avant toute modification, comme J4-01 l'exige : `tools/milestone.py`,
jalon `j3-menu-2026-12-02` — commit `630d4c8`, le SDK épinglé avec ses onze correctifs et leurs
empreintes, les deux binaires octet pour octet, les 740 fichiers générés, la configuration
privée, et la course B2 d'origine. `verify` dit ce qui diffère, `restore` remet l'état en place
en mettant le précédent de côté. 15 tests, dont un qui vérifie qu'aucun fichier du jeu n'est
jamais copié.

### 12.2 Trois sondes de fichiers qui ne sont pas des défauts [V]

Le journal du jalon porte 23 `NtCreateFile failed`, dont sept fichiers audio
`d:\audiodata\aemsdata\*.ast` et `crowdstreams.big`. L'hypothèse « fichiers AST manquants » du
mandat §4 est **écartée** : aucun de ces chemins n'existe dans l'image extraite, pas plus que
`d:\data9.big`, `d:\user.ini`, `d:\test.ini` ou `d:\BigFile_CheckpointA`. L'image porte
`data0.big` à `data8.big` et leurs en-têtes ; le jeu sonde d'abord un fichier libre qui
surchargerait l'archive, ne le trouve pas, et lit l'archive. Les codes le confirment :
`0xc000003a` (chemin absent) pour le dossier `audiodata` qui n'existe pas, `0xc0000034` (nom
absent) pour les fichiers dans un dossier qui existe.

### 12.3 L'erreur de stockage : une zone de travail détruite que XAM garde [V]

C'est une **utilisation après libération dans le SDK**, et c'est la cause racine du message vu
par le porteur.

`TitleState::CreateSubsystems` crée la zone de travail du titre à la taille par défaut
(384 KiB), puis `CreateXAM` remet à XAM une **référence sur cet objet**. Plus tard,
`InitializeProcess` lit l'en-tête `kXEXHeaderTitleWorkspaceSize` du titre — **2 MiB** ici —,
constate une taille différente et appelle `CreateWorkspace`, qui **détruit** la première zone.
`object_table_` est averti du changement ; XAM ne l'est pas, et conserve la référence morte pour
toute la vie du titre.

La trace ajoutée par 0013 le dit mot pour mot :

```
Workspace 0x5ad8571f9270 born at 0x2ffa1000, 0x60000 bytes
Workspace replaced: 0x5ad8571f9270 of 0x60000 bytes by 0x5ad857217da0 of 0x200000 bytes
Workspace 0x5ad8571f9270 dies, 0x0 of 0x60000 was held
```

puis, quand le titre demande 11 884 octets :

```
exception: SIGSEGV at librexkernel.so+0x19bfc2, fault address 0x31343360 (read)
guest thread Main XThread, lr 0x831E63FC, r3 0x00000000, r4 0x00002E6C
[sp+0x168] librexxam.so+0x74199        <- XamAlloc
[sp+0x1d8] libwc2010_fifadllzf.so      <- le titre
```

L'adresse fautive n'est pas un pointeur : ce sont les octets de ce qui a repris le bloc libéré.

**Ce que cela explique.** Le symptôme changeait d'une exécution à l'autre — six « no room for
0x30 bytes » dans l'exécution validée, un refus de `0x2e6c` dans une autre, un `SIGSEGV` dans
l'allocateur lui-même dans une troisième — parce que ce qui réoccupe la mémoire libérée diffère
à chaque fois. Les hypothèses que j'avais formées avant de mesurer — zone trop petite, fuite de
blocs, `XamFree` manquant — étaient **toutes fausses** : `XamFree` est implémenté,
`XAMState::FreeHeap` est indexé sur l'adresse exacte donc ne peut pas avaler un bloc de la zone
par erreur, et seuls `XamAlloc` et `XamAllocEx` prélèvent sur cette zone, donc tout bloc vivant
appartient au titre.

**L'allocateur est sain** [V]. `BestFitRangeAllocator`, éprouvé hors du moteur sur 200 000 pas
d'allocation et de libération aléatoires, tient sa comptabilité exacte à chaque pas, refusionne
ses plages libres en une seule et ressert la plage entière. Il ne refuse `0x2e6c` sur une zone
de 384 KiB vide que lorsque l'objet interrogé n'est plus vivant.

**Le correctif** (0016) donne à XAM un relais qui transmet à la zone *en vigueur*, de sorte
qu'un remplacement lui est invisible ; et `CreateWorkspace` avertit désormais s'il remplace une
zone qui porte encore des blocs — le titre y aurait des pointeurs. Deux tests le tiennent.
Après correction, une exécution de 219 s : aucun refus, aucun plantage, arrêt par le minuteur.

### 12.4 La performance, mesurée avant toute optimisation [V]

Le mandat interdit d'optimiser sans mesurer et de présumer que G-5 est en cause. Voici ce que la
machine du porteur dit, profil `perf` à 997 Hz sur l'exécution du jalon :

| part des échantillons | fil | symbole |
|---|---|---|
| 31,60 % | RenderThread | `sub_82724130` — attente active invitée, huit `db16cyc` et `bdnz` |
| 17,00 % | Main XThread | `pthread_mutex_unlock` |
| 16,76 % | Main XThread | `pthread_mutex_trylock` |
| 6,79 % | Main XThread | `__vdso_clock_gettime` |
| 0,35 % | Main XThread | `Clock::QueryGuestTickCount` |
| 0,34 % | Main XThread | `LockAndUpdateGuestClock` |

Après 0012, sur le binaire reconstruit : `sub_82724130` 32,3 %, et le fil principal 43 % répartis
entre `__vdso_clock_gettime` (26,9 %), `CurrentAnchor` (10,8 %) et le reste de la lecture
d'horloge. Le mutex a disparu du profil ; le titre interroge toujours l'heure aussi vite qu'il
peut, parce que c'est ce que fait son attente.

Ce que `sub_82724130` est, lu dans le code généré : **une attente temporisée, pas un verrou**.
Elle baisse la priorité du fil matériel (`cctpl`), se replie sur quatre tours de huit `db16cyc`,
la relève (`cctpm`), lit un drapeau et un champ de temps en mémoire invitée, et compare l'écart
à **5000** avant d'appeler une routine plus lourde. Sur la console, un tour coûte environ 512
cycles ; chez nous, `db16cyc` ne produit **aucun code**, donc le fil interroge bien plus souvent
— sans que cela change la durée de l'attente, qui est bornée par le temps.

Ce que cela établit :

- **Le GPU n'est pas le goulot** : occupé 21 % du temps, médiane sur toute l'exécution.
- **La journalisation répétitive ne coûte rien de mesurable** : aucun symbole de journalisation
  n'apparaît dans le profil, alors que 28 560 des 28 739 lignes du journal sont un seul message.
  C'était l'une des pistes du mandat ; elle est écartée par la mesure.
- **G-5 n'est pas nommée** : son coût reste non mesuré, mais il n'est pas dominant. Les deux
  postes dominants sont une fonction invitée et un verrou de l'hôte.
- **41 % de tous les échantillons** étaient un seul mutex global pris et rendu autour d'une
  lecture d'horloge, parce que le chemin de lecture **accumulait un état** : chaque lecteur
  calculait les tops hôte écoulés depuis le lecteur précédent et réécrivait deux variables
  globales. Le titre interroge sa base de temps par `KeQueryInterruptTime`, qui lit le compteur
  *et* la fréquence : deux prises par appel, ce qui explique que la colonne `unlock` soit la plus
  haute.

**Le correctif** (0012) publie un instantané immuable — tops hôte, tops invité, rapport,
fréquence, base, échelle — par un pointeur atomique ; une lecture devient un chargement et de
l'arithmétique. Le mutex quitte le profil. **Trois essais contre trois**, mêmes conditions,
même fenêtre de 80 s :

| | essai 1 | essai 2 | essai 3 | médiane |
|---|---|---|---|---|
| sans 0012 | 44,6/s | 45,9/s | 47,7/s | **45,9/s** |
| avec 0012 | 51,9/s | 51,9/s | 52,7/s | **51,9/s** |

**+13 %**, sans recouvrement entre les deux groupes. La métrique est le débit de soumission de
dessins, faute de mieux à ce moment-là. Un premier essai isolé avait suggéré +125 % : il était
un artefact de la variance (une exécution sans correctif à 23,2/s). **Un seul essai ne prouve
rien** ; c'est ce que la campagne a corrigé.

### 12.5 Le jeu produit 61 images par seconde [V]

La mesure manquait, et les deux voies externes ont échoué : la couche `VK_LAYER_MESA_overlay`
n'écrit ses lignes qu'à la destruction de l'instance Vulkan, ce qu'un plantage ne fait jamais —
six exécutions, six fichiers ne portant qu'un en-tête. Le correctif 0015 compte donc les paquets
*swap* du titre, c'est-à-dire les images qu'il remet, et imprime une ligne par seconde :

```
frames: 61 in 1.00s, 61.0 a second, frame time median 16.5 ms, p95 17.4 ms, worst 17.6 ms
```

Tenu sur 197 secondes consécutives. **Le titre produit donc 60 images par seconde avec des temps
de trame réguliers**, là où le porteur en estime dix à l'œil.

La seconde moitié de l'écart est tranchée aussi. Une trame qui a utilisé un pipeline provisoire,
le temps que son shader compile, **n'est pas présentée du tout** : `async_shader_compilation` et
`async_skip_incomplete_frames` sont actifs par défaut, et le message qui le dit n'est écrit
qu'une fois par processus. Le correctif 0017 compte les deux issues :

```
presentation: 60 presented, 0 skipped for a placeholder pipeline in 1.00s
```

**Soixante trames par seconde atteignent donc l'écran, et quasiment aucune n'est jetée.**

Le compteur d'appels graphiques, ajouté à 0015, complète la liste du mandat :

```
frames: 61 in 1.00s, 61.0 a second, frame time median 16.4 ms, p95 17.4 ms, worst 17.5 ms,
        1680 draws (1680 a second, 27.5 a frame), 4121 swaps so far
```

**28 appels de dessin par trame, environ 1700 par seconde** — une scène très légère, ce qu'un
menu est. Avec un GPU occupé à 22 %, ce n'est ni la charge graphique ni le nombre d'appels qui
borne quoi que ce soit. À ce rythme, les 46 avertissements de constante invalide par seconde
mesurés plus haut représentaient environ **un dessin sur 38**, soit moins d'un par trame. Les
deux mesures concordent : le titre produit, l'hôte présente. Ce que le porteur estime à dix
images par seconde n'est donc ni une production lente ni des trames perdues [V]. Il reste
l'hypothèse du **rythme du contenu** : l'animation du menu avance au rythme de la logique du
jeu, et le fil principal passe l'essentiel de son temps dans une attente active. Le profil y est
cohérent — `Job Manager` passe de 6,3 s à 12,9 s de temps CPU quand 0012 accélère le fil
principal — mais cela reste à démontrer [D], et seule une observation humaine sur le binaire
corrigé peut dire ce qui se voit.

### 12.6 Les 12 608 (ici 28 560) constantes de texture invalides [V]/[H]

Deux constantes expliquent la totalité du volume, et décodées champ par champ elles sont
**cohérentes partout sauf sur leurs deux bits de type** :

| dwords | contenu décodé |
|---|---|
| `0802D800 0F0D9086 001FE3FF 00A80C14 00000003 00000A01` | 2D linéaire 1024×256, `k_8_8_8_8`, pas 1024, base `0x0F0D9000`, clamp bordure |
| `0800D800 1331F052 003FE3FF 00A80D10 00000003 00000A01` | 2D linéaire 1024×512, `k_DXT1`, pas 1024, base `0x13318000` |

Un pas qui égale la largeur, deux fois, n'est pas ce à quoi ressemble un registre périmé ou à
moitié écrit : ces mots ont été écrits exprès. L'hypothèse « notre écriture de registre perd les
bits de type » est d'ailleurs réfutée par le fait que le menu s'affiche, donc que d'autres
constantes sont valides.

Le correctif 0014 nomme le **créneau**, que le message taisait, et garde une ligne par couple
(créneau, constante) au lieu d'une par dessin — la première, puis à 64, à 4096 et toutes les
65 536, chaque ligne portant le compte courant. Aucun fait n'est perdu et rien n'est masqué : ce
n'est pas le réglage `allow_invalid_fetch_constants`, qui supprimerait le contrôle, et ce n'est
pas fait pour la vitesse, puisque la mesure dit que ces lignes ne coûtent rien. Premier
résultat : la constante `k_DXT1` est au **créneau 0**, et le second site d'appel — celui qui
interroge le créneau 0 hors de la boucle de liaison — la voit aussi.

Conséquence sur le rendu : la clé reste invalide, la liaison est remise à zéro, la texture n'est
donc **pas liée** ; le dessin a lieu sans elle. Si cela se voit à l'écran, seul le porteur peut
le dire — c'est une des questions de la prochaine validation visuelle.

### 12.7 L'audio [H]

Le fil `RwAudioCore Dac` consomme 4 % d'un cœur, `SDLAudioP15` 0,2 %. Un seul avertissement
XMA sur toute l'exécution : `XMA: Write to unknown register (0601) value 00000002`, écrit une
fois puis ignoré. L'hypothèse des fichiers AST manquants est écartée (§12.2). La question du
mandat — la déformation dépend-elle des performances ou non — demande une écoute humaine sur le
binaire corrigé : c'est la seconde question de la prochaine validation visuelle.

### 12.8 Une structure de temps invitée à moitié entretenue [V], sans effet mesuré [V]

Le noyau de la console publie `KeTimeStampBundle` (ordinal 0x00AD) : trois champs — temps
d'interruption, temps système, compteur de tops — que l'interruption d'horloge rafraîchit chaque
milliseconde, et que les titres lisent **directement en mémoire** plutôt que d'appeler le
noyau. La version épinglée crée la structure, démarre un minuteur à 1 ms, et ce minuteur ne met à
jour que **le compteur de tops**. Le temps d'interruption et le temps système restent donc à
**zéro pour toute la vie du titre**, alors que le commentaire au-dessus annonce les trois.

Un titre qui mesure une durée sur ces champs voit un temps nul. Le fil principal de ce portage
passe son temps à interroger l'heure, et son fil de rendu est dans une attente temporisée
invitée qui lit un champ de temps en mémoire, se replie sur `db16cyc` et compare l'écart à 5000
avant d'abandonner. Rien ne prouve encore que c'est **ce** champ qu'ils lisent [H] — mais une
structure du noyau qui annonce qu'un titre tourne depuis zéro seconde est fausse en elle-même.

Le correctif 0018 fait écrire les trois champs par le même minuteur, depuis la même horloge que
les exports du noyau. **Il n'a aucun effet mesurable sur le débit** : deux essais contre deux,
le temps CPU des fils de travail donne 11,4 s contre 11,8 s sur 150 s, dans le bruit, là où 0012
donnait 11,8 s contre 12,9 s. C'est une correction de justesse, pas de vitesse, et la mesure le
dit. Deux tests : tous les champs sont posés au démarrage et le temps système
est plausible et cohérent à une seconde près avec `QueryGuestSystemTime` ; et après 120 ms
d'attente, le temps d'interruption et le temps système ont tous deux avancé, d'au moins 500 000
unités de 100 ns et pas absurdement plus.

### 12.9 Ce que J4 laisse ouvert

- [D] L'écart entre 61 images produites et dix perçues.
- [D] Le verrou tournant invité de `sub_82724130`, 31,6 % des échantillons : le fil de rendu
  attend un verrou, et le repli `db16cyc` ne produit aucun code hôte, donc il interroge ce
  verrou bien plus souvent que la console. Correction possible, non engagée : traduire
  `db16cyc` par une pause réelle. Elle exige une régénération du code.
- [D] Le coût de G-5, toujours non mesuré.
- [H] La cause de la déformation audio.
- [D] Ce que valent à l'écran les dessins sans texture liée.
- Le chemin vers le premier match jouable n'est pas encore exploré : ni sélection d'équipes, ni
  chargement, ni moteur.

## 13. Le stockage, établi appel par appel (D-032, B)

### 13.1 L'ordre réel, mesuré à la milliseconde [V]

La trace d'entrée des appels de contenu (0019 amendé) lève l'ambiguïté que la trace de sortie
laissait : la sortie est écrite par le fil différé, l'entrée par le fil du titre. Neuvième
fenêtre d'essai, correctifs 0019 et 0020 actifs :

| instant | fil | fait |
|---|---|---|
| `.225` | titre | `no mount covers 'rmcsave:'` puis `NtCreateFile 'rmcsave:\' -> 0xc0000034` |
| `.244` | titre | **entrée** dans `XamContentCreateEx`, racine `rmcsave`, drapeaux `0x33`, conteneur `WCSettings0 20261202205141`, type `0x1`, **avec** structure overlapped |
| `.244` | différé | `content root 'rmcsave:' linked to \Device\Content\1\` |
| `.244` | différé | sortie : disposition **2 (ouverture)**, résultat **`0x00000000`** |
| `.325` | titre | `XamContentClose('rmcsave')` → `0x00000000` |
| ~`.33`–`.41` | titre | `SIGSEGV`, lecture de l'adresse invitée 0 dans `sub_83036F90 +0x78` |

**Trois conclusions que cet ordre impose :**

1. **L'échec d'ouverture n'est pas la cause.** Il précède de 19 ms la *demande* du titre : à cet
   instant, rien ne pouvait être monté, et aucune implémentation ne le pouvait. C'est une
   **sonde** : le titre regarde si le volume est déjà là. Son échec est le comportement attendu.
2. **La chaîne de stockage du SDK fonctionne.** `XamContentCreateEx` ouvre le conteneur que le
   jeu a écrit la veille, monte le volume et rend **succès**. Avec 0020, le montage tombe dans
   **la même milliseconde** que l'entrée de l'appel ; sans lui, 115 ms plus tard.
3. **Le plantage survient après une création *et* une fermeture réussies.** Il n'est donc pas
   expliqué par le stockage, et 0020 ne pouvait pas le corriger — ce que le porteur avait
   anticipé.

### 13.2 Codes de retour, structure overlapped, événements [V] pour le SDK, [D] pour le titre

- **Retour immédiat** : `CreateAndMountContent` rend `X_ERROR_IO_PENDING` (`0x000003E5`) dès
  qu'une structure overlapped est fournie — c'est le cas ici (« overlapped yes »).
- **Retour différé** : `0x00000000`, écrit par le fil différé.
- **Structure overlapped** : `CompleteDeferred` écrit `result = IO_PENDING` **avant** de mettre
  le travail en file, et pose le `context` sur le fil appelant. À la complétion,
  `CompleteOverlappedEx` écrit `extended_error`, puis `length`, puis **`result` en dernier** —
  l'ordre correct pour un titre qui scrute `result`, et sous barrière de publication.
- **Événement** : si le titre a posé un handle d'événement dans la structure, il est **signalé**
  après l'écriture des champs. **Si** le titre en a posé un : la trace actuelle ne dit pas encore
  ce que contenaient ces champs. [D]
- **Routine de complétion** : si elle est présente, une APC est déposée sur le fil qui a fait la
  demande. Même réserve : non observé ici. [D]

### 13.3 Les trois comportements, distingués

| | Xbox 360 | SDK ReXGlue v0.11.0 | Titre recompilé, observé |
|---|---|---|---|
| Sonde d'un volume non monté | échoue | échoue (`0xc0000034`) | échoue, et le titre continue — attendu |
| `XamContentCreateEx` avec overlapped | rend `ERROR_IO_PENDING`, opération en arrière-plan, achèvement en quelques ms | rend `IO_PENDING`, travail différé ; **dormait 100 ms** avant de travailler, désormais 0 par défaut | demande, puis ferme 81 ms plus tard |
| Montage de la racine | le volume devient ouvrable à l'achèvement | idem, `Link("rmcsave:")` ; tracé | tracé, **même milliseconde** |
| `XamContentOpenFile` | ouvre un fichier **dans** un paquet de contenu et rend un handle | **non implémenté** : rend `FILE_NOT_FOUND` quoi qu'on lui demande | **jamais appelé** — aucune ligne de trace sur les deux fenêtres où la trace était active |
| Fermeture | démonte la racine, invalide les handles ouverts | idem (`CloseOpenedFilesFromContent`, `Unlink`) | appelée, rend succès |

**Conséquence pour `XamContentOpenFile`** : son implémentation n'est **pas** sur le chemin
critique de ce titre. Elle reste une lacune réelle du SDK, à combler le jour où un titre
l'appelle, et ce n'est pas celui-ci.

### 13.4 Le pointeur nul, et ce qu'il n'est pas [V]/[H]

Le site d'appel, lu dans le code généré, est `sub_83038050` :

```
bl 0x828334c8        ; sauvegarde r28-r31 et lr
stwu r1,-128(r1)
mr  r28,r3           ; r28 = argument
addi r30,r28,4 ; addi r29,r28,20
... bl 0x82ffa5e0 (deux fois) ... bl 0x83035c50 ...
mr r4,r31 ; mr r3,r29 ; bl 0x83036f90   ; retour en 0x830380A8
```

Donc l'appelé reçoit `r3 = r28 + 20`. Au plantage : **`r3 = 0`, `r29 = 0`, `r30 = 0`**, et
`r31 = r4 = 0x7018D884` (une adresse de pile, cohérente avec l'argument attendu). Un `r3` nul
exige `r28 + 20 == 0` : **r28/r29/r30 ont été perdus entre la sauvegarde du prologue et
l'appel**, c'est-à-dire par un appelé qui ne restaure pas un registre non volatil. C'est la
**famille de défauts de J3**, non le stockage. [H] quant au site exact.

Un indice dans cette direction, trouvé statiquement : `sub_82FFA5E0` — appelée deux fois sur ce
chemin — est une **fonction coupée en deux** par une amorce. Ses douze instructions couvrent
exactement son étendue et courent dans `sub_82FFA610`, qui porte la libération du cadre, la
restauration de `lr` et celle de `r31`. Le correctif 0007 rattrape cette coupure par un saut en
queue, donc l'épilogue s'exécute ; mais c'est exactement la forme qui, ailleurs, a fait perdre
des registres. Les deux autres appelés (`sub_83035C50`, `sub_83036F90`) ont un prologue et
n'écrivent ni `r28` ni `r29` dans leur propre corps — un appelé transitif reste possible.

**Ce qui manque pour conclure** : une exécution instrumentée relevant `r28`/`r29` autour des
trois appels de `sub_83038050`, et les champs de la structure overlapped que le titre fournit.
Cette instrumentation est écrite mais **non construite** : l'essai utilisateur en cours interdit
toute reconstruction.

### 13.5 Ce que la résolution devra démontrer

Le porteur l'a fixé : un **test de régression**, et la **création, la lecture et la persistance
effective** d'une sauvegarde. État actuel : deux conteneurs existent sur le disque, écrits par le
jeu les 2026-12-02 à 20:27:36 et 20:51:41, dans le dossier privé — **la persistance côté disque
est donc observée** ; la **lecture par le jeu n'est pas validée**, et aucun conteneur neuf n'a
été écrit pendant les essais du 2026-12-03.

## 14. Les quatre réserves de la relecture indépendante (D-032, C)

Verdict, preuve, correctif. Les correctifs R1 à R3 touchent des **tests** ; ils sont écrits mais
**pas encore compilés** : l'essai utilisateur en cours interdit toute reconstruction, et une
assertion non exécutée n'est pas une assertion vérifiée.

### R1 — 0020, seuil de 60 ms dans le test [fondée]

**Verdict : fondée.** Le test affirmait `durée < 60 ms` sur le cas sans attente. Rien ne borne
l'ordonnancement du fil de dépêche sur une machine chargée : la mesure échouerait pour une raison
étrangère au changement. C'est un seuil absolu là où le réglage ne contrôle qu'une **différence**.

**Preuve** : par construction. La durée mesurée comprend la mise en file, le réveil du fil de
dépêche, l'exécution du travail et la boucle d'attente du test ; aucune de ces étapes n'est bornée
par le réglage. Les mesures de l'essai le montrent d'ailleurs du côté du jeu : le montage tombe à
1 ms dans une fenêtre et dans la même milliseconde dans une autre — le même code, deux durées.

**Correctif minimal** : n'affirmer que ce que le réglage contrôle. Une attente de 150 ms ne peut
pas s'achever en moins de 100 ms (`slow >= 100`), et le défaut la bat d'au moins 100 ms
(`fast + 100 <= slow`). Les deux mesures portent le même bruit d'ordonnancement, ce qui rend la
différence sûre. Le seuil absolu disparaît.

### R2 — 0020, course entre la complétion et l'assertion `IO_PENDING` [fondée]

**Verdict : fondée.** Sans attente, le fil de dépêche peut achever le travail entre le retour de
`CompleteDeferred` et la ligne suivante du test. L'assertion `result == IO_PENDING` était donc
chanceuse, et d'autant plus fragile que 0020 supprime précisément le délai qui la protégeait.

**Preuve** : par construction, et c'est le même raisonnement que celui qui a fait tomber le test
de 0012 — une fenêtre de quelques microsecondes entre deux instructions du fil de test, qu'aucune
synchronisation ne fermait.

**Correctif minimal** : rendre l'observation déterministe plutôt que rapide. Le travail différé
est retenu dans une **barrière que le test ouvre lui-même** : le test attend que le travail soit
*entré*, vérifie alors `IO_PENDING`, puis libère. La propriété affirmée est exactement celle dont
un titre dépend — le résultat reste `IO_PENDING` jusqu'à ce que le travail ait tourné.

### R3 — 0012, le chevauchement n'était pas démontré [fondée]

**Verdict : fondée.** Le protocole corrigé garantissait au moins une lecture par fil, donc
l'absence d'exécution vide, mais pas que la moindre lecture ait eu lieu **pendant** une
reconfiguration : un lecteur pouvait lire une fois avant la première écriture et une fois après la
dernière.

**Preuve** : par construction, et la trajectoire de ce test la rend crédible — sa première version
passait en ne testant presque rien (un tour descendu à quatre lectures).

**Correctif minimal** : le rédacteur ne s'arrête plus à un nombre d'écritures. Il reconfigure
jusqu'à ce que **chaque lecteur ait lu au moins deux fois** *et* que les lecteurs aient **vu la
fréquence changer sous eux**, avec une échéance de 5 s. Le test affirme les deux. Le chevauchement
devient un fait de l'exécution.

### R4 — 0012, croissance du nombre de `ClockAnchor` [fondée, bornée, documentée]

**Verdict : fondée comme devoir de documentation ; la consigne de ne pas introduire de libération
est juste** — libérer un ancrage qu'un lecteur détient encore rétablirait exactement
l'utilisation après libération que ce fichier évite.

**Preuve, comptée et vérifiable** (`grep` sur les quatre mutateurs dans tout le SDK) :

- un ancrage à la première lecture de l'horloge ;
- un par appel à l'un des quatre mutateurs ;
- les **seuls** appelants de ces mutateurs dans le SDK sont trois lignes de
  `TitleState::CreateSubsystems`, exécutées **une fois par lancement de titre** ;
- `Clock::SetGuestSystemTime` n'a **aucun appelant** ;
- `NtSetSystemTime`, le seul export par lequel un titre pourrait atteindre l'horloge, est une
  **souche**.

Donc **quatre ancrages, environ 224 octets, par lancement de titre**, trois de plus par relance
dans le même processus, et **rien de ce que fait l'invité n'en ajoute**. Le seul endroit où le
nombre croît est le binaire de test du SDK, où le test de concurrence reconfigure l'horloge
quelques milliers de fois : environ 290 Ko pour la vie de ce processus. C'est le pire cas mesuré,
et c'est un test.

**Correctif : aucun.** La borne est documentée dans le code et ici. Aucune libération introduite.

## 14 bis. Les trois réserves suivantes, et la CI qui en a tranché une (D-032, D)

**La CI GitHub nº 142 au commit `c94fa68` a démontré R2.** Run 47066310417, test 1931,
`overlapped_test.cpp:174`, expansion **`0 == 997`**. L'assertion était
`CHECK(result == IO_PENDING)` : le travail différé **avait déjà abouti** et écrit succès (`0`) là
où le test attendait « en attente » (`997`). La course était réelle. Le même échec est aussi la
preuve que le délai retiré par 0020 a bien disparu — sans lui, l'assertion passait.

C'est la deuxième fois qu'un de mes tests échoue en CI en passant localement. La leçon est la
même : **un contrôle local vert ne vaut pas preuve**, et un test sensible au temps ne devient
fiable qu'en cessant de mesurer le temps.

### R1-b — la différence de deux mesures reste sensible à l'ordonnancement [fondée]

**Verdict : fondée.** `fast_ms + 100 <= slow_ms` compare deux mesures qui portent chacune leur
propre retard d'ordonnancement ; rien ne borne leur écart sur une machine chargée.

**Correctif minimal, déterministe** : ne plus mesurer de temps. Le répartiteur **compte les
millisecondes qu'il demande à dormir**, dans un compteur déclaré dans l'en-tête **privé**
`src/kernel/dispatcher.h` — aucune interface publique ne bouge — et le test affirme ce nombre
**exactement** : zéro par défaut, sept quand le réglage dit sept. Aucun ordonnancement ne peut
rendre cette réponse fausse. C'est une couture de test dans du code de production : c'est le prix
du déterminisme, et il est explicite.

### R2-b — un `REQUIRE` pouvait laisser le travail différé sur une pile morte [fondée, défaut réel]

**Verdict : fondée, et c'était un vrai défaut de mon test.** Le travail capturait les drapeaux
**par référence** ; un `REQUIRE` en échec déroulait la portée et laissait le fil de dépêche
tourner sur un cadre de pile détruit — une utilisation après libération dans le test lui-même.

**Correctif minimal** : la barrière est détenue par un `shared_ptr` que le travail capture **par
valeur**, donc elle survit à la portée ; et un garde l'ouvre **dans son destructeur**, donc tout
chemin de sortie — échec d'assertion compris — libère le travail sur de la mémoire vivante.

### R3-b — le compteur de changements était partagé et écrasé [fondée, défaut réel]

**Verdict : fondée, et c'était un vrai défaut.** `observed_changes.store(changes)` : chaque
lecteur **écrasait** le compteur avec son propre total, donc un seul lecteur chanceux pouvait
satisfaire une assertion censée valoir pour tous.

**Correctif minimal** : un compteur **par lecteur**, et le test vérifie le **minimum** — donc la
participation effective de chacun. La campagne de reconfiguration est de plus **bornée** par un
plafond de vingt fois le nombre demandé, en plus de son échéance, et la façon dont elle s'est
terminée est rapportée au lieu d'être cachée.

### R4 — conditions de validité de la borne [documentée]

La borne de quatre ancrages par lancement vaut **tant que** : les seuls appelants des quatre
mutateurs restent les trois lignes de `TitleState::CreateSubsystems` ; `SetGuestSystemTime` n'a
pas d'appelant ; `NtSetSystemTime` reste une souche et aucun autre export ne se met à appeler un
mutateur ; un seul titre est lancé par processus (chaque relance en ajoute trois) ; et rien
n'appelle un mutateur par trame, par vblank ou par fil invité. Rompre l'une de ces conditions
rompt la borne : un appelant par trame ajouterait soixante ancrages par seconde, environ 13 Ko
par minute — lent, mais plus constant. **Aucune libération introduite** : libérer un ancrage
qu'un lecteur détient encore rétablirait l'utilisation après libération que ce fichier évite.

## 15. Le correctif 0020, évalué pour lui-même (D-032, E)

Le porteur demande, puisque 0020 n'est pas la résolution du plantage, d'en évaluer séparément la
justification, les effets sur les autres opérations différées et l'intérêt du délai nul par
défaut. Sans le retirer ni le reconfigurer.

### 15.1 Les opérations concernées, énumérées

`CompleteDeferred` a exactement **quatre** appelants dans le SDK :

| Appelant | Opération du titre |
|---|---|
| `XAMDispatchPrompt` (deux sites) | afficher un dialogue système : message, sélecteur de périphérique, clavier |
| `XAMDispatchHeadless` | le même, répondu d'office en mode sans affichage |
| `EnumerateItems` | énumérer du contenu ou des périphériques (`XamEnumerate`) |
| `CreateAndMountContent` | créer ou ouvrir un contenu, et monter sa racine |

Le délai de 100 ms s'appliquait **à chacune**, inconditionnellement.

### 15.2 Justification, indépendante du plantage [V]

Elle tient sans invoquer le plantage :

- **Le délai était du temps mort pur.** Il ne faisait partie d'aucun contrat : le résultat est
  posé à `IO_PENDING` **avant** la mise en file, donc un titre qui scrute voit « en attente » quel
  que soit le délai. Le délai ne décidait que du moment où l'opération *avait lieu*.
- **Son coût est mesuré.** La création de contenu est passée de **115 ms à 1 ms**, puis à la même
  milliseconde. Et l'énumération se paie à chaque lot : une exécution d'essai en porte **quatre**,
  donc ~400 ms de pure attente au seul démarrage, pour des opérations qu'un titre attend avant de
  continuer.
- **Le mode sans affichage était particulièrement absurde** : `XAMDispatchHeadless` existe pour
  répondre d'office, et il dormait 100 ms avant de le faire.

### 15.3 Effets sur les autres opérations différées [V] pour la forme, [H] pour le ressenti

- **Énumération** : elle devient immédiate. C'est l'effet le plus large, et il va dans le sens du
  comportement console, où une énumération locale prend des millisecondes.
- **Dialogues** : un dialogue réellement montré à un humain prend le temps de l'humain ; le délai
  ne jouait que pour les réponses automatiques. Aucun effet négatif identifié. [H] faute d'avoir
  observé un dialogue dans un essai.
- **Création de contenu** : mesurée, décrite au §13.
- **Risque théorique inverse** : un titre qui compterait sur l'opération pour **ne pas** encore
  avoir eu lieu. Le sens dangereux est l'autre — achever **plus tard** que le titre ne l'attend —
  et c'est celui que l'ancien défaut aggravait. Aucun titre connu ne dépend de l'absence
  d'achèvement, et le contrat `IO_PENDING` synchrone tient toujours.
- **Seule conséquence observée du défaut nul** : l'échec du test 1931 en CI nº 142, c'est-à-dire
  un artefact de test — et la preuve que le délai a bien disparu.

### 15.4 Intérêt de conserver, et ce qui reste à arbitrer

**Recommandation : conserver 0020 avec le défaut nul.** Il retire un temps mort mesuré de quatre
opérations, ne modifie aucun contrat, et se révoque par une ligne de configuration sans
reconstruction — ce qui est précisément ce qui le rend acceptable.

Arbitrages, à rendre par le porteur :

1. **Le délai doit-il rester un réglage global**, ou devenir propre à chaque famille d'opération
   (dialogue, énumération, contenu) ? *Recommandation : global, jusqu'à preuve qu'un titre
   demande autrement.*
2. **Faut-il un délai non nul pour les dialogues**, pour forcer les titres dans leur chemin
   asynchrone ? *Recommandation : non. Le contrat `IO_PENDING` synchrone suffit à les y forcer.*
3. **Faut-il consigner le réglage dans la configuration de lancement**, pour que l'état soit
   explicite dans chaque journal plutôt qu'implicite dans le défaut ? *Recommandation : oui.*

**Ce que 0020 ne fait pas, et doit continuer de ne pas faire** : il ne monte rien de force, ne
simule aucun succès et n'ajoute aucun délai arbitraire. Il en retire un.

## 16. Les quatre lots du mandat J4 (D-033)

Les huit arbitrages C1–C5 et E1–E3 sont consignés en **D-033** par le porteur lui-même ; cette
section ne les redécide pas, elle rend compte de leur mise en œuvre. Chaque lot est soumis à la
relecture contradictoire indépendante avant validation.

### 16.1 LOT J4-CI — fiabilisation des tests

**La CI nº 145 a confirmé R3-b.** Run 47071224680 au commit `c144a27`, test 1398,
`clock_test.cpp:227`, `CHECK(few.observed_changes > 0)`, expansion `0 > 0`. La cause est celle que
la revue avait nommée : le compteur de changements était **partagé et écrasé** par chaque lecteur
(`store`, non `fetch_add`), donc un lecteur n'ayant rien vu effaçait un lecteur ayant vu. La
condition d'arrêt du rédacteur ne pouvait alors jamais se lire comme atteinte, la campagne allait
jusqu'à son échéance, et l'assertion portait sur un compteur à zéro.

**C'est la troisième fois qu'un de mes tests échoue en CI en passant localement** (nº 138 sur
`ec3c1f3`, nº 142 sur `c94fa68`, nº 145 sur `c144a27`). Les trois causes étaient dans le test, non
dans le code mesuré, et les trois étaient de la même nature : un test sensible au temps ou à
l'ordonnancement. La conclusion est consignée comme règle : **un contrôle local vert ne vaut pas
preuve**, et une propriété de concurrence ne se vérifie pas en espérant un entrelacement.

Traitement des réserves résiduelles :

| Réserve | Traitement |
|---|---|
| **R1-b** temporisation | La valeur **par défaut réelle** est lue **avant** que quoi que ce soit ne la pose (`Get() == 0`). Le compteur est **isolé par structure overlapped**, dans un anneau borné des 64 dernières : une opération concurrente ne peut plus déplacer la réponse d'une autre, ce qu'un total global ne pouvait pas promettre. Une structure jamais différée répond **-1**, et non un zéro qu'on pourrait lire comme « aucune attente ». Aucune mesure de durée réelle. |
| **R2-b** durée de vie | La barrière est détenue par un `shared_ptr` que le travail capture **par valeur** ; un garde l'ouvre **dans son destructeur** ; et un **second garde**, détruit après le premier, attend que la structure quitte `IO_PENDING` avant la fin de la portée — parce que le travail écrit aussi dans de la mémoire invitée que le harnais de test possède. Chemins normaux **et** chemins d'échec. |
| **R3-b** concurrence | **Deux validations distinctes.** (1) Le banc de charge, avec **comptabilisation individuelle** : chaque lecteur a son compteur, et le test vérifie le **minimum**, donc la participation de chacun ; la campagne est bornée par un plafond en plus de l'échéance, et la façon dont elle s'est terminée est **rapportée**, non affirmée. (2) Un **test déterministe** : l'horloge appelle désormais un crochet **à l'intérieur** de la fenêtre qu'un rédacteur ouvre — génération impaire, horloge hôte lue, ancrage non encore publié. Le test gare un lecteur, laisse le rédacteur atteindre la fenêtre, y relâche le lecteur, attend qu'il ait **commencé** sa lecture, puis vérifie que sa réponse se situe entre les deux lectures qui encadrent la fenêtre. Le lecteur est donc **prouvé** dans la fenêtre ; avec la fréquence divisée par deux — le sens qui ferait reculer le temps — l'assertion échoue sans le compteur de génération et tient avec. Le crochet est nul dans toute construction qui ne le pose pas. |
| **R4** documentation | **Erreur arithmétique corrigée** : soixante ancrages par seconde, 56 octets chacun, font 3 360 octets par seconde, **201 600 octets par minute, soit environ 197 Kio/minute** — et non les 13 Ko annoncés, faux d'un facteur quinze. Les cinq conditions de validité de la borne sont conservées. **Aucun mécanisme de libération introduit.** |

**Ce qui n'est pas acquis** : ces amendements ne sont **pas compilés**. L'essai utilisateur en
cours interdit la reconstruction, et une assertion qui n'a pas tourné n'est pas une assertion
vérifiée. Les critères d'acceptation du lot — tests reproductibles, aucun test désactivé, aucune
assertion affaiblie, CI verte sur le SHA soumis — ne pourront être constatés qu'après
autorisation de reconstruire.

### 16.2 LOT J4-REG — diagnostic du plantage interactif

La sonde privée `boot_probe_save.cpp` est écrite et attend la construction. Et l'audit par chaîne
(§16.3) apporte, sans qu'on le lui ait demandé, un résultat qui **change la priorité des
hypothèses** :

- **`sub_82FFA5E0` n'est pas incriminée** : sa chaîne de deux corps est un **faux positif
  démontré**, elle restaure ses registres et équilibre son cadre.
- `sub_83038050`, `sub_83035C50`, `sub_83036F90`, `sub_82F01328` ne sont **même pas candidats**.

Donc, dans ce modèle, **aucune fonction du chemin reconstruit statiquement ne perd de registre**.
La suspicion du §13.4 n'est pas confirmée et n'est pas reportée comme si elle l'était.

**Correction minimale envisageable : aucune, aujourd'hui.** Il n'y a pas de site fautif identifié,
donc rien à corriger. Les trois lectures restantes, et ce que chacune coûterait :

| Lecture | Correction envisageable | Portée et risques | Arbitrage requis |
|---|---|---|---|
| un appelé **transitif**, hors du chemin reconstruit | si c'est un fragment mal rattaché : le déclarer *chunk* de son parent (voie 0011 / G-6) | configuration des amorces ⇒ **nouvelle génération du code invité** ; risque de déplacer d'autres frontières | **oui**, avant toute régénération |
| un **appel indirect**, hors de portée du modèle | identifier la cible à l'exécution, puis comme ci-dessus | idem | **oui** |
| le chemin exécuté **n'est pas** celui reconstruit | aucune : refaire la reconstruction | nulle | non |

Aucune de ces voies n'est engagée. **Si la correction relève du découpage, elle exigera une
régénération, et je demanderai l'arbitrage avant de la préparer.** Aucune modification
supplémentaire de la couche de stockage n'est faite : il n'y a pas de preuve nouvelle qui la
justifie.

### 16.3 LOT J4-STATIC — l'outil existe et a tourné

`tools/chain_audit.py`, 19 tests synthétiques couvrant les douze cas demandés, câblé en
auto-test. Résultats complets au §8 de `docs/J4_STATIC_CHECK_FEASIBILITY.md`. En une ligne :
**26 012 candidats bruts → 102 violations démontrées, 1 389 faux positifs démontrés, 24 521
indéterminés, 0 non analysable**, sur 89 673 chaînes reconstituées. Les 2 234 rattachements
ambigus tombent en indéterminé, jamais en faux positif ; aucun saut en queue n'est compté comme
une continuation sans preuve.

### 16.4 LOT J4-DEFERRED — 0020 conservé, et rendu explicite

Conforme à E1–E3 : un réglage **global**, `kernel.deferred_overlapped_delay_ms`, **zéro par
défaut**, sans délai particulier pour les dialogues ni réglage par famille, et le comportement
antérieur se retrouve en portant la valeur à **100**, sans reconstruction.

- **Inscrit dans la configuration de lancement** : le fichier `wc2010.toml` du dossier privé porte
  désormais le réglage, avec la raison du choix et la façon de le révoquer. L'état cesse d'être
  implicite dans les défauts du SDK.
- **Journalisé au démarrage** : le répartiteur dit `deferred overlapped delay: N ms` **une fois
  par titre**, à sa construction. Aucune donnée privée, aucune répétition.
- **Les quatre opérations concernées** sont énumérées au §15.1 : deux chemins de dialogue, le
  dialogue sans affichage, l'énumération de contenu, la création et le montage de contenu.
- **Le contrat de complétion asynchrone n'est pas touché** : `CompleteOverlappedEx` écrit l'erreur
  étendue, puis la longueur, puis le **résultat en dernier**, sous barrière de publication, signale
  ensuite l'événement fourni par le titre et dépose l'APC si une routine de complétion est posée.
  0020 retire un sommeil ; il ne réordonne rien.
- **0020 n'est pas la résolution du plantage interactif**, et n'est pas présenté comme telle.

### 16.5 Un plantage précoce observé une fois, et ce qu'il n'est pas [V]

La quinzième fenêtre d'essai est morte en quelques secondes sur une signature **différente** de
celle des quatorze précédentes : lecture de l'adresse invitée **`0x00000004`**, fil
`XThreadB7FE6C0`, `lr 0x82050594`, `r3 = r31 = 0x8217D400`. C'est la famille « lecture à 0x04 sur
un autre fil » déjà aperçue en J3, où elle ne s'était produite qu'avec un binaire instrumenté
(§11.11).

Elle est survenue juste après l'ajout du fichier de configuration de lancement, donc la question
se posait. **Elle a été posée et tranchée** : trois essais contrôlés de 100 s — **deux avec** le
fichier, **un sans** — **aucun plantage**. La configuration de lancement n'est donc **pas** en
cause, et la corrélation d'un seul essai était fortuite. Les bibliothèques en service sont les
bibliothèques tracées, ce qui déplace l'ordonnancement : c'est cohérent avec une famille qui ne
s'était manifestée qu'instrumentée, et cela reste une **hypothèse**.

Compte des essais à cette heure : **seize fenêtres**, **quatorze plantages** — treize au point de
sauvegarde avec des registres identiques, et celui-ci, une fois, ailleurs.

## 17. LOT J4-REG — la cause racine du plantage interactif, mesurée (D-025, mandat A)

### 17.1 Scénario de reproduction déterministe [V]

Le porteur a décrit sa séquence : START, puis un écran annonçant que la sauvegarde automatique est
désactivée (« validation A — OK »), puis un appui sur X, puis l'arrêt du jeu. Cette information a
permis de **reproduire le défaut sans intervention humaine** : `/dev/uinput` est accessible, la
fenêtre du jeu est identifiable par l'IPC du compositeur, et la table de correspondance du SDK dit
que **la touche X du clavier est le bouton START** (`keybind_start = "X,Return"`), tandis que le
bouton X de la manette est la touche **L** et le bouton **A** les touches **Espace** ou
**point-virgule**.

Chronologie mesurée, une injection de START et rien d'autre :

| instant | fil | fait |
|---|---|---|
| `12:07:37.726` | travailleur | `no mount covers 'rmcsave:'` — la sonde du volume, attendue |
| `.743` | travailleur | **entrée** dans `XamContentCreateEx` |
| `.744` | différé | volume monté, **succès** |
| `.822` | travailleur | `XamContentClose` → **succès** |
| **`.004` (+2,2 s)** | **fil principal** | `sub_83030C88` rend la main avec **r1 224 octets plus bas** |
| `.004` | fil principal | `sub_83035C50` en hérite : **-224 octets** |
| `.004` | fil principal | `SIGSEGV`, lecture de l'adresse invitée 0 dans `sub_83036F90 +0x78` |

**Contrôle sans aucune entrée** : 300 s, **aucun plantage, aucune vérification de sauvegarde,
aucun déséquilibre de pile**. Avec l'injection de START : plantage, deux fois sur deux, aux mêmes
adresses et aux mêmes valeurs. Le défaut est donc **déclenché par l'interaction** et
**déterministe**.

**Une correction à apporter à la lecture du porteur** : le plantage survient **2,2 s après la
vérification de sauvegarde, sans qu'aucune autre touche soit nécessaire**, et sur le **fil
principal** alors que les appels de contenu sont sur un travailleur. L'appui sur X coïncide avec
l'arrêt ; il ne le provoque pas. **Appuyer sur A ne devrait donc pas permettre de franchir
l'écran** — ce qui reste à vérifier, et ce n'est pas la voie de sortie.

### 17.2 La première divergence effective [V]

C'est **le pointeur de pile**, et non un registre :

```
save probe: sub_83030C88 left the stack pointer at 0x7018d5f0, it was 0x7018d6d0 (-224 bytes)
save probe: sub_83035C50 left the stack pointer at 0x7018d680, it was 0x7018d760 (-224 bytes)
```

`sub_83035C50` est **saine** : son corps alloue 144 octets et en rend 144. Elle hérite simplement
du déséquilibre de son appelée. `sub_83030C88` alloue `stwu r1,-224(r1)` et **rend la main sans
libérer**.

La perte de `r29` et `r30` (tous deux nuls au plantage) est une **conséquence** : la zone de
sauvegarde du millicode est adressée par rapport à `r1`, donc un `r1` déplacé fait restaurer les
registres depuis la mauvaise mémoire. C'est l'inverse de l'ordre que je supposais au §13.4.

**`sub_82FFA5E0` est exonérée par la mesure** : son `+96 octets` est sa seconde moitié
(`sub_82FFA610`) qui libère le cadre alloué par la première — un couple correct. Le §13.4
soupçonnait cette fonction ; la mesure la met hors de cause, comme l'audit par chaîne l'avait
indiqué.

### 17.3 Pourquoi `sub_83030C88` ne libère pas [V]

Elle est **découpée par deux amorces de pointeurs**, et le découpage vient des données du jeu :

```
fifadllzf_pointers.toml:7893:  0x83030EB0 = { name = "sub_83030EB0" }  # data @0x824D1D28
fifadllzf_pointers.toml:7894:  0x83030ED0 = { name = "sub_83030ED0" }  # data @0x824D1D2C
```

Deux mots **adjacents** de la donnée pointent au milieu de cette fonction : c'est la forme d'une
**table de saut**. Les trois morceaux, lus dans le code généré :

| morceau | étendue | instructions | alloue | libère | restaure | sorties |
|---|---|---|---|---|---|---|
| `sub_83030C88` | 552 o | **167** (668 o) | **224** | une fois | millicode ×1 | 2 sauts en queue + **1 `return` nu** |
| `sub_83030EB0` | 32 o | 8 | — | — | — | 1 saut en queue |
| `sub_83030ED0` | 120 o | 29 | — | **224** | millicode ×1 | 1 `return` |

Le corps du premier morceau porte **167 instructions pour une étendue déclarée de 138 mots** : il
court donc au-delà de ses bornes, et il contient un **`return` nu** — une sortie qui rend la main
**sans l'épilogue**, exactement le défaut nommé au §11.7. L'épilogue (libération des 224 octets et
restauration) vit dans le **troisième** morceau.

**C'est la famille de défauts de J3**, sur un chemin exécuté : même forme que celle que 0007,
0008, 0010 ont traitée cas par cas et que **0011 + G-6** traitent à la racine en rattachant les
morceaux à leur parent.

### 17.4 Ce que l'audit par chaîne avait dit, et ce que cela enseigne [V]

`chain_audit.py` classait `sub_83030C88` en **« indéterminé »** — ni violation démontrée, ni faux
positif. **L'outil ne l'avait donc pas blanchie**, et la consigne du porteur — ne tenir aucune
fonction pour innocente sur la seule absence de signalement — était exactement juste : le vrai
défaut se trouvait dans le seau des 24 521 indéterminés, pas dans celui des 102 violations.

### 17.5 La correction envisagée, sa portée, ses risques, ses conditions de validation

**Correction minimale** : déclarer les deux morceaux *chunks* de leur parent, dans la surcharge
privée du module — la voie 1 déjà éprouvée en J3 (D-029, G-6) et mise en œuvre par 0011 :

```toml
0x83030EB0 = { name = "sub_83030EB0", parent = 0x83030C88 }
0x83030ED0 = { name = "sub_83030ED0", parent = 0x83030C88 }
```

**Portée** : deux entrées, une région. Aucune autre amorce touchée, aucune modification du
générateur, aucun correctif SDK nouveau — 0011 fait déjà le travail.

**Elle exige une nouvelle génération du code invité** pour le module `fifadllzf`, donc un
**arbitrage préalable du porteur**, un bureau au repos le temps de l'étape, et une réédition de
liens de l'hôte.

**Risques, et ce qui les borne** :

1. *Les morceaux sont probablement des cibles d'appel indirect* (table de saut). Un *chunk*
   conserve son propre corps et son enregistrement : un appel indirect continue de résoudre.
   C'est l'exigence J3-14, et les tests de 0011 la couvrent.
2. *Absorber du code qui n'est pas celui du parent.* 0011 n'exempte un morceau que pour **son
   parent déclaré** (correction demandée par D-030) ; les autres fonctions continuent de s'arrêter
   dessus.
3. *Une régénération régénère tout.* Bornée par les quatre jalons restaurables et par le **mode
   différentiel** de `chain_audit.py` : la comparaison avant/après dira les anomalies nouvelles,
   disparues et reclassées — c'est précisément l'usage prévu par C4.
4. *Le découpage peut cacher d'autres sorties sans épilogue* dans la même région. La sonde le dira
   après régénération.

**Conditions de validation, à remplir toutes** :

1. `chain_audit.py --against` la base : la chaîne de `sub_83030C88` quitte « indéterminé », et
   **aucune violation nouvelle** ailleurs.
2. La sonde mesure `sub_83030C88` rendant la main **équilibrée**.
3. Le scénario START injecté ne plante plus, et le jeu **franchit l'écran**.
4. La suite du SDK reste verte, et la CI GitHub verte sur le SHA soumis.
5. Le jalon en cours reste restaurable octet pour octet.

**Voie 2 (repli)** : garantir la libération sur chaque sortie d'un morceau. Elle touche le
générateur et reste le repli prévu par D-029 — non engagée.

## 18. Après G-7 : la nouvelle frontière, et ce que les saccades ne sont pas

### 18.1 G-7 a franchi la frontière de J4 [V, validation humaine]

Le porteur a constaté, écran en main : menu principal atteint, navigation fonctionnelle, menus
fluides, **sélection des équipes réussie, lancement du match réussi**. Les 224 octets de cadre
jamais rendus par `sub_83030C88` étaient donc bien ce qui arrêtait le jeu (§17). Consigné en
D-034 ; jalon `j4-g7-menus-2026-12-03` (commit `64c27b1`, arbre généré `0312e941…`, course B2
`b2-run-20261203T115405Z`).

Le différentiel de `chain_audit` sur la régénération : **0 anomalie nouvelle, 1 disparue —
`sub_83030C88` —, 0 reclassée**, une chaîne propre de plus et un rattachement ambigu de moins.
Chirurgical. Et son silence ne vaut pas innocuité : S1 à S6 restent ouvertes.

### 18.2 Le plantage du chargement de match : une autre signature [V]

| | plantage de l'écran de sauvegarde (résolu) | plantage du chargement de match |
|---|---|---|
| adresse lue | `0x00000000` | **`0x00000009`** |
| fonction fautive | `sub_83036F90 +0x78` | **`sub_833AD590`** |
| `lr` | `0x830380A8` | **`0x833AD5E4`** |
| registres au plantage | `r3=0`, `r29=0`, `r30=0` | `r3=0xB8FB8D60`, `r4=0xB8FB8DE0`, `r29=0x83A80000`, `r30=5`, **`r31=1`** |
| pile | **déséquilibrée de 224 octets** | **équilibrée** — les 4 écarts relevés sont tous le couple bénin `sub_82FFA610 +96` |

**Ce n'est donc pas la même famille**, et rien ne permet de le présumer. Le code hôte fautif,
désassemblé, calcule un accès de tableau :

```
mov 0x20(%r14),%eax      ; un registre invité
mov (%rbx,%rax,1),%eax   ; charge une valeur  -> 2
bswap / shl $0x2         ; (valeur << 2)      -> 8
add 0xf8(%r14),%eax      ; + r31              -> r31 = 1
>> mov (%rbx,%rax,1),%edi ; lecture de l'adresse invitée 9 : faute
```

`0xf8` est l'emplacement de `r31` dans le contexte invité (mesuré par 0009). **`r31` vaut 1 là où
le code attend une adresse de base** : une table indexée dont la base est un entier. Ce n'est pas
un cadre perdu ; c'est un registre qui ne contient pas ce que le code suppose.

La pile symbolisée nomme les appelantes : `sub_833C9CD8` → `sub_833B1650` → `sub_833A3F98` →
… → `sub_833AD590`. La sonde est étendue à cette chaîne et attend une reproduction.

**Contexte, et ce qu'il ne prouve pas** : juste avant le plantage, le titre sonde une longue liste
d'actifs de scène (`d:\data\sceneassets\banner\…`, `accessory`, `hair`, `fx`) et des `*.ast`, tous
en `0xc000003a` — le dossier n'existe pas dans l'image. C'est la **même forme de surcharge libre**
qu'au §12.2 : le jeu sonde un fichier libre, ne le trouve pas, et lit l'archive. Rien n'établit
que ces échecs causent le plantage, et rien ne l'exclut.

### 18.3 Les saccades : ce que la mesure écarte déjà [V]

Mesure sur **2 451 secondes** de la session du porteur, par le compteur de 0015 :

| | |
|---|---|
| cadence médiane | **61,0 images/s** |
| temps de trame médian | **16,4 ms** |
| p95 médian | **17,4 ms** |
| secondes sous 58 images/s | **31 sur 2 451** (1,3 %) |
| pires secondes | 102,5 ms avec **641 dessins/trame** ; 54,5 ms avec 133 ; 50,6 ms avec 288 |

**La présentation n'est pas en cause** : elle tient 61 Hz régulier, en phase de menu comme en
phase chargée, et les rares creux coïncident avec des **pointes de dessins** (641 contre 56
habituellement), c'est-à-dire des scènes ou des chargements lourds — pas un défaut de cadence.

Le porteur distingue **menus fluides** et **vidéo saccadée**. Avec 61 Hz dans les deux cas, la
différence ne peut pas être la cadence de présentation : elle est dans le **renouvellement du
contenu** — à quelle fréquence une *nouvelle* image est produite — ou dans l'alimentation audio.
Aucune des deux n'est mesurée aujourd'hui.

**Les quatre axes du mandat, et leur état** :

| Axe | État |
|---|---|
| cadence de présentation | **mesurée** : 61 Hz, stable [V] |
| renouvellement effectif du contenu | **non mesuré** — demande un compteur d'images distinctes |
| cadence de décodage vidéo | **non mesurée** |
| alimentation des tampons audio et synchronisation | **non mesurée** |

Aucune optimisation n'est engagée : il n'y a rien à optimiser avant d'avoir distingué ces axes.

### 18.4 L'origine de `r31 = 1`, établie statiquement [V]

La sonde étendue n'a rien dit sur la chaîne de chargement : ses quatre crochets ajoutés ne
vérifiaient rien, parce que la vérification n'était armée que pendant le passage de
`sub_83038050`. **C'est un défaut de la sonde, pas une absence de défaut du titre** ; il est
corrigé — ce qu'un appelé doit à son appelant (le pointeur de pile et r28 à r31 tels qu'il les a
reçus) est dû sur tous les chemins, donc vérifié sur tous les chemins.

La question se résout cependant **sans nouvelle exécution**, par lecture du code généré.

**`sub_833AD590` pose `r31` elle-même** :

```
+0x014  lis  r11,-31849        ; r11 = 0x83570000
+0x018  addi r31,r11,-14084    ; r31 = 0x8356C8FC  -- la base d'une table de pointeurs
+0x020  lwzx r8,r9,r31         ; lit l'entrée [index*4 + base]
+0x050  bl 0x833ad4c8          ; *** le seul appel avant la faute ***
+0x05c  lwzx r9,r10,r31        ; <-- FAUTE : r31 vaut 1, plus 0x8356C8FC
+0x064  bctrl                  ; l'appel indirect que la table sert
```

Entre la pose de `r31` et la lecture fautive il y a **un seul appel**, `bl 0x833ad4c8`. Donc
**`sub_833AD4C8` n'a pas rendu `r31`**. Au plantage, `r30 = 5` et `r31 = 1` : les valeurs de
travail d'une boucle, pas celles qui avaient été sauvegardées.

**Pourquoi**, lu dans la région :

| morceau | étendue | instr. | écrit | sauvegarde pile | restaure pile | saut en queue |
|---|---|---|---|---|---|---|
| `sub_833AD4C8` | 60 o | 20 | r30, r31 | `std r30,-16(r1)`, `std r31,-8(r1)` | `ld r30`, `ld r31` | → `sub_833AD504` |
| `sub_833AD504` | 28 o | 7 | — | — | — | → `sub_833AD520` |
| `sub_833AD520` | 112 o | 28 | r30, r31 | **aucune** | `ld r30,-16(r1)`, `ld r31,-8(r1)` | → `sub_833AD504` |

Une seule fonction d'origine va de `0x833AD4C8` à `0x833AD590`. Elle sauvegarde `r30`/`r31` à
l'entrée et les restaure à ses sorties — mais **ses sorties sont réparties sur deux fragments**,
et les fragments sont des fonctions C++ distinctes reliées par des sauts en queue. Mieux : les
morceaux `520` et `504` se renvoient l'un à l'autre, c'est-à-dire que **la boucle de la fonction
d'origine est devenue un cycle de sauts en queue**. `sub_833AD520` ne porte que des
*restaurations* : il dépend de la sauvegarde faite par `4C8`. Sur le chemin emprunté, la main
revient à l'appelante **sans que ces restaurations aient été exécutées**.

**Même famille que J3 et G-7, dans une nouvelle région**, et le découpage vient encore d'une
amorce : `0x833AD520` est déclarée dans le fichier des pointeurs (`# code lis @0x83318440`).
`0x833AD504` n'y est pas.

**Et l'audit par chaîne ne signale aucun des trois morceaux** (« continué dans, ou propre »),
tandis qu'il classe l'appelante `sub_833AD590` en « indéterminé ». C'est la **deuxième fois** que
le vrai défaut se trouve hors du seau des violations : la consigne du porteur — ne tenir aucune
fonction pour innocente sur l'absence de signalement — se vérifie à nouveau.

### 18.5 La correction, et un choix de méthode à arbitrer

**Correction minimale pour cette région**, même forme que G-7, **non appliquée** :

```toml
0x833AD4C8 = { end = 0x833AD590, name = "sub_833AD4C8" }
0x833AD504 = { name = "sub_833AD504", parent = 0x833AD4C8 }
0x833AD520 = { name = "sub_833AD520", parent = 0x833AD4C8 }
```

Elle exige **une nouvelle régénération**, donc un arbitrage. Deux méthodes s'offrent :

**(a) Région par région.** Appliquer ces trois lignes, régénérer, valider. Simple, borné,
mais chaque nouvelle frontière de la même famille coûtera une régénération.

**(b) Énumérer d'abord la forme, puis une seule régénération.** La forme est désormais précise :
*une chaîne de fragments où la sauvegarde d'un registre non volatil est dans un morceau et sa
restauration dans un autre, les morceaux étant reliés par des sauts en queue, avec au moins une
sortie qui ne passe pas par la restauration.* C'est exactement ce que `chain_audit` saurait
énumérer **une fois les réserves S1, S2 et S4 traitées** (chaque chemin de sortie considéré, le
déplacement de pile suivi, toutes les sorties examinées). Je produirais la liste **avec ses
preuves**, le porteur arbitrerait l'ensemble, et une seule régénération couvrirait les régions
retenues — sans transformation massive, puisque chaque entrée serait justifiée par la même mesure.

**Recommandation : (b)**, parce que la frontière actuelle n'est pas la dernière de cette famille
et que chaque régénération demande un bureau au repos. Mais (a) est plus rapide si l'objectif est
de voir le premier match aujourd'hui.

## 19. G-8 : origine, étendue, correction proposée (D-035, conditions 3 et 7)

### 19.1 Origine de chaque fragment [V]

| adresse | d'où elle vient | référencée par |
|---|---|---|
| `0x833AD4C8` | **découverte par le générateur** — déclarée nulle part : c'est un vrai début de fonction | appelée par `sub_833AD590` |
| `0x833AD504` | **ma propre surcharge autofix** (`autofix/fifadllzf.toml`), ajoutée par une étape `seed`/`bound` de J2–J3 — ni le jeu, ni le projet A | **un branchement direct** du code d'origine, et les sauts en queue des deux autres morceaux |
| `0x833AD520` | **moisson de pointeurs** : `# code lis @0x83318440`, une adresse matérialisée par une paire `lis`/`addi` — donc plausiblement une cible d'appel indirect | un saut en queue de `sub_833AD504` ; **aucun branchement direct** |
| `0x833AD590` | découverte par le générateur : la fonction suivante, avec son propre prologue | — |

**Un fait à ne pas masquer** : l'une des deux coupures est **la mienne**. Une partie de cette
famille de défauts n'est donc pas imputable aux données du jeu mais à la surcharge que nous avons
construite — ce qui ne change pas la correction, mais change la lecture.

### 19.2 Étendue [V]

Les trois fragments **pavent la région exactement** :

```
0x833AD4C8 + 60  = 0x833AD504
0x833AD504 + 28  = 0x833AD520
0x833AD520 + 112 = 0x833AD590
```

La fonction d'origine couvre donc **200 octets** (`0xC8`), de `0x833AD4C8` à `0x833AD590`
exclu. `end = 0x833AD590` est exact, et l'`end` explicite est nécessaire pour la même raison
qu'en J3 et en G-7 : sans lui, la normalisation abaisse l'étendue au premier start suivant.

### 19.3 Correction proposée, non appliquée

```toml
0x833AD4C8 = { end = 0x833AD590, name = "sub_833AD4C8" }
0x833AD504 = { name = "sub_833AD504", parent = 0x833AD4C8 }
0x833AD520 = { name = "sub_833AD520", parent = 0x833AD4C8 }
```

**Aucune amorce supprimée.** Les deux morceaux gardent leur corps et leur enregistrement, donc le
branchement direct vers `0x833AD504` devient un saut interne partageant le cadre, et
`0x833AD520` reste résoluble si un appel indirect l'atteint — ce que la paire `lis`/`addi` de
`0x83318440` rend plausible et que rien ne permet d'exclure.

**Risques, et ce qui les borne** — les mêmes qu'en G-7, plus un :

1. `0x833AD520` **pourrait être une cible d'appel indirect** : le mécanisme de *chunk* la préserve
   (exigence J3-14, couverte par les tests de 0011).
2. Absorber du code étranger : 0011 n'exempte que pour le **parent déclaré** (D-030).
3. Une régénération régénère tout : bornée par les **cinq jalons** et par le mode différentiel,
   qui a déjà prouvé sa précision sur G-7 (0 nouvelle, 1 disparue, 0 reclassée).
4. **La région contient une boucle devenue un cycle de sauts en queue.** Le rattachement la rend
   interne ; c'est le cas que 0011 traite, mais c'est la première fois qu'il rencontre un cycle.
   À surveiller au différentiel.

**Conditions de validation** : différentiel sans violation nouvelle ; la sonde — désormais
correctement armée — mesure `sub_833AD4C8` rendant `r30` et `r31` **tels qu'elle les a reçus** ;
le chargement du match aboutit ; suite SDK verte ; jalon restaurable.

### 19.4 Pourquoi je recommande le repli sur l'option A

L'énumération de l'option B demande un moteur par chemins **sûr**, et le §9 de l'étude de
faisabilité dit où il en est : deux défauts réels corrigés, et une limite structurelle — les
fragments **dupliquent les blocs partagés**, donc un espace d'adresses plat confond deux corps. Le
modèle juste est un graphe **par corps** relié par les sauts en queue : une refonte, pas un
ajustement.

Le porteur a prévu ce cas. **Je recommande l'option A, limitée à G-8**, pour atteindre le premier
match, et de garder l'énumération comme travail suivant — avec un moteur dont la justesse sera
démontrée sur les trois cas de référence J3, G-7 et G-8 **avant** de produire une liste.

## 20. G-8 appliquée : validation technique point par point (D-025, mandat C)

### 20.1 La configuration, et son étendue finale [V]

Méthode de G-7, dans l'ordre qui compte : **fragments d'abord**, parent ensuite. Les deux passes
rapportent **« 0 ends lowered »** — la normalisation enjambe les *chunks* du même parent, ce
qu'un ordre inverse ne donnait pas. Étendue finale écrite : `end = 0x833AD590`, exacte au pavage
des trois fragments (60 + 28 + 112 = 200 octets). **Aucune amorce supprimée.**

### 20.2 Le code régénéré, propriété par propriété [V]

| exigence du mandat | constat |
|---|---|
| **conservation de `r30` et `r31`** | le parent **sauvegarde** (`std r30,-16(r1)`, `std r31,-8(r1)`) **et restaure** (`ld r30`, `ld r31`) dans le même corps |
| **équilibre du pointeur de pile** | la fonction n'allouait pas de cadre (`stwu` absent) : elle sauvegarde dans la zone de son appelant, et l'équilibre est trivialement tenu |
| **restitution de la boucle d'origine** | `bdnz` est devenu **`if (ctx.ctr.u32 != 0) goto loc_833AD4DC;`** — un branchement interne, dans le même corps |
| **sauts en queue devenus branchements internes** | le parent passe de **1 saut en queue à 0**, et de **0 à 7 étiquettes internes** ; 50 instructions contre 20 |
| **accessibilité des épilogues** | la seule instruction de sortie du corps est `blr`, atteinte après les deux restaurations |
| **aucune sortie prématurée nouvelle** | un seul `return;` nu, **légitime** : il suit immédiatement `ld r30` / `ld r31` / `blr` |
| **conservation des entrées indirectes** | les deux morceaux gardent leur corps et leur enregistrement ; leurs corps sont **inchangés au bit près** (§20.3) |

### 20.3 Les différences hors de la région [V]

Comparaison **fonction par fonction** des deux arbres générés, avant et après :

```
corps : 103 679 avant, 103 679 après
seulement avant : 0
seulement après : 0
changés        : 1  —  sub_833AD4C8
```

**Un seul corps a changé sur 103 679.** Les 676 fichiers qui diffèrent sur 687 ne sont que du
**repartitionnement** (`codegen.partition.json`, les en-têtes `wc2010_funcs.N.h`) : la comparaison
par fichier est trompeuse, la comparaison par fonction est la bonne.

### 20.4 Le différentiel, et le signal nouveau qu'il faut expliquer [V]

Même moteur des deux côtés, l'arbre d'avant conservé et relu :

```
pre-existing: 24981
new: 1: sub_833AD504
gone: 1: sub_833AD4C8
reclassified: 0
```

**La disparition** est celle attendue : la chaîne de `sub_833AD4C8`, « indéterminée » sur trois
corps, devient une chaîne propre d'un seul corps.

**L'apparition demande une explication, et elle en a une** : le parent ne saute plus en queue vers
`sub_833AD504`, donc ce morceau n'est plus « continué dans » et devient **une tête de chaîne à
lui seul** (`504` → `520`, avec le cycle). Jugé **hors contexte**, un *chunk* ne peut pas être
équilibré : son corps dépend du cadre de son parent par construction. Et son corps est
**inchangé au bit près** — la comparaison par fonction le prouve. Rien n'a empiré ; seul le
contexte de classement a changé.

**Ce que cela révèle, et qui va au chantier de l'option B** : `chain_audit` **ne lit pas les
déclarations `parent` de la configuration**. Il juge donc un *chunk* isolément alors que le
modèle juste le rattacherait à la chaîne de son parent. C'est une lacune à combler avec S1 à S6,
et elle produira ce signal à chaque rattachement futur.

### 20.5 Ce qui reste à constater

- **Contrôles B2** : deux constats, **les mêmes qu'avant G-8** — `guard-written-outside` (44, le
  cache du navigateur) et `c21-not-met` avec **4 messages du constructeur et 2 sites, inchangés**.
  `entry_diagnostics` passe de 49 à 51, soit exactement les deux entrées déclarées.
- **Suite SDK** : inchangée, 2 273 tests verts à la dernière construction du SDK ; cette passe
  n'a reconstruit que l'hôte.
- **CI GitHub sur le SHA soumis** : **non vérifiée par moi** — je n'ai pas d'accès à l'API.
- **Validation fonctionnelle** : le binaire instrumenté est prêt
  (`libwc2010_fifadllzf.so` `601facce…`) ; il faut une reproduction du parcours jusqu'au
  chargement du match.

## 21. Le match figé : ce que la mesure établit, et ce qu'elle élimine (D-036, mandat B)

Mesures prises **sur le processus vivant**, pendant que le match du porteur restait figé — une
occasion qui aurait coûté une manipulation de plus si je l'avais laissée passer.

### 21.1 Conservation de `r30` et `r31` après G-8 [V]

La sonde vérifie désormais le pointeur de pile et `r28`–`r31` **sur tous les chemins**, et non plus
seulement pendant le passage d'une chaîne. Sur cette session :

- **aucun** signalement « did not give rXX back » ;
- aucun déséquilibre autre que le couple bénin `sub_82FFA610 +96` (4 400 occurrences, c'est un
  chemin chaud) ;
- **`sub_833AD4C8` n'apparaît pas une seule fois** dans les signalements.

### 21.2 Les cinq grandeurs du mandat, mesurées séparément

| grandeur | mesure |
|---|---|
| **images présentées** | **61,0 par seconde**, temps de trame 16,7 ms médian, p95 17,3 ms |
| **appels de dessin** | **872,5 par trame** — contre 56 aux menus et 2 927/4 021 pendant le chargement |
| **variation du contenu dessiné** | le nombre de dessins est **constant à 0,3 près** pendant des minutes |
| **chronomètre du match** | avance (observation du porteur) |
| **positions et animations** | **aucun mouvement** (observation du porteur) |

### 21.3 Les fils, leur activité et leurs attentes [V]

66 fils. Sur 6 secondes de mesure, et confirmé par un profil `perf` de 45 s :

| fil | CPU | état | où |
|---|---|---|---|
| RenderThread | **99,8 %** | **R** | 31 % des échantillons dans `sub_82724130` — l'**attente temporisée** (repli `db16cyc`, seuil 5000) |
| Main XThread | **99,3 %** | **R** | ~22 % en lecture d'horloge ; **4,9 % dans `sub_826C09F0`** |
| GPU Commands | 34,8 % | S | écritures de registres Xenos — **contre 2 à 4 % aux menus** |
| RwAudioCore Dac | 15,8 % | S | `sub_82F97B98` |
| Job Manager ×4 | **13 % au total** | S | quasi inactifs |
| InputThread | 0,5 % | S | — |

### 21.4 Ce que cela élimine, et ce qui reste

| hypothèse du mandat | état |
|---|---|
| **simulation des joueurs inactive** | **écartée** : `sub_826C09F0`, 637 instructions, est du **calcul vectoriel** — `vmsum3fp128` 20, `vmulfp128` 24, `stvx128` 47, `lfs`/`stfs` 93, `fcmpu` 29 — sans aucun `db16cyc` : c'est du travail, pas une attente. Le fil principal l'exécute en continu. |
| **simulation active mais rendu figé** | **écartée** : 61 images/s et **872,5 appels de dessin par trame**. Le rendu n'est pas figé ; il soumet une scène complète. |
| **fil de simulation en attente** | **partiellement écartée** : le fil principal n'attend pas (il calcule) ; le fil de rendu attend, mais son attente **aboutit normalement** — `sub_82735D80`, le chemin de dépassement du seuil 5000, est **absent du profil** (0 échantillon). |
| **commandes non transmises à la simulation** | **mesurée comme sans effet** : injection du stick gauche (A/D/W/S) et du bouton A dans le match figé — dessins par trame **872,2 → 872,6**, aucun changement. |
| **événement d'engagement non déclenché** | **ouverte, et la plus compatible** avec un nombre de dessins constant à 0,3 près : la même scène est soumise à chaque trame. |
| **système d'animation bloqué** | **ouverte** |
| **état interne incohérent** | **ouverte** |
| **défaut de synchronisation ou de temporisation** | **ouverte**, mais pas du côté du rendu |

**Fonctions non implémentées pendant le match : aucune.** Les quatre seules du journal sont au
démarrage (`IoDismountVolumeByFileHandle`, `XeKeysConsolePrivateKeySign`, `XLiveBaseUnk58046`,
`XamBackgroundDownloadSetMode`). **Aucune anomalie de registre ni de pile.** Les 41 échecs
d'ouverture de fichier sont tous du motif « surcharge libre » déjà établi au §12.2 — dont un
`d:\data\sceneassets\hirezcrowd\`, à rapprocher des clignotements de tribunes.

### 21.5 Ce qu'il faut mesurer ensuite, et pourquoi cela demande une reproduction

Il manque des **cadences**, que ni `perf` ni `/proc` ne donnent : combien de fois par seconde la
simulation est appelée, combien de fois l'attente du rendu est satisfaite, et **si le titre
interroge les manettes**. Deux instruments sont donc préparés :

- la sonde privée compte, **une fois par seconde**, les appels à `sub_826C09F0` (le calcul),
  `sub_82724130` et `sub_82735D80` (l'attente et son dépassement), `sub_82732790` (l'appelante) ;
- un correctif de diagnostic du SDK compte les appels à `XamInputGetState` — si le titre
  n'interroge pas les manettes, « commandes non transmises » cesse d'être une hypothèse.

Le mode piles d'appel de `perf` refuse de s'ouvrir sur cette machine (le mode plat fonctionne), ce
qui prive d'une voie moins coûteuse. Ces compteurs exigent une reconstruction, donc **une
reproduction du parcours** une fois le binaire prêt.

### 21.6 Deux cadences mesurées, et une correction que je dois à mes propres conclusions [V]

Deux instruments ont été construits — des compteurs dans la sonde privée et un correctif de
diagnostic (0021) qui dit, une fois par seconde, combien de fois le titre a interrogé les manettes
et **ce qu'on lui a répondu**. Ils ont été validés sans solliciter le porteur, et ils livrent deux
résultats.

**L'attente du fil de rendu est un vrai tourniquet** :

| fonction | appels par seconde |
|---|---|
| `sub_82724130` — l'attente temporisée | **23 871 856** |
| `sub_82732790` — son appelante | **60** |
| `sub_82735D80` — le chemin de dépassement | **0** |

L'appelante tourne **une fois par trame** et l'attente est appelée **environ 400 000 fois par
trame**. C'est la mesure qui manquait au sujet de `db16cyc` : sur la console, chaque tour de ce
repli coûte quelque 512 cycles ; chez nous il ne produit aucun code, donc la boucle tourne des
centaines de milliers de fois là où la console en faisait quelques centaines. **Le dépassement du
seuil n'est jamais atteint** : l'attente aboutit, elle coûte simplement très cher.

**Et une correction que je dois à mes propres conclusions.** Le titre **interroge bien les
manettes, 62 fois par seconde** — « commandes non transmises » est donc faux au niveau de
l'interrogation. Mais la trace dit aussi ceci : fenêtre focalisée, **touche X maintenue cinq
secondes**, **sept rapports consécutifs** annonçant `buttons 0x0000`. **Mes injections clavier
n'atteignent jamais le titre.**

La cause est lue dans le SDK : `ChooseDeviceLocked` retient **un seul périphérique par
utilisateur** — le dernier actif, sinon le premier — il ne fusionne pas les pads. Une **manette
Microsoft physique** est branchée (`/dev/input/js0`), et c'est elle qui occupe l'utilisateur 0.

**Ce que cela invalide dans ce que j'ai écrit** : au §17.1 j'ai présenté le plantage de l'écran de
sauvegarde comme **déclenché par l'interaction**, sur la base de deux exécutions où j'injectais
START et d'un contrôle sans entrée. Puisque mes injections n'arrivaient pas, **cette attribution
n'est pas établie** : les deux plantages ont eu lieu *sans* entrée effective. Le reste du §17 — la
chaîne mesurée, les 224 octets, la cause racine — ne dépend pas de ce point et reste acquis. Mais
le scénario « START déclenche » doit être retiré, et il l'est ici.

**Ce qu'il reste à savoir, et qui demande le porteur** : lorsque *sa* manette est pressée, le titre
en est-il informé ? Un seul essai le dira — maintenir un bouton quelques secondes pendant que la
trace tourne.

## 22. Les joueurs absents : ce que la mesure a déjà éliminé, et l'instrument qui reste (mandat du 3 décembre)

Le porteur a demandé d'établir la cause **avant** toute correction, en distinguant cinq
lectures : pas d'instanciation des joueurs, défaut de chargement des modèles ou des ressources,
défaut d'initialisation des entités du match, défaut de rendu de joueurs pourtant présents dans
la simulation, blocage de l'état d'engagement. Il a aussi demandé de vérifier la caméra, et
rappelé que ni les 61 images par seconde ni les dessins par trame ne démontrent la présence des
joueurs. Voici l'état, séparé entre ce qui est mesuré et ce qui reste ouvert.

### 22.1 Les commandes arrivent bien au titre

Mesure, correctif 0021, pendant l'essai : 840 rapports `buttons 0x0000`, **11 rapports
`0x1000` (A)** et **4 rapports `0x4000` (X)**, et **253 rapports avec le stick gauche hors de la
zone morte** (par exemple `1736/-752`, `623/-83`). La lecture « les commandes ne sont pas
transmises » est **écartée** : le titre reçoit les boutons et les axes.

À noter, sans rapport avec l'absence des joueurs : au repos le stick est rapporté **non nul**
(`-454/-329` à gauche, `0/1092` à droite). C'est une dérive de la manette physique, transmise
telle quelle. Elle n'explique rien ici, mais elle est réelle et il faudra en tenir compte dès
que le jeu répondra aux commandes.

### 22.2 L'extraction du disque est complète

Vérification contre l'identification J0 : **49 fichiers sur 49**, et les 23 entrées racine du
disque sont toutes présentes. Le disque lui-même n'a pas de répertoire `data\sceneassets` : les
ressources vivent dans `data0.big` à `data8.big`. Les échecs d'ouverture de fichiers libres
(`sceneassets\hair`, `accessory`, `banner`, `fx`, `hirezcrowd`, `loc\locale.bh`) sont donc le
comportement normal d'un moteur EA qui cherche d'abord une surcharge en fichier libre. La
lecture « ressources absentes de l'extraction » est **écartée**.

### 22.3 Aucune trame n'est jetée, aucun dessin n'est refusé par le pilote

Mesures 0015 et 0017 sur l'essai : **61 images présentées par seconde**, temps de trame médian
16,7 ms, p95 17,4 ms ; **0 trame écartée** pour pipeline provisoire sur toute la session (une
seule occurrence, à 15:46:37, avant le match) ; **aucun** message d'échec de dessin côté pilote.

*Rectification.* Un premier relevé de ma part a lu 1 165 occurrences de « skipped for a
placeholder pipeline » comme 1 165 dessins écartés. C'étaient les 1 165 lignes de rapport
par seconde du correctif 0017, dont le compteur d'écartés vaut zéro. Le fait mesuré est
l'inverse de ce que ce relevé suggérait.

### 22.4 La scène du match est redessinée à l'identique, et cela se chiffre

Les dessins par trame, par régime :

| Phase | Dessins par trame | Temps de trame médian |
|---|---|---|
| Menus, navigation | 28 à 57 | 16,4 ms |
| Chargement du match (15:57:03 → 15:58:04) | 183 → 1 479 → 1 791 → 2 368 | 33,3 ms |
| Match, de 15:58:25 à 16:22:42 | **703,5**, invariant à 0,1 près | 16,7 ms |

**703,5 dessins par trame pendant 24 minutes sans varier** est le fait central. Une scène où
vingt-deux joueurs s'animent ne tient pas un compte de dessins constant à la première décimale :
les niveaux de détail changent, les objets entrent et sortent du champ. Ce compte dit que le
titre soumet la **même** liste de dessins à chaque trame.

Ce que cela ne dit pas : si cette liste contient des joueurs figés ou n'en contient aucun. Un
joueur immobile produirait aussi un compte constant. Le compte seul ne tranche pas, et c'est
précisément pour cela qu'il fallait un autre instrument.

### 22.5 Les constantes de texture invalides : décodées, chiffrées, et trop peu nombreuses

Neuf constantes distinctes seulement, sur les slots 0, 3, 4, 6, 8, 11, 12 (et -1, le second
site d'appel du même événement). Décodées avec la définition du SDK (`rex/xenos/fetch.h`) :

| Slot | Dimension | Taille | Format | Pas | Base |
|---|---|---|---|---|---|
| 0 | 2D | 1024x256 | 8_8_8_8 | 1024 | 0x0f0d9000 |
| 0 | 2D | 1024x512 | DXT1 | 1024 | 0x1331f000 |
| 0 | 2D tuilée | 1280x720 | 8_8_8_8 | 1280 | 0x0fade000 |
| 3 | cube | 128x128 | DXT4_5 | 128 | 0x0e04a000 |
| 4 | cube | 128x128 | DXT4_5 | 128 | 0x0e032000 |
| 6 | 3D | 32x32x4 | 8 | 256 | 0x0c5e6000 |
| 6 | 2D tuilée | 1024x1024 | DXT1 + mips | 1024 | 0x0ed00000 |
| 8, 11 | 2D tuilée | 512x512 | 8 | 512 | 0x0b532000 |
| 12 | 2D tuilée | 1024x1024 | 24_8 | 1024 | 0x116cb000 |

**Dans les neuf cas le pas égale exactement la largeur**, les dimensions sont cohérentes, et les
formats sont ceux qu'on attend (cartes de réflexion en cube, une profondeur 24_8, une cible de
rendu 1280x720). Seuls **les deux bits de type** sont à zéro. Une perte aussi chirurgicale, sur
des descripteurs par ailleurs irréprochables, n'est pas un registre à moitié écrit.

Deux faits de plus. Les six constantes propres au match apparaissent **toutes à la même
milliseconde**, 15:58:16.567 : une seule passe d'initialisation de la scène les écrit. Et en
volume, d'après les compteurs cumulés rapportés sur 1 466 s de match, elles représentent de
l'ordre de **17 lectures de texture non liée par trame, sur 703 dessins** — soit au plus 2,4 %
des dessins.

**Conclusion de volume** : ce défaut est réel et il faudra le traiter — c'est un candidat direct
pour les clignotements des tribunes du mandat C — mais **il ne peut pas expliquer l'absence
d'une équipe entière**. Dix-sept lectures par trame ne sont pas vingt-deux joueurs.

Une piste a été ouverte et **refermée** sur ce point : `XGSetTextureHeader`, la fonction de la
bibliothèque XGRAPHICS qui renseigne ce champ de type, est une souche dans le SDK, et le XEX du
titre importe bien `XGRAPHC`. Mais `REX_STUB` journalise au premier appel et le journal ne
contient **aucune** mention `XG` : la souche n'est jamais appelée. Les en-têtes de texture sont
donc fabriqués par le code invité recompilé lui-même, ce qui rapproche la perte de ces deux bits
de la famille de corruption déjà connue — à instruire, sans l'affirmer.

### 22.6 Ce qui n'est pas mesurable sur cette machine

`strace` est refusé (`kernel.yama.ptrace_scope = 1`) ; je n'ai pas modifié ce réglage. Les
positions des descripteurs des archives restent à zéro parce que le SDK lit par `pread`, qui ne
les déplace pas : les compteurs `/proc` ne disent donc pas si les archives sont lues. Les 1 540
lectures par seconde observées sur le processus vivant viennent très probablement de PipeWire
(sockets et memfd audio) et non des archives. **Cette piste n'a rien établi** et je l'ai arrêtée.

### 22.7 L'instrument qui tranche, et pourquoi il fallait deux correctifs

Il restait un trou dans la chaîne de mesure. Le compteur de 0015 compte les **paquets de dessin
que le titre émet**, en amont de `IssueDraw`. Or `IssueDraw` a **cinq sorties qui rendent un
succès sans rien soumettre**, et quatre sont muettes :

| Sortie | Condition | Compté avant ? |
|---|---|---|
| `surface_pitch == 0` avec rastérisation par ailleurs faite | registre de surface | non |
| rastérisation non potentiellement faite, sans memexport | état de rastérisation | non |
| rastérisation retirée après examen du pixel shader | masque de couleur, profondeur | non |
| `host_draw_vertex_count == 0` après traitement des primitives | index ou flux vides | non |
| pipeline provisoire (compilation asynchrone) | 0017 | oui — et il vaut **0** |

Un dessin qui sort par l'une des quatre premières est compté dans les 703 et dessiné nulle part,
et rien dans le journal ne le distingue d'un dessin exécuté. C'est exactement la frontière que le
mandat demande de tracer : joueurs jamais soumis, ou joueurs soumis et invisibles.

**Correctif 0022** compte chaque sortie de `IssueDraw`, y compris la sortie soumise et les échecs
bruyants, et ventile le **compte d'index invité** en huit tranches. Une tranche présente sur une
sortie abandonnée et absente de la sortie soumise nomme ce qui est perdu.

**Correctif 0023** recense ce que les dessins soumis **sont** : chaque dessin soumis est classé
sous le couple de shaders qu'il emploie, avec la somme de ses index. Le maillage d'un joueur et
la pelouse d'un terrain ne sont pas dessinés par le même programme : une famille absente apparaît
comme un couple de shaders que plus aucun dessin n'emploie. Le même correctif empreinte les
**soixante-quatre premières constantes flottantes de sommet** de chaque dessin et en tire trois
nombres : combien de jeux de constantes distincts une trame contient, si le jeu dominant d'une
trame est identique à celui de la suivante, et les quatre premiers flottants de ce jeu dominant,
imprimés chaque seconde pour qu'on puisse lire leur comportement dans le temps. Une caméra qui
bouge change ces constantes ; une caméra arrêtée au point central ne les change pas.

Ces flottants sont appelés **constantes** et non caméra : ce code ne peut pas établir quelle
constante un titre emploie pour sa matrice de vue, et un diagnostic qui nomme ce qu'il n'a pas
établi vaut moins que pas de diagnostic. Les deux correctifs sont **diagnostiques seuls** :
aucune sortie ne change, aucun dessin n'est ajouté, retiré ni réordonné, aucune condition n'est
relâchée. Les bornes (24 couples de shaders, 128 empreintes par trame) sont **dites** quand elles
sont dépassées, parce qu'une borne qui tronque en silence se lit « c'est tout ce qu'il y avait ».

### 22.8 Où en est la question du porteur

| Lecture à distinguer | État |
|---|---|
| Commandes non transmises | **écartée** (22.1) |
| Ressources absentes de l'extraction | **écartée** (22.2) |
| Trames produites puis jetées | **écartée** (22.3) |
| Dessins refusés par le pilote | **écartée** (22.3) |
| Textures invalides comme cause de l'absence | **écartée en volume** (22.5) — reste un défaut réel à traiter |
| Pas d'instanciation / entités non initialisées / engagement bloqué | ouvertes — 0022 les sépare du rendu |
| Joueurs présents mais non rendus | ouverte — 0023 la tranche |
| Position et comportement de la caméra | instrumentés par 0023, pas encore mesurés |

**Aucune correction n'a été faite sur ce défaut, et aucune régénération n'a été lancée.** Les
deux correctifs ajoutés ne mesurent. La mesure demande un essai du porteur qui atteigne un
match, puisque l'injection clavier n'atteint pas le titre (une manette physique occupe
l'utilisateur 0) et que chaque reconstruction coûte un retour au match : c'est pourquoi les deux
instruments sont dans **une seule** construction.

## 23. Les joueurs absents : ce que 0022 et 0023 ont mesuré dans le match (mandat du 3 décembre)

Essai du porteur du 3 décembre, run `j407-census-153209Z`, match atteint vers 16:40 et laissé
tourner sans intervention. Mesures lues sur le processus vivant.

### 23.1 Tout ce que le titre émet atteint le GPU

| Sortie de `IssueDraw` | Dans le match stable | Ailleurs dans la session |
|---|---|---|
| **soumis** | **41 228/s, soit 675 par trame** | — |
| pas de surface (`surface_pitch == 0`) | 0 | 0 |
| rastérisation non faite | 0 | 24 dessins, une fois, à 16:32:30 |
| rastérisation retirée | 0 | 0 |
| zéro sommet après primitives | 0 | 0 |
| pipeline provisoire | 0 | 18 fenêtres entre 16:32:30 et **16:39:17**, de 1 à 122 dessins |
| échec bruyant | 0 | 0 |

Mon correctif n'imprime que les sorties non nulles ; seule `submitted` apparaît pendant le match.
Les abandons sur pipeline provisoire sont tous **antérieurs à 16:39:17**, pendant le chargement,
quand les shaders se compilent encore. **Dans le match, aucun dessin n'est abandonné.**

*Précision que je dois à l'exactitude* : j'ai d'abord écrit « les cinq sorties sont à zéro » sans
réserve. C'est vrai du match ; ce n'est pas vrai de la session entière, où 24 + 335 dessins
sortent par deux de ces chemins pendant le démarrage et le chargement.

### 23.2 La géométrie est là, à l'échelle d'un personnage

Les 675 dessins d'une trame, par compte d'index invité :

| Index par dessin | 0 | 1-15 | 16-63 | 64-255 | 256-1k | 1k-4k | 4k-16k | 16k+ |
|---|---|---|---|---|---|---|---|---|
| Dessins par trame | 0 | 134 | 10 | 20 | **247** | **179** | **77** | 10 |

Et par couple de shaders, des familles de **25, 36, 46 et 54 dessins** portant de 540 à 4 334
index chacun. Ce ne sont pas des dessins d'interface : c'est de la géométrie de la taille d'un
maillage de personnage, et elle est soumise.

Je ne dis pas pour autant que ce sont les joueurs. Ces familles peuvent être des pans de
tribunes, des panneaux publicitaires ou du décor. Le recensement compte, il ne nomme pas.

### 23.3 Les données de sommet sont lues correctement

Une constante de sommet de type invalide fait **refuser** le dessin par `IssueDraw`, avec un
avertissement. Le journal n'en contient **aucun** sur toute la session. La perte des deux bits de
type, bien réelle sur les constantes de **texture**, n'atteint donc pas les constantes de
**sommet** : les sommets sont lus où il faut.

Volume exact des constantes de texture invalides dans ce run, calculé sur les compteurs cumulés
et leur durée : **environ 23 lectures de texture non liée par trame** (en dédoublonnant les deux
sites d'appel qui rapportent le même événement sous les slots 0 et -1), sur 675 dessins.

### 23.4 L'état de transformation ne change pas, et il y en a très peu

| Mesure | Menus | Match |
|---|---|---|
| Jeux de constantes distincts par trame (c0 à c15) | 1 à 2 | **exactement 20** |
| Trames dont le jeu dominant est identique à la précédente | 59/60 | **60/61** |
| Quatre premiers flottants du jeu dominant | 1 0 0 0 | **178,71567  4343,3467  -10348,042  0** |
| Dessins partageant ce jeu dominant | 31 sur 31 | 250 sur 688 |

Le jeu dominant est **inchangé d'une trame à l'autre** pendant des minutes, et ses valeurs sont
identiques à la septième décimale. Ce que cela établit : la caméra et l'état de passe ne bougent
pas. Ce que cela n'établit pas : où est la caméra. Je ne sais pas quelle constante ce titre
emploie pour sa matrice de vue, et je ne vais pas le deviner.

**Vingt** jeux distincts pour 675 dessins est peu. Une scène où vingt-deux joueurs portent chacun
leur transformation propre dans les premières constantes en montrerait davantage. L'explication
la plus simple est que ces soixante-quatre constantes portent l'état de *passe* (ombres, reflets,
passe principale) et non la transformation par objet — auquel cas 20 passes est tout à fait
normal, et **l'instrument regarde au mauvais endroit**.

### 23.5 La fonction la plus chaude du match a un seul appelant, et un compte fixe

| Mesure | Valeur |
|---|---|
| Appels de `sub_826C09F0` | 507 780 par seconde, **répétés à l'identique** seconde après seconde |
| Appelants distincts | **un seul**, `0x826c1518` |
| Par trame | 8 463 exactement |

`0x826c1518` tombe dans `sub_826C13E8 +304`. Le corps généré de cette fonction construit un plan
normalisé à partir de trois points : deux soustractions de vecteurs, un produit vectoriel par
permutations, puis une racine carrée inverse affinée deux fois par Newton.

**Lecture** : un compte parfaitement fixe, trame après trame, est la signature du parcours d'une
structure *statique* — une géométrie de collision, par exemple — et non d'une simulation dont
l'état évolue. Ces 511 000 appels par seconde ne démontrent donc **pas** la présence des joueurs
dans la simulation. C'est une correction de ma propre lecture du §21 : j'y présentais ce débit
comme « la simulation du match ».

### 23.6 Les dessins par trame, régime par régime, sur deux runs

| Phase | Run `g8-input-144635Z` | Run `j407-census-153209Z` |
|---|---|---|
| Menus | 28 à 57 | 28 à 57 |
| Chargement | jusqu'à 2 368 | jusqu'à ~2 400 |
| Match, tenu | **703,5** pendant 24 min | **687,5 à 687,7** pendant 30 min |

Deux runs indépendants, même signature : un compte invariant à la décimale. Le titre soumet la
même liste de dessins à chaque trame.

### 23.7 Ce qui reste, et l'instrument qui le tranche

Les deux lectures encore debout :

- **les joueurs ne sont pas dans le flux de dessin** (pas d'instanciation, entités non
  initialisées, ou engagement bloqué) ;
- **les joueurs y sont et ne produisent rien de visible**.

Ce qui n'a pas encore été regardé : le **bloc complet des constantes flottantes de sommet**. Une
transformation de peau ne vit pas dans les soixante-quatre premières constantes mais au-dessus,
et deux formes de ce bloc rendent une géométrie soumise invisible sans rien changer aux comptes
mesurés — un bloc de zéros, qui replie tous les sommets d'un maillage sur un point, et un bloc
non fini, dont le GPU élimine purement les triangles.

**Correctif 0024** examine ce bloc entier — 256 constantes, 1 024 mots — pour chaque dessin
soumis, par tests entiers seulement : combien de mots sont nuls, combien portent un exposant
plein, et le plus grand exposant parmi les autres ; les trois totaux sont sommés **par couple de
shaders**. Aucune arithmétique flottante n'est faite sur les valeurs du titre et aucune n'est
imprimée : ce qui sort est trois comptes et un exposant par famille de dessins. La borne de 0023
passe de 24 à 64 couples, puisque le match l'a dépassée de 335 dessins par trame — et le
correctif l'avait dit, ce à quoi ce rapport sert.

### 23.8 Un point de gouvernance réglé en chemin

J'avais signalé ne pas pouvoir prouver que `app/wc2010.toml` est lu. C'est établi par le code du
SDK : le réglage `app.config_file` vaut par défaut `{app.root}/{app.name}.toml`, le fichier est
chargé s'il existe, et une clé dont le réglage n'est pas encore enregistré est **mise en attente**
puis appliquée à l'enregistrement. L'inscription exigée par D-033 E3 porte donc bien.

Reste une anomalie mineure non expliquée : la ligne `gpu = "debug"` que j'ai ajoutée pour obtenir
la liste des pipelines créés **n'a produit aucune ligne de niveau debug**. Le fichier est lu, la
catégorie s'appelle bien `gpu`, le niveau `debug` est une valeur autorisée et la macro n'est pas
compilée hors du binaire. La cause n'est pas établie, et je ne la présente pas comme réglée. Elle
ne bloque rien : le recensement de 0023 dit quels couples de shaders sont employés, ce qui était
l'essentiel.

## 24. L'expérience comparative, et une configuration de lancement qui n'était jamais lue

Le porteur a autorisé, le 3 décembre, une expérience comparative avec
`allow_invalid_fetch_constants` activé, **exclusivement à des fins de diagnostic**, en demandant
de comparer les deux configurations, de relever les différences, de rétablir la valeur initiale,
et de ne pas considérer l'option comme une correction même si les joueurs devenaient visibles.

### 24.1 Une erreur de méthode de ma part, et le défaut qu'elle a mis au jour

Ma première tentative n'était pas une expérience. J'ai écrit la clé sous `[xenos]`, alors que la
classe de réglages du SDK a pour propriétaire `gpu.xenos` : le chemin réel est
`gpu.xenos.allow_invalid_fetch_constants`. Le message du SDK affiche la forme ligne de commande,
qui n'est pas le chemin TOML — c'est un piège, mais la faute est la mienne.

J'ai aussi d'abord comparé **38 avertissements sur 45 minutes** à **2 avertissements sur 35
secondes** et conclu à un effet. À durée égale, les deux runs en comptaient **2 et 2** : aucun
effet. La comparaison était invalide, et je la retire.

La clé corrigée, le réglage restait sans effet. La cause est plus sérieuse. Dans `src/app/app.cpp`,
le fichier de configuration est lu ainsi :

```
if (const std::filesystem::path file = REX_PATHS().config_file.Get(); !file.empty()) { ... }
settings_control.ApplyEnvironment();     // APRÈS
```

`app.config_file` vaut par défaut `{app.root}/{app.name}.toml`. À l'instant où il est résolu,
`ApplyEnvironment()` n'a pas encore tourné, donc `{app.root}` vaut encore son défaut —
`platform::GetAppRoot()`, soit **le dossier de l'exécutable** — et non `REX_APP_ROOT`. Le SDK
cherchait `host/build/wc2010.toml`, absent, et ne chargeait rien. Les journaux arrivaient bien
dans `app/logs` parce que *ce* chemin est résolu après.

**La configuration de lancement de D-033 E3 n'a donc jamais été lue.** Démonstration, en passant
`--config_file` explicitement (la ligne de commande est appliquée avant la lecture) :

| Signal | Sans `--config_file` | Avec |
|---|---|---|
| Avertissements de type de texture invalide, 30 s | 2 | **0** |
| Lignes de niveau debug | 0 | **1 798** |
| Pipelines créés, visibles dans le journal | 0 | **20** |

Je corrige donc le §23.8, où j'avais conclu de la seule lecture du code que le fichier portait :
**il ne portait pas**. Conséquence pour D-033 E3 : `deferred_overlapped_delay_ms = 0` n'a jamais
été appliqué *depuis le fichier*. Le comportement était correct par coïncidence, 0 étant aussi le
défaut du correctif 0020 — mais la condition de réversibilité exigée (porter la valeur à 100 sans
reconstruction) **ne fonctionnait pas**. Elle fonctionne depuis que le script de lancement nomme
le fichier. Le volume des lignes debug est sain : 1 768 des 1 798 sont un `PRESENT` par trame,
soit 60 par seconde, et non par dessin.

### 24.2 Le résultat de l'expérience

| | Référence, réglage absent | Expérience, réglage actif |
|---|---|---|
| Run | `j407-block-161319Z` | `j407-allowfetch3-163631Z` |
| Avertissements de type invalide | 38 | **0** |
| Dessins soumis par trame | 864 | 710 |
| Couples de shaders recensés | 41 | 39 |
| Mots non finis par dessin, sur 1 024 | 672,5 (65,7 %) | 654,3 (63,9 %) |
| Jeux de constantes distincts par trame | 21 à 23 | 22 |
| Jeu dominant inchangé d'une trame à l'autre | 60/61 | 60/61 |
| **Ce que le porteur voit** | joueurs absents | **« toujours pareil »** |

Les écarts de comptes (864 contre 710 dessins) viennent de la configuration du match, pas du
réglage : les deux runs ont des caméras et des équipes différentes. Ce qui compte est que le
réglage **lie effectivement** les neuf textures — plus un seul avertissement — et **ne change rien
à l'écran**.

**Conclusion** : la perte des deux bits de type sur les constantes de texture est **écartée**
comme cause de l'absence des joueurs. Elle reste un défaut réel, à instruire pour les
clignotements des tribunes du mandat C.

La valeur initiale est rétablie : le fichier est **identique octet pour octet** au fichier de
référence mis de côté avant l'expérience. Aucune régénération, aucune modification du harnais.

### 24.3 Un acquis de plus, gratuit

La liste des pipelines créés étant désormais visible, elle se compare au recensement de ce qui est
employé, sur le run du match :

| Mesure | Valeur |
|---|---|
| Pipelines créés, distincts | 185 |
| Couples de shaders réellement dessinés | 111 |
| Créés et jamais dessinés | 74 |
| **Shaders de sommet créés** | **80** |
| **Shaders de sommet jamais dessinés** | **0** |

Les 74 pipelines inemployés sont des permutations d'état sur les mêmes shaders, ce qui est normal.
Le fait utile est le dernier : **aucun shader de sommet n'est compilé puis laissé inemployé**. La
lecture « le programme qui dessine les joueurs n'est jamais appelé » est donc **écartée**.

### 24.4 Les lectures encore debout

| Lecture | État |
|---|---|
| Commandes non transmises | écartée (§22.1) |
| Ressources absentes de l'extraction | écartée (§22.2) |
| Trames jetées, dessins refusés par le pilote | écartées (§22.3, §23.1) |
| Dessins abandonnés par une sortie muette de `IssueDraw` | écartée dans le match (§23.1) |
| Constantes de sommet invalides | écartée (§23.3) |
| Textures au type perdu comme cause | **écartée par expérience** (§24.2) |
| Shader des joueurs jamais employé | **écartée** (§24.3) |
| Transformations non finies **lues par un shader** | **ouverte** — c'est ce que 0025 mesure |
| Pas d'instanciation, entités non initialisées, engagement bloqué | ouvertes |

## 25. Les joueurs sont dans le flux de dessin : ce que 0025 établit

Essai du porteur, run `j407-declared-180938Z`, match atteint et laissé tourner. Chiffres
identiques sur **254 fenêtres recensées**, soit plus de quatre minutes de match.

### 25.1 Le partage des 39 familles

| | Familles | Dessins par trame |
|---|---|---|
| Déclarent une constante **non finie** | **1** | 2 |
| **Indexent leurs constantes dynamiquement** | **21** | **485** sur 716 |
| Ne déclarent que des constantes finies | 17 | 229 |

La seule famille qui déclare du non fini est `vs 0f547c16 ps 9252d469` : **2 dessins par trame**,
et **14 de ses 22 constantes déclarées** ne sont pas des nombres. C'est un défaut réel — ces deux
dessins ont une transformation qui n'est pas un nombre et le GPU en élimine les triangles — mais
deux dessins ne sont pas vingt-deux joueurs.

### 25.2 Sept familles qui ont la forme d'un joueur

Parmi les familles à indexation dynamique :

| Shaders | Dessins | Index par dessin |
|---|---|---|
| `vs 81c916b8 ps d5bdc14b` | **44** | 492 |
| `vs 00abc7af ps a4dd768f` | **44** | 588 |
| `vs c7b95fb7 ps abb590ba` | **42** | 803 |
| `vs 34057815 ps 0ac1165e` | **44** | 989 |
| `vs 81c916b8 ps 4e2a8fa3` | **44** | 1 389 |
| `vs 81c916b8 ps 472ff326` | **44** | 1 536 |
| `vs 65a2fdf3 ps 261d2c36` | **44** | 4 404 |

Sept parties d'un même type d'objet, de tailles toutes distinctes, chacune dessinée **quarante-
quatre fois**, et **les sept indexent leurs constantes au moment de l'exécution** — ce que fait un
maillage à squelette pour atteindre ses matrices d'os. Quarante-quatre, c'est vingt-deux deux fois.

Ce que cela établit : **la géométrie des joueurs est soumise au GPU**. La lecture « pas
d'instanciation des joueurs » et la lecture « défaut de chargement des modèles » tombent : on ne
soumet pas sept maillages distincts quarante-quatre fois sans modèles ni entités.

Ce que cela n'établit pas : que ces sept familles *soient* les joueurs. Un compteur ne nomme pas.
Mais aucune autre famille de la trame n'a cette forme, et la forme est celle d'une équipe.

### 25.3 Pourquoi l'instrument refuse de conclure sur les familles dynamiques

`float_dynamic_addressing` signifie que le `float_bitmap` du shader est tout à un : rien de
statique ne peut dire quelle constante sera lue. Le correctif compte donc ces dessins **à part**
et les exclut des comptes de constantes déclarées. Les replier dans le même total aurait produit
« 485 dessins déclarent du non fini », c'est-à-dire exactement la conclusion que la mesure est
censée tester. Une mesure qui fabrique son résultat ne mesure rien.

### 25.4 Ce qui reste, et la limite posée d'avance

Les deux tiers du bloc ne sont pas finis, et cela veut dire deux choses opposées selon l'endroit :

- constantes finies en **préfixe propre**, non fini en queue jamais écrite → emplacements
  inutilisés ordinaires, et l'absence des joueurs est ailleurs ;
- valeurs non finies **basses**, parmi celles qu'une transformation emploie → les données du titre
  sont fausses, et un maillage pondéré sur ces entrées a des sommets qui ne sont pas des nombres,
  que le GPU élimine : dessin soumis, rien à l'écran.

Le correctif **0026** relève par famille l'indice le plus bas non fini, le plus haut fini, et un
profil sur huit régions de trente-deux constantes, en enveloppe sur les dessins de la famille.

**Limite posée maintenant, pas après** : pour un shader qui indexe dynamiquement, aucune mesure de
ce côté n'établira **quelle** constante il lit. Le profil dira si lire du rebut est possible et
où ; il ne dira pas que cela arrive. Séparer les deux demande l'indice lui-même, que seul le
shader en exécution détient. Si le profil montre du non fini bas, la suite se joue dans le code
invité qui écrit ces constantes, pas dans le GPU.

### 25.5 Un fait de contexte qui pèse

Au lanceur, le bloc est **propre** : 0 % de mots non finis dans les six familles, et environ
1 006 mots sur 1 024 à zéro. Dans le match, 59,8 % à 66,8 % selon la famille. Le fichier de
registres du SDK étant initialisé à zéro, la conclusion tient : **c'est pendant le match que le
titre écrit ces valeurs non finies**, elles ne sont pas un résidu de démarrage.

## 26. La disposition du bloc, et une lecture de moi qu'elle réfute

Run `j407-layout-183522Z`, match atteint et laissé tourner, 693,6 dessins par trame.

### 26.1 Les valeurs non finies forment une bande centrale, pas une queue

Par dessin, pour une famille représentative de 46 dessins :

| Région | c0-31 | c32-63 | c64-95 | c96-127 | c128-159 | c160-191 | c192-223 | c224-255 |
|---|---|---|---|---|---|---|---|---|
| Constantes non finies | 3 | 8 | **32** | **32** | **32** | **32** | 28 | **0** |

`c64` à `c191` sont **entièrement** non finies, `c192-223` presque, et **`c224-255` ne l'est pas du
tout**. Les constantes `c0` à `c11` sont finies dans la plupart des familles. Des données saines
en dessous de la bande **et** au-dessus.

Cela élimine l'explication commode « le titre remplit un préfixe et laisse une queue intacte » :
une queue intacte serait en haut, et le haut est propre.

### 26.2 Et ce motif ne sépare pas le visible de l'absent

| Famille | Dessins | Index/dessin | Plus basse constante non finie | Non finies en c0-31, par dessin |
|---|---|---|---|---|
| `d2bd5bc0 / cdf2d23f` | 54 | 4 334 | **c4** | ~5,5 |
| `81c916b8 / 4e2a8fa3` | 46 | 1 389 | c12 | 3 |
| `cb7723b7 / 7abdfefb` | 72 | 6 | c64 | 0 |

La famille de 54 dessins à 4 334 index est la plus grosse géométrie de la trame — et le porteur
**voit le terrain**. Elle porte pourtant des constantes non finies plus bas encore que les familles
en forme de joueur. **Une famille qui s'affiche porte la même forme que celles qui n'apparaissent
pas.**

**Conclusion, contre ma propre hypothèse** : la présence de valeurs non finies dans les constantes
basses n'est pas la cause de l'absence des joueurs. C'est le profil de 0026 qui l'a montré, et
c'est exactement pourquoi la limite avait été posée d'avance plutôt que la conclusion tirée de
0024.

### 26.3 Ce qui n'a pas été localisé : les zéros

Environ 44 constantes par dessin sont nulles, et leur position n'a jamais été relevée. Un bloc de
zéros replie tous les sommets d'un maillage sur un point, sans aucun NaN : c'est un mécanisme
d'invisibilité au moins aussi plausible, et non mesuré.

La comparaison qui tranche ne demande aucune connaissance des indices d'un shader : **une région
de zéros chez une famille, là où une famille visible porte des données finies**, sépare « sa
transformation n'a jamais été chargée » de « sa transformation est saine ».

### 26.4 Le correctif 0027 : deux discriminants dans une seule construction

Chaque essai coûte au porteur une navigation jusqu'à un match, donc 0027 mesure deux choses
indépendantes :

1. **Les zéros reçoivent le même profil par région** que les non finis. Avec les deux et le nombre
   de dessins, le compte de finis se déduit par soustraction, et la disposition du bloc de chaque
   famille se lit côte à côte.
2. **Chaque famille enregistre `RB_SURFACE_INFO`, `RB_COLOR_INFO` et `RB_DEPTH_INFO`**, bruts. Si
   les familles en forme de joueur écrivent dans une base EDRAM différente de celles qui sont
   visibles, leur géométrie est rendue là où rien n'atteint l'écran — cause entièrement différente
   d'une transformation fausse. Les valeurs sortent **non décodées** : nommer un champ serait une
   affirmation, et la comparaison entre familles n'en a pas besoin.

Les registres sont lus, jamais écrits. Aucun dessin ne change.

## 27. 0027 : la cible de rendu et le bloc de constantes sont écartés tous les deux

Run `j407-zeros-191241Z`, match atteint, 715,1 dessins par trame, 22 jeux de constantes distincts,
jeu dominant inchangé sur 60 trames.

### 27.1 Les joueurs dessinent dans la cible du terrain visible

| Famille | Dessins | Index/dessin | surface | profondeur |
|---|---|---|---|---|
| `d2bd5bc0 / cdf2d23f` (terrain, **visible**) | 54 | 4 334 | `0a010280` | `000102e0` |
| les **sept** familles en forme de joueur | 42 à 44 | 492 à 4 404 | `0a010280` | `000102e0` |
| interface, petites familles | 1 à 72 | 1 à 3 201 | `14000500` | `000102d0` |

Deux cibles dans la trame, et **les joueurs partagent celle du terrain visible**. La lecture
« géométrie rendue là où rien n'atteint l'écran » est **écartée**.

### 27.2 La disposition du bloc est la même partout

Constantes par dessin, f finies / z nulles / n non finies :

| Famille | c0-31 | c32-63 | c64-95 | c96-191 | c192-223 | c224-255 |
|---|---|---|---|---|---|---|
| Terrain visible, 54 dessins | 26f 1z 5n | 24f 0z 8n | 0f 0z **32n** | 0f 0z **32n** | 4f 0z 28n | 19f 13z 0n |
| Joueur, 44 dessins | 28f 1z 3n | 22f 2z 8n | 0f 0z **32n** | 0f 0z **32n** | 4f 0z 28n | 19f 13z 0n |
| Interface, 72 dessins | 30f 2z 0n | 28f 4z 0n | 0f 0z **32n** | 0f 0z **32n** | 4f 0z 28n | 23f 9z 0n |

La bande non finie `c64-c191` est **globale**, présente à l'identique chez le terrain visible et
chez l'interface. Les zéros sont partout une à quatre constantes par région en bas et neuf à
treize dans la région haute. **Aucune famille n'a de bloc de zéros là où une autre porte des
données.**

**Conclusion** : ni les valeurs non finies ni les zéros du bloc de constantes ne séparent ce qui
s'affiche de ce qui manque. Les deux formes de l'hypothèse « transformation collapsée ou non
numérique » sont **écartées**.

### 27.3 Ce qui reste : l'état qui décide de la survie d'un triangle

Cinq mécanismes font disparaître une géométrie sans toucher à aucun chiffre relevé jusqu'ici :
élimination des faces, test de profondeur, mélange, ciseau, fenêtre de vue.

L'un est partiellement fermé : un dessin dont le masque de couleur et les écritures de profondeur
ne laissent rien à faire sort de `IssueDraw` par `draw_state::IsRasterizationDone`, et 0022 a
mesuré cette sortie à **zéro** sur tout le match. Chaque dessin soumis écrit quelque chose. Cela ne
ferme ni un test de profondeur qui rejette, ni un mélange qui annule, ni un ciseau qui exclut.

Le correctif **0028** relève par famille onze registres bruts — `PA_SU_SC_MODE_CNTL`,
`RB_DEPTHCONTROL`, `RB_BLENDCONTROL0`, `RB_COLOR_MASK`, les deux moitiés de
`PA_SC_WINDOW_SCISSOR`, `PA_CL_VTE_CNTL` et les quatre échelles et décalages de la fenêtre de vue
— sur une seconde ligne par famille. Non décodés : la mesure a besoin d'une **comparaison**, pas
d'une interprétation. Un registre qui diffère entre le terrain visible et les familles de 44 est
un candidat ; un registre qui concorde n'en est pas.

### 27.4 Le ballon : observation retirée par le porteur

J'avais consigné que le porteur rapportait le ballon affiché au dernier essai, et ouvert trois
lectures dont une sensibilité au temps du titre. **Le porteur est revenu sur cette observation :
il n'est plus sûr d'avoir vu le ballon.** L'observation est donc retirée, rien n'est construit
dessus, et l'hypothèse d'une sensibilité au temps perd sa base. Elle n'est ni retenue ni écartée :
elle n'a jamais eu de fait à l'appui.

Ce qui reste vrai et vérifiable : entre les deux essais, seul du code de mesure a changé. Il
n'écrit aucun registre, et il coûte environ 42 millions de tests entiers par seconde dans le
chemin de dessin.

## 28. 0028 : les cinq mécanismes de rastérisation sont fermés, et une correction de ma part

Run `j407-raster-201531Z`, match atteint, 715,3 dessins par trame, 19 états de rastérisation
distincts sur 41 familles.

### 28.1 La comparaison pour laquelle le correctif a été écrit

| Registre | Terrain, 54 dessins, **visible** | Familles joueur, 44 dessins |
|---|---|---|
| Découpage des faces | `00018002` | `00018002` |
| Contrôle de profondeur | `00700766` | `00700766` |
| Ciseau, bas-droite | `02d00280` | `02d00280` |
| Fenêtre de vue, les quatre valeurs | `44200000 44200000 c3b40000 43b40000` | identiques |
| Mélange | `07060706` | **`00010001`** |
| Masque de couleur | `00000007` | **`0000000f`** |

Les deux seuls écarts vont dans le sens **contraire** d'une explication : `00010001` est
« source × 1 + destination × 0 », soit un remplacement opaque — un mélange qui ne peut rien
effacer —, et `0000000f` écrit quatre canaux là où le terrain visible n'en écrit que trois.

**Élimination, découpage, profondeur, mélange, ciseau et fenêtre de vue : écartés.** Les
joueurs sont rastérisés dans les mêmes conditions que la géométrie que le porteur voit.

### 28.2 Correction du §27 : ce n'est pas la forme du bloc qui compte, c'est qui le lit

J'avais écarté le bloc de constantes au §27 parce que sa disposition est identique dans toutes les
familles. La disposition l'est. **Qui lit quoi ne l'est pas.**

| Famille | Constantes déclarées statiquement | Dont non finies | Indexation dynamique |
|---|---|---|---|
| Terrain, 54 dessins, visible | **4 par dessin** | **0** | non |
| Interface, 72 dessins, visible | 4 par dessin | 0 | non |
| Les **sept** familles joueur | 0 | — | **oui, sur tous leurs dessins** |

*Correction (§30)* : cette ligne portait d'abord 216 et 288, qui sont les **agrégats** sur les
dessins de la famille (54 × 4 et 72 × 4), et non des comptes par dessin. Par dessin, le terrain
déclare quatre constantes, soit une matrice. La conclusion est inchangée et renforcée : aucune
famille à déclaration statique ne déclare une constante non finie.

Le terrain ne lit **que** des constantes finies, et c'est démontré par son propre `float_bitmap`.
Les sept familles joueur indexent à l'exécution : la bande `c64-c191`, entièrement non finie, est
**dans** ce qu'elles peuvent lire. Écrire « le bloc est écarté » a effacé cette asymétrie, et
c'est la seule qui reste debout. La correction est mienne.

### 28.3 La question qui en découle, et le correctif 0029

Le titre écrit-il jamais cette bande ? Il n'a que deux moyens :

| Chemin | Paquet | Usage typique | Sortie silencieuse ? |
|---|---|---|---|
| En ligne dans le tampon d'anneau | `SET_CONSTANT` | transformation d'une géométrie statique | non |
| Depuis la mémoire invitée | `LOAD_ALU_CONSTANT` | envoi d'un tableau de matrices d'os | **oui** |

Le second chemin, dans `ExecutePacketType3_LOAD_ALU_CONSTANT` :

```cpp
u32* xlat_address = GetPhysicalForWrite<u32>(physical_memory_, address, size_dwords * sizeof(u32));
if (!xlat_address) {
  return true;      // le chargement entier est jeté, succès rendu, aucune trace
}
```

**Un envoi d'os perdu et un titre qui n'écrit jamais la bande sont indiscernables dans le fichier
de registres, et signifient le contraire.** Le correctif 0029 compte les deux chemins par région de
32 constantes, les chargements par type, et ceux jetés faute de traduction d'adresse, en gardant la
première adresse et sa taille.

Le rapport est émis depuis le chemin d'anneau **en plus** du paquet de chargement : sinon un titre
qui n'emploie jamais `LOAD_ALU_CONSTANT` ne produirait aucune ligne, et le silence d'un instrument
ne se distingue pas d'un instrument en panne.

La sortie silencieuse n'est **pas** touchée. Si le compte s'avère élevé, ce qu'il convient d'en
faire est une décision du porteur, non l'effet de bord d'une mesure.

## 29. 0029 : un résultat solide, et un défaut de mon propre instrument

Runs `j407-constwrites-193355Z` (mort au démarrage) et `j407-constwrites2-193745Z` (match atteint,
866,8 dessins par trame). Totaux sur **744 fenêtres** d'une seconde, lanceur, chargement et match
confondus.

### 29.1 Ce que 0029 établit, et qui tient

| Mesure | Valeur |
|---|---|
| `LOAD_ALU_CONSTANT` émis, dans le match | ~**40 000 par seconde** |
| Chargements de type ALU | la totalité ; fetch, bool, loop, bloc de registres : 0 |
| **Chargements jetés faute de traduction d'adresse** | **0, sur les 744 fenêtres** |

**La sortie silencieuse de `ExecutePacketType3_LOAD_ALU_CONSTANT` ne se déclenche jamais dans ce
titre.** L'hypothèse « un envoi de matrices d'os perdu par ce chemin » est **écartée**. Ce compteur
était au bon endroit et n'a pas besoin d'être revu.

### 29.2 Ce que 0029 n'établit pas, et pourquoi

Écritures de constantes flottantes relevées par les deux chemins comptés, en mots, sur 744
fenêtres :

| Région | Depuis l'anneau | Depuis la mémoire |
|---|---|---|
| c0-31 | 0 | **0** |
| c32-63 | 0 | 17 422 896 |
| c64-95 à c192-223 | 0 | **0** |
| c224-255 | 0 | 109 966 672 |

Zéro fenêtre avec une écriture dans `c64-c223`. La conclusion tentante serait « le titre n'écrit
jamais cette bande ». **Elle n'est pas établie**, et c'est le tableau lui-même qui le montre :
`c0-31` ne reçoit pas un mot, alors que 0027 y a mesuré **environ 28 constantes finies par
dessin** dans le même match. Un fichier de registres déclaré `u32 values[kRegisterCount]{}`, donc
initialisé à zéro, ne peut pas contenir des valeurs que personne n'écrit.

**Mon instrument manquait un chemin.** `WriteALURangeFromRing` et `WriteALURangeFromMem` sont deux
aides parmi plusieurs : `PM4_SET_SHADER_CONSTANTS` appelle le writer générique avec un index
**absolu** et ne passe jamais par l'aide ALU, et un paquet de type 0 écrit les registres
directement. J'ai compté deux chemins sur plusieurs et je l'ai lu comme un fait sur le titre.

### 29.3 Le correctif 0030

Le compteur descend dans `CommandProcessor::WriteRegister`, **point unique que tous les chemins
atteignent**. Une écriture qui tombe dans les 1 024 mots du bloc flottant est comptée par région
de 32 constantes, et **la forme de la valeur est comptée avec** : une écriture dont l'exposant est
plein est comptée à part. Cela distingue une région qui *contient* des valeurs non finies d'une
région que le titre *remplit* de telles valeurs — et c'est toute la question sur `c64-c191`.

Les deux compteurs de chemin sont conservés : l'écart entre eux et le total fait apparaître un
troisième chemin s'il porte du trafic.

### 29.4 Une récurrence de la famille 0x04 au démarrage

Le premier lancement avec 0029 est mort avant tout comptage : `SIGSEGV`, lecture invitée de
l'adresse `0x00000004`, fil invité `XThreadEDFFD6C0`, `lr 0x82050594`, `r1 0x701EFBF0`. C'est la
signature de la famille de plantage 0x04 au démarrage, tenue à part depuis D-032. Je ne l'attribue
pas au correctif — le code ajouté tourne sur le fil GPU, le plantage est dans un fil du titre —
mais je consigne la récurrence. Le second lancement, binaires identiques, a démarré normalement.
Cette famille reste ouverte, et trois non-reproductions ne prouvent toujours rien.

## 30. La cause : le titre écrit des non-nombres dans la bande que les joueurs indexent

Run `j407-allwrites-205558Z`, match atteint, 697,4 dessins par trame, **840 fenêtres** d'une
seconde. Compteur posé dans `CommandProcessor::WriteRegister`, point unique que tous les chemins
d'écriture traversent.

### 30.1 Ce que le titre écrit, et sous quelle forme

Écritures dans le bloc des constantes flottantes de sommet, par seconde dans le match :

| Région | Mots écrits | Dont **non finis** | Part |
|---|---|---|---|
| c0-31 | 223 680 | 7 980 | 3,6 % |
| c32-63 | 77 760 | 5 760 | 7,4 % |
| **c64-95** | 2 724 224 | **2 611 904** | **95,9 %** |
| **c96-127** | 1 904 384 | **1 904 384** | **100 %** |
| **c128-159** | 1 643 264 | **1 643 264** | **100 %** |
| **c160-191** | 771 808 | **771 808** | **100 %** |
| c192-223 | 343 680 | 340 800 | 99,2 % |
| c224-255 | 93 120 | 8 640 | 9,3 % |

Même tableau sur les 840 fenêtres. Au **lanceur**, le même compteur donne des écritures dans
toutes les régions et **zéro** valeur non finie.

Ce que cela établit, et qui ferme la question posée au §29 : la bande `c64-c191` n'est pas une
zone périmée qu'on ne rafraîchit plus. **Le titre y écrit activement des millions de mots par
seconde, et pratiquement aucun n'est un nombre.** Ce n'est pas un chargement perdu — 0029 a montré
qu'aucun n'est jeté — c'est un calcul qui produit des non-nombres.

### 30.2 La séparation est exacte

Par dessin, dans le même match :

| Famille | Dessins | Index/dessin | Constantes déclarées | Dont non finies | Indexation dynamique |
|---|---|---|---|---|---|
| `bc1af300 / beb2cba6` | 640 | 4 | 28 | **0** | non |
| `ed858b5d / 501530d6` | 640 | 165 | 31 | **0** | non |
| `d092884d / 718c2db7` | 232 | 146 | 10 | **0** | non |
| `d2bd5bc0 / cdf2d23f` | 158 | 2 618 | 4 | **0** | non |
| `7ac29c8a / 135fb50f` | 150 | 3 688 | 9 | **0** | non |
| `892b2463 / 5036fff3` | 1 006 | 508 | — | — | **oui, les 1 006** |
| `8e38357d / 9239e423` | 202 | 1 192 | — | — | **oui** |
| `efe6df8c / dd509301` | 202 | 297 | — | — | **oui** |
| `00abc7af / a4dd768f` | 44 | 588 | — | — | **oui** |

**Toute** famille à déclaration statique déclare **zéro** constante non finie : aucune ne lit la
bande, et toutes celles-là sont de la géométrie que le porteur voit. **Toute** famille à
indexation dynamique peut l'atteindre — et c'est là que vivent les sept familles en forme de
joueur, 42 à 44 dessins chacune, sept tailles de maillage distinctes.

### 30.3 La cause, et ce qu'elle n'est pas

**Le chemin GPU est innocent.** Par mesure et par élimination :

| Mécanisme | Verdict |
|---|---|
| Dessins non soumis, sortie muette de `IssueDraw` | écarté (0 dans le match) |
| Constantes de sommet invalides | écarté (0 avertissement) |
| Textures au type perdu | écarté par expérience |
| Shader jamais employé | écarté (80 créés, 80 dessinés) |
| Cible de rendu | écarté (même cible que le terrain visible) |
| Découpage, profondeur, mélange, masque, ciseau, fenêtre de vue | écartés tous les six |
| Chargement de constantes perdu en silence | écarté (0 jeté sur 744 fenêtres) |

Ce qui reste est **en amont du GPU** : le code invité qui calcule les constantes de transformation
de la géométrie à squelette produit des valeurs qui ne sont pas des nombres, et les envoie dans la
région que ces shaders indexent. Un sommet transformé par un non-nombre donne un triangle que le
GPU élimine : le dessin est soumis, rien n'apparaît. Le terrain et l'interface, qui déclarent
quatre à trente et une constantes dans les régions basses et saines, s'affichent.

C'est la famille de défauts que ce projet poursuit depuis J3 : un calcul invité qui rend des
flottants corrompus. Le registre `r31 = 0x3F7FFFF9` du §11 en était déjà un motif.

### 30.4 Ce qui n'est pas encore établi

Que les sept familles **lisent** effectivement une constante non finie. Leur shader indexe à
l'exécution, et aucune mesure statique ne donnera l'indice ; seul le shader en cours d'exécution
le détient. Ce qui est établi est que la région qu'elles peuvent atteindre est remplie de
non-nombres à 96-100 %, que toutes les familles visibles lisent ailleurs, et que tous les autres
mécanismes sont fermés.

Que le défaut vienne du découpage des fonctions, d'une corruption de registre ou d'un calcul
légitime sur des données déjà fausses. Rien ici ne le dit.

**Prochaine étape proposée, non engagée** : `LOAD_ALU_CONSTANT` porte l'**adresse invitée** qu'il
lit. Relever les adresses sources des écritures qui tombent dans `c64-c191` nomme le tampon
mémoire du titre où ces non-nombres sont déjà présents ; la sonde privée peut alors établir quel
code invité les y écrit. Cela reste du diagnostic, sans régénération.

## 31. La dette de diagnostic : recensement, coût mesuré, utilité restante (mandat E)

### 31.1 Coût mesuré de la série, et la limite de cette mesure

Médiane du temps de trame dans le match, relevée par le correctif 0015 sur chaque run de la série :

| Run | Correctifs ajoutés | Médiane | p95 | Dessins/trame |
|---|---|---|---|---|
| `g8-input-144635Z` | jusqu'à 0021 | 16,70 ms | 17,40 ms | 703 |
| `j407-census-153209Z` | 0022, 0023 | 16,70 ms | 17,40 ms | 688 |
| `j407-block-161319Z` | 0024 | 16,80 ms | 17,40 ms | 861 |
| `j407-declared-165328Z` | 0025 | 16,80 ms | — | 715 |
| `j407-zeros-174721Z` | 0026, 0027 | 16,70 ms | — | 715 |
| `j407-raster-182449Z` | 0028 | 16,60 ms | — | 715 |
| `j407-allwrites-195605Z` | 0029, 0030 | 16,70 ms | — | 698 |

Le taux présenté est resté 60 à 61 images par seconde sur toute la série.

**Limite posée** : la trame est bornée par la présentation à 60 Hz. Ce tableau donne donc un
**majorant** du coût — au plus 0,2 ms par trame, soit 1,2 % — et il **ne peut pas** résoudre un
coût inférieur à la marge disponible. Pour une mesure fine il faudrait le temps processeur du fil
GPU, qui n'a pas été relevé par run. Je ne présente pas ce majorant comme une mesure du coût réel.

### 31.2 Les onze correctifs, un par un

| № | Objectif | Résultat obtenu | Utilité restante | Nature |
|---|---|---|---|---|
| 0021 | les boutons et les axes atteignent-ils le titre | oui : 11 A, 4 X, 253 rapports hors zone morte ; a aussi révélé la dérive du stick au repos | moyenne : revérifier quand les commandes agiront | **temporaire** |
| 0022 | combien des dessins émis atteignent le GPU | tous, dans le match ; les cinq sorties muettes à zéro | **haute** : seul garde-fou contre une régression qui ferait abandonner des dessins | **pérenne**, à rétrograder en niveau bas |
| 0023 | de quoi une trame est faite, par couple de shaders ; état de passe figé | a identifié les sept familles en forme de joueur ; caméra immobile sur 60 trames | **haute** tant que les joueurs manquent | temporaire |
| 0024 | forme du bloc de constantes par dessin | deux tiers de non finis, en toutes familles | **faible** : remplacé par le profil par région de 0026 et 0027 | **à retirer** |
| 0025 | un shader déclare-t-il une constante non finie | 1 famille sur 39, 2 dessins ; 23 familles indexent dynamiquement | **haute** : porte l'asymétrie centrale | temporaire |
| 0026 | où siègent les non finis (indices et régions) | bande centrale c64-c191, extrémités propres | moyenne : absorbé par 0027 | à fusionner dans 0027 |
| 0027 | profil des zéros ; cible EDRAM par famille | zéros écartés ; cible écartée (même que le terrain visible) | moyenne | temporaire |
| 0028 | les onze registres qui décident de la survie d'un triangle | les cinq mécanismes écartés | **faible** : la question est répondue | **à retirer** après publication |
| 0029 | les deux chemins d'écriture ; chargements jetés | 0 chargement jeté sur 744 fenêtres ; **compteurs de région incomplets par construction** | compteur de chargements jetés : haute. Compteurs de région : **nulle, trompeuse** | **à réduire** au seul compteur de chargements jetés |
| 0030 | les écritures au point commun, avec la forme des valeurs | **la cause** : la bande est remplie de non-nombres par le titre | **haute** : c'est la mesure du défaut lui-même, et ce par quoi une correction se vérifiera | **pérenne** |
| 0031 | les valeurs sont-elles déjà non finies dans la mémoire source ; NaN contre infinis ; plages de destination | à mesurer | **haute** | temporaire |

### 31.3 Les instruments privés

| Instrument | Objectif | Coût observé | Utilité restante | Nature |
|---|---|---|---|---|
| Sondes du chemin de sauvegarde (`sub_82FFA5E0`, `sub_82FFA610`, …) | localiser la perte de cadre de pile | **élevé en journal** : 23 913 lignes sur un seul run, ~15 par seconde, toutes la paire bénigne `+96` | faible : le défaut est corrigé par G-7 et G-8 | **à réduire** : garder le contrôle, taire la paire connue bénigne |
| `WC2010_RATE` × 4 | débits de la simulation et de l'attente de rendu | négligeable | moyenne | temporaire |
| Histogramme d'appelants de `sub_826C09F0` | qui conduit le travail le plus chaud | négligeable | moyenne : a montré un appelant unique et un compte fixe | temporaire |
| `log.categories.gpu = "debug"` | liste des pipelines créés | 1 768 lignes `PRESENT` par seconde, une par trame | faible : la liste est obtenue | **à retirer** |

**Coût en journal, mesuré.** Le run `j407-allwrites-195605Z` a tourné 42 minutes et son
`start.log` a atteint **100 Mo**, soit environ 40 Mo par heure, presque entièrement les lignes
`PRESENT` du niveau debug et la paire bénigne de la sonde de sauvegarde. Sur un dossier privé
partagé avec les binaires et les jalons, c'est le coût le plus tangible de la dette de diagnostic,
et il tombe à presque rien dès les deux retraits de l'étape 1 ci-dessous.

*Ce chiffre vient d'un manquement de ma part* : j'avais laissé cette fenêtre ouverte en passant
aux travaux de nuit au lieu de l'arrêter, et c'est le porteur qui l'a signalé. La fenêtre est
arrêtée, aucun objet de mémoire invitée n'est resté dans `/dev/shm`, et les mesures du §30 avaient
déjà été relevées.

### 31.4 Comment retirer sans perdre les preuves

Chaque mesure est consignée dans ce rapport avec ses chiffres, le nom du run qui l'a produite et la
date, et les journaux restent dans le dossier privé. **Retirer un instrument ne retire donc aucune
preuve.** L'ordre de retrait proposé, à exécuter quand le défaut des joueurs sera traité :

1. immédiatement : `gpu = "debug"` de la configuration de lancement, et 0024 ;
2. après publication du présent rapport : 0028, et la réduction de 0029 à son seul compteur utile ;
3. réduction des sondes du chemin de sauvegarde à un contrôle silencieux sur la paire bénigne ;
4. quand les joueurs s'afficheront : 0023, 0025, 0026, 0027, 0031 et les instruments privés ;
5. conservés : 0022 rétrogradé en niveau bas, et 0030, qui mesure le défaut et vérifiera sa
   correction.

Aucun retrait n'est engagé cette nuit : le mandat demande de les **prévoir**, et le défaut des
joueurs n'est pas corrigé.

## 32. Audit statique : la recompilation des instructions flottantes et vectorielles (mandat B)

Travail fait sans exécuter le jeu, sur le SDK épinglé et sur notre configuration de génération. Le
mandat demande de distinguer, parmi huit causes possibles, « une instruction flottante ou
vectorielle incorrectement recompilée » et « une divergence de sémantique entre le PowerPC invité
et le code hôte ». Voici ce que l'audit établit.

### 32.1 Notre configuration emploie le mode rapide pour les neuf familles

`private/project/codegen_options.toml` **ne contient aucune section `[vector_math]`**. Les neuf
réglages sont donc à leur défaut, `kFast`, que le SDK documente lui-même ainsi :

```
kFast,  /**< Host SSE arithmetic, rounding and denormal results differ from the guest. */
kExact, /**< Bit exact guest results. */
```

Les neuf : `vmaddfp`, `vnmsubfp`, `vmsum3fp128`, `vmsum4fp128`, `vrefp`, `vrsqrtefp`, `vexptefp`,
`fres`, `frsqrte`. Chaque clé couvre aussi les formes 128 de son instruction.

### 32.2 La divergence des dénormaux est fermée

`BuilderContext::EmitSetFlushMode(true)` émet `ctx.fpscr.SetFlushMode(ctx.vscr.nj)` : le mode FTZ
et DAZ du MXCSR de l'hôte **suit le bit NJ de `VSCR`** de l'invité. Un dénormal n'est donc pas
écrasé d'un côté et conservé de l'autre. Ce mécanisme — un dénormal mis à zéro puis inversé, qui
donnerait un infini — est **écarté**.

### 32.3 Deux divergences réelles, et ce qu'elles peuvent faire

**`vnmsubfp`, chemin `kFast`.** Émis comme
`xor(sub(mul(a,b), c), 0x80000000)`. Le signe est juste : c'est bien `-(a·b − c)`. Mais cela fait
**deux arrondis** là où `vnmsubfp` du PowerPC est une opération fusionnée à **un seul** arrondi —
et le commentaire du SDK juste au-dessus affirme « with a single rounding ». C'est un défaut de
documentation du SDK et une divergence d'un ulp. Elle ne peut pas créer un non-nombre à partir
d'entrées finies.

**`vrsqrtefp`, chemin `kFast`.** Émis comme `div(1, sqrt(x))`, soit une division et une racine en
**pleine précision**, là où `vrsqrtefp` de l'invité ne rend qu'une **estimation** à 1/4096 près.
Le mode rapide est donc *plus* précis que le matériel qu'il imite. Pour `x = 0` les deux rendent
`+∞` ; pour `x < 0`, un NaN. Aucune divergence sur les non-nombres.

### 32.4 Une divergence qui, elle, pourrait créer un infini — et qui reste ouverte

**`vmsum3fp128` et `vmsum4fp128`, chemin `kFast`.** Émis comme `_mm_dp_ps`, dont l'ordre de
sommation est l'arbre `(a₀b₀ + a₁b₁) + (a₂b₂ + a₃b₃)`. Le chemin `kExact` est qualifié par le SDK
de **bit exact** vis-à-vis de l'invité, ce qui dit que l'ordre et les arrondis intermédiaires du
mode rapide **ne sont pas** ceux du PowerPC.

Le mécanisme par lequel cela produirait un non-nombre est précis : un produit scalaire dont les
termes s'annulent presque donne, selon l'ordre de sommation, **exactement zéro** d'un côté et un
très petit nombre non nul de l'autre. Un zéro passé ensuite à `vrsqrtefp` ou `vrefp` rend `+∞`, et
cet infini multiplié par un zéro rend un NaN.

Et ce n'est pas une abstraction : la fonction la plus chaude du match, `sub_826C13E8`, fait
exactement cette suite — deux soustractions de vecteurs, un produit vectoriel, **`vmsum3fp128`**,
puis **`vrsqrtefp`**, puis deux affinages de Newton employant `vnmsubfp`. Elle est appelée 8 463
fois par trame, et son unique appelant la conduit à un rythme parfaitement constant.

**Ce candidat n'est ni retenu ni écarté, et il ne peut pas l'être cette nuit.** Le vérifier demande
de porter les neuf clés `[vector_math]` à `exact` et de **régénérer le code invité**, ce que le
mandat interdit explicitement. Le test est simple, son coût est une génération complète, et il
relève donc d'un arbitrage du porteur. Je le soumets plutôt que de le présumer.

### 32.5 Ce que l'audit ne dit pas

Il ne dit pas que les constantes non finies viennent de là. Il dit que, des huit causes à
distinguer, l'une — la divergence de sémantique — a désormais un mécanisme nommé, un site
identifié dans le chemin chaud, et un test défini dont le coût est connu. Les sept autres restent
ouvertes, et la propagation d'une valeur déjà invalide reste la plus économique en hypothèses :
`vrsqrtefp(0)` rend `+∞` sur les deux machines, et une donnée source dégénérée suffit alors, sans
aucun défaut de recompilation.

## 33. Relecture indépendante de la série 0022-0031, par moi-même, sans exécution

Le mandat demande des relectures indépendantes. Faute d'un relecteur externe cette nuit, j'ai
relu la série ligne par ligne contre son propre texte. Cinq défauts, dont trois déjà consignés
ailleurs et deux nouveaux.

### 33.1 Nouveau : 0023 n'empreinte pas ce que son en-tête annonce

```cpp
constexpr u32 kCensusConstantCount = 64;
...
for (u32 i = 0; i < kCensusConstantCount; ++i) {
  hash = (hash ^ static_cast<u64>(regs[base + i])) * 0x100000001b3ULL;
}
```

La boucle lit `kCensusConstantCount` **mots**, soit 64 dwords, soit les **seize** premières
constantes `c0` à `c15`. L'en-tête du correctif 0023 et plusieurs passages de ce rapport annoncent
« les soixante-quatre premières constantes flottantes de sommet ». **C'est faux d'un facteur
quatre.** Le nom `kCensusConstantCount` y a contribué : il compte des mots, pas des constantes.

Ce que cela change aux conclusions : **rien de substantiel.** Les trois nombres tirés de
l'empreinte — 20 à 23 jeux distincts par trame, jeu dominant inchangé sur 60 trames sur 61, et ses
quatre premiers flottants constants à la septième décimale — restent vrais, simplement sur une
fenêtre de seize constantes et non de soixante-quatre. L'argument qui s'appuyait dessus — « ces
constantes portent l'état de passe et non la transformation par objet » — est même **renforcé** :
seize constantes sont encore moins susceptibles de porter une transformation par objet.

**Correction non appliquée cette nuit, et pourquoi.** Changer ce commentaire déplace les lignes de
contexte dont dépendent les correctifs 0024 et suivants, et change surtout l'empreinte de
dérivation nix des binaires qui ont produit **toutes** les mesures des §23 à §30. Le code reste
donc identique au mot, et la correction est portée ici et dans la file d'attente, pour être
appliquée lors d'une reconstruction délibérée de la série.

### 33.2 Nouveau : 0031 déclarait un espace de noms qui masquait celui du SDK

La première version du nouvel en-tête déclarait `namespace rex::gpu::xenos`. Or tout le code sous
`src/gpu` résout `xenos::RegisterFile` depuis `rex::gpu` : créer `rex::gpu::xenos` **masque**
`rex::xenos` et la bibliothèque GPU entière cesse de compiler. La première construction l'a dit en
quinze erreurs. C'est désormais `rex::gpu`, comme `vblank_pacing.h` et `sampler_info.h`, avec la
raison écrite à l'espace de noms.

Défaut trouvé par le compilateur, pas par ma relecture — je le note comme tel.

### 33.3 Déjà consigné : 0029 comptait deux chemins sur plusieurs

Voir §29.2. Les compteurs de région de 0029 sont **trompeurs** et non seulement incomplets : ils
donnent zéro là où le trafic est massif. 0030 les remplace et ils sont marqués « utilité nulle »
au §31.2.

### 33.4 Nuance à poser : 0027 et 0028 relèvent l'état du *premier* dessin d'une famille

Les registres de cible (`RB_SURFACE_INFO`, `RB_COLOR_INFO`, `RB_DEPTH_INFO`) et les onze registres
de rastérisation sont enregistrés **au moment où la famille apparaît dans la trame**, donc à son
premier dessin. Une famille dont l'état change entre ses dessins ne le montrerait pas. Les
conclusions des §27.1 et §28.1 reposent sur l'égalité de ces valeurs entre familles, et cette
égalité est établie pour le premier dessin de chacune, non pour tous. Je n'ai pas de raison de
penser que l'état change au sein d'une famille — un couple de shaders avec un état variable serait
deux pipelines — mais ce n'est pas mesuré, et c'est dit.

### 33.5 Nuance à poser : 0022 ne compte pas les copies

`IssueDraw` rend `IssueCopy()` tout en haut quand le mode EDRAM est `kCopy`, avant tout comptage.
Une copie n'est pas un dessin et ne pas la compter est juste, mais la somme des sorties comptées
n'égale donc pas le nombre de paquets reçus. Les totaux du §23.1 sont des dessins, pas des paquets.

### 33.6 La file de corrections, à appliquer à la prochaine reconstruction délibérée

| Correctif | Correction | Pourquoi différée |
|---|---|---|
| 0023 | renommer `kCensusConstantCount` en `kCensusFingerprintDwords` et corriger l'en-tête : seize constantes, pas soixante-quatre | déplace le contexte de 0024 et suivants, et change l'empreinte des binaires de mesure |
| 0025 | en-tête : « les totaux de 0024 gardent le même sens » est faux, la classification passe du mot à la constante | même raison, déjà en file depuis le §25 |
| 0029 | retirer les compteurs de région, trompeurs ; garder le compteur de chargements jetés | attendre que 0031 ait rendu ses mesures |

Aucune de ces corrections ne change un comportement mesuré. Les trois sont des textes et un nom.

## 34. Côté invité : ce que l'analyse statique écarte déjà (mandat B)

Le mandat demande de remonter au producteur des valeurs non finies en distinguant huit causes, et
de **ne pas présumer** que le défaut relève de la famille J3, G-7 ou G-8. Sans exécution, voici ce
qui est déjà tranché sur le chemin chaud identifié au §23.5 — `sub_826C13E8`, le constructeur de
plans, et son appelé `sub_826C09F0`.

### 34.1 Aucun défaut structurel dans cette région

`tools/chain_audit.py --shape --only 0x826C09F0 --only 0x826C13E8` :

```
chains showing the shape or a violation: 0
```

`tools/seed_audit.py --from 0x826C0000 --to 0x826C2000` classe les quinze amorces de la région :
**10 fonctions réelles, 3 entrées multiples, 1 bloc interne, 1 indéterminée**. Les deux fonctions
du chemin chaud sont des **fonctions réelles, corps commençant par un prologue** :

```
0x826c09f0 sub_826C09F0  real function  its body begins with a prologue
0x826c13e8 sub_826C13E8  real function  its body begins with a prologue
```

Ni l'une ni l'autre n'est un morceau d'une fonction coupée, et aucune chaîne de la région ne perd
un registre non volatil ni ne déséquilibre la pile. **La famille J3, G-7 et G-8 est donc écartée
pour cette région** — ce qui est exactement ce que le mandat demandait de vérifier plutôt que de
présumer. Elle n'est pas écartée ailleurs : le producteur réel des constantes n'est pas encore
nommé, et rien ne dit qu'il est dans cette région.

### 34.2 L'état des huit causes à distinguer

| Cause | État |
|---|---|
| Corruption de registre | ouverte ; non observée sur le chemin chaud (34.1) |
| Perte de cadre de pile | **écartée pour cette région** (34.1) |
| Découpage incorrect des fonctions | **écartée pour cette région** (34.1) |
| Instruction flottante ou vectorielle incorrectement recompilée | **écartée** pour le signe et les dénormaux ; deux divergences d'arrondi réelles et inoffensives (§32.3) |
| Donnée non initialisée | ouverte |
| Erreur de chargement ou de conversion | ouverte ; le chargement de constantes ne perd rien (0 jeté sur 744 fenêtres, §29.1) |
| Divergence de sémantique invité/hôte | **candidat nommé**, mécanisme et site identifiés, test défini mais interdit sans régénération (§32.4) |
| Propagation de valeurs déjà invalides | ouverte, et **la plus économique** : `vrsqrtefp(0)` rend `+∞` sur les deux machines, donc une donnée source dégénérée suffit sans aucun défaut de recompilation |

### 34.3 Ce qui exige une exécution, et pourquoi

Nommer les fonctions invitées qui écrivent les tampons sources demande l'**adresse** de ces
tampons, et cette adresse n'existe que pendant une exécution : elle est portée par les paquets que
le titre émet. Le correctif 0031 la capture — comptes agrégés, plages de destination bornées,
première apparition bornée à huit mots — mais il faut un match pour qu'il parle.

C'est la limite de la nuit. Tout ce qui pouvait être établi sans lancer le jeu l'a été.

## 35. Protocole de validation du binaire instrumenté 0031

Préparé la nuit du 3 au 4 décembre, à exécuter quand le porteur sera disponible. Le mandat
interdisait de lancer le jeu cette nuit ; le binaire est prêt et ce protocole dit quoi en faire.

### 35.1 Ce que le binaire mesure, et ce qu'il ne touche pas

Il porte les correctifs 0001 à 0031. Le seul ajout par rapport au binaire du §30 est le correctif
0031 : la classification des valeurs **dans la mémoire d'où elles viennent**, avant écriture, pour
la bande `c64-c191`. Rien n'est écrit, rien n'est remplacé, **aucun NaN n'est substitué par un zéro
ni par une matrice identité** — le mandat l'interdit et cela détruirait la mesure.

### 35.2 Ce que le porteur doit faire

1. Je lance la fenêtre (préflight CP-4, journal dans un dossier de run daté).
2. **Atteindre un match et le laisser tourner une minute**, sans interaction particulière.
3. Me le dire. Je relève, puis **j'arrête la fenêtre immédiatement** — le manquement du §31.3 ne
   se répétera pas.

L'injection clavier n'atteint pas le titre tant qu'une manette physique occupe l'utilisateur 0
(`/dev/input/js0` présent). Débrancher la manette me permettrait de naviguer moi-même et
supprimerait cet aller-retour ; ce n'est pas nécessaire au protocole.

### 35.3 Ce que je relèverai, et ce que chaque réponse signifie

Ligne agrégée, une par seconde :

```
constants c64-c191 in the memory they come from: N writes, M dwords, X NaN, Y infinities,
Z finite, W zero; K destination ranges, V writes past the bound
```

| Observation | Lecture |
|---|---|
| `X + Y` proche de `M` | les valeurs sont **déjà** non finies dans la mémoire source : le titre les calcule, et tout le chemin GPU est définitivement hors de cause |
| `X + Y` nul alors que 0030 compte des non finis au registre | les valeurs deviendraient non finies **entre** la lecture et l'écriture, ce qui désignerait le SDK et non le titre — je ne m'y attends pas, et c'est précisément pourquoi la mesure existe |
| `Y` dominant (infinis) | une division ou une réciproque de zéro en amont ; cherchez un `vrsqrtefp` ou un `vrefp` sur une norme nulle |
| `X` dominant (NaN) | un `0 × ∞`, un `∞ − ∞` ou une racine de négatif ; l'infini serait déjà né plus tôt |
| `K` petit et stable | peu de plages de destination, donc un petit nombre de tampons sources à remonter |
| `V` non nul | plus de 16 plages distinctes : la borne est dépassée et le dit, et il faudra l'élargir |

Lignes par plage, et la capture unique de la première écriture non finie avec huit mots, qui donne
la constante de destination et la forme exacte des premières valeurs fautives.

### 35.4 Différences entre phases, que le même journal donnera

Le mandat demande de comparer menus, cinématiques, chargement et match. Le journal étant horodaté
et le rapport émis chaque seconde, les quatre phases se lisent sur la même trace sans instrument
supplémentaire : au lanceur, 0030 a déjà montré des écritures dans toutes les régions et **zéro**
valeur non finie. Il suffira donc de relever la seconde où `X + Y` cesse d'être nul : c'est la
**première apparition**, et le mandat la demande explicitement.

### 35.5 Retour en arrière

Aucune donnée originale n'est touchée, aucune régénération n'a eu lieu, et les huit jalons sont
restaurables. Revenir à l'état validé G-8 se fait par
`python3 -I tools/milestone.py restore --name j4-g8-match-2026-12-03 --confirm`, qui remet la
configuration, l'arbre généré et les binaires validés, sans reconstruction.

### 34.4 La donnée non initialisée, examinée statiquement

`GetRuntimeSettings().scribble_heap` vaut **`false`** par défaut
(`include/rex/kernel/runtime_settings.h:29`) et n'est pas activé par notre configuration. La
mémoire invitée fraîche est donc ce que donne une page anonyme sous Linux, c'est-à-dire **zéro**,
ce qui est aussi ce que donne un noyau de console qui efface. Aucune divergence.

Et même activé, le motif de remplissage est `0xCD` : `0xCDCDCDCD` lu comme un flottant vaut
**−4,31×10⁸**, un nombre **fini**. Aucun remplissage du SDK ne produit un NaN. Aucun `memset` à
`0xFF` n'existe dans le noyau ni dans la base.

**Conséquence logique, qui déplace la question.** Une donnée non écrite vaut zéro ici comme
là-bas ; un vecteur de longueur nulle donne `vrsqrtefp(0) = +∞` sur les deux machines, et
`0 × ∞ = NaN` sur les deux. **La production du NaN est donc probablement de l'arithmétique
fidèle.** Ce qui diffère n'est pas le calcul : c'est qu'une étape antérieure n'a pas produit la
donnée. Le défaut à chercher est en amont du calcul flottant — un chemin de contrôle qui ne
s'exécute pas, ou un registre qui ne porte pas ce qu'il devrait — et non dans la recompilation des
instructions, que le §32 a par ailleurs lavée de tout soupçon sur ce point.

C'est la raison pour laquelle le correctif 0031 ne cherche pas seulement *si* les valeurs sont
déjà invalides, mais **quelles plages** les portent et **quand** elles le deviennent pour la
première fois : c'est l'instant de la première apparition qui désignera l'étape manquante.

## 36. Lot C : comment démontrer la lecture, et pourquoi l'instrument n'est pas écrit cette nuit

Le mandat demande d'établir « dans la mesure du possible » si les sept familles suspectes **lisent
effectivement** les constantes non finies, et de **distinguer une corrélation forte d'une causalité
démontrée**. Voici où en est cette distinction, et l'instrument qui la trancherait.

### 36.1 L'état exact de la preuve

**Corrélation forte, établie** : les sept familles indexent leurs constantes à l'exécution sur
chacun de leurs dessins ; la bande `c64-c191` qu'elles peuvent atteindre est remplie de
non-nombres à 96-100 % par le titre lui-même ; **toutes** les familles visibles déclarent leurs
constantes statiquement et n'en déclarent aucune dans la bande ; et les neuf autres mécanismes
d'invisibilité sont fermés par mesure.

**Causalité, non démontrée** : aucune mesure prise jusqu'ici ne dit qu'un de ces shaders a lu une
constante non finie. `float_dynamic_addressing` signifie précisément que rien de statique ne le
dira — « peut lire n'importe laquelle » n'est pas « lit celle-ci ».

### 36.2 L'instrument qui le démontrerait, et il existe déjà à moitié

Le SDK porte un **interprète de shaders** côté processeur, `src/gpu/xenos/pipeline/shader/
interpreter.{h,cpp}`, aujourd'hui employé par le seul estimateur d'étendue de dessin. Son
interface donne exactement ce qu'il faut :

```cpp
ShaderInterpreter(const xenos::RegisterFile& register_file, IPhysicalMemory& memory);
static bool CanInterpretShader(const Shader& shader);  // refuse les lectures de texture
void SetShader(const Shader& shader);
void Execute();
// et, en privé, le point de lecture cherché :
const std::array<f32, 4> GetFloatConstant(u32 address, bool is_relative, ...);
```

**Conception du correctif 0032**, à écrire : une fois par seconde, pour **un** dessin de chaque
famille, exécuter le shader de sommet dans l'interprète sur le registre et la mémoire du moment, et
enregistrer dans `GetFloatConstant` chaque indice de constante **réellement lu**, avec la forme de
sa valeur. Une famille qui lit une constante de la bande, et dont cette constante est un
non-nombre, **démontre** la causalité pour ce shader. Une famille qui ne lit que des constantes
finies la réfute, et l'enquête repart.

Coût : une exécution de shader par famille et par seconde, soit une quarantaine, contre les 43 000
dessins par seconde du match. Négligeable, et borné par construction.

Trois réserves à porter dans l'en-tête du correctif quand il sera écrit :

1. l'interprète exécute **un** sommet ; l'indice `a0` d'un autre sommet du même maillage peut
   différer, donc une lecture non observée ne prouve pas l'absence de lecture ;
2. `CanInterpretShader` refuse un shader portant des résultats de lecture de texture — rare pour un
   étage de sommet, mais une famille refusée devra être **dite**, non omise ;
3. interpréter est une seconde exécution du shader, côté processeur : ce qu'elle lit est ce que
   *cette* exécution lit, et l'égalité avec l'exécution GPU repose sur l'interprète, pas sur une
   observation du GPU.

### 36.3 Pourquoi il n'est pas écrit cette nuit

Le correctif 0031 attend déjà un match pour parler, et le mandat dit de préparer le binaire puis de
s'arrêter. Écrire 0032 maintenant ajouterait un second instrument **non éprouvé** au même essai,
sans pouvoir le confronter à une exécution : si ses chiffres étaient surprenants, je ne saurais pas
distinguer un défaut de l'instrument d'un fait sur le titre. C'est précisément l'erreur commise
avec les compteurs de région de 0029, qui ont mesuré deux chemins sur plusieurs et se sont lus
comme un fait.

Ordre proposé : 0031 d'abord, lu sur un match ; puis 0032, écrit en sachant ce que 0031 aura dit.

## 37. Pourquoi le clavier n'atteignait pas le titre : deux défauts cumulés, dont une erreur de ma part

Le porteur a débranché la manette le 4 décembre pour me permettre de naviguer moi-même. Le clavier
ne commandait toujours rien. La cause n'est pas celle que j'avais annoncée.

### 37.1 Ce que j'avais affirmé, et qui était faux

J'avais écrit que `ChooseDeviceLocked` garde un seul périphérique par utilisateur et qu'une manette
physique, maintenue « dernier périphérique actif » par sa dérive au repos, occupait l'utilisateur 0
et empêchait le clavier d'atteindre le titre. **C'était faux.**

### 37.2 La cause réelle

```cpp
bool KeyboardMousePad::IsEnabled() const {
  return settings_.mnk_mode.Get() || settings_.mnk_passthrough.Get();
}

void KeyboardMousePad::EnumerateDevices(std::vector<rex::hid::PadDevice>& out) {
  if (!IsEnabled()) {
    return;
  }
  ...
```

`hid.mnk_mode` et `hid.mnk_passthrough` valent **`false`** par défaut
(`include/rex/hid/input_system.h`). Sans l'un des deux, `EnumerateDevices` n'énumère **aucun**
clavier : le clavier n'est pas une manette du tout. Il ne s'agissait donc pas d'un conflit de
périphériques, mais d'un périphérique qui n'existait pas.

Et un second défaut masquait le premier : jusqu'à la correction du §24.1, le fichier de
configuration **n'était pas lu**. Activer le réglage n'aurait rien changé. Les deux défauts se
cumulaient, et c'est pourquoi aucun essai antérieur n'a pu l'établir.

### 37.3 Vérification

`[hid] mnk_mode = true` ajouté à la configuration de lancement, puis un appui maintenu sur Entrée :

```
input: 2669 polls so far, user 0 last told buttons 0x0010, ...
input: 2731 polls so far, user 0 last told buttons 0x0010, ...
input: 2793 polls so far, user 0 last told buttons 0x0010, ...
```

`0x0010` est le bouton START. **Le titre reçoit les commandes du clavier.** Retirer la section
rétablit le défaut, sans reconstruction.

### 37.4 Ce que cela change, et ce que cela ne change pas

Cela **ne change pas** le §22.1 : pendant l'essai du porteur, les boutons et les axes atteignaient
bien le titre, parce qu'une manette physique était branchée et qu'une manette, elle, est toujours
énumérée. La mesure était juste ; mon explication de l'échec des injections ne l'était pas.

Cela change la méthode : je peux désormais piloter le jeu sans solliciter le porteur. La table des
liaisons est celle du SDK et non celle que je supposais — croix directionnelle sur **Shift+flèche**,
stick gauche sur **W A S D**, flèches nues sur le **stick droit** —, ce qui explique pourquoi mes
premiers appuis de direction ne produisaient rien.

### 37.5 Limite de la navigation à l'aveugle

Je ne regarde pas l'image (D-007) et je lis la phase dans la signature des dessins par trame, qui
est fiable : au repos elle est stable à ±0,5 dessin, et chaque appui utile la déplace. Elle dit
**où j'en suis**, pas **ce que l'écran propose**. Progression obtenue en aveugle : 30 → 53 → 72 →
198 → 403 → 165 → 190/207 → 212, avec le débit des maths vectorielles resté à **0**, donc hors
match. Atteindre un match exige de connaître les intitulés, ce que seul le porteur voit.

## 38. Le ballon qui bouge, et le zéro du correctif 0031

Run `j408-source2-034913Z`, 4 décembre. Le porteur a amené le jeu jusqu'à un match et rapporte :
**« au départ du match j'ai vu le ballon et il a bougé (pour la passe de début de match) »**.

### 38.1 Ce que le ballon tranche, et que douze mesures n'avaient pas tranché

| Lecture | État après cette observation |
|---|---|
| Blocage de l'état d'engagement | **écartée** : l'engagement a lieu, le ballon part |
| La simulation du match ne tourne pas | **écartée** : le ballon se déplace selon le jeu |
| La géométrie articulée ne s'affiche pas | **la seule debout** |

Un ballon est un maillage **non articulé** : il déclare ses constantes statiquement, ne lit donc
que des valeurs finies, et il s'affiche **et** se déplace correctement. Les joueurs sont articulés,
indexent leurs constantes à l'exécution, et la région qu'ils peuvent atteindre est remplie de
non-nombres. C'est la séparation la plus propre obtenue depuis le début de cette enquête : la même
trame, la même cible, la même caméra, le même instant — et ce qui est non articulé apparaît quand
ce qui est articulé manque.

### 38.2 Mesures du match en mouvement

| Mesure | Match figé (3 déc.) | Match en mouvement (4 déc.) |
|---|---|---|
| Maths vectorielles | 507 780/s, **compte fixe** | 509 769/s, variable |
| Dessins par trame | 687 à 715, **invariants à 0,2** | 855, et les comptes par famille **varient** |
| Familles en forme de joueur | sept à **42-44**, invariantes | 56, 56, 56, 36, 32, six à 28, 22 |
| Bande `c64-c191` | 100 % non finie | **100 % non finie** |
| Constantes non finies déclarées | 0 dans toutes les familles statiques | **0** |
| Dessins abandonnés | 0 | **0** |

Les comptes par famille qui **varient** sont la signature d'un écrêtage qui varie, donc d'une
caméra et d'entités qui bougent — là où le match figé les tenait invariants à la décimale. L'état
du jeu est donc meilleur qu'au §30, et le défaut des constantes est **inchangé**.

### 38.3 Le correctif 0031 rend zéro, et ce zéro est le résultat

```
constants c64-c191 in the memory they come from: 0 writes, 0 dwords, 0 NaN, 0 infinities,
0 finite, 0 zero; 0 destination ranges, 0 writes past the bound
```

Zéro écriture, dans un match où 0030 compte **6,58 millions** de mots écrits dans le bloc **dans la
même seconde** — dont environ 405 000 seulement par le chemin mémoire.

J'avais écrit que `WriteRegistersFromMem` était « le point unique où les mots sources d'une écriture
de constante sont lus ». **C'était faux, pour la seconde fois sur la même question.** Les 6,2
millions restants arrivent par des **paquets PM4 de type 0**, qui écrivent registre par registre
directement depuis l'anneau et ne traversent **aucune** des deux aides que j'avais instrumentées.

Je garde le correctif 0031 et son zéro. Une mesure qui ne trouve rien là où l'on attendait quelque
chose est un résultat : retirer l'instrument retirerait la preuve que le chemin mémoire ne porte
pas ce trafic.

### 38.4 Ce que cela répond quand même, et sans instrument de plus

Au point `WriteRegister`, la valeur écrite est **exactement** celle que le titre a placée dans son
flux de commandes : entre les deux il n'y a qu'un échange d'octets. Les 2,9 millions de mots non
finis par seconde que 0030 y compte dans `c64-c95`, et les 100 % de `c96-c191`, sont donc des
valeurs **déjà non finies dans la mémoire d'où elles viennent**.

**La première question du mandat A est répondue : oui.** Le correctif 0030 l'avait établi dès le
3 décembre, et c'est moi qui n'en avais pas vu la portée — j'ai cherché un instrument de plus là où
la mesure existante suffisait.

### 38.5 Le correctif 0032

Il ajoute, au point qui voit réellement le trafic, le **partage NaN contre infinis** par région de
32 constantes, et garde la **première** écriture fautive — indice de constante et valeur brute —
rapportée une seule fois pour tout le run. Un infini naît d'une division ou d'une réciproque de
zéro, ou d'un débordement ; un NaN d'un `0 × ∞`, d'un `∞ − ∞` ou d'une racine de négatif. Savoir
lequel domine dit quoi chercher en amont, et les compter ensemble perd exactement cela.

La classification réutilise `ShapeOf` de `gpu/xenos/constant_watch.h`, qui porte les douze tests
synthétiques de 0031, plutôt qu'une seconde copie du même test de bits. Le correctif ne suit pas de
plages de destination sur ce chemin : un paquet de type 0 écrit un mot, donc une table de plages
déborderait ses seize entrées immédiatement et ne rapporterait que sa propre borne.

### 38.6 Un progrès de méthode : je n'ai plus besoin du porteur pour atteindre un match

`[hid] mnk_mode = true` rend le clavier manette (§37), et le porteur m'a indiqué que j'étais au
menu de lancement. La navigation à l'aveugle reste guidée par la signature des dessins et par le
débit des maths vectorielles, qui vaut 0 hors match et ~510 000/s en match — un signal binaire
fiable. Les prochains essais sont donc à ma charge.

## 39. Huit millions de NaN par seconde, et pas un seul infini

Run `j408-split-041047Z`, 4 décembre. **J'ai atteint le match seul**, sans solliciter le porteur :
`[hid] mnk_mode = true` rend le clavier manette, et la phase se lit dans la signature des dessins
et dans le débit des maths vectorielles — 0 hors match, 507 780/s dedans. La séquence utile, pour
mémoire : START au titre, puis A, A, START, A jusqu'au premier menu (53 dessins/trame), puis START
(→ 72), A (→ 209), A (→ 410), A (→ 402), A (→ 166), A (→ 190), puis **stick gauche vers la gauche
suivi de A**, qui lance le chargement (4 174 → 1 323 → 2 468 dessins/trame) et aboutit au match.

### 39.1 Le partage, par région de 32 constantes

| Région | Mots écrits | Non finis | **NaN** | **Infinis** |
|---|---|---|---|---|
| c0-31 | 406 080 | 7 980 | 7 980 | **0** |
| c32-63 | 77 760 | 5 760 | 5 760 | **0** |
| c64-95 | 3 360 640 | 3 156 064 | 3 156 064 | **0** |
| c96-127 | 1 910 400 | 1 910 400 | 1 910 400 | **0** |
| c128-159 | 1 643 520 | 1 643 520 | 1 643 520 | **0** |
| c160-191 | 1 128 960 | 1 128 960 | 1 128 960 | **0** |
| c192-223 | 589 440 | 589 440 | 589 440 | **0** |
| c224-255 | 225 600 | 11 040 | 11 040 | **0** |
| **Total** | | | **8 453 164/s** | **0** |

Sur 251 fenêtres d'une seconde. **Aucun infini, dans aucune région, jamais.**

### 39.2 La première écriture fautive

```
first constant write that is not a number: c32, value 7fc00000, which is a NaN
```

Émise à 05:13:39, soit **2 min 52 s** après le démarrage du processus, à une seconde où la trame
portait **396,8 dessins** — c'est-à-dire dans un **menu**, et non dans le match. L'empoisonnement
commence donc dès que le jeu prépare pour la première fois une scène de personnages articulés, bien
avant le coup d'envoi.

### 39.3 Ce que l'absence d'infinis élimine : mon propre candidat du §32.4

J'avais nommé un mécanisme précis : un produit scalaire `vmsum3fp128` s'annulant à **exactement**
zéro sur l'hôte et pas sur l'invité, puis `vrsqrtefp` transformant ce zéro en `+∞`, puis `0 × ∞`
donnant un NaN. **Ce mécanisme laisserait des infinis dans les données. Il n'y en a aucun.**

Plus généralement : une arithmétique produisant huit millions de NaN par seconde déborderait
quelque part et laisserait un infini quelque part. Zéro infini sur 251 fenêtres n'est pas le profil
d'un calcul qui dérape — c'est le profil d'une **valeur écrite exprès**.

Le candidat « divergence de sémantique invité/hôte » du §32.4 perd donc son mécanisme, et avec lui
l'intérêt de la régénération `[vector_math] = exact` que je soumettais au porteur. **Je retire cette
demande d'arbitrage** : elle coûterait une génération complète pour tester une hypothèse que la
mesure vient de vider.

### 39.4 `0x7FC00000`, et la question qui reste

`0x7FC00000` est le **NaN silencieux canonique**. C'est ce que produisent le PowerPC et le x86 pour
une opération invalide, et c'est aussi ce qu'un programme écrit délibérément pour marquer une valeur
comme non renseignée. Les deux lectures ont des conséquences opposées :

| Lecture | Ce qu'il faudrait alors chercher |
|---|---|
| **Remplissage délibéré** (une seule charge, `0x7FC00000`) | l'étape qui devait **écraser** ce remplissage par les matrices calculées, et qui ne tourne pas |
| **Résidu d'arithmétique** (charges variées) | l'opération qui produit le NaN, et ses opérandes |

Une opération invalide sur des opérandes différents propage des mantisses différentes : la
**charge** du NaN sépare donc les deux. C'est ce que mesure le correctif **0033**, par un décompte
de la charge canonique contre les autres, avec huit charges distinctes conservées et les écritures
au-delà de la borne comptées. Sa logique est dans `gpu/xenos/constant_watch.h`, avec **trois tests
synthétiques** propres.

### 39.5 L'état du faisceau

| Fait | Source |
|---|---|
| Les joueurs sont soumis au GPU, sept familles articulées | §25, §30 |
| Le chemin GPU est innocenté, dix mécanismes fermés | §22 à §30 |
| La simulation tourne et l'engagement a lieu | §38, le ballon qui bouge |
| Un maillage **non** articulé s'affiche dans la même trame | §38 |
| La région que les articulés indexent est remplie de NaN | §30, §39 |
| Les valeurs sont déjà des NaN dans la mémoire source | §38.4 |
| **Aucun infini**, donc pas une dérive de calcul | §39.1 |
| La première apparition est dans un **menu**, pas le match | §39.2 |

## 40. Les charges des NaN : propagation d'un NaN canonique, et une rétractation de ma rétractation

Run `j408-payload-042318Z`, 4 décembre, match atteint seul. Correctif 0033.

### 40.1 Quatre charges, et deux seulement portent le trafic

| Charge | Fenêtres où elle apparaît | Écritures/s dans le match | Ce que c'est |
|---|---|---|---|
| `0x7FC00000` | 118 | ~4,0 M | NaN silencieux **canonique** |
| `0xFFC00000` | 118 | ~4,4 M | le **même**, bit de signe posé |
| `0x7FFF0000` | 2 | — | une autre charge, mantisse `0x7F0000` |
| `0xFFFF0000` | 2 | — | la même, négative |

Zéro écriture au-delà de la borne de huit charges. Première écriture fautive du run : **`c32`,
`0x7FC00000`**.

### 40.2 Ce que cela établit

Une arithmétique sur des opérandes différents propage des **mantisses différentes**. Ici la
mantisse est `0x400000` dans 99,99 % des cas, et seul le **signe** varie. Ce n'est donc ni un
remplissage à motif unique, ni un éventail de résidus : c'est la **propagation d'un unique NaN
canonique** à travers toute la chaîne de transformation.

Et le `0xFFC00000` a une explication mécanique exacte dans notre propre code généré : le chemin
`kFast` de `vnmsubfp` est émis comme `xor(sub(mul(a,b), c), 0x80000000)`. Un NaN qui le traverse
ressort **avec son signe inversé**. Les deux charges dominantes sont donc un seul NaN, vu avant et
après des opérations qui nient.

La question que je posais au §39.4 — remplissage délibéré contre résidu d'arithmétique — ne se
tranche donc pas telle quelle, et je ne vais pas prétendre le contraire. Ce qui est établi est plus
précis et plus utile : **le NaN est créé une fois, sous sa forme canonique, puis propagé.** Sa
création est un évènement rare ; sa diffusion est massive.

### 40.3 Rétractation de ma rétractation du §39.3

Au §39.3 j'ai déclaré **mort** le candidat du §32.4 — la divergence de sommation de `vmsum3fp128` —
parce qu'il n'y a aucun infini, et j'ai en conséquence **retiré** la demande d'arbitrage sur une
régénération `[vector_math] = exact`. **Ce raisonnement était faux, et l'erreur est la mienne.**

Le mécanisme que j'avais écrit passait par un infini : produit scalaire à zéro, `vrsqrtefp(0) = +∞`,
puis `0 × ∞` = NaN. L'absence d'infinis tue bien **cette** variante. Mais il en existe une autre,
qui ne produit **jamais** d'infini :

> un produit scalaire dont les termes s'annulent peut tomber, selon l'ordre de sommation, très
> légèrement **négatif** au lieu de très légèrement positif. `vrsqrtefp` d'un négatif rend un NaN
> **directement**, canonique, sans qu'aucun infini n'existe à aucun moment.

C'est exactement compatible avec les 8,45 millions de NaN canoniques et les zéro infinis, et c'est
exactement le point où `_mm_dp_ps`, dont l'arbre de sommation n'est pas celui de l'invité, peut
diverger. La fonction la plus chaude du match, `sub_826C13E8`, enchaîne `vmsum3fp128` puis
`vrsqrtefp` puis deux `vnmsubfp` — et `vnmsubfp` est précisément ce qui explique le `0xFFC00000`.

**Je réinstalle donc la demande d'arbitrage**, en la corrigeant : porter les neuf clés
`[vector_math]` à `exact` et régénérer est le test direct de ce candidat. Je l'avais retirée sur un
mécanisme de ma propre construction, pas sur la mesure.

### 40.4 Ce qui reste à distinguer, et comment

| Lecture | État |
|---|---|
| Le NaN est créé par une opération invalide de l'invité, fidèlement recompilée | ouverte |
| Le NaN est créé par une **divergence** d'ordre de sommation hôte/invité | **ouverte, mécanisme corrigé**, testable par régénération `exact` |
| Le NaN est un marqueur écrit exprès par le titre, jamais écrasé | ouverte |
| Le NaN naît d'un infini | **écartée** : aucun infini, nulle part, jamais |

Les trois premières se séparent au point de **création**, pas de propagation. La capture de la
première écriture le situe déjà : `c32`, dans un **menu**, 2 min 52 s après le démarrage.

### 40.5 Navigation : la signature des dessins ne suffit pas, l'empreinte des shaders oui

Le rejeu de la séquence a échoué parce que **des écrans différents partagent le même compte de
dessins** — 52, 53, 56 et 57 appartiennent à plusieurs écrans, et mes appuis sur B et BACK
m'avaient en fait ramené au lanceur sans que le compte le dise. L'ensemble des **couples de
shaders** employés, lui, distingue les écrans sans ambiguïté : le lanceur est
`13e0, b6c9, 4f32, 1e68, 5db2`, et chaque écran suivant ajoute ses propres familles.

`private/host/screen.sh` imprime cette empreinte, et c'est elle qui a permis de refaire le chemin.
Le dernier pas dépend de la position de la sélection, qui n'est pas mémorisée entre les passages :
il faut sonder les directions jusqu'à la signature de chargement (> 800 dessins/trame). Aucun de
ces signaux ne regarde l'image.

## 41. La fonction que j'avais désignée est disculpée par la mesure

Run `j408-plane-043740Z`, 4 décembre, match atteint seul. Sonde privée, sixième passe.

### 41.1 Le dispositif

`sub_826C13E8` est la fonction la plus chaude d'un match et son corps enchaîne exactement les
opérations qui peuvent fabriquer un NaN canonique sans passer par un infini : deux soustractions de
vecteurs, un produit vectoriel, `vmsum3fp128`, `vrsqrtefp`, puis deux `vnmsubfp`. Ses trois vecteurs
d'entrée vivent en mémoire invitée aux adresses `r6`, `r7` et `r8` ; son résultat est écrit à
`r3 + 32`.

La sonde lit les trois entrées **avant** l'appel, laisse le corps réel s'exécuter, lit la sortie
**après**, et classe chaque appel en quatre : créé (entrées finies, sortie non), propagé (une
entrée déjà fautive, sortie fautive), nettoyé (entrée fautive, sortie finie), ou fini de bout en
bout. Une capture **bornée** à seize mots était prévue pour la première création.

### 41.2 Le résultat

```
plane: 360085 calls in the last second, 0 created a value that is not a number from finite
inputs, 0 propagated one, 0 cleaned one, 360085 finite throughout, 0 with an argument that was
not a vector address
```

**360 085 appels par seconde, tous finis en entrée et finis en sortie.** Aucune création, aucune
propagation. La capture de première création n'a jamais été émise, parce qu'il n'y a jamais eu de
création.

### 41.3 Ce que cela élimine

| Lecture | État |
|---|---|
| `sub_826C13E8` crée le NaN | **écartée par mesure** |
| `sub_826C13E8` propage un NaN reçu | **écartée** : ses entrées sont toujours finies |
| Le candidat du §40.3 agit **à ce site** | **écarté** : c'est le site qui fait la suite en cause, et il est propre |

Et une conséquence qui me revient : la demande d'arbitrage sur une régénération
`[vector_math] = exact`, que j'avais retirée au §39.3 puis réinstallée au §40.3, **perd son site**.
Le candidat subsiste comme **classe** — une divergence d'ordre de sommation peut agir dans
n'importe laquelle des milliers de fonctions employant `vmsum3fp128`, et la régénération reste le
seul test qui les couvre toutes d'un coup — mais plus aucun site n'est nommé pour l'étayer.

Je le dis sans détour : j'ai retiré cette demande sur un mécanisme mal spécifié, l'ai réinstallée
sur un mécanisme corrigé, et la mesure vient de retirer le seul site qui la motivait. Elle reste
soumise au porteur, **en priorité basse** : trouver où le NaN naît vaut mieux que régénérer pour
tester une classe entière à l'aveugle.

### 41.4 Ce que la mesure dit aussi, et qui est utile

Cette fonction traite 360 000 triplets de points par seconde, **tous finis**. Les données
géométriques qu'elle consomme sont donc saines. Le NaN ne vient pas de la géométrie que ce chemin
manipule : il vient d'ailleurs, et « ailleurs » est désormais plus petit.

### 41.5 Le pas suivant, qui ne demande pas de régénération

Le NaN arrive dans le bloc de constantes par des paquets de type 0, c'est-à-dire copié depuis un
tampon du titre. Ce tampon existe donc en mémoire invitée, **déjà rempli de `0x7FC00000`**, avant
tout envoi au GPU. Le localiser est un balayage borné de la mémoire invitée à la recherche de
longues suites de ce motif : cela nomme les tableaux source, et la sonde peut ensuite surveiller
qui y écrit. Aucune régénération, une seule réédition de liens.

## 42. La contamination prise en flagrant délit : une graine de 720 NaN, puis la saturation

Run `j408-plane-043740Z`, 416 à 464 fenêtres d'une seconde couvrant le lanceur, les menus, un écran
de personnages et un match.

### 42.1 Les NaN sont strictement liés au rendu articulé

| | Secondes | Écritures dans `c96-127` | Dont non finies |
|---|---|---|---|
| **Sans** aucun dessin à indexation dynamique | 211 | 1 896 960 | **0** |
| **Avec** des dessins à indexation dynamique | 253 | 432 393 888 | 414 612 588 (95,9 %) |

Zéro sur 1,9 million d'un côté, 95,9 % sur 432 millions de l'autre. La corrélation ne laisse pas de
place au hasard : **les écritures qui accompagnent la géométrie articulée sont les écritures de
NaN**.

### 42.2 Et la bande est saine quand le rendu articulé commence

| Seconde | `c64-95` NaN/écrites | `c96-127` | `c128-159` | Dessins articulés/trame |
|---|---|---|---|---|
| 05:41:20 | 0 / 3 840 | 0 / 3 840 | 0 / 3 840 | 0 |
| **05:41:21** | **720 / 369 792** | 0 / 320 064 | 0 / 18 176 | 1 599 |
| 05:41:22 | 1 080 / 411 840 | 0 / 356 160 | 0 / 19 200 | 1 599 |
| 05:41:23 | 158 132 / 568 784 | 114 272 / 436 784 | 89 956 / 101 952 | 1 721 |
| 05:41:24 | 267 480 / 766 560 | 193 200 / 568 800 | 152 640 / 160 320 | 1 705 |
| 05:41:25 et après | ~267 000 / ~700 000 | ~190 000 / ~515 000 | ~152 000 / ~160 000 | ~1 680 |

Le volume d'écritures est multiplié par **cent** à 05:41:21 — l'envoi des matrices de peau qui
démarre — et pendant **deux secondes** la géométrie articulée est dessinée avec un bloc de
constantes **entièrement sain**. Les premiers NaN sont **720 sur 369 792**, soit **0,2 %**, dans la
seule région `c64-95`. Puis 0,3 %. Puis 28 %. Puis saturation.

### 42.3 Ce que cette forme établit, et ce qu'elle élimine

**Ce n'est pas un remplissage.** Un remplissage délibéré poserait son motif d'un coup, au moment de
l'allocation ou de l'initialisation. Ici la bande est **finie** quand le rendu articulé commence, et
elle se dégrade sur deux à trois secondes à partir d'une graine de 0,2 %.

| Lecture | État |
|---|---|
| Marqueur « non renseigné » écrit exprès, jamais écrasé | **écartée** : la bande est finie pendant deux secondes de rendu articulé |
| Tableau jamais initialisé | **écartée** : il est initialisé, et correctement |
| Un NaN créé une fois, puis **propagé par une étape qui accumule** d'une trame à la suivante | **la seule compatible** avec une croissance de 0,2 % à 95 % en trois secondes |

Une croissance progressive à partir d'une graine minuscule est la signature d'une boucle de
rétroaction : un NaN entre dans une matrice, cette matrice sert à calculer la suivante, et la
contamination se répand jusqu'à saturer. C'est aussi pourquoi la charge reste **canonique** : un
NaN propagé conserve sa mantisse, et seul `vnmsubfp` lui retourne le signe.

### 42.4 Une prédiction falsifiable, à vérifier d'un coup d'œil

Si la contamination met deux à trois secondes à saturer, alors **au tout début d'un match les
joueurs devraient être visibles pendant environ deux secondes, puis disparaître.** Le porteur a déjà
rapporté avoir vu le ballon partir pour la passe d'engagement ; la question est maintenant précise
et ne demande aucune mesure : **voit-on les joueurs dans les premières secondes, avant qu'ils ne
s'effacent ?**

Une réponse positive confirmerait le mécanisme de bout en bout. Une réponse négative le mettrait en
difficulté, et il faudrait alors expliquer pourquoi deux secondes de constantes saines ne
produisent rien de visible.

### 42.5 Ce qu'il reste à trouver, et où chercher

La **graine**. 720 NaN dans une seconde, dans `c64-95` seulement, au moment où l'envoi des matrices
démarre. Ce qui précède immédiatement cet instant est le candidat : la première passe de calcul des
matrices de peau. `sub_826C13E8` est disculpée (§41), donc ce n'est pas le chemin géométrique
qu'elle sert.

Un mécanisme reste à écarter ou à retenir, et il est bon marché à tester : **une division par un
écart de temps nul**. `0 / 0` rend exactement le NaN canonique **sans aucun infini**, ce qui est le
seul profil compatible avec les 8,45 millions de NaN et les zéro infinis mesurés. Et ce projet a
déjà touché à l'horloge invitée (correctif 0012). Si deux lectures consécutives de l'horloge rendent
la même valeur, l'écart vaut zéro, et une animation qui divise par cet écart produit la graine.

## 43. La graine fait une matrice, et la propagation a la forme d'un squelette

### 43.1 L'arithmétique de la graine

| Seconde | NaN/s dans `c64-95` | Par trame à 60 im/s | En constantes | En matrices 3×4 |
|---|---|---|---|---|
| 05:41:21 | 720 | 12 mots | **3** | **1** |
| 05:41:22 | 1 080 | 18 mots | 4,5 | 1,5 |
| 05:41:23 | 158 132 | 2 636 mots | 659 | ~220 |
| 05:41:24 et après | ~267 000 | ~4 450 mots | ~1 112 | ~370 |

Une matrice d'os est **trois constantes** de quatre flottants — une matrice 3×4, la forme usuelle
d'une transformation rigide. La graine mesurée est donc **une seule matrice par trame**, puis une
et demie, puis deux cent vingt.

### 43.2 Ce que cette progression dit du mécanisme

Une contamination qui part d'**une** matrice, double presque, puis saute à deux cents en une
seconde, et sature ensuite : c'est la forme d'une **hiérarchie**. Un squelette se calcule en
multipliant la matrice d'un os par celle de son parent ; un NaN dans un parent contamine tous ses
enfants à la trame suivante, et le nombre d'os atteints croît en descendant l'arbre jusqu'à le
couvrir entièrement.

C'est cohérent avec tout le faisceau :

| Observation | Expliquée par |
|---|---|
| Charge **canonique** conservée (`0x7FC00000`) | un NaN propagé garde sa mantisse |
| L'autre charge est `0xFFC00000` | `vnmsubfp`, émis comme `xor(..., 0x80000000)`, retourne le signe |
| **Zéro infini**, jamais | une multiplication de matrices propage sans jamais déborder |
| Deux secondes saines au départ | le temps que le NaN descende l'arbre |
| Saturation à 95 %, pas 100 % | les os de la racine et les objets non articulés restent sains |
| Le ballon s'affiche et bouge | il n'a pas de squelette |

### 43.3 Ce qui reste, et l'instrument qui le nomme

Il reste **l'os zéro** : quelle matrice devient NaN la première, et pourquoi.

La capture de première écriture du correctif 0032 ne suffit pas : elle est émise **une fois par
run**, et elle a donc tiré sur l'évènement de 05:13:39 dans un menu, pas sur la graine du match.
L'instrument qui la nommerait est une variante bornée : garder la **première écriture non finie de
chaque région**, avec son indice de constante — ce qui dit quelle ligne de quelle matrice part la
première — et non une seule pour tout le processus.

C'est petit, c'est borné, et cela ne demande ni régénération ni essai du porteur, seulement une
réédition de liens. Je ne l'écris pas dans l'immédiat : la prédiction du §42.4 attend une réponse
du porteur, et si les joueurs sont bien visibles deux secondes au début d'un match, le mécanisme
est confirmé de bout en bout et l'instrument suivant se conçoit en le sachant.

### 43.4 Candidat de mécanisme pour la graine, et pourquoi il reste ouvert

Une division `0 / 0` rend exactement le NaN canonique **sans aucun infini**, seul profil compatible
avec les mesures. Le titre lit l'heure directement dans `KeTimeStampBundle`, une structure de la
mémoire invitée que le correctif 0018 a rendue complète et qu'un minuteur rafraîchit toutes les
**millisecondes**. À 60 images par seconde la trame dure 16,7 ms, donc un écart par trame ne peut
pas être nul — mais une étape qui lirait cette structure **plus d'une fois par milliseconde**
verrait, elle, un écart nul.

Ce candidat ne peut pas être observé directement : le titre lit la structure en mémoire, sans
passer par un appel que le SDK pourrait intercepter. Ce qui est mesurable est la **cadence réelle**
du rafraîchissement : si le minuteur ne tient pas la milliseconde et avance par bonds, la fenêtre
pendant laquelle un écart vaut zéro s'élargit d'autant. C'est l'autre instrument à écrire, et il
est indépendant du premier.

## 44. La contamination commence avant le match, et deux de mes lectures tombent

Le porteur rapporte, le 4 décembre : **« Les joueurs ne sont jamais apparus lors de mes précédents
essais, même brièvement. »** La prédiction du §42.4 n'est donc **pas** confirmée, et il demande de
vérifier si la contamination commence pendant les menus, le chargement ou les cinématiques, avant
que le terrain n'apparaisse. Elle commence là, et la mesure le dit sans ambiguïté.

### 44.1 Correction de provenance, d'abord

Les §39 à §43 nommaient les runs `j408-split-051029Z`, `j408-payload-053708Z` et
`j408-plane-061517Z`. **Ces noms sont faux** : les runs réels sont `j408-split-041047Z`,
`j408-payload-042318Z` et `j408-plane-043740Z`. Les chiffres viennent bien des journaux réels — ils
ont été lus par le chemin enregistré au moment de la mesure — mais les étiquettes que j'ai écrites
étaient inventées, et la provenance est exactement ce qui rend une mesure vérifiable. Corrigé
partout.

### 44.2 La contamination commence 83 secondes avant le match

| Évènement | Instant |
|---|---|
| Dernière seconde **sans aucun** NaN | 05:41:20 |
| **Première** seconde avec des NaN | **05:41:21** (114 327 NaN) |
| Première seconde au régime de maths du match | **05:42:44** |

**Quatre-vingt-trois secondes** séparent les deux. À l'instant de la première contamination, la
trame porte 1 878 dessins et le débit des maths vectorielles vaut 108 par seconde : ce n'est pas un
match.

Et la scène de cet instant est caractérisée par son recensement :

| Instant | Familles | Dessins | Dont à indexation dynamique | NaN |
|---|---|---|---|---|
| 05:41:19 | 14 | 112 | **0** | **0** |
| 05:41:22 | 29 | 1 947 | **1 599** | oui |
| 05:41:26 | 60 | 4 228 | 1 673 | oui |

À 05:41:19 la scène est plate : quatorze familles, cent douze dessins, **aucune** indexation
dynamique, aucun NaN. À 05:41:22 la géométrie articulée arrive en force — 1 599 dessins
dynamiques, dont une famille de 1 182 dessins à 490 index — et les NaN sont là.

**La contamination commence donc à l'instant exact où la géométrie articulée apparaît pour la
première fois**, dans la séquence d'avant-match, et elle persiste. Quand le match démarre, l'état
est déjà saturé : c'est pourquoi les joueurs n'apparaissent **jamais**, même brièvement. La mesure
et l'observation du porteur concordent, et c'est ma prédiction qui était fausse — les deux secondes
saines ont bien eu lieu, mais quatre-vingt-trois secondes trop tôt pour qu'un œil au coup d'envoi
les voie.

### 44.3 Retrait de la graine d'une matrice et de la propagation hiérarchique

Le §43 affirmait une graine de **720 NaN par seconde, soit une matrice 3×4 par trame**, puis une
propagation en arbre. **Les deux sont retirés.** Le 720 était la part de la seule région `c64-95` ;
la première seconde contaminée en porte en réalité **114 327**, répartis d'un coup sur cinq régions :

| Seconde | c0-31 | c32-63 | c64-95 | c96-127 | c128-159 | c160-191 | c192-223 | c224-255 |
|---|---|---|---|---|---|---|---|---|
| 05:41:20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **05:41:21** | **71 036** | 7 211 | 720 | 0 | 0 | 960 | 0 | **34 400** |
| 05:41:22 | 106 560 | 10 800 | 1 080 | 0 | 0 | 1 440 | 0 | 51 600 |
| 05:41:23 | 32 370 | 2 906 | **158 132** | **114 272** | **89 956** | 65 328 | 34 080 | 21 608 |
| 05:41:24 | 6 750 | **0** | 267 480 | 193 200 | 152 640 | 109 920 | 58 080 | 12 960 |

Il n'y a pas de graine minuscule : l'apparition est **large et simultanée**, la plus forte dans
`c0-31` et `c224-255` — les régions que les familles **visibles** déclarent. Puis, deux secondes
plus tard, l'image **bascule** : `c0-31` retombe à 6 750, `c32-63` passe à **zéro**, et la bande
`c64-c191` prend l'essentiel.

Une apparition simultanée dans cinq régions suivie d'une redistribution n'est pas la signature
d'un NaN unique descendant un arbre d'os. **Je ne retiens donc plus la propagation hiérarchique**,
comme le porteur le demande, et j'écarte l'arithmétique qui la soutenait : elle venait d'avoir
regardé une seule région.

### 44.4 Ce qui reste établi après ces retraits

| Fait | Source |
|---|---|
| Les NaN sont strictement liés aux dessins à indexation dynamique : 0 sur 1,9 M sans, 95,9 % sur 432 M avec | §42.1 |
| Toutes les valeurs non finies sont des NaN ; **zéro infini**, jamais, nulle part | §39.1 |
| Deux charges seulement, `0x7FC00000` et son opposé, la mantisse ne varie pas | §40.1 |
| Les valeurs sont déjà des NaN dans la mémoire d'où elles viennent | §38.4 |
| La contamination commence avec le premier dessin articulé, 83 s avant le match | §44.2 |
| La scène d'avant est saine : 112 dessins, aucune indexation dynamique, aucun NaN | §44.2 |
| `sub_826C13E8` ne crée ni ne propage : 360 085 appels/s, tous finis | §41.2 |
| Le chemin GPU est innocenté, dix mécanismes fermés | §22 à §30 |

## 45. La cadence de l'horloge est fidèle : le candidat du temps nul est écarté

Run `j409-first-064217Z`, correctif 0034, second instrument. Mesure autonome, sans essai du porteur.

### 45.1 Le relevé

Sur **320 fenêtres d'une seconde** et **320 181 rafraîchissements**, y compris sous la charge des
menus jusqu'à 400 dessins par trame :

| Mesure | Valeur |
|---|---|
| Rafraîchissements par seconde | 1 000 à 1 001 |
| Écarts au-delà de **2 ms** | **2 sur 320 181**, soit 0,0006 % |
| Écarts au-delà de **5 ms** | **0** |
| Écarts au-delà de **16 ms** | **0** |
| Écart le plus long de tout le run | **2,707 ms** |

Les écarts très courts qui apparaissent — jusqu'à 0,003 ms — sont la compensation du minuteur après
un écart légèrement long, et non une anomalie : le compte par seconde reste à 1 000.

### 45.2 Ce que cela écarte

`KeTimeStampBundle` avance donc **fidèlement à la milliseconde**. Deux conséquences :

- à 60 images par seconde la trame dure 16,7 ms, donc un écart calculé **par trame** vaut une
  quinzaine de tops et **ne peut pas être nul** ;
- un titre qui lirait la structure **deux fois dans la même milliseconde** verrait bien un écart
  nul — mais il le verrait **aussi sur la console**, où l'interruption d'horloge bat au même rythme
  d'une milliseconde. Ce ne serait donc pas un défaut du portage.

**Le candidat « division par un écart de temps nul causé par notre minuteur » est écarté.** C'est
le second mécanisme que je proposais pour la graine, et le second que la mesure vide. Le premier
était le chemin `vmsum3fp128` / `vrsqrtefp` de `sub_826C13E8`, disculpé au §41.

### 45.3 Limite de ce relevé

Il mesure la cadence du **rafraîchissement**, pas les lectures du titre : celles-ci sont de simples
accès à la mémoire invitée et n'atteignent jamais le SDK. Le relevé **borne ce qui est possible** —
et la borne est serrée — sans montrer ce que le titre fait. Et il a été pris au lanceur et dans les
menus, pas pendant un match ni pendant la scène articulée, faute d'avoir pu les atteindre lors de
ce run.

### 45.4 Le premier instrument attend une scène articulée

Le premier write non fini **par région** est construit et en place, et il n'a **rien émis** : sur
tous les écrans de menu traversés — jusqu'à 407 dessins par trame et 17 familles — **aucune région
n'a reçu une seule valeur non finie**. Ce qui confirme le §44.2 par un autre chemin : les menus sans
géométrie articulée sont sains.

La navigation à l'aveugle a buté sur un écran que rien ne franchit : à 190 et 207 dessins par
trame, A fait basculer deux états et les six autres entrées ne produisent rien. Ce n'est pas une
liste mais un dialogue, et les deux chemins qui avaient lancé un match lors des runs précédents —
`LS_DOWN` puis A, et `LS_LEFT` puis A — n'y mènent plus, la surbrillance n'étant pas conservée
entre les passages.

## 46. La première écriture de chaque région : la contamination naît dans `c0-c31`, intacte

Run `j409-first3-073218Z`, correctif 0034, premier instrument. **Scène articulée atteinte sans
solliciter le porteur**, après correction de ma séquence de pilotage : l'alternance utile est
`START A START A` — c'est le **second** START qui franchit l'écran, et mon script n'en mettait
qu'un. Le dernier pas est `LS_DOWN LS_DOWN A`, deux déplacements avant la validation.

### 46.1 Les huit premières écritures, en deux vagues

| Vague | Instant | Région | Première constante | Valeur |
|---|---|---|---|---|
| **1** | 08:35:36.502 | 0 — c0 à c31 | **c4** | `7fc00000`, NaN **positif** |
| **1** | 08:35:36.502 | 1 — c32 à c63 | **c32** | `7fc00000`, NaN **positif** |
| 1 | 08:35:36.502 | 2 — c64 à c95 | c92 | `ffc00000`, négatif |
| 1 | 08:35:36.502 | 5 — c160 à c191 | c164 | `ffc00000` |
| 1 | 08:35:36.502 | 7 — c224 à c255 | c229 | `ffc00000` |
| **2** | 08:35:38.503 | 3 — c96 à c127 | **c96** | `ffc00000` |
| **2** | 08:35:38.503 | 4 — c128 à c159 | **c128** | `ffc00000` |
| **2** | 08:35:38.503 | 6 — c192 à c223 | **c192** | `ffc00000` |

Deux structures s'y lisent.

**La seconde vague tombe exactement sur la première constante de chaque région** — c96, c128,
c192 — et exactement **2,001 s** après la première. C'est la signature d'un envoi **en bloc**
démarrant à une frontière, non d'une contamination qui se répandrait de voisin en voisin.

**Seules `c4` et `c32` reçoivent le NaN non négatif**, `0x7FC00000`, le canonique intact. Toutes
les autres reçoivent `0xFFC00000`, c'est-à-dire un NaN **ayant déjà traversé une opération qui
inverse le signe** — et `vnmsubfp`, émis `xor(..., 0x80000000)`, en est une.

### 46.2 Les volumes confirment le sens de la contamination

| Seconde | NaN par région |
|---|---|
| 08:35:35 | **aucun** |
| **08:35:36** | **c0-31 : 56 796**, c32-63 : 5 731, c64-95 : 576, c160-191 : 768, c224-255 : 26 496 |
| 08:35:37 | mêmes régions, doublées |
| 08:35:38 | c64-95 : 115 532, puis c96-127 : 81 976, c128-159 : 66 180, c192-223 : 20 504 |
| 08:35:39 | c32-63 retombe à **0** ; la bande porte l'essentiel |

Et les charges, par seconde : **58 836 canoniques positifs contre 31 531 autres**, puis 110 260
contre 59 226 — le **positif domine d'abord** —, puis le rapport s'inverse : 172 618 contre
232 868, puis 416 857 contre 362 036.

**La contamination naît donc dans `c0-c31`, sous sa forme intacte, à partir de `c4`.** La forme
négative apparaît dans le même instant ailleurs, puis prend le dessus à mesure que la bande se
remplit. Aucun infini, à aucune seconde, dans aucune région.

### 46.3 Le contexte, et ce qu'il écarte encore

À 08:35:35 la scène porte 40 familles, 1 434 dessins et **429 dessins articulés**, sans un seul
NaN. La contamination survient à la seconde suivante, pendant une transition — à 08:35:37 la scène
retombe à 121 dessins.

La cadence de l'horloge pendant ces secondes : 1 000 à 1 001 rafraîchissements, écart le plus long
1,263 ms, **aucun au-delà de 2 ms**. L'horloge est hors de cause à l'instant même de la
contamination, et non seulement en moyenne.

### 46.4 Ce que cela donne au troisième volet

Le producteur écrit **`c4` et `c32` avec un NaN canonique intact**, et c'est le point le plus proche
de la source que la mesure puisse atteindre depuis le GPU. Tout le reste — `c92`, `c164`, `c229`,
puis les blocs à `c96`, `c128`, `c192` — porte déjà la marque d'un traitement.

Ce que cela **n'établit pas** : que `c4` soit la source. Une écriture peut porter un NaN intact et
venir elle-même d'un tampon déjà corrompu ; le signe dit seulement qu'elle n'a pas traversé
d'inversion. Et l'ordre dans une même milliseconde n'est pas résolu : les cinq premières régions
sont rapportées au même horodatage.

La suite, à instruire : ce qui écrit `c0-c31` à ce rythme — 56 796 mots dans la première seconde,
soit environ sept réécritures de la région par trame — et pourquoi le premier indice touché est
`c4` et non `c0`.

## 47. Le titre reçoit les commandes et les ignore jusqu'à ce qu'il ait fini : une cadence, pas une panne

Le porteur a signalé le 4 décembre que mes appuis « n'ont pas l'air de fonctionner ». La mesure dit
le contraire, et ce que la mesure dit ensuite est plus intéressant que l'alternative.

### 47.1 Les appuis arrivent, c'est mesuré

| Vérification | Résultat |
|---|---|
| Rapports du correctif 0021 pendant un maintien de 3 s | **13 → 16** : le titre voit START |
| Valeurs de boutons vues dans un run | `0x0000`, `0x0001`, `0x0002`, `0x0010`, `0x1000`, `0x1010` |
| Focus de la fenêtre | `wc2010`, vérifié avant chaque appui |
| Boucle de rendu | `sub_82732790` à **60 appels par seconde**, un par trame |

Le titre reçoit donc les boutons, la croix directionnelle et les combinaisons, il rend soixante
images par seconde, et il **n'avance pas**. Ce n'est ni l'injection, ni le focus, ni une panne.

### 47.2 La cause : il faut du temps entre les entrées

La même chaîne `START A START A`, avec **2,4 s** de temporisation, ne produit rien. Avec **10 s**,
elle donne immédiatement :

```
START -> 71,8 draws/frame
A     -> 185,0
START -> 190,3
A     -> 207,5
```

Le titre ignore l'entrée jusqu'à ce qu'un travail asynchrone s'achève — un chargement d'écran, très
probablement. Cela explique rétrospectivement mes deux réussites : entre deux appuis je lisais les
journaux, ce qui laissait des dizaines de secondes, là où mes scripts enchaînaient en deux.

**La cause de l'intermittence était ma cadence**, et non la surbrillance, le focus ou le mode
d'entrée. `private/host/to_skinned.sh` porte désormais ces temporisations et la leçon en tête de
fichier.

### 47.3 Une fausse piste de ma part, vérifiée dans le code et retirée

J'avais activé `hid.mnk_passthrough` en croyant **ajouter** les frappes clavier à la manette. Le
code dit l'inverse :

```cpp
Result<rex::hid::PadState> KeyboardMousePad::GetState(...) {
  ...
  if (IsPassthrough()) {
    return Err<rex::hid::PadState>(ErrorCategory::kNotFound,
                                   "passthrough keeps the user free for a pad");
  }
```

Le mode frappe clavier **remplace** la manette. En l'activant j'avais supprimé toute entrée de
manette, et le run suivant ne voyait plus que `0x0000`. Retiré, avec la raison inscrite dans
`app/wc2010.toml` pour que personne ne la réessaie. Le code montre aussi que l'état n'est rapporté
que si la fenêtre a le **focus**, ce que le script assure.

Et une correction au §37 : j'y concluais que `mnk_mode` suffisait parce que START était reçu.
Recevoir n'est pas être écouté.

### 47.4 Le producteur : état honnête

Le troisième volet validé par le porteur demande une **scène contaminée vivante** et un profil, car
le GPU ne voit que le dernier maillon : le titre écrit en mémoire, le pilote D3D copie dans le
tampon d'anneau, et les paquets de type 0 déposent dans les registres.

En attendant, un angle statique a été tenté et **il ne donne pas de résultat** : un en-tête de
paquet de type 0 pour les constantes de sommet encode le registre `0x4000 + index`, et 45 fonctions
du module insèrent cet immédiat par `ori rX,rY,16384`. **C'est un rétrécissement par conjecture,
pas une mesure** — un `ori 0x4000` peut être tout autre chose, et je ne retiens pas cette liste
comme un ensemble de suspects.

Ce qui est en revanche acquis pour cibler le sondage : le producteur écrit **`c4` et `c32` avec un
NaN canonique intact**, à raison d'environ sept réécritures de `c0-c31` par trame, et tout le reste
porte déjà la marque d'une inversion de signe. La fonction cherchée écrit donc dans les constantes
**basses**, pas dans la bande.

## 48. Nommer le tampon du titre : le saut que `LOAD_ALU_CONSTANT` permet

### 48.1 Pourquoi le profilage tombe, et pourquoi ce n'est pas grave

Le plan annoncé — profiler la scène contaminée avec `perf` en mode plat, puis sonder les fonctions
chaudes ainsi nommées — **ne peut pas être exécuté** : `perf` n'est plus disponible sur cette
machine, ni dans le shell de développement ni dans le système. Je ne vais pas le réclamer : la
mesure de 0034 ouvre un chemin plus direct.

### 48.2 Le raisonnement, à partir des huit premières écritures

`c4` et `c32` sont les **deux seuls** points recevant `0x7FC00000`, le NaN canonique **intact**.
Tous les autres — `c92`, `c164`, `c229`, puis les blocs à `c96`, `c128`, `c192` — reçoivent
`0xFFC00000`, c'est-à-dire le même NaN **après une opération qui inverse le signe**, ce que fait
`vnmsubfp`, émis `xor(..., 0x80000000)`.

Or `c32` appartient à `c32-63`, et le correctif 0029 montre cette région alimentée par
**`LOAD_ALU_CONSTANT`**. Ce paquet est le seul qui charge des constantes **depuis la mémoire
invitée**, et il porte donc l'**adresse** du tampon du titre. Toutes les mesures précédentes
étaient prises au registre, où l'on ne voit que ce que le flux de commandes livre.

### 48.3 Le correctif 0035

Deux parties, diagnostic seul.

La surveillance de 0031 était réglée sur `c64-c191`, la bande. Elle couvre maintenant le **bloc
entier**. Ne regarder que la bande passait à côté du seul endroit où la source peut être nommée —
défaut de mon cadrage, non de l'instrument.

Et dans `ExecutePacketType3_LOAD_ALU_CONSTANT`, le premier chargement dont les données **portent
déjà** une valeur non finie est rapporté **une fois pour tout le run** : l'adresse invitée, la
taille en mots, la constante de destination et l'indice dans le chargement, la valeur fautive, et
les **quatre premiers mots** du tampon. Quatre mots identifient un tampon sans en copier le
contenu, ce qui est la borne que le mandat demande.

### 48.4 Une incohérence de mes compteurs, consignée et non exploitée

Dans la même seconde de la même scène, `c32-63` affiche **77 760** mots « au registre » et
**124 160** « depuis la mémoire ». Un total de chemin ne peut pas dépasser le total au registre.
Le plus probable est que le compteur mémoire compte ce qu'un paquet **demande** et non ce qui
atteint un registre.

Cela n'affecte ni les premières écritures de 0034, prises au registre, ni 0035, qui rapporte une
adresse et non un compte. Mais **les chiffres par région de 0029 ne doivent plus servir à de
l'arithmétique** tant que ce n'est pas tranché, et je le marque ici plutôt que de m'en apercevoir
plus tard.

### 48.5 Le chemin vers la scène contaminée, désormais fiable

`private/host/to_skinned.sh`, avec la leçon du §47 en tête :

| Étape | Entrée | Signature attendue |
|---|---|---|
| Sortir de l'intro | `START`, répété, temporisation 4 s | jusqu'à > 45 dessins/trame |
| La chaîne | `START A START A`, temporisation **10 s** | 53 → 57 → 73 → 185 |
| L'approche | `A`, jusqu'à quatre fois | 400 puis 165 à 190 |
| Le lancement | balayage, `LS_DOWN A` et variantes | > 800, et les lignes de 0034 |

Les temporisations longues sont la clé : le titre reçoit les boutons mais ignore l'entrée jusqu'à
ce qu'un chargement asynchrone s'achève.

## 49. Deux de mes instruments se contredisent : la voie du tampon source est suspendue

Run `j409-source-085334Z`, correctif 0035. Scène contaminée atteinte (2 008 dessins par trame,
huit premières écritures par région relevées). **Aucune ligne d'adresse n'a été émise.**

### 49.1 Le résultat brut

| Mesure | Valeur |
|---|---|
| `LOAD_ALU_CONSTANT` émis | **25 380 par seconde**, tous de type ALU, 0 jeté |
| Adresse d'un chargement portant déjà un NaN | **aucune** |
| Surveillance du bloc entier (`Watch(0, 256)`) | **0 écriture, 0 mot, 0 NaN** |
| Compteur `from memory` de 0029, même run | `c32-63` : **986 688** mots ; `c224-255` : **61 064 000** |

### 49.2 La contradiction, et pourquoi je ne la tranche pas par le raisonnement

Les deux compteurs sont sur la **même** chaîne d'appels :

```cpp
void CommandProcessor::WriteALURangeFromMem(u32 start_index, u32* base, u32 num_registers) {
  CountConstantWrites(ConstantWrites().from_memory, start_index, num_registers);   // 0029
  WriteRegistersFromMem(start_index + 0x4000, base, num_registers);                // la surveillance est ici
}
```

Si `from_memory` compte 61 millions de mots, `WriteRegistersFromMem` est appelée avec des
destinations dans le bloc, et la surveillance **doit** se déclencher. Elle compte zéro.

Vérifications faites, qui n'expliquent rien : le module est frais et contient les trois chaînes
d'instruments, y compris celle de 0035 ; la fenêtre est bien `Watch(0, 256)` ; le site d'appel
calcule correctement le recouvrement ; et `from_ring` vaut zéro partout, donc l'autre chemin n'est
pas en cause.

Il y a en outre un signe indépendant que `from_memory` est le fautif : il **dépasse** le total
mesuré au registre — 205 000 mots par seconde pour `c224-255` contre 103 200 — ce qu'un total de
chemin ne peut pas faire. C'était déjà noté au §48.4.

**Je ne conclus donc ni dans un sens ni dans l'autre.** Deux instruments à moi donnent des lectures
incompatibles sur la même question ; l'un au moins est faux, et je ne sais pas encore lequel ni
pourquoi.

### 49.3 Ce que cela retire, et ce que cela ne retire pas

**Retiré** : le raisonnement du §48.2, qui partait de « `c32-63` est alimentée par
`LOAD_ALU_CONSTANT` » pour conclure qu'une adresse pouvait être nommée. Cette prémisse repose sur
le compteur suspect. L'absence de ligne d'adresse est d'ailleurs **cohérente** avec l'hypothèse
inverse : le chemin mémoire ne porterait aucune écriture vers le bloc, et tout passerait par les
paquets de type 0, où aucune adresse n'existe.

**Non retiré**, parce que mesuré en un point unique et non par comparaison de chemins :

| Résultat | Point de mesure |
|---|---|
| 8,45 M de NaN par seconde, **zéro infini** | `WriteRegister` |
| Deux charges seulement, `0x7FC00000` et son opposé | `WriteRegister` |
| Les huit premières écritures par région, `c4` et `c32` intactes | `WriteRegister` |
| Cadence de l'horloge, candidat du temps nul écarté | le minuteur lui-même |
| `sub_826C13E8` ne crée ni ne propage, 360 085 appels tous finis | la sonde, autour de l'appel |
| Les NaN strictement liés aux dessins articulés, 0 sur 1,9 M sans | `WriteRegister` |

### 49.4 Le pas suivant, et il est petit

Résoudre la contradiction avant d'aller plus loin. `CountConstantWrites` attribue ses régions à
partir de `start_index` traité comme un décalage en mots depuis la première constante ; la
surveillance, elle, reçoit l'indice **absolu** du registre. Si l'un des deux interprète mal son
paramètre, les totaux divergent exactement comme observé. Le vérifier demande un test synthétique
sur `CountConstantWrites`, c'est-à-dire la sortir dans un en-tête testable comme l'a été
`ConstantLoadWatch` — ce que le mandat D demandait déjà pour tout nouvel instrument, et que 0029
n'a pas eu.

C'est la dette de diagnostic qui se rappelle : l'instrument sans test est celui qui mentira.

## 50. La contradiction résolue : j'avais instrumenté une fonction que le moteur Vulkan contourne

Run `j409-differential-092259Z`, correctif 0036.

### 50.1 Le différentiel

```
from memory 0 0 0 0 0 0 0 2928
WriteRegistersFromMem called 0 times, 0 of them into the block, carrying 0 dwords
```

**Zéro appel**, pas même un seul, alors que `from_memory` compte 2 928 mots. C'est la troisième
issue que le correctif prévoyait, et elle désigne mon placement.

### 50.2 La cause

```cpp
// src/gpu/xenos/command_processor.h:240
virtual void WriteRegistersFromMem(u32 start_index, u32* base, u32 num_registers);

// src/gpu/xenos/vulkan/command_processor.h:274
void WriteRegistersFromMem(u32 start_index, u32* base, u32 num_registers) override;
```

La fonction est **virtuelle**, et `VulkanCommandProcessor` la **redéfinit**. La redéfinition traite
elle-même les plages de constantes et sort par des **retours anticipés** ; elle ne retombe sur
`CommandProcessor::WriteRegistersFromMem` qu'en dernier recours.

J'ai instrumenté la version de la **classe de base**. Nous employons le moteur **Vulkan**. Mes
instruments n'ont donc jamais tourné pour ces écritures — ni la surveillance des correctifs 0031 et
0035, ni le différentiel de 0036.

### 50.3 Ce que cela rétablit et ce que cela établit

**Rétabli** : le compteur `from_memory` du correctif 0029 est dans `WriteALURangeFromMem`, qui
n'est **pas** virtuelle. Il mesure donc réellement quelque chose — les mots *demandés* par le
chemin mémoire —, et la prémisse du §48.2, que j'avais retirée au §49.3, **tient** : `c32-63` et
`c224-255` sont bien alimentées par `LOAD_ALU_CONSTANT`.

Cela explique aussi son excès apparent sur le total au registre (205 600 contre 103 200 mots par
seconde pour `c224-255`) : la redéfinition Vulkan **filtre**, et n'écrit qu'un sous-ensemble de ce
que le paquet demande. `from_memory` compte la demande, `at_the_register` l'aboutissement. Les deux
sont justes et ne mesurent pas la même chose — ce que le §48.4 soupçonnait sans pouvoir le montrer.

**Établi, et c'est un résultat neuf** : le rapport d'adresse du correctif 0035 est dans
`ExecutePacketType3_LOAD_ALU_CONSTANT`, **non virtuelle**, et ce gestionnaire tourne — il compte
25 380 chargements par seconde dans la scène contaminée. Son **silence** n'est donc pas un défaut
d'instrument : **aucun de ces chargements ne porte de NaN dans ses données source**.

Les constantes chargées depuis la mémoire sont donc **saines**. Les NaN arrivent par les **paquets
de type 0**, que le titre assemble dans son flux de commandes, et où aucune adresse de tampon
n'existe. C'est ce que 0030 montrait déjà en volume — 6,2 des 6,58 millions de mots par seconde par
cette voie — et qui est maintenant établi pour les NaN eux-mêmes.

### 50.4 Conséquences pour la suite

| Point | État |
|---|---|
| La voie « nommer le tampon source par l'adresse d'un chargement » | **fermée**, et pour la bonne raison : les chargements sont propres |
| Les instruments des correctifs 0031, 0035 et 0036 | **inopérants** tels que placés ; à déplacer dans `WriteALURangeFromMem`, non virtuelle, s'ils doivent servir |
| Le compteur `from_memory` de 0029 | **réhabilité**, en lisant « mots demandés » et non « mots écrits » |
| Le §49.3, qui retirait la prémisse du §48.2 | **annulé** : la prémisse tient |

Et la leçon de méthode, qui est à moi : dans une hiérarchie où le moteur graphique redéfinit la
moitié du chemin, **placer un compteur dans la classe de base ne mesure rien**. Les quatre
instruments qui ont donné des résultats solides — 0030, 0032, 0033, 0034 — sont tous dans
`WriteRegister`, qui n'est pas virtuelle. Ce n'était pas un choix éclairé de ma part ; c'est une
chance que je transforme en règle.

## 51. La corruption est dans les données du titre, en amont de l'émission

Runs `j409-candidates-*` et `j409-device3-083336Z`, septième et huitième passes de la sonde privée.
C'est le premier résultat de cette enquête qui situe la corruption **dans la mémoire du jeu** et non
dans ce que le GPU en reçoit.

### 51.1 Comment la candidate a été choisie : par la mesure, non par la conjecture

La recherche statique du §47.4 avait nommé 45 fonctions insérant l'immédiat `0x4000`, et je l'avais
consignée comme une **conjecture sans valeur de preuve**. La sonde les a toutes comptées, et le
débit a tranché :

| Fonction | Appels par seconde, scène articulée |
|---|---|
| **`sub_82739C48`** | **2 640 à 7 680** |
| `sub_828F20C0` | ~200 |
| les 43 autres | 0 à 6 |

Trois ordres de grandeur d'écart. La conjecture a servi à **produire un ensemble** ; c'est la mesure
qui a désigné.

### 51.2 Ce que fait cette fonction

`sub_82739C48(r3, r4)` reçoit un pointeur de structure et un masque de drapeaux, lit des champs aux
offsets 11 992, 12 868 et 12 872, puis assemble des paquets : la forme d'une **vidange d'état** de
device. Les constantes qu'elle émet ne sont donc pas dans un argument — elles vivent dans cette
structure, ce qui transforme la question en une question mesurable.

### 51.3 La mesure, par échantillonnage borné

Un seul balayage par seconde, sur une fenêtre de **16 Kio** depuis le pointeur, comptant les formes
et rien d'autre : aucune valeur journalisée, aucune écriture, le corps réel exécuté sur tous les
chemins. À vingt mille appels par seconde, scruter chaque appel coûterait des centaines de
mégaoctets de lecture pour rien.

| | Lanceur | Scène articulée |
|---|---|---|
| Pointeur | `0xb94c0680` | `0xb94c0680`, le même |
| **NaN** sur 4 096 mots | **13** | **652, 648, 137** |
| Infinis | 0 | **0** |
| Zéros | 3 065 | 2 006 à 2 058 |
| Finis | 1 018 | 1 432 à 1 901 |
| Appels par seconde | 233 à 244 | **18 066 à 21 751** |

Les treize NaN du lanceur sont reproduits à l'identique sur vingt-huit relevés consécutifs, alors
que le bloc de constantes du GPU en contient **zéro** à ce moment : ce sont des champs que la
vidange n'émet pas, ou des sentinelles. Dans la scène articulée le compte passe à **plusieurs
centaines**, et il **varie** d'un relevé à l'autre, ce qu'on attend d'une structure réécrite à
chaque trame.

### 51.4 Ce que cela établit

**La structure d'état du titre porte déjà les NaN.** `sub_82739C48` ne les fabrique pas : elle
transmet ce qu'elle a reçu. Le producteur est donc **en amont d'elle**, dans le code invité qui
remplit cette structure.

Et toujours **aucun infini**, nulle part : ni dans les constantes du GPU (§39), ni dans la
structure du titre. Le NaN est créé canonique, et il est créé avant d'arriver ici.

### 51.5 Ce que cela n'établit pas

Que les 652 NaN de la fenêtre soient *ceux* qui finissent dans les constantes. La fenêtre de 16 Kio
est une borne arbitraire et la structure est visiblement plus vaste — la fonction lit déjà à l'offset
12 872, et rien ne dit que les tableaux de constantes y tiennent. Un compte qui monte de 13 à 652 au
moment exact où la contamination apparaît est une **corrélation forte**, pas une identité.

Et l'ordre entre les deux n'est pas résolu : la structure peut porter des NaN *parce que* le même
producteur l'alimente, ou *parce que* le résultat d'une vidange y est relu.

### 51.6 Trois défauts de ma tenue dans cette séquence

1. **La huitième passe n'avait pas compilé** — `use of undeclared identifier 'Shape'` : j'avais
   inséré le code **avant** les définitions de la sixième passe dont il dépend. Son silence dans la
   scène contaminée n'était donc pas un résultat : l'instrument n'existait pas dans le binaire.
2. **J'ai annoncé « échantillonneur lié » sans le vérifier**, pour la seconde fois de la session
   après l'annonce de construction du §49. La vérification se fait désormais sur la **chaîne
   présente dans le module**, et c'est ce qui a révélé l'échec.
3. **Le préflight a refusé un lancement** à cause d'un objet de mémoire invitée que le run
   précédent finissait de nettoyer : mon enchaînement trop rapide, et le contrôle a eu raison de
   m'arrêter. Rien n'a été forcé ; l'objet a disparu de lui-même.

## 52. Quels champs du titre portent les NaN : un tableau, et un curseur qui avance

Run `j409-offsets-*`, huitième passe étendue. Le compte du §51 disait que la structure est
corrompue ; les offsets disent **quoi** l'est.

### 52.1 Le relevé

| Relevé | Plus bas | Plus haut | Les seize premiers |
|---|---|---|---|
| 1 | `0x10` | `0x3b5c` | `0x10 0x18 0x1c 0x20`, puis `0xb80 0xb84 0xb88 … 0xbac` |
| 2 | `0x10` | `0x3b5c` | `0x10 0x18 0x1c 0x20`, puis `0x980 0x984 0x988 … 0x9ac` |

Compte dans la même seconde : **149 NaN**, 0 infini, 2 022 zéros, 1 925 finis, pour **23 023**
appels à la fonction.

### 52.2 Trois faits, et ce qu'ils disent

**Quatre mots isolés en tête**, à `0x10`, `0x18`, `0x1c` et `0x20`. Ils sont présents dans les deux
relevés, aux mêmes places : ce sont des champs fixes, non un tableau.

**Des séquences contiguës** ensuite — mots consécutifs de quatre en quatre sur toute la profondeur
des seize gardés. C'est la signature d'un **tableau de flottants**, non de champs épars.

**Le début de ces séquences se déplace** : `0x980` dans un relevé, `0xb80` dans l'autre, soit
512 octets d'écart, c'est-à-dire 128 mots ou 32 constantes. Un point de départ qui bouge d'un
relevé à l'autre est un **curseur d'écriture qui avance** : le tableau est rempli progressivement,
et la zone non finie est là où le producteur a écrit en dernier.

**La fenêtre était assez large** : le plus haut offset, `0x3b5c`, soit 15 196, reste sous les
16 384 de la borne. Et il **dépasse** les trois offsets que la fonction lit elle-même — 11 992,
12 868 et 12 872 — qui tombent donc tous dans la plage corrompue.

### 52.3 Ce que cela ne dit pas

Les valeurs lues à 12 868 et 12 872 sont chargées comme des **pointeurs** par la fonction, et un
pointeur comme `0xb94c0680` n'a pas l'exposant plein : il n'est pas compté comme NaN. Que ces
offsets tombent dans la plage ne signifie donc pas que ces champs-là soient corrompus — la plage
est large et contient autre chose.

L'étendue réelle de la zone corrompue n'est pas mesurée : je n'ai que le plus bas, le plus haut et
seize offsets sur 149. Savoir si c'est **un** tableau de 12,8 Kio ou **plusieurs** plus petits
demande de rapporter les bornes des séquences, non un échantillon de leurs membres. C'est la
prochaine extension, et elle est d'une ligne.

### 52.4 Où en est la remontée

| Maillon | État |
|---|---|
| Les constantes du GPU portent des NaN canoniques, sans aucun infini | **mesuré** (§39, §40) |
| Les chargements depuis la mémoire invitée sont **propres** | **mesuré** (§50) |
| Les NaN arrivent par les paquets que le titre assemble | **mesuré** (§50) |
| Une seule fonction sur 45 candidates assemble ces paquets | **mesuré** (§51.1) |
| Elle **transmet** et ne fabrique pas : sa structure porte déjà les NaN | **mesuré** (§51.4) |
| Les NaN sont dans un **tableau de flottants** de cette structure, rempli par un curseur | **mesuré** (§52.2) |
| Quel code invité remplit ce tableau | **ouvert** |

Le dernier maillon manquant est donc le producteur lui-même, et la cible est désormais précise :
le code qui écrit dans la plage `0x980`-`0x3b5c` de la structure `0xb94c0680`.

## 53. Les valeurs, et non les formes : le §51 tient, le §52 est en partie retiré

Run `j409-values-*`. J'ai compté des **formes** là où il fallait comparer des **valeurs**, et je
reprends les deux sections précédentes à la lumière de la mesure qui manquait.

### 53.1 L'alerte, et ce qu'elle valait

Les quatre champs fixes de tête de la structure valent :

```
0x10 = ff8013a0    0x18 = ff80000b    0x1c = ffffffff    0x20 = ffffffd0
```

`0xffffffff` est l'entier **−1** et `0xffffffd0` est **−48**. Mon test de forme, qui ne regarde que
l'exposant, les compte comme des NaN alors que ce sont des **sentinelles entières**. J'en ai conclu
que le §51 tombait. **Cette conclusion était excessive**, et la mesure suivante l'a montré.

### 53.2 Les valeurs distinctes, et le verdict

| Valeur | Occurrences | Ce que c'est |
|---|---|---|
| **`7fc00000`** | **37** | NaN silencieux **canonique** |
| **`ffc00000`** | **48** | le même, signe inversé |
| `ffffffff` | 8 | entier −1 |
| `ff8013a0`, `ff80000b`, `ffffffd0`, `ffca3000`, `ffca2000` | 1 chacune | entiers ou handles |

Sur **101** mots à exposant plein, **85 sont le NaN canonique** — exactement les deux charges
mesurées au registre du GPU (§40), et dans un rapport comparable, 48 négatifs pour 37 positifs.
Les sentinelles entières existent, et j'avais raison sur les champs de tête, mais elles sont
**minoritaires** : douze sur cent un.

**Le §51 tient donc** : la structure d'état du titre porte les mêmes NaN canoniques que les
constantes du GPU, et `sub_82739C48` transmet au lieu de fabriquer. Le producteur est en amont.

### 53.3 Ce que le §52 perd

La « séquence contiguë de 12 Kio », `[0xae0..0x3ae4]`, est un **artefact de ma détection de
séquences** et elle est retirée. Le défaut :

```cpp
if (runs && previous + 4 == offset) { run_end[runs - 1] = offset; }
else if (runs < kRunsKept) { ... }
previous = offset;          // mis à jour même quand l'offset est abandonné
```

Les huit emplacements pleins, un offset non adjacent est abandonné — mais `previous` avance quand
même. Le prochain offset qui tombe à `previous + 4` **étend alors la dernière séquence
enregistrée**, par-dessus tout ce qui a été abandonné entre les deux. Cent un mots épars ont ainsi
produit une plage de douze kilooctets. Corrigé par un drapeau qui n'autorise l'extension que si
l'offset prolonge réellement la séquence du dernier emplacement, et les séquences au-delà de la
borne sont désormais **comptées**.

Ce que le §52 **garde** : les quatre champs fixes de tête, présents aux mêmes offsets dans les deux
relevés ; les suites de mots consécutifs réellement observées dans l'échantillon des seize
(`0x980 0x984 0x988 …`), qui ne dépendent pas de la détection fautive ; et le déplacement du point
de départ entre relevés, `0x980` contre `0xb80`.

### 53.4 La leçon, et elle est deux fois la même

La distinction entre les **charges** des NaN était le résultat le plus solide de cette enquête
(§40 : deux charges seulement, mantisse invariable). J'avais l'outil pour ne pas confondre un
entier `-1` avec un NaN, et je ne l'ai pas employé avant de conclure. Puis, en corrigeant, j'ai
conclu trop vite dans l'autre sens.

Et la détection de séquences est le troisième instrument de cette session à mentir par un défaut de
bornes — après les compteurs de région de 0029 et le placement dans une fonction virtuelle du §50.
Les trois ont en commun de n'avoir **aucun test synthétique**, ce que le mandat D exige. Les deux
instruments qui en ont — `ConstantLoadWatch` et `NaNPayloadTally` — n'ont jamais menti.

## 54. Réconciliation du §53.2, et trois niveaux de preuve qu'il faut cesser de confondre (mandat B)

### 54.1 Les trois occurrences manquantes

Le porteur relève que le tableau du §53.2 donne 85 + 13 = **98** occurrences pour **101** annoncées.
Les trois manquantes sont dans la ligne même de l'instrument, et c'est ma prose qui les a omises :

```
device state values with a full exponent, 8 distinct kept, 3 past the bound: ...
```

**98 dans les huit catégories retenues + 3 au-delà de la borne = 101.** Il existait donc au moins
**neuf** motifs distincts, et trois occurrences appartiennent à des motifs que ma borne de huit a
écartés. L'instrument l'a dit ; je ne l'ai pas reporté.

Et un relevé d'une autre seconde montre que la composition **varie**, avec des motifs que le premier
n'avait pas :

```
7 distinct kept, 0 past the bound: ffc00000x46 7fc00000x2 ffca3000x1 ffca2000x1
                                   ffffffffx7 ffca0000x1 ffff0000x2
```

`ffca0000`, `ffca2000`, `ffca3000` et `ffff0000` ne sont **pas** le NaN canonique : exposant plein,
mais mantisse quelconque. Le rapport entre les deux charges canoniques varie aussi fortement — 46
contre 2 ici, 48 contre 37 là. La borne est donc relevée, et le §53.2 corrigé : il annonçait
« 85 sur 101 », ce qui est vrai pour **cet** échantillon et non une proportion stable.

### 54.2 Trois niveaux de preuve, et où en sont mes résultats

Le porteur demande de distinguer systématiquement :

| Niveau | Ce que c'est | Ce que mes instruments en établissent |
|---|---|---|
| **1** | un **motif binaire compatible** avec un NaN : exposant plein, mantisse non nulle | **tout ce que j'ai mesuré**, sans exception |
| **2** | une valeur **effectivement interprétée comme flottant** par le matériel ou le code | **aucun** résultat ne l'établit |
| **3** | une valeur **effectivement employée dans une transformation** de sommets | **aucun** résultat ne l'établit |

C'est une révision sérieuse de la portée de tout ce qui précède, et elle est juste.

`0xFFFFFFFF` est l'entier −1 et porte un exposant plein : niveau 1 sans être un flottant. Un champ
de la structure d'état peut contenir un handle, un masque ou un compteur, et mon test de forme ne
les distingue pas. Les motifs `0xFFCAxxxx` relevés ci-dessus ressemblent d'ailleurs davantage à des
adresses qu'à des flottants.

Ce qui **atténue** le doute, sans le lever, pour les constantes du GPU : les registres `c0` à `c255`
sont le bloc des constantes **flottantes** de l'étage sommet, lu par `SQ_VS_CONST`, et les charges y
sont massivement les deux canoniques (§40). Mais même là, un titre peut y ranger des entiers qu'un
shader lit par opérations binaires, et je n'ai pas mesuré qu'un shader les lise (§36 : la causalité
n'est pas démontrée, et `float_dynamic_addressing` est précisément ce qui l'empêche).

**Donc** : « 8,45 millions de NaN par seconde » doit se lire « 8,45 millions de mots par seconde
dont le motif binaire est celui d'un NaN ». La différence n'est pas rhétorique : elle sépare un fait
mesuré d'une conclusion sur le rendu.

### 54.3 Les conclusions qui en dépendent, réexaminées

| Conclusion | Niveau atteint | État |
|---|---|---|
| Les constantes de sommet reçoivent massivement des motifs de NaN canonique | 1 | tient |
| **Zéro** motif d'infini, nulle part, jamais | 1 | tient — et c'est un résultat négatif, donc robuste |
| Deux charges dominantes seulement, mantisse invariable | 1 | tient pour les constantes ; **faux pour la structure d'état**, qui en porte au moins neuf |
| Les motifs sont déjà présents dans la mémoire d'où ils viennent | 1 | tient |
| `sub_82739C48` transmet et ne fabrique pas | 1 | tient, mais seulement au niveau 1 |
| La structure d'état porte « les mêmes NaN » que les constantes | 1 | **affaibli** : mêmes motifs pour 85 sur 101 d'un échantillon, avec au moins sept autres motifs présents |
| Les joueurs sont invisibles **parce que** leurs transformations ne sont pas des nombres | 3 | **non établi**, et ne l'a jamais été |

La dernière ligne est la plus importante. Le faisceau du §30 reste un faisceau : dix mécanismes de
rendu écartés par mesure, et une corrélation forte avec les familles articulées. Il ne contient
aucune preuve de niveau 3.

## 55. Recensement des instruments depuis 0021, et la découverte qu'il impose (mandat A)

Le porteur demande ce recensement **avant** de poursuivre. Il a immédiatement produit un résultat
que douze sections d'enquête n'avaient pas vu, et qui change la portée de mes quatre instruments
principaux.

### 55.1 Il existe deux routes disjointes vers le bloc des constantes

Lecture du moteur Vulkan, et non supposition :

```cpp
void VulkanCommandProcessor::WriteRegistersFromMem(u32 start_index, u32* base, u32 n) {
  ...
  if (start_index >= SHADER_CONSTANT_000_X && end_index <= SHADER_CONSTANT_511_W) {
    memory::copy_and_swap(register_file_->values + start_index, base, n);   // écrit directement
    ... invalidation des tampons ...
    return;                                                  // WriteRegister n'est jamais appelée
  }
```

| | **Route A — scalaire** | **Route B — par intervalle** |
|---|---|---|
| point d'entrée | `ExecutePacketType0`, `ExecutePacketType1` | `LOAD_ALU_CONSTANT`, `SET_CONSTANT` par intervalle |
| chemin | `WriteRegister(index, value)`, un mot à la fois | `WriteALURangeFromMem/FromRing` → `WriteRegistersFromMem` **redéfinie** |
| arrivée | fichier de registres, via la classe de base | `copy_and_swap` direct dans le fichier de registres |
| passe par `WriteRegister` | **oui** | **non**, quand l'intervalle tient entièrement dans le bloc |
| mes instruments | **0030, 0032, 0033, 0034** | **aucun** |

La redéfinition Vulkan de `WriteRegister` appelle bien `CommandProcessor::WriteRegister` en première
instruction : la route A est donc intégralement instrumentée. Mais la route B court-circuite ce
point. Et un intervalle qui **chevauche** la borne du bloc retombe sur le chemin générique, donc
devient visible : la couverture n'est même pas une partition stable, elle dépend des bornes.

### 55.2 Ce que cela fait aux chiffres déjà publiés

Les 432 393 888 écritures et les 8 453 164 motifs de NaN par seconde sont **la route A seule**, donc
**les paquets de type 0**. Ce n'est pas un sous-comptage d'un tout mesuré : c'est un comptage complet
d'une route, l'autre n'ayant **jamais** été observée. Cela concorde avec la sonde privée, qui a vu
`sub_82739C48` émettre précisément des paquets de type 0 (§52, §53).

La route B, elle, reste entièrement inconnue. Elle peut porter les valeurs finies, d'autres motifs
de NaN, ou rien. Toute phrase affirmant « les constantes reçoivent massivement des NaN » doit se
lire « les constantes écrites par paquets de type 0 reçoivent massivement des motifs de NaN ».

### 55.3 Le recensement

« exécuté » signifie : le point de mesure est atteint sous le moteur Vulkan, pas seulement compilé.

| # | Objectif | Emplacement | Exécuté | Tests | Bornes et limites | Conclusions portées | Défauts |
|---|---|---|---|---|---|---|---|
| 0021 | tracer la lecture des manettes | `xam_input.cpp` | oui | aucun | une ligne par seconde | §37, §47 cadence d'entrée | — |
| 0022 | issue de chaque dessin | `vulkan/command_processor.cpp` | oui, backend direct | aucun | agrégats par seconde | §22 zéro dessin abandonné | j'ai lu 1165 lignes comme 1165 abandons (§22.3) |
| 0023 | recensement par trame | idem | oui | aucun | fenêtre de **16** constantes, 64 **mots** | §25 familles, tailles de maillage | nom `kCensusConstantCount` trompeur (compte des mots) |
| 0024 | forme du bloc de constantes | idem | oui | aucun | 254 fenêtres | §24 | — |
| 0025 | constantes déclarées par shader | idem | oui | aucun | — | §25 indexation dynamique | affirmation d'en-tête à corriger |
| 0026 | disposition du bloc | idem | oui | aucun | — | §26 | — |
| 0027 | profil de zéros et cible | idem | oui | aucun | — | §27 cible identique au terrain | — |
| 0028 | état de rastérisation | idem | oui | aucun | — | §28 six mécanismes écartés | — |
| 0029 | chemins d'écriture | `WriteALURangeFromMem`, **non virtuelle** | oui | aucun | compte des **demandes**, pas des arrivées | §48 route B sollicitée, §49 | placée trop haut : ne voit que deux chemins (§29) |
| **0030** | écritures au registre | `CommandProcessor::WriteRegister` | oui | aucun | **route A seule** (§55.1) | §30, §39, §51 | couverture partielle, découverte ici |
| 0031 | surveillance de la source | `WriteRegistersFromMem` **base** | **non** | 12 | fenêtre de 16 intervalles | §35 — **void** | point virtuel redéfini |
| 0032 | partage NaN / infini | `WriteRegister` | oui | via 0031 | route A seule | §39 **zéro infini** | hérite de 0030 |
| 0033 | charges des NaN | `constant_watch.h` + `WriteRegister` | oui | 3 | **8 motifs distincts** | §40, §53, §54 | borne de 8 : trois occurrences non attribuées (§54.1) |
| 0034 | première écriture par région, cadence d'horloge | `WriteRegister`, `xboxkrnl_module.cpp` | oui | aucun | 8 régions | §44, §45, §46 | route A seule |
| 0035 | nommer le tampon source | `WriteRegistersFromMem` **base** | **non** | aucun | — | « charges propres » — **void** | point virtuel redéfini |
| 0036 | différentiel des compteurs | idem | **non** | aucun | — | a révélé le défaut de 0031/0035 | a servi en échouant |
| sonde 4 | cadences `WC2010_RATE` | code invité, `REX_HOOK_RAW` | oui | aucun | 4 fonctions | §41 | — |
| sonde 5 | histogramme d'appelants | idem | oui | aucun | — | §41 | — |
| sonde 6 | surveillance de plans | `sub_826C13E8` | oui | aucun | — | §41 **exonéré**, fini→fini | — |
| sonde 7 | 45 compteurs candidats | idem | oui | aucun | 45 fonctions | §52 choix de `sub_82739C48` par mesure | — |
| sonde 8 | échantillon de la structure d'état | idem | oui | aucun | 8 motifs, 8 séquences | §51, §52, §53 | séquences fantômes à saturation, **corrigé** (§53) |

### 55.4 Ce que le recensement établit

Trois instruments sur vingt-deux n'ont jamais tourné, et tous trois visaient le même point virtuel.
Un quatrième groupe — les quatre qui portent l'essentiel des conclusions — ne couvre qu'une des deux
routes. Et seuls deux instruments ont des tests synthétiques.

La conclusion la plus solide reste la plus négative : **zéro motif d'infini**, sur la route A, en
plusieurs runs. Un résultat négatif sur une route partielle garde sa valeur pour cette route.

La priorité n'est donc pas un instrument de plus : c'est **un seul** instrument sur la route B, pour
savoir si le gros des constantes arrive contaminé ou propre. C'est l'objet du correctif 0037.

## 56. La route par intervalle est propre, et le producteur écrit donc en paquets de type 0

Le correctif 0037 a tourné. Deux sessions bornées, arrêtées par moi, dossiers de sortie dans le
dossier privé comme le garde l'exige — il a d'ailleurs refusé la première tentative, dont le dossier
était hors du dossier privé, et il avait raison.

### 56.1 Les six contrôles du mandat D, un par un

| Exigence | État |
|---|---|
| tests synthétiques | 7 nouveaux cas pour `ClipToFloatConstants`, plus les 12 de `ConstantLoadWatch` repris inchangés |
| contrôle positif | la route B compte **1 870 647 écritures** : le point de mesure s'exécute |
| contrôle négatif | `WriteRegistersFromMem` de la classe de base : **480 appels, 0 dans le bloc**, et la veille 0031 reste à zéro partout |
| présence dans le binaire | chaîne présente dans `librexgpu-xenos-vulkan.so`, **absente** de `librexgpu-xenos-null.so` |
| exécution sur le chemin étudié | lignes par seconde pendant toute la scène contaminée |
| limites documentées | fenêtre c0-c255, classement avant la copie et avant l'échange d'octets, table de 16 intervalles |

Le contrôle négatif fait mieux que valider l'instrument : **il mesure le §55.1**. 480 appels à la
fonction de base, **aucun** portant sur le bloc des constantes, veut dire qu'aucun intervalle de
constantes n'a jamais chevauché la borne du bloc. Les deux routes sont donc effectivement disjointes,
et ce n'est plus une lecture de la source.

### 56.2 Les deux routes dans la scène contaminée

Route B, cumul sur la session entière :

| Intervalle de destination | Constantes | Écritures | Mots | NaN | Infinis |
|---|---|---|---|---|---|
| à partir de c252 | 4 | 1 388 932 | 22 222 912 | **0** | 0 |
| à partir de c248 | 8 | 266 424 | 8 525 568 | **0** | 0 |
| à partir de c240 | 16 | 78 258 | 5 008 512 | **0** | 0 |
| à partir de c60 | 4 | 136 164 | 2 178 624 | **0** | 0 |
| à partir de c244 | 12 | 869 | 41 712 | **0** | 0 |
| **total** | | **1 870 647** | **37 977 328** | **0** | **0** |

Route A, par seconde, dans la même scène :

| Région | Mots | dont NaN | part |
|---|---|---|---|
| c0-c31 | 3 676 176 | 60 996 | 1,7 % |
| c32-c63 | 230 880 | 0 | 0 % |
| c64-c95 | 2 648 944 | 2 259 604 | 85,3 % |
| c96-c127 | 1 559 792 | 1 379 792 | 88,5 % |
| c128-c159 | 1 219 712 | 1 212 032 | 99,4 % |
| c160-c191 | 852 512 | 838 112 | 98,3 % |
| c192-c223 | 444 288 | 432 288 | 97,3 % |
| c224-c255 | 342 496 | 108 096 | 31,6 % |
| **total** | **10 974 800** | **6 290 920** | **57,3 %** |

Et zéro infini, comme toujours.

### 56.3 Ce que cela établit

**La route par intervalle est propre.** 37,9 millions de mots, cinq intervalles de destination, pas
un seul motif de NaN — et la ligne « première écriture portant une valeur qui n'est pas un nombre »
n'est jamais apparue sur cette route, ce qui est une seconde confirmation par un mécanisme
indépendant dans le même instrument. Ce n'est pas un canal marginal qu'on pourrait négliger : son
volume est du même ordre que celui de la route A.

**Les deux routes visent des zones différentes.** La route B écrit c240 à c255, et c60. Elle ne
touche **jamais** c64 à c191, la bande où vivent les transformations des familles articulées. Toute
la bande contaminée n'est alimentée que par des paquets de type 0.

**Donc le producteur émet en paquets de type 0.** C'est exactement ce que fait `sub_82739C48`, choisi
au §52 par mesure de cadence parmi 45 candidats. Les deux bouts de la chaîne concordent maintenant
par mesure, et non par vraisemblance.

Deux détails à ne pas lisser. La région c32-c63 affiche 0 non fini dans cette seconde alors que le
§46 l'a vue recevoir `7fc00000` en c32 : l'instrument de première écriture couvre tout le run, la
ligne par seconde une fenêtre, et la contamination de cette région est donc intermittente. Et la
région c0-c31 n'est contaminée qu'à 1,7 %, ce qui la distingue nettement des régions c64-c191.

Tout cela reste du **niveau 1** du §54.2 : des motifs binaires. Rien n'établit encore qu'un shader
lise ces mots comme des flottants, ni qu'il s'en serve dans une transformation.

## 57. Les quatre instruments qui portent les conclusions ont enfin des tests (mandat A)

Le recensement du §55 a relevé que 0030, 0032 et 0034 — les instruments dont dépendent le §30, le
§39, le §44, le §46 et le §51 — n'avaient **aucun** test synthétique, et que leur arithmétique était
enfouie dans le .cpp, donc intestable là où elle se trouvait.

Le correctif 0038 la déplace **sans la changer** dans `constant_watch.h`, et **fait pointer le code
exécuté sur ces fonctions**. Ce point est le seul qui compte : une copie parallèle aurait passé ses
tests pendant que le chemin réel gardait son défaut. `kConstantRegions` et `kConstantsPerRegion` sont
désormais des alias de l'en-tête, pour que les deux ne puissent plus diverger.

Huit cas, suivant la liste du porteur :

| Catégorie demandée | Cas |
|---|---|
| limites de régions | les deux bornes du bloc, et c31/c32, c63/c64, c191, c255 |
| offsets | les quatre mots d'une constante tombent sur elle, pas sur la voisine |
| compteurs d'occurrences | une seconde écriture dans la même région ne change rien |
| séquences disjointes | cinq régions en une seconde restent cinq, et c96 n'est pas impliqué |
| dépassements de capacité | un indice de région hors bornes est **compté** et jamais écrit |
| entier contre flottant | `ffffffff`, `ffffffd0`, `ffca3000`, `ffff0000` classés NaN **par forme** |

Le dernier cas mérite d'être lu comme une limite inscrite, pas comme un succès : il **affirme** que
`0xFFFFFFFF`, l'entier −1, est classé comme un motif de NaN. C'est le comportement correct d'un test
de bits et c'est exactement la limite du §54.2. L'inscrire dans la suite empêche de la redécouvrir
comme une surprise.

Un cas vérifie aussi que c4, c32, c92, c96, c128, c164, c192 et c229 — les constantes nommées au §46
— tombent bien dans les régions 0, 1, 2, 3, 4, 5, 6 et 7. Si l'arithmétique avait été fausse, ces
lignes auraient nommé les mauvaises régions.

Construit au chemin attendu `dyspr9zkvj1vsakgx8da0w57z2k172v7`, **2303 tests, 100 % passés**, les
huit nouveaux présents par leur nom. Les expressions extraites sont identiques caractère pour
caractère à celles qu'elles remplacent, donc aucune mesure antérieure n'est invalidée.

Reste sans test, et assumé : les correctifs 0022 à 0028, qui ne font que recopier des registres dans
une ligne de compte rendu, et les sondes privées, dont la détection de séquences est traitée à part.

## 58. Les émetteurs : ce que le code généré donne, ce qu'il ne peut pas donner, et la mesure qui tranche

### 58.1 Le mécanisme d'émission, lu dans le code invité

`sub_82739C48` réserve de la place par `sub_82733598`, qui renvoie un pointeur d'écriture, puis pousse
les mots par `stwu rX,4(r3)`. C'est la mécanique d'écriture dans l'anneau, et elle est lisible.

Un seul détail évite une erreur : le `ori r17,r17,16384` de cette fonction met un **drapeau** à 0x4000
dans l'argument `r4`, ce n'est pas une base de paquet. La ressemblance est trompeuse.

### 58.2 Les deux émetteurs que la recherche statique atteint

En exigeant qu'un `ori` avec une base du bloc alimente **effectivement** l'écriture dans l'anneau, le
code généré n'en livre que deux, et tous deux la même forme :

```
lis  r11,47          → 0x002F0000
ori  r11,r11,16384   → 0x002F4000
stwu r11,4(r3)       → en-tête dans l'anneau
li   r5,192 ; bl 0x82833540   → 192 octets recopiés derrière
```

`0x002F4000` se décode sans ambiguïté : type **0**, `count-1 = 0x2F` donc **48 registres**,
`one_reg = 0`, `base_index = 0x4000` donc **c0**. Soit c0 à c11, recopiés tels quels depuis un tampon.
Les deux fonctions sont `sub_820C5EC8` et `sub_82740EC0`.

Et c'est tout. Les 254 autres bases possibles n'apparaissent nulle part comme immédiat alimentant
l'anneau. **La recherche statique ne peut pas aller plus loin** : les bases visant c64 et au-delà sont
calculées à l'exécution. Ce n'est pas un échec de la méthode, c'est son résultat, et il désigne
l'instrument suivant.

### 58.3 La mesure, correctif 0039

Les formes de paquets de type 0 touchant le bloc, mesurées. **La table a saturé** : 24 formes
retenues, **98 031 occurrences au-delà de la borne**. Les 24 ne sont donc **pas** l'ensemble, et la
borne le dit elle-même — c'est précisément ce que la discipline du mandat D demande.

D'abord la convergence : la forme `base 4000, 48 registres` arrive **456 696 fois**, avec seulement
3 192 mots non numériques. C'est exactement la forme des deux émetteurs trouvés statiquement. Analyse
statique et mesure se rejoignent sur la même signature.

Puis le résultat qui tranche. La base `4100`, c'est-à-dire **c64**, le début de la bande des familles
articulées, arrive sous cinq formes :

| Registres | Portée | Paquets | Mots non numériques | |
|---|---|---|---|---|
| 240 | c64 à c123 | 8 910 | 47 040 | contaminée |
| 224 | c64 à c119 | 3 211 | **0** | **propre** |
| 208 | c64 à c115 | 104 | **0** | **propre** |
| 96 | c64 à c87 | 162 | 13 632 | contaminée |
| 64 | c64 à c79 | 5 127 | 33 132 | contaminée |

**La même destination reçoit des charges propres et des charges contaminées.** La différence n'est
donc pas la destination : c'est la **source**. Plusieurs chemins d'émission écrivent la même bande de
constantes, et certains seulement portent des non-nombres.

C'est le discriminant que la remontée au producteur attendait. Jusqu'ici l'enquête cherchait « qui
écrit c64-c191 » ; la question devient « qu'est-ce qui distingue le chemin de 224 registres, propre,
du chemin de 240 registres, contaminé ». Les deux visent presque la même plage, à quatre constantes
près.

Autres formes contaminées relevées : `43a0` = c232 sur 16 registres, 44 868 paquets et 91 656 mots non
numériques ; `4290` = c164 sur 288 registres ; `4170` = c92 sur 304 registres ; `4390` = c228 sur 32.

### 58.4 Ce que cela n'établit pas

Rien ici ne sort du **niveau 1** du §54.2. Et la saturation impose une réserve : une forme absente de
la table n'est pas une forme absente du jeu. Le prochain relevé doit relever la borne avant de
prétendre à un inventaire.

## 59. Où les non-nombres se trouvent dans le paquet : une structure, enfin

Le correctif 0040 relève la borne des formes de 24 à 128 et, surtout, enregistre **où** dans le paquet
les mots non numériques se trouvent, pas seulement combien. L'hypothèse testée était que le paquet
contaminé de 240 registres serait le paquet propre de 224 avec quatre constantes ajoutées. **Elle est
réfutée** : les deux portées se recouvrent largement. Mais la mesure en livre une autre, meilleure.

### 59.1 La contamination commence toujours au début d'une constante

Sur **106 formes distinctes**, la première valeur non numérique tombe sur le composant **0** — le `x`
d'une constante — **106 fois sur 106**. Jamais sur `y`, `z` ni `w`.

```
composant où la portée commence : {0: 106}
composant où la portée finit    : {3: 87, 2: 18, 0: 1}
```

C'est un fait dur, et il dit quelque chose du producteur : il écrit par **vecteurs de quatre
flottants entiers**, pas mot par mot. Une corruption d'un dword isolé est donc exclue, et une
corruption mi-vecteur aussi.

### 59.2 La contamination se tient à la queue du bloc écrit

Seules les formes à **tête propre** renseignent sur une frontière — 37 des 106. Pour celles-là, la
distance entre la dernière constante écrite et la première constante contaminée :

| Dernière − première contaminée | Formes | Étendue contaminée |
|---|---|---|
| **2** | **16** | **les trois dernières constantes** |
| 14 | 5 | les quinze dernières |
| 6 | 4 | les sept dernières |
| 3 | 3 | les quatre dernières |
| 0, 1, 4, 5, 8, 15, 22, 131, 247 | 1 chacune | — |

Les seize cas de la ligne dominante sont sans exception :

```
  couvre c0..c123   → commence à c121        couvre c64..c99   → commence à c97
  couvre c16..c35   → commence à c33         couvre c84..c123  → commence à c121
  couvre c20..c47   → commence à c45         couvre c104..c123 → commence à c121
  couvre c24..c35   → commence à c33         couvre c112..c123 → commence à c121
  couvre c28..c47   → commence à c45         couvre c120..c123 → commence à c121
```

À chaque fois, **dernière − 2**. La position n'est donc pas une adresse absolue : c'est une position
**relative à la fin du bloc écrit**. Ma première lecture — « c121 est un point d'ancrage » — était
fausse ; c121 revenait simplement parce que beaucoup de paquets finissent à c123.

### 59.3 Ce que cela suggère, et ce qu'il ne faut pas en conclure

Trois constantes, c'est douze flottants : la forme exacte d'une **transformation affine 4×3**, la
disposition usuelle d'une matrice de squelette. Les autres étendues observées sont de quatre, sept et
quinze constantes.

Cela déplace le soupçon. Une valeur non numérique **à la queue d'un bloc**, par vecteurs entiers,
ressemble à un **compte ou une borne de boucle d'une unité trop grande**, ou à un dernier élément non
initialisé — et non à une opération flottante qui fabriquerait un NaN. C'est la première fois dans
cette enquête qu'un indice porte sur un **mécanisme** plutôt que sur une corrélation, et il va dans le
sens de la consigne du porteur : ne pas présumer un défaut de la famille `vector_math`.

Les réserves, qui sont réelles. La table a **saturé de nouveau** : 128 formes retenues, **367
occurrences au-delà de la borne** — mieux que les 98 031 du §58, mais une forme absente de la table
n'est toujours pas une forme absente du jeu. Les 69 formes contaminées dès leur premier mot ne disent
rien d'une frontière. La ligne dominante est 16 cas sur 37, soit un motif net et non une loi. Et tout
ceci demeure au **niveau 1** du §54.2 : des motifs binaires.

## 60. La base des paquets ne vient pas du code : elle vient des données

Investigation statique, sans exécution ni injection, pendant la suspension du pilotage.

### 60.1 Ce qui a été cherché, et n'existe pas

Un en-tête de paquet de type 0 visant le bloc des constantes vaut `((count-1) << 16) | base`, avec
`base = 0x4000 + 4c`. Trois recherches, toutes exhaustives sur le code généré :

| Recherche | Résultat |
|---|---|
| `ori rX,rX,16384` alimentant **effectivement** une écriture dans l'anneau | **2 sites**, tous deux base immédiate c0, 48 registres (§58.2) |
| les 254 autres bases du bloc comme immédiat alimentant l'anneau | **aucun** |
| `addi rX,rY,16384`, forme d'une base **calculée** | 27 sites, **aucun** ne vise le bloc |

Les 27 sites de la troisième ligne méritent d'être nommés pour ce qu'ils sont, afin que personne ne
les reprenne comme une piste : ce sont des **arrondis en virgule fixe**. Le motif est invariable —
`addi r11,r11,16384` suivi de `srawi r11,r11,15` — soit l'ajout d'un demi en format 1.15 avant une
division par 32768. Rien à voir avec un registre de constantes.

Les onze écritures dans l'anneau de `sub_82739C48` ont également été lues une à une. Leurs en-têtes
sont `0x000005C8`, `0x00020000`, `0xC0006000` et des valeurs calculées depuis des champs de
structure — **aucune** ne porte une base du bloc des constantes.

### 60.2 Ce que ce résultat négatif dit

La mesure du §58 est catégorique : des paquets de type 0 arrivent sur **128 formes distinctes au
moins**, avec des bases allant de c0 à c252. Le code ne contient pourtant aucune construction
d'une telle base. Les deux faits ne se contredisent pas : ils impliquent que **l'indice de registre
n'est pas écrit dans le code, mais lu dans les données**.

Autrement dit le titre ne dit pas « écris à partir de c64 » : il parcourt une description — très
probablement des triplets *(registre, nombre, pointeur)* — et l'indice vient de cette description.
C'est la pratique usuelle d'un moteur qui téléverse des blocs de constantes décrits par les
matériaux, et cela explique du même coup la **variété** des formes observées, qu'un code à bases
immédiates ne pourrait pas produire.

### 60.3 La conséquence sur la recherche du producteur, et sa part d'hypothèse

Si l'indice vient des données, alors la question « qui écrit c64-c191 » est mal posée. Ce qu'il faut
trouver, ce sont les **tampons sources** que ces descriptions désignent, et c'est là que les valeurs
non numériques se trouvent déjà (§55.2 : elles sont invalides avant la transmission).

Et cela se combine au §59 d'une manière qui se tient : la contamination siège **à la queue** du bloc
écrit, par vecteurs entiers, le plus souvent sur les **trois dernières constantes**. Un bloc dont le
*nombre déclaré* dépasse les données valides de son tampon produirait exactement cela — une queue de
non-nombres, alignée sur les vecteurs, à une position relative à la fin et non à une adresse absolue.

**C'est une hypothèse, et elle est nommée comme telle.** Elle est cohérente avec quatre mesures
indépendantes — l'alignement sur le composant 0 (106 sur 106), la position relative à la fin, la
variété des formes, et l'invalidité amont — mais aucune mesure ne l'a encore testée. Ce qui la
testerait : lire le triplet au moment de l'émission et comparer le nombre déclaré à la taille du
tampon. Cela demande une exécution, donc l'arbitrage du porteur sur la reprise du pilotage.

Rien de tout cela ne sort du **niveau 1** du §54.2.

## 61. Le descripteur trouvé : l'émetteur lit un triplet de huit octets

Le §60 concluait, par un résultat négatif, que l'indice de registre devait venir des données. Le code
le confirme, et il est entièrement lisible.

### 61.1 Pourquoi aucune recherche d'immédiat ne pouvait aboutir

`sub_827399C0`, appelé par `sub_82739C48`, construit l'en-tête ainsi :

```
addi   r9,r28,-1        count − 1
rlwinm r9,r9,16,0,15    (count − 1) << 16
addi   r10,r30,4096     index + 0x1000
rlwinm r7,r10,2,0,29    (index + 0x1000) × 4
or     r9,r7,r9         l'en-tête de type 0
stwu   r9,4(r3)         écrit dans l'anneau
rlwinm r31,r28,2,0,29   count × 4, la taille en octets
mr     r4,r30 ; mr r5,r31 ; addi r3,r3,4 ; bl 0x82833540   memcpy
```

**Le `0x4000` du bloc des constantes naît de `0x1000 × 4`.** Il n'apparaît donc jamais comme un
immédiat, et les trois recherches du §60 ne pouvaient rien trouver. Pour `index = 0` la base vaut
`0x4000`, c'est-à-dire c0 ; pour `index = 64`, `0x4100`, c'est-à-dire c64 — la bande des familles
articulées. L'indice est bien une **donnée**.

### 61.2 Le descripteur, champ par champ

Le prologue de la même fonction parcourt une table :

```
lwz  r11,20(r4)      le décalage de la table, dans l'argument r4
add  r11,r11,r4      l'adresse de la table
addi r26,r11,20      le premier enregistrement, 20 octets plus loin
lwz  r11,16(r11)     une longueur, à +16
add  r25,r11,r26     la fin de la table
```

puis, par enregistrement :

| Décalage | Taille | Contenu | Registre |
|---|---|---|---|
| +0 | `u16` | **l'indice de la première constante** | `r30` |
| +2 | `u16` | **le nombre de registres déclaré** | `r28` |
| +4 | `u32` | **le décalage de la source** | `r10` |

L'enregistrement fait **huit octets** (`addi r26,r11,4` après un premier `addi r11,r26,4`), et
l'adresse de la source vaut `décalage + r24`, où `r24` est le troisième argument de la fonction.
La boucle s'arrête à `r25`, la fin de la table.

C'est exactement le triplet *(registre, nombre, pointeur)* annoncé au §60.3 comme hypothèse. Il
cesse d'en être une : **il est lu dans le code**.

Une remarque qui compte pour la suite : le nombre est un `u16` **et il n'est pas contraint** à cet
endroit. Le §58 a mesuré des formes allant jusqu'à 624 registres, ce qui tient largement dans un
`u16` ; rien ici ne vérifie que ce nombre corresponde aux données disponibles à la source.

### 61.3 Ce que cela change, et ce que cela ne démontre pas

La question du producteur est maintenant posée au bon endroit. Elle n'est plus « quelle fonction
écrit c64-c191 » mais **« qui remplit ces enregistrements, et avec quel rapport entre le nombre
déclaré et les données réellement présentes à la source »**.

L'hypothèse du §60.3 — un nombre déclaré dépassant les données valides de son tampon — devient
**directement vérifiable**, puisque les deux grandeurs à comparer sont désormais nommées : `r28` d'un
côté, l'étendue de la source de l'autre. Le protocole est au document
`docs/J4_NAN_BUFFER_PROTOCOL.md`.

Elle **reste une hypothèse**. Rien de ce qui précède ne la démontre : le code montre qu'un nombre
déclaré existe et qu'il n'est pas vérifié, pas qu'il soit faux. Et tout ceci demeure au **niveau 1**
du §54.2 — des motifs binaires.

### 61.4 Qui remplit la table : recherche statique, résultat négatif

La signature d'un remplisseur est précise — un `u16` en +0, un `u16` en +2, un `u32` en +4, sur une
même base — et seize fonctions la présentent. C'est trop pour une réponse, et la signature est
générique : toute structure de huit octets portant deux demi-mots et un mot la produit.

Le candidat le plus plausible par le module, `sub_82726A90`, est **écarté par lecture** : il écrit en
outre un octet en +8, donc son enregistrement n'a pas huit octets, et il compare à `0x4002` en
chargeant `0x1A23A6` — une autre structure, probablement un descripteur de ressource.

Je n'identifie donc pas le remplisseur statiquement, et je m'arrête là plutôt que d'enchaîner sur
des ressemblances. La voie efficace est la mesure : lire les enregistrements à l'émission, ce que le
protocole décrit et ce qui demande une exécution.

Deux tâches statiques restent ouvertes, avec leur portée :

1. **L'allocateur du titre**, pour obtenir une borne exacte du tampon (voie A du protocole).
   Identifier l'allocation du jeu est un travail d'ampleur, et je ne l'ai pas entamé cette nuit
   plutôt que de l'entamer mal.
2. **L'écriture du champ de longueur en +16 de la table**, qui donnerait le nombre d'enregistrements
   et donc son producteur. Même difficulté que le remplisseur.

## 62. L'essai de mesure : la sonde a mesuré, et la jointure a réfuté mon décodage

Un seul lancement, autorisé et surveillé. **510 secondes sur les 600** du budget, arrêt compris.
Fermeture propre, aucun résidu — vérifié indépendamment du harnais : zéro scope connu de systemd,
aucun processus, aucune socket, aucun objet de mémoire partagée, registres vides.

### 62.1 Ce qui a fonctionné

Le pilote O-3 a été employé seul. Les appuis ont été acceptés par le titre — l'essai précédent l'avait
déjà établi dans le titre même, par le tracé `last told buttons 0x1000` puis `0x0000`.

La sonde de `sub_827399C0` a mesuré abondamment :

```
descriptors: 359917 calls, 467673 records walked, 8 kinds kept,
             0 past the bound, 0 tables past the record bound,
             0 unreadable addresses refused
```

**La discipline des bornes a tenu, et elle a tenu sous une vraie erreur de décodage** — ce qui est la
démonstration la plus forte qu'on puisse en avoir. Deux enregistrements ont été relevés comme
« exceeded the bound 314 fois » et « bound 0 words », parce que je sondais une adresse fausse : la
vérification de page a **refusé de lire** au lieu de fauter. Aucune lecture n'a été tentée sur une
adresse que le titre lui-même ne pouvait pas lire.

### 62.2 Ce que la navigation n'a pas démontré

Le taux de dessin est resté entre 52 et 57 par trame, du début à la fin. Aucune géométrie articulée
n'a été atteinte : le marqueur du correctif 0034 n'est jamais apparu.

Et la distinction que le porteur demande explicitement doit être faite ici : **la réception d'une
commande n'est pas une transition de menu démontrée.** Les appuis sont reçus, c'est établi ; le taux
de dessin a bougé à l'intérieur d'une plage de menu ; rien ne démontre qu'un écran ait changé, et je
ne regarde pas l'image (D-007).

### 62.3 La jointure a réfuté mon décodage

C'est le résultat de l'essai, et il est négatif.

| Descripteurs relevés | Formes réellement émises |
|---|---|
| c0 × 96, c0 × 83, c0 × 160, c0 × 147, c0 × 316, c0 × 305, c252 × 16, c508 × 16 | c0 × **48**, c0 × **1008**, c0 × **1024** |

**Aucun** en-tête de descripteur ne correspond à une forme que le côté GPU a vue passer. La
correspondance avait été bâtie exprès pour la consigne 4 du porteur, et elle a fait son office : elle
a **réfuté** le décodage au lieu de me laisser y croire.

### 62.4 Deux erreurs de décodage, trouvées par relecture après la mesure

Les deux sont dans le code généré, et les deux expliquent ce qui précède.

**Un nombre déclaré nul termine la fonction, il ne saute pas un enregistrement.**

```
cmplwi r28,0
beq 0x82739afc      <- l'épilogue, et non le test de boucle à 0x82739af4
```

Ma sonde continuait. Elle lisait donc des enregistrements au-delà du terminateur : d'où des nombres
invraisemblables, des décalages qui semblaient négatifs, et l'absence de toute correspondance.

**L'adresse source n'est pas `décalage + r5`.** L'émetteur transforme cette somme avant de s'en
servir :

```
r31 = décalage + r5
r11 = (r31 >> 20) & 0xFFF        rlwinm r11,r31,12,20,31
r8  = r11 + 512                  addi   r8,r11,512
r10 = r8 & 0x1000                rlwinm r10,r8,0,19,19
r11 = r31 & 0x1FFFFFFF           clrlwi r11,r31,3
src = (r10 + r11) - 0x40000000   add ; addis r30,r11,-16384
```

Je lisais la somme non transformée. Les deux corrections sont faites dans la sonde, qui compile ;
elle n'a **pas** été relancée.

### 62.5 L'hypothèse n'est ni confirmée ni réfutée

Il faut le dire nettement : **cette mesure ne l'a pas testée.** Le nombre déclaré n'a pas été comparé
aux données disponibles, puisque les enregistrements lus n'étaient pas les bons et que l'adresse
source était fausse. Rien ici ne permet d'affirmer que la longueur déclarée soit incorrecte, et rien
ne permet de l'exclure.

Un seul motif non fini a été relevé, et il ne prouve rien de plus que son existence : `ffffffff`,
au mot 7 d'un enregistrement — **l'entier −1**, un motif de **niveau 1** au sens du §54.2, sur un
enregistrement qui provient probablement de la zone lue au-delà du terminateur.

Et la consigne du porteur vaut d'être répétée : ne pas présumer que ces motifs correspondent à des
matrices de squelette. Rien ne l'établit.

### 62.6 Ce que l'essai a tout de même acquis

1. **Le pilotage par O-3 fonctionne en conditions réelles**, et le confinement par cgroup aussi :
   scope dédié créé, délai porté par systemd, arrêt et constat propres, 510 s sur 600.
2. **La sonde s'exécute sur le chemin étudié** : 359 917 appels mesurés, soit le contrôle positif du
   mandat D.
3. **La règle des bornes a résisté à une erreur réelle** : aucune lecture hors des pages lisibles,
   et le refus a été compté plutôt que silencieux.
4. **Deux erreurs de décodage sont identifiées et corrigées**, par relecture du code généré et non
   par conjecture.
5. **La navigation vers un match reste non résolue** : les appuis arrivent, la transition n'est pas
   démontrée.

## 63. `sub_827399C0` alimente la route propre : une branche entière est éliminée

Essai à navigation manuelle du porteur, pilote O-3 désactivé, un seul lancement. **144 secondes sur
600**, neuf contrôles passés, aucun résidu — vérifié indépendamment du harnais. Le porteur a atteint
le coup d'envoi en **82 secondes**, là où mes navigations automatisées ne franchissaient pas le
premier menu.

### 63.1 Le décodage est confirmé par une mesure indépendante

Les correctifs du §62.4 posés, la sonde relève neuf descripteurs. Et la jointure, cette fois,
**correspond** :

| Descripteur | Route B, mesurée côté GPU |
|---|---|
| c60 + 16 registres | 4 constantes depuis c60 |
| c240 + 64 registres | 16 constantes depuis c240 |
| c244 + 48 registres | 12 constantes depuis c244 |
| c248 + 32 registres | 8 constantes depuis c248 |
| c252 + 16 registres | 4 constantes depuis c252 |

**Les cinq intervalles de destination de la route B ont chacun un descripteur, et la route B n'a
aucun intervalle sans descripteur.** Les unités concordent aussi — l'indice en constantes, le nombre
en registres, quatre pour une — ce qui valide la correction du §62.4 par une voie entièrement
indépendante : la table lue d'un côté, les paquets reçus de l'autre.

Quatre descripteurs n'ont pas d'intervalle correspondant : c316, c500, c504, c508. Tous sont des
constantes **de pixel**, au-delà de c255, que la fenêtre de l'instrument de route B exclut par
construction. C'est une cohérence, non un écart.

### 63.2 Et la route B ne porte aucun NaN

Dans ce run, en match :

```
route B at the Vulkan override: 2 626 255 writes, 58 064 208 dwords,
                                0 NaN, 0 infinities
route A at the register, NaN par région : 36 | 0 | 36880 | 22816 | 20736 | 12656 | 6400 | 84
```

Cinquante-huit millions de mots par la route par intervalle, **pas un seul motif de NaN**. Et la
route A, scalaire, en porte des dizaines de milliers par seconde dans les régions c64 à c223 — la
bande des familles articulées.

### 63.3 Ce que cela élimine

**L'émetteur que je viens d'identifier alimente la route propre.** `sub_827399C0`, sa table de
descripteurs, ses nombres déclarés et ses tampons sources ne sont **pas** là où les NaN naissent.

Cela élimine une branche entière de l'enquête, y compris l'hypothèse du §60.3 **telle qu'elle visait
cet émetteur** : un nombre déclaré dépassant les données de son tampon ne peut pas expliquer des NaN
sur une route dont la sortie n'en contient aucun. L'hypothèse n'est pas réfutée en général — elle
est **privée de son sujet** et doit être revisée vers ce qui alimente la route A.

Et il faut le dire : **les tampons n'ont pas été inspectés.** Le compteur rapporte `bound 0 words`
pour les neuf descripteurs, donc l'adresse source traduite n'est toujours pas lisible par la
traduction virtuelle — le motif en est au §63.5. La conclusion ci-dessus ne repose donc pas sur la
lecture des tampons, mais sur la **sortie** mesurée de la route, ce qui est une preuve plus directe.

### 63.4 Où viser désormais, et un fait nouveau

Les formes contaminées de la route A dans ce run :

| Base | Registres | Paquets | Mots non numériques | Position |
|---|---|---|---|---|
| `4130` = c76 | 560 | 59 | 24 176 | registres 0 à 559, **tout le paquet** |
| `4240` = c144 | 112 | 144 | 15 456 | 0 à 111, tout le paquet |
| `40b0` = c44 | 16 | 78 | 31 | 0 à 14 |
| `4060` = c24 | 144 | 189 | 168 | **registres 84 à 130** |

La dernière ligne est nouvelle et contredit la lecture dominante du §59 : les non-nombres y occupent
une **bande au milieu** du paquet, ni le début ni la queue. Le §59 relevait seize formes sur
trente-sept dont les trois dernières constantes étaient contaminées ; voici un cas où la
contamination est strictement intérieure. La forme « queue du bloc » n'est donc pas une loi, ce que
le §59 disait déjà, et l'existence d'une bande intérieure l'affaiblit encore.

### 63.5 Pourquoi les tampons restent illisibles, et ce que je n'en conclus pas

L'adresse que l'émetteur recopie se calcule, instruction par instruction, en
`((r31 & 0x1FFFFFFF) + bit) + 0xC0000000`. La fenêtre `0xC0000000` est un intervalle **physique** de
la console, et `be_ptr::TryGetHost` traduit une adresse **virtuelle** : elle refuse donc, à juste
titre, et la sonde ne lit rien.

Conformément à la consigne du porteur, **je n'en tire aucune conclusion sur les tampons.** Ce qu'il
faudrait est une traduction physique, et je ne l'ai pas cherchée dans le SDK avant d'en avoir le
besoin démontré — ce qui n'est plus le cas pour cet émetteur, puisque sa route est propre.

### 63.6 Deux observations mineures, consignées

Le titre a écrit `E gpu indirect buffer failed to execute a packet` sur sa dernière ligne, au moment
de l'arrêt. Cela peut être la conséquence d'un démontage en cours de tampon ; je ne l'interprète pas.

Et ce que le porteur a perçu comme un plantage au coup d'envoi était **mon arrêt** : la géométrie
articulée est apparue à 17:24:52, mon minuteur de soixante secondes a stoppé le jeu à 17:25:56.
Aucune signature de plantage dans le journal, aucun rapport de crash.

## 64. L'instrument de jointure, et le troisième constructeur d'en-tête que la préparation a trouvé

Mandat J4-17, pistes A et B. Le §63 a éliminé `sub_827399C0` : il alimente la route B, qui a porté
58 064 208 mots sans un seul qui ne soit un nombre. Les non-nombres arrivent par la route A, et
trois recherches statiques exhaustives n'ont pas su nommer ses émetteurs, leurs bases étant
calculées à l'exécution. L'instrument ci-dessous les mesure.

### 64.1 Ce que la fonction de réservation est, lue dans le code généré

`sub_827337C8` n'est pas une hypothèse : son corps dit ce qu'elle fait.

```
lwz    r11,48(r3)        le curseur d'écriture
rlwinm r30,r4,2,0,29     r4 dwords, donc r30 octets
lwz    r10,52(r3)        la limite
add    r11,r30,r11       où l'écriture finirait
cmplw  cr6,r11,r10
ble    cr6,loc_82733834  cela tient : rendre le curseur
bl     0x82733598        cela ne tient pas : vider
... bl 0x82732ab8        toujours pas : faire de la place
lwz    r3,48(r31)        rendre le curseur, ou zéro en cas d'échec
```

Donc `r4` compte des dwords, la valeur de retour est le premier octet que l'appelant peut écrire, et
l'adresse de retour de l'appelant est le site qui va y écrire un paquet.

**Correction d'une formulation du mandat** : `sub_82733598` n'est pas une seconde fonction de
réservation. C'est le vidage que la réservation appelle quand la place manque. Elle est instrumentée
quand même, parce qu'elle borne une époque et qu'un anneau qui revient à son début redistribue les
mêmes adresses.

### 64.2 Les trois rôles, et celui que l'instrument observe réellement

| Rôle | Ce que l'instrument en dit |
|---|---|
| **Réservataire** | Observé : l'adresse de retour de l'appelant de `sub_827337C8`. |
| **Émetteur effectif** | Déduit, et seulement sous condition : il coïncide avec le réservataire quand la réservation ne portait que ce paquet. La position du paquet dans sa réservation est relevée précisément pour que ce cas se distingue de l'autre. |
| **Producteur des données** | **Pas observé du tout.** Rien dans cet instrument n'autorise une conclusion à son sujet. |

### 64.3 Les sept exigences de fiabilité, et où chacune est tenue par du code

| Exigence | Réponse dans `include/rex/gpu/emitter_join.h` |
|---|---|
| Espaces physique et virtuel | Les 29 bits de poids faible ne nomment un octet physique que dans les quatre miroirs à partir de `0x80000000`. `IsPhysicalWindow` dit de quel côté une adresse se trouve, et une correspondance qui traverse la frontière est marquée `across_spaces` et **n'est pas** comptée comme attribuée. |
| Alias mémoire | La jointure se fait sur la forme canonique, et les fenêtres effectivement vues de chaque côté sont enregistrées en ensembles de bits, pour qu'une jointure qui ne tient que par le masque soit lisible comme telle. |
| Retours au début de l'anneau | Le décalage de lecture est déjà pris modulo la capacité par le lecteur : l'adresse jointe est celle de l'en-tête du paquet, pas un cumul. |
| Réutilisation des adresses | Quand plus d'une réservation vivante couvre l'adresse, le résultat est `ambiguous` et **n'est pas** compté comme attribué, quoi que disent les numéros de séquence. Une correspondance d'adresse seule ne suffit pas. |
| Tampons indirects | Le tampon d'où vient un paquet voyage avec lui, et une forme arrivant de deux sortes de tampon porte `kinds_disagree`. Le registre du tampon courant est sauvé et restauré autour d'un tampon imbriqué — sans quoi tout paquet suivant un tampon indirect serait attribué à la base de celui-ci. |
| Réservations à plusieurs paquets | La position du paquet dans sa réservation est relevée en intervalle par réservataire. Un intervalle réduit au début prouve un paquet par réservation ; tout autre intervalle prouve le contraire. |
| Ordre temporel, événements perdus | Le journal est borné et écrase son entrée la plus ancienne : une réservation dont les paquets s'exécutent tard a disparu. C'est compté en évictions et la recherche est comptée non attribuée, jamais devinée. `full()` dit si la borne a été atteinte. |

Vingt cas synthétiques, positifs et négatifs, couvrent ces règles
(`tests/unit/gpu/emitter_join_test.cpp`).

### 64.4 Le piège d'implémentation qui aurait produit une mesure nulle et crédible

`rexgpu-xenos-base` est une bibliothèque **statique** liée dans `rexgpu-xenos-null` **et** dans
`rexgpu-xenos-vulkan`. Un singleton défini là existerait en deux exemplaires : la sonde aurait
rempli l'un et le processeur de commandes aurait lu l'autre, et chaque recherche serait revenue non
attribuée — un résultat nul causé par l'instrument. Le journal est donc défini dans `rexbase`, qui
est partagée.

C'est un argument, pas une mesure. `InstanceTag()` rend l'adresse du journal, les deux côtés
l'impriment, et si les deux diffèrent la jointure ne dit rien. Le rapport le dira au lieu de
présenter des zéros comme un résultat.

### 64.5 Ce que la préparation a trouvé sans lancer le jeu

`sub_827337C8` n'a que **quatorze sites d'appel**, dans treize fonctions. `sub_827399C0` — l'émetteur
de la route B déjà identifié — en est un : c'est un **témoin positif**, ses formes doivent
s'attribuer à `0x82739A38`.

Une recherche exhaustive des constructeurs d'en-tête de type 0 vers le bloc de constantes (la forme
`((index + 0x1000) * 4) | ((count - 1) << 16)`) donne trois candidats, dont un faux positif :

- `sub_827399C0` — route B, déjà mesurée.
- `sub_8273AB70` — **nouveau**. `sub_8273AB70(objet, premier_constante, source, nombre_constantes)`
  émet exactement un paquet : en-tête, remplissage à zéro, la copie des constantes, remplissage.
- `sub_8272C628` — **faux positif** : ce sont des mises à jour de champs de bits (`rlwimi` dans les
  bits 16 à 27, masque `0xFFF0000`), pas des en-têtes.

L'arithmétique de `sub_8273AB70` reproduit **toutes** les formes mesurées, contaminées et propres :

| Forme mesurée | Arguments qui la produisent | dwords réservés |
|---|---|---|
| base `0x4000` = c0, 48 registres (propre) | premier 0, 12 constantes | 49 |
| base `0x40b0` = c44, 16 registres | premier 44, 4 constantes | 17 |
| base `0x4060` = c24, 144 registres | premier 24, 36 constantes | 145 |
| base `0x4130` = c76, 560 registres | premier 76, 140 constantes | 561 |
| base `0x4240` = c144, 112 registres | premier 144, 28 constantes | 113 |

Et voici la réserve, qui est la raison de l'essai : **les sept sites d'appel directs de
`sub_8273AB70` emploient tous des immédiats** — c252, c500, c0, c256, c244, c4 — et **aucun** ne
produit c24, c44, c76 ni c144. La correspondance ci-dessus est donc une correspondance **de forme**,
pas une correspondance démontrée. Trois lectures restent ouvertes : un appel indirect par pointeur de
fonction, un quatrième chemin que le motif de recherche manque, ou un site mal attribué.

C'est exactement ce que la mesure tranche, et c'est pour cela que la deuxième trame d'appel est
relevée : si la route A s'attribue à `0x8273ABBC` — l'intérieur de `sub_8273AB70` — alors cette
fonction est l'émetteur et la trame au-dessus nomme qui l'a appelée.

### 64.6 Détail de convention relevé dans le code, qui aurait faussé la lecture

`sub_8273AB70` écrit son en-tête par `stwu r11,4(r3)` : le curseur rendu par la réservation désigne
le **dernier dword écrit**, pas le premier libre. L'en-tête d'un paquet se trouve donc à
`réservation + 4`, et la position relevée pour un paquet seul dans sa réservation vaut 1 et non 0.
C'est consigné ici pour que la lecture du rapport ne prenne pas cette unité pour un empilement de
plusieurs paquets.

## 65. L'essai de jointure : la jointure échoue, et la mesure donne pourtant la réponse

Essai du 2026-12-05 21:37:10 à 21:42:16. Un seul lancement, 306 s sur les 600 s autorisées, cgroup
dédié, pilote O-3 désactivé par retrait de ses clés, navigation personnelle du porteur. Quinze
contrôles passés, aucun échec. Le marqueur de géométrie articulée s'est déclenché à 100 s et **n'a
rien déclenché** ; le porteur a signalé le coup d'envoi à 184 s et 121 s de match ont été collectées.
Aucune signature de plantage, aucun rapport de plantage, aucune ressource résiduelle.

### 65.1 Ce que la jointure a produit : rien, et pourquoi

```
reservation lookups: 45708 attempts, 0 attributed, 1293 ambiguous,
                     12716 across the address spaces, 31699 unattributed
reservation journal: 2588956 noted, 2586908 evictions, full: yes
```

**Zéro attribution.** Conformément à la discipline, aucune conclusion sur les émetteurs n'est tirée
de cette jointure. Trois causes, toutes mesurées :

1. **Le journal a été submergé.** Le titre prend **2 592 776 réservations** en 306 s, soit environ
   8 500 par seconde. Le journal en garde 2 048 : **0,24 seconde d'historique**. 2 586 908 entrées ont
   été évincées. L'instrument a signalé sa propre borne (`full: yes`, évictions comptées) au lieu de
   présenter des zéros comme un résultat — mais la borne était hors d'échelle d'un facteur mille.

2. **La fonction instrumentée n'est pas l'allocateur du flux de constantes.** Cinq sites seulement
   appellent `sub_827337C8`, et **99,0 %** du trafic vient d'un seul :

   | Réservataire | Appelé depuis | Appels | Taille |
   |---|---|---|---|
   | `0x827398bc` dans `sub_82739870` | `0x8273a0e4` | **2 565 793** | 38 à 197 dwords |
   | `0x8272f604` dans `sub_8272F398` | `0x826f8c1c` | 15 702 | 64 dwords |
   | `0x8273beac` dans `sub_8273BE90` | `0x82730418` | 11 279 | 70 dwords |
   | `0x8273f75c` dans `sub_8273F640` | `0x8272f2bc` | 1 | 220 dwords |
   | `0x82734eec` dans `sub_82734EC8` | `0x8272ebf0` | 1 | 2 309 dwords |

   Et `sub_82739870`, lu dans le code généré, n'émet pas de constantes : il écrit
   `0xC0003B00` = `PM4_INVALIDATE_STATE` puis `0xC0002B00 | ((n+1) << 16)` =
   **`PM4_IM_LOAD_IMMEDIATE`**, un chargement de mémoire d'instructions. Les opcodes sont ceux de
   `include/rex/xenos/packet.h`, pas une lecture de ma part. À 8 500 par seconde pour environ 8 660
   dessins par seconde, **le titre charge un shader par dessin** — un fait de performance, pas de
   constantes. `sub_8273AB70`, mon candidat du §64.5, **ne réserve jamais**.

3. **Les 12 716 correspondances « across the address spaces » ne valent rien.** Avec 0,24 s
   d'historique et un arène réutilisée 8 500 fois par seconde, un recouvrement d'adresse est
   fortuit. Deux d'entre elles sont même impossibles : une réservation de 70 dwords ne peut pas
   contenir un paquet de 1 009.

**Défaut de mon instrument, à corriger** : la règle virtuel/physique est un prédicat sur une adresse
**invitée**. L'adresse que le processeur de commandes présente vient de `primary_buffer_ptr_` ou du
`ptr` d'un tampon indirect, que le SDK documente comme déjà physique ; la fenêtre 0 y est donc
physique et non virtuelle. Le prédicat l'a classée virtuelle et a rangé en `across_spaces` ce qu'il
aurait dû trancher autrement. Les compteurs étant séparés, rien n'est perdu — mais la règle est
fausse côté hôte et la correction est de porter l'information « cette adresse est physique par
construction » avec la recherche, au lieu de la deviner.

### 65.2 Ce que la mesure a donné quand même : deux valeurs, et une frontière

Sur **109 formes de paquets** relevées, le premier mot non numérique de chacune vaut :

```
0x7FC00000  ou  0xFFC00000
```

**Et rien d'autre.** Deux valeurs sur 109 formes.

C'est le motif du NaN silencieux canonique, dans ses deux signes.

**Rectification, sur réserve du porteur (J4-18, mandat A).** J'avais écrit que cette exclusivité
prouvait une origine arithmétique et faisait passer les constats au niveau 2. **Je retire cela.** La
mesure porte sur le **premier** mot non fini de chaque forme, un échantillon de 109 valeurs, et un
motif — même exclusif — ne dit rien de la manière dont il est né. Les trois niveaux restent
distincts et le constat reste au **niveau 1** :

| Niveau | Ce que c'est | Où en est la mesure |
|---|---|---|
| 1 | un motif binaire compatible avec un NaN | **établi** |
| 2 | une valeur effectivement interprétée comme flottant | **non établi** : rien n'observe une lecture de ces constantes par un calcul flottant |
| 3 | une valeur produite par une opération flottante indéfinie | **non établi** |

Et quatre origines qu'il ne faut pas écarter, aucune n'exigeant qu'un calcul ait divergé :

- une **initialisation volontaire** au NaN canonique, par exemple pour marquer un emplacement non
  renseigné — c'est une pratique courante et elle produirait exactement cette exclusivité ;
- une **propagation** depuis une seule valeur invalide, le NaN canonique étant ce que la plupart des
  opérations rendent dès qu'une entrée est un NaN ;
- une **réutilisation de données déjà contaminées**, recopiées sans calcul ;
- une **erreur de recompilation** du code invité, dans la traduction d'une opération PPC.

L'exclusivité du motif est un **indice fort** que les valeurs partagent une seule origine, et rien
de plus. Ce qui la départagera est la mesure des tampons sources et la recherche de la première
apparition du motif, pas le motif lui-même.

Et la frontière, lue sur les compteurs par région de 32 constantes, en une seconde de match :

| Région | Mots écrits | Non numériques | Part |
|---|---|---|---|
| c0–c31 | 323 168 | 7 980 | 2,5 % |
| c32–c63 | 77 760 | 5 760 | 7,4 % |
| c64–c95 | 3 065 536 | 2 911 540 | 95,0 % |
| **c96–c127** | 1 911 104 | 1 911 104 | **100,000 %** |
| **c128–c159** | 1 640 704 | 1 640 704 | **100,000 %** |
| **c160–c191** | 961 024 | 961 024 | **100,000 %** |
| c192–c223 | 470 400 | 468 720 | 99,6 % |
| c224–c255 | 169 536 | 8 640 | 5,1 % |

Trois régions à l'égalité exacte : **pas un seul mot numérique n'est écrit dans c96 à c191.**

### 65.3 La structure de la contamination est indexée par la destination, non par le paquet

Le §59 lisait une contamination « en queue de paquet ». La mesure le réfute : en traduisant la bande
de chaque forme en indices **absolus** de constantes, les mêmes intervalles reviennent sous des
géométries de paquet entièrement différentes.

| Intervalle absolu | Nombre de formes distinctes qui le portent | Bases de ces paquets |
|---|---|---|
| **c121–c123** | **9** | c0, c72, c80, c84, c88, c92, c96, c100, c120 |
| **c45–c56** | **6** | c8, c12, c20, c24, c36, c40 |
| c229–c232 | 4 | c76, c164, c212, c228 |
| c33–c35 | 3 | c16, c24, c28 |
| c248–c254 | 2 | c244, c248 |
| c4–c7 | 2 | c0 (deux longueurs) |

Neuf formes de paquet, de 16 à 496 registres, basées sur neuf constantes différentes, produisent
toutes exactement `c121 .. c123`. Une queue de paquet ne peut pas faire cela. **La contamination est
une propriété de la constante de destination, pas de la position dans le paquet.** Les « queues »
du §59 étaient l'artefact de paquets qui se terminent à c123.

Et au-dessus de c64, le régime change : la bande part de la base du paquet et court jusqu'à sa fin,
avec 98 % des paquets et 98 % des mots touchés.

**Rectification (J4-18, mandat A).** J'avais annoncé « treize longueurs » et en avais listé quatorze,
et la liste elle-même était incomplète. Le compte mesuré depuis la base `0x4100` = c64 est de
**trente-et-une** longueurs distinctes :

```
16  32  48  64  80  96 112 128 144 160 176 192 208 224 240 256
272 288 304 336 368 384 400 416 432 448 496 560 592 608 624
```

toutes intégralement non numériques dès le premier mot.

### 65.4 Ce que cela fait à l'hypothèse du dépassement de tampon

Elle s'affaiblit, sans être réfutée, et pour une raison plus solide que le motif.

Ce que la mesure établit contre elle est **structurel** : la contamination est indexée par la
constante de destination et non par la position dans le paquet (§65.3). Un dépassement de longueur
produit des mots invalides **à la fin de ce qui est lu**, donc à une position liée au paquet. Neuf
géométries différentes qui donnent toutes `c121..c123` ne sont pas cela.

Sur le motif, en revanche, je ne conclus rien : une zone dépassée pourrait parfaitement contenir du
NaN canonique, précisément si cette zone est initialisée ainsi. L'argument « des motifs variés »
que j'avais avancé supposait ce qu'il fallait démontrer.

Quant à l'amont, je ne nomme aucun calcul. Rien dans cet essai n'observe la production des valeurs,
et le §64.2 l'avait annoncé : le producteur des données n'est pas instrumenté. Dire « un calcul
produit du NaN » serait choisir l'une des quatre origines du §65.2 sans mesure.

### 65.5 Une correction au §63

Dans cet essai, **la route B a porté zéro écriture** — `0 writes, 0 dwords, 0 destination ranges` —
alors que la sonde des descripteurs a compté 6 783 756 appels de `sub_827399C0` et 5 143 295
enregistrements parcourus. Cet émetteur tourne donc à plein régime et sa sortie n'est pas passée par
la route B.

La correspondance du §63 entre les cinq intervalles de la route B et les descripteurs tenait pour
l'exécution mesurée ce jour-là ; elle ne permet pas de conclure que `sub_827399C0` alimente *toujours*
la route propre. Le §63 disait « dans les conditions mesurées » : cette réserve était nécessaire et
elle vient de servir. `sub_827399C0` redevient un candidat pour la route A, et il fait partie des
quatorze sites de réservation sans avoir réservé une seule fois ici — ce qui est en soi à expliquer.

## 66. La lecture physique : six vérifications préalables, lues dans le code et non supposées

Mandat J4-18, point B. Les tampons sources de `sub_827399C0` sont dans la fenêtre physique, que la
traduction virtuelle refuse (§62). Voici la convention de `GetPhysicalForRead` et de ce qu'elle
appelle, **lue** et non devinée.

### 66.1 La convention d'adressage

```cpp
// src/gpu/xenos/physical_memory.h
inline constexpr u32 kPhysicalAddressMask = 0x1FFFFFFF;

template <typename T = u8>
const T* GetPhysicalForRead(IPhysicalMemory& memory, u32 address, u32 length) {
  auto span = memory.GetReadOnlyPhysicalSpan({address & kPhysicalAddressMask, length});
  return span ? reinterpret_cast<const T*>(span->data()) : nullptr;
}

// include/rex/kernel/heap.h — ce que la traduction fait réellement
template <typename T = u8*>
T TranslatePhysical(u32 guest_address) const {
  return reinterpret_cast<T>(physical_membase_ + (guest_address & 0x1FFFFFFF));
}
```

L'adresse est **masquée par la traduction elle-même**. La sonde n'a donc pas à masquer avant
d'appeler, et le masque de `CanonicalPhysical` du §64 est exactement celui du SDK.

### 66.2 La traduction des alias physiques

Les cinq régions `0x00000000`, `0x80000000`, `0xA0000000`, `0xC0000000` et `0xE0000000` résolvent au
même octet par le masque de 29 bits. C'est la propriété que l'essai a mesurée sans que je l'aie
voulu : les réservations sortaient en fenêtre `0xA0000000` (`windows noted 0x20`) et les paquets en
fenêtre 0 (`windows looked up 0x01`). Un cas de test vérifie que les cinq fenêtres se tronquent
identiquement.

### 66.3 Les limites des plages accessibles

```cpp
// src/kernel/title_context.cpp
constexpr u64 kPhysicalSize = 0x20000000;
bool InPhysical(u64 address, u64 length) { return address + length <= kPhysicalSize; }
```

**Une plage qui dépasse est refusée en entier, pas tronquée.** Un tampon près du haut de la mémoire
se lirait donc comme « indisponible » plutôt que « partiellement disponible » — une mesure nulle
causée par l'instrument, encore. `ClipPhysicalWords` tronque d'abord, et un cas de test compare les
deux comportements.

### 66.4 Les risques de débordement arithmétique

Les paramètres d'`InPhysical` sont des **u64**. La somme `adresse + longueur` est donc élargie avant
d'être calculée et ne peut pas boucler, quelles que soient les valeurs. C'est une propriété de la
signature et non des valeurs rencontrées. `ClipPhysicalWords` calcule en 64 bits pour la même
raison, et trois cas de test emploient les valeurs qui boucleraient en 32 bits —
`ClipPhysicalWords(0xFFFFFFFC, 0xFFFFFFFF)` rend 1 et non une plage immense.

### 66.5 L'ordre des octets

La documentation de `TranslatePhysical` le dit : *« The contents are big endian. »* `ReadWord` est
le seul endroit où l'échange a lieu, donc il est testé une fois au lieu d'être réécrit à chaque
usage. Le cas négatif vérifie que `3F 80 00 00` donne bien `0x3F800000` et **pas** `0x0000803F`, qui
serait un dénormal et non la valeur un.

### 66.6 Les lectures traversant plusieurs pages

La mémoire physique est **plate et contiguë** : un seul `physical_membase_` plus un décalage sur
512 Mio. Une lecture qui franchit une frontière de page est donc une plage contiguë d'octets hôtes,
contrairement au chemin virtuel qui répond page par page — c'est précisément ce qui avait forcé la
sonde du §62 à vérifier chaque page.

**Et c'est là qu'il faut s'arrêter.** Une plage contiguë dans la projection hôte ne dit rien sur
l'allocation : elle peut parfaitement traverser la fin d'une allocation et le début d'une autre.

### 66.7 La limite que rien ne lève

> *« Guest physical memory. Each call fails only for a range outside the 512 MiB of physical memory.
> **It does not check mapping or protection.** »* — `IPhysicalMemory`, `include/rex/guest.h`

L'interface le dit elle-même. Une adresse lisible physiquement peut être non mappée du point de vue
du titre. Donc **chaque source est rapportée deux fois** : ce que la lecture physique a trouvé, et
si la même adresse est lisible par le chemin virtuel. Les deux ne sont jamais fusionnées en une
seule affirmation, et aucune borne calculée ici n'est présentée comme la borne d'une allocation.

### 66.8 Ce que la mesure établira, et ce qu'elle n'établira pas

La correspondance sera établie **par le contenu** : la sonde empreinte les mots lus dans le tampon,
le processeur de commandes empreinte les mots qu'il émet réellement, et les deux sont comparées. Une
concordance signifie que cette suite exacte de mots, dans cet ordre, vient de ce tampon. Une
concordance de forme ou d'adresse ne peut pas dire cela — le §62 l'a appris à mes dépens.

La table est indexée **par contenu et non par récence**. Mon premier jet gardait les huit dernières
réclamations par forme : cela aurait échoué exactement comme le journal des réservations du §65.1,
la sonde publiant environ dix-sept mille fois par seconde. Garder le récent en espérant que le
consommateur ne soit pas loin derrière est l'erreur, pas la profondeur.

Ce que la mesure n'établira pas : l'origine des valeurs. Même des tampons sources intégralement
remplis de NaN canonique laisseraient ouvertes les quatre lectures du §65.2 — initialisation
volontaire, propagation, réutilisation de données contaminées, erreur de recompilation. L'étape
suivante, conditionnelle et bornée, est d'identifier les écritures **vers** ces tampons.

## 67. Le mode `vector_math = fast` crée des NaN que la console n'avait pas — mesuré

Mandat J4-20, point C. Investigation statique et tests synthétiques, **aucune exécution du titre**.

### 67.1 Ce que le générateur de code offre, et ce que cette génération a pris

`src/codegen/config.h` déclare neuf instructions à deux émissions possibles :

```cpp
enum class VectorMath : u8 {
  kFast,  /**< Host SSE arithmetic, rounding and denormal results differ from the guest. */
  kExact, /**< Bit exact guest results. */
};
```

Les neuf sont exactement la liste du mandat : `vmaddfp` (fusionnée), `vnmsubfp`, `vmsum3fp128` et
`vmsum4fp128` (produits scalaires), `vrefp` (division), `vrsqrtefp` (normalisation), `vexptefp`,
`fres`, `frsqrte`. **Le défaut est `kFast` pour les neuf.**

Et le code invité généré contient, compté :

| Émission | Occurrences | Ce que c'est |
|---|---|---|
| `simde_mm_dp_ps` masque `0xEF` | **3 070** | `vmsum3fp128`, mode rapide |
| `simde_mm_dp_ps` masque `0xFF` | **925** | `vmsum4fp128`, mode rapide |
| `simde_mm_div_ps(1, simde_mm_sqrt_ps(..))` | **2 960** | `vrsqrtefp`, mode rapide |
| `simde_mm_div_ps(1, ..)` | 1 683 | `vrefp`, mode rapide |
| `DotProduct3`, `DotProduct4`, `MultiplyAdd`, `ReciprocalSqrtEstimate` | **0** | mode exact |

Vérifié dans le générateur : `dp_ps` n'est émis qu'aux lignes 190 et 208 de
`builder/vector.cpp` — les deux chemins rapides des `vmsum` — et `div_ps(1, sqrt_ps(..))` qu'à la
ligne 141, le chemin rapide de `vrsqrtefp`. Les comptes ne sont donc pas ambigus.

**Pas une seule instruction n'est émise en mode exact.**

### 67.2 La divergence qui crée un NaN, isolée et mesurée

Huit millions d'essais déterministes. La **seule** différence entre les deux côtés est l'émission du
produit scalaire ; la soustraction qui suit est identique. La forme est celle d'une renormalisation
ou d'une reconstruction de quaternion : `1 - produit_scalaire(v, v)` sur un vecteur unitaire.

| | `vmsum3fp128` | `vmsum4fp128` |
|---|---|---|
| soustractions qui diffèrent | 3 440 766 | 3 791 843 |
| négatif **des deux côtés** (un NaN de toute façon) | 114 | 709 375 |
| **négatif du côté rapide seulement** | **209** (1 sur 38 277) | **1 136 006** (1 sur 7) |
| négatif du côté Xenon seulement | **0** | 676 |

Le premier cas rencontré, en entier :

```
v        = -0.000128026295  -0.0357716717  -0.999360025
1 - rapide = b4000000  (-1.1920929e-07)
1 - exact  = 00000000  (0)
racine du premier -> ffc00000      racine du second -> 00000000
```

**`0xFFC00000` est l'une des deux seules valeurs que le §65 a trouvées dans les tampons de
constantes.** L'autre est `0x7FC00000`.

Le taux de 1 sur 7 pour `vmsum4fp128` porte sur cette famille d'entrées synthétiques et ne se
généralise pas. Celui de `vmsum3fp128`, 1 sur 38 277, est le chiffre prudent.

### 67.3 Le signe du NaN : la seconde divergence, mesurée

Mot de contrôle de l'hôte réglé comme le code généré le règle (rinçage à zéro, VSCR NJ = 1) :

| Entrée de `vrsqrtefp` | rapide | exact (Xenon) |
|---|---|---|
| `-1.0f` | `ffc00000` | `7fc00000` |
| `-1e-20` | `ffc00000` | `7fc00000` |
| plus petit négatif normal | `ffc00000` | `7fc00000` |
| `-inf` | `ffc00000` | `7fc00000` |

Quatre entrées sur quatorze diffèrent **par le seul bit de signe**. Et les valeurs mesurées sur
l'hôte pour toute opération arithmétique invalide — `0/0`, `sqrt(-1)`, `inf-inf`, `inf*0`,
`log(-1)` — sont **toutes** `0xFFC00000`, alors que le QNaN par défaut du PowerPC est `0x7FC00000`.

**Rectification d'un premier jet.** Mon premier test rapportait aussi des divergences sur les
dénormaux. C'était une faute de ma part : le code généré émet
`ctx.fpscr.SetFlushMode(ctx.vscr.nj)` avant chaque instruction vectorielle, et mon test ne réglait
pas le mot de contrôle de l'hôte. Avec le réglage correct, **ces divergences disparaissent**.

### 67.4 Le canal qui canonise, lu dans le code du SDK

`PackInteger`, dans `include/rex/ppc/vmx.h` :

```cpp
if ((bits & 0x7FFFFFFFu) > 0x7F800000u) {   // un NaN, quel que soit son signe
  return lane.nan_field;                     // 0x8000, 0x200 ou 0x80000
}
```

et `vupkd3d128` rend `0x7FC00000` pour un champ à son minimum. Donc **tout NaN qui traverse un
aller-retour `vpkd3d128`/`vupkd3d128` ressort exactement en `0x7FC00000`**, ayant perdu son signe
et sa charge utile. Ce n'est pas une divergence : c'est le matériel Xenon, fidèlement reproduit, et
les plages d'empaquetage (`kShortRange = {-32767, 32767}`) montrent que le sentinelle `-32768` est
réservée au NaN et jamais atteinte par saturation.

Et une négation ou une multiplication par un négatif échange les deux signes — mesuré.

### 67.5 Ce que cela explique, et ce que cela n'explique pas

**Les deux valeurs, et leur exclusivité, sont expliquées** sans aucune hypothèse sur ce que les
données signifient :

- `0xFFC00000` : ce que l'hôte produit pour une opération invalide, et ce que `vrsqrtefp` rapide
  rend pour un négatif.
- `0x7FC00000` : ce que le Xenon aurait rendu, ce qu'un aller-retour d'empaquetage canonise, et ce
  qu'une négation de `0xFFC00000` donne.

**Et un argument de cohérence, qui n'est pas une mesure** : un taux de 1 sur 38 000 ne peut pas à
lui seul rendre 100,000 % d'une bande non numérique. Mais un NaN se **propage** : un seul mauvais
produit scalaire contamine toute une matrice, et des matrices chaînées contaminent toute la suite.
La bande c96–c191 entièrement non numérique est compatible avec cela. Compatible n'est pas démontré.

**Ce qui n'est pas démontré, et il faut le dire net :**

1. Qu'un seul des 3 995 `vmsum*fp128` ou des 2 960 `vrsqrtefp` se trouve dans le chemin qui remplit
   les constantes c64–c223. C'est le maillon manquant, et aucune analyse statique ne l'établira
   seule : il faut la mesure.
2. Que les NaN mesurés viennent de là plutôt que des trois autres origines du §65.2.
3. Que corriger le mode ferait apparaître les joueurs.

### 67.6 Deux résultats négatifs, à conserver

- **Les opérations fusionnées ne retournent pas de signe sur la forme `1 - x*x`.** Douze millions
  six cent mille flottants balayés dans `[0.5, 1.5)` : 6 800 356 résultats diffèrent entre `vmaddfp`
  et `vnmsubfp` rapides et exacts, et **aucun** ne diffère de signe. La raison est connue : pour
  `x²` dans `[0.5, 2]` la soustraction `1 - fl(x²)` est exacte, donc la double arrondi ne peut pas
  franchir zéro. La divergence des opérations fusionnées n'est **pas** le mécanisme.
- **`0x7FC00000` n'apparaît nulle part comme immédiat** dans le code invité généré. L'hypothèse
  d'une initialisation volontaire écrite en dur dans le code n'est pas soutenue — ce qui ne dit rien
  d'une initialisation par des données.

### 67.7 L'arbitrage que cela demande

Le mandat J4-20 interdit explicitement l'activation de `vector_math = exact` pour une nouvelle
génération. Je ne l'ai donc pas faite et je ne la prépare pas. Mais c'est désormais l'arbitrage
le plus chargé de conséquences du dossier, et il appartient au porteur.

## 68. Les quatre protocoles du prochain essai, et l'inventaire des instruments

Mandat J4-20, points D et E. Écrits avant l'essai, pour que le résultat ne choisisse pas sa propre
interprétation.

### 68.1 Le coût des instruments, mesuré

Aux débits que l'essai du §65 a mesurés — 16 808 enregistrements de descripteur par seconde de 16 à
64 registres, environ 39 000 paquets de type 0 par seconde portant 3 628 426 mots — et avec le code
tel qu'il est compilé :

| Travail | Débit | Coût par seconde de charge |
|---|---|---|
| sonde : lectures des sources (avant et après) | 33 616 lectures de 32 mots | 1,734 ms |
| sonde : publications sous le verrou | 16 808 | 0,270 ms |
| processeur : empreinte des charges utiles | 3 628 426 mots | 3,631 ms |
| processeur : comparaisons contre une table pleine | 39 000 | 0,750 ms |

**6,385 ms par seconde, soit 0,64 %**, et réparti sur deux fils : 2,0 ms du côté du titre, 4,4 ms du
côté GPU. À dix images par seconde, c'est en dessous du bruit. Ce n'est pas une estimation : c'est
le même code, appelé au même débit, chronométré.

### 68.2 Protocole 1 — tampons sources contaminés **et** correspondance démontrée

La correspondance est démontrée quand `matched_discriminating` est non nul : la concordance porte
sur une suite de mots contenant plus d'une valeur distincte. Une concordance sur un bloc uniforme ne
compte pas, le §64.3 l'ayant établi.

Alors : les NaN sont déjà dans le tampon avant l'émission, et `sub_827399C0` les transporte.

**Investigation suivante** : identifier les écritures vers ce tampon. Le pointeur source est
`*(objet + 32)` ou `*(objet + 24)`, lu dans les trois sites d'appel (§69.1). Instrument : une
surveillance **bornée** des écritures sur les pages de ce seul tampon, par
`IPhysicalWriteListener::OnPhysicalWrite`, armée uniquement sur les adresses que la mesure aura
nommées — jamais sur la mémoire entière.

**Coût** : une faute de page par page écrite et par réarmement. Inconnu avant mesure, donc à borner
par un compteur et un désarmement automatique au-delà d'un seuil.

**Condition de validation** : la première écriture d'un motif invalide dans le tampon est attribuée
à un site invité, et ce site est lisible dans le code généré.

### 68.3 Protocole 2 — tampons sources **valides** mais paquets contaminés

Les tampons ne contiennent que des nombres, et les paquets émis contiennent des NaN. La
contamination naît alors **entre** la lecture du tampon et l'écriture du paquet, donc dans
`sub_827399C0` lui-même ou dans le chemin GPU.

**Investigation suivante** : comparer mot à mot, et non par empreinte, sur un seul descripteur et
une seule occurrence — la première divergence donne la position exacte. Puis relire le corps de
`sub_827399C0` sur cette position.

**Coût** : négligeable, un seul enregistrement suivi.

**Condition de validation** : l'indice du premier mot qui diffère est stable d'une occurrence à
l'autre.

### 68.4 Protocole 3 — aucune correspondance malgré une couverture suffisante

La couverture est suffisante quand `sources: ... calls` et `measured` sont égaux, que
`compared_before_any_claim` est petit devant `compared`, et que `fingerprints_past_the_bound` et
`shapes_past_the_bound` sont nuls. **Si l'un de ces trois compteurs n'est pas nul, ce protocole ne
s'applique pas** — c'est le protocole 4.

Alors : `sub_827399C0` n'alimente pas les paquets contaminés, et il faut le dire. Le §65.5 avait
déjà retiré au §63 le droit de conclure dans l'autre sens.

**Investigation suivante** : le candidat restant est `sub_8273AB70` (§64.5), dont les sept sites
directs emploient des immédiats qui ne produisent pas c64 — donc, soit un huitième chemin, soit un
appel indirect, soit un émetteur que les trois recherches statiques ont manqué. L'instrument qui
tranche est l'adresse invitée du paquet, déjà en place et déjà exacte (§65.1) : il suffit de la
joindre à l'allocateur **réel** du flux, que le §65.1 a montré n'être pas `sub_827337C8`.

**Coût** : une nouvelle recherche d'allocateur, comparable à la nuit de J4-17.

**Condition de validation** : un réservataire dont les plages couvrent les adresses des paquets
contaminés, avec la couverture et l'ambiguïté rapportées comme au §64.3.

### 68.5 Protocole 4 — mesures insuffisantes ou saturées

Déclenché par `shapes_past_the_bound > 0`, `fingerprints_past_the_bound > 0`,
`compared_before_any_claim` comparable à `compared`, ou `calls != measured`.

**Rien n'est conclu.** Ni dans un sens ni dans l'autre : votre sixième contrôle l'exige et le §65.1
montre ce que coûte de l'oublier.

**Investigation suivante** : relever les bornes atteintes, augmenter **celles-là seulement**, et
relancer. Les bornes sont `kShapes = 64` et `kFingerprintsPerShape = 24`, tous deux des tableaux
fixes ; les porter à 128 et 64 coûte 4 fois la mémoire de la table, qui est aujourd'hui de l'ordre
de quelques dizaines de kilo-octets.

**Condition de validation** : les quatre compteurs de saturation à zéro sur un essai complet.

### 68.6 Inventaire des instruments encore actifs

| Instrument | Patch | État | Coût | Décision proposée |
|---|---|---|---|---|
| recensement des écritures de constantes par région | 0029–0034 | **actif, porteur** | un test de forme par mot | conserver : c'est la source du §65.2 |
| formes des paquets de type 0 et position des non-nombres | 0039, 0040 | **actif, porteur** | une table par paquet | conserver : c'est la source du §65.3 |
| route B au recouvrement Vulkan | 0037 | **actif** | un compteur par appel | conserver : c'est ce qui a répondu au §65.5 |
| marche des descripteurs | 0044–0046 | **actif, porteur** | un parcours par appel | conserver |
| journal des réservations | 0047, 0048 | **actif, sans résultat** | 0,8 ms/s | **désactiver** : le §65.1 a montré que la fonction instrumentée n'est pas l'allocateur du flux. Conserver le code et les tests, ne plus publier |
| lecture physique et comparaison de contenu | 0049, 0050 | **actif, à l'essai** | 6,4 ms/s | conserver : c'est l'instrument du prochain essai |
| pilote privé O-3 | 0041–0043 | **inactif** par retrait des clés | nul quand désactivé | conserver tel quel, perfectionnement reporté |
| sondes de la chaîne de chargement | passes 1 à 8 | **actives** | faible | conserver : les jalons y renvoient |

**Désactivation sélective proposée, et rien de plus** : ne plus appeler
`EmitterJoin::NoteReservation` depuis la sonde ni `EmitterJoin::Attribute` depuis le processeur,
en gardant le journal, ses vingt cas et le rapport. Cela rend 0,8 ms par seconde et supprime
2,6 millions de prises de verrou par essai, sans perdre une capacité : si le vrai allocateur est
trouvé, deux lignes le réarment.

Aucun jalon n'est touché. Aucun instrument n'est supprimé. Aucune refonte.

## 69. En amont de `sub_827399C0` : la chaîne d'appel et la provenance des pointeurs

Mandat J4-20, point B. Lecture du code généré existant, aucune exécution.

### 69.1 La chaîne, complète et sans embranchement

```
sub_82733D58 ─┐
sub_82734238 ─┼─> sub_82739C48 ──> sub_827399C0 ──> le paquet de type 0
sub_82734628 ─┘      (1 400 lignes)     (191 lignes)
```

`sub_827399C0` a **un seul appelant direct**, `sub_82739C48`, depuis trois sites, et **aucun appel
indirect** : les seules autres occurrences de son adresse sont son enregistrement dans la table de
fonctions. C'est une chaîne étroite, ce qui est une bonne nouvelle pour la suite.

### 69.2 La provenance des pointeurs, lue aux trois sites

| Site | table (`r4`) | base source (`r5`) |
|---|---|---|
| `0x82739E1C` | `r29 + 40` | `*(r29 + 24)` |
| `0x8273A068` | `r30 + 872` | `*(r30 + 32)` |
| `0x8273A174` | `r30 + 872` | `*(r30 + 32)` |

La base source est donc un **champ pointeur de l'objet**, et non une allocation locale. Deux
dispositions d'objet apparaissent : l'une avec la table à `+40` et le pointeur à `+24`, l'autre avec
la table à `+872` et le pointeur à `+32`.

Pour la seconde, `+872` voisine `+876`, que `sub_82739870` lit comme la taille de la mémoire
d'instructions avant de l'émettre en `PM4_IM_LOAD_IMMEDIATE` (§65.1). La lecture cohérente est donc
que cet objet est un **shader** : `+32` le pointeur de ses valeurs de constantes, `+872` sa table de
descripteurs d'envoi, `+876` la taille de ses instructions. C'est une lecture, pas une
démonstration.

### 69.3 Ce module ne calcule pas

Les vingt-huit fonctions définies entre `0x82739000` et `0x8273B000` forment le module d'état GPU.
Comptées, les opérations flottantes ou vectorielles qu'elles contiennent :

| Fonction | lignes | opérations flottantes ou vectorielles |
|---|---|---|
| `sub_82739C48` | 1 400 | **0** |
| `sub_827399C0` | 191 | **0** |
| `sub_8273AB70` | 125 | **0** |
| `sub_82739870` | 158 | **0** |
| `sub_8273A760` | 174 | 20 |
| `sub_8273A890` | 69 | 7 |
| les vingt-deux autres | — | **0** |

**Le module transporte, il ne calcule pas.** Les 1 400 lignes de `sub_82739C48` ne contiennent pas
une seule opération flottante. Le producteur des valeurs est donc ailleurs, et il n'est pas atteint
par cette chaîne d'appel — ce qui ferme une direction de recherche et en ouvre une autre : le
producteur écrit dans le tampon que `*(objet + 32)` désigne, et c'est cette écriture qu'il faut
attraper (protocole 1, §68.2).

### 69.4 Les autres réservataires, pour mémoire

L'essai du §65 a nommé les cinq sites qui réservent de la place dans le flux de commandes, et aucun
n'est dans cette chaîne :

| Réservataire | Appels en 306 s | Taille | Ce que c'est |
|---|---|---|---|
| `0x827398bc` (`sub_82739870`) | 2 565 793 | 38 à 197 dwords | `PM4_INVALIDATE_STATE` puis `PM4_IM_LOAD_IMMEDIATE` : un shader par dessin |
| `0x8272f604` (`sub_8272F398`) | 15 702 | 64 dwords | — |
| `0x8273beac` (`sub_8273BE90`) | 11 279 | 70 dwords | — |
| `0x8273f75c` (`sub_8273F640`) | 1 | 220 dwords | — |
| `0x82734eec` (`sub_82734EC8`) | 1 | 2 309 dwords | — |

`0x82739A38`, l'intérieur de `sub_827399C0`, **n'apparaît pas** : cet émetteur ne réserve pas par
`sub_827337C8`. C'est une donnée pour le protocole 3 et une limite du journal des réservations, déjà
consignée au §68.6.

## 70. Quatre questions que la divergence vectorielle ne confond pas

Mandat J4-21, point A. La divergence synthétique entre les modes rapide et exact est **un résultat
acquis**. Elle porte sur quatre questions distinctes, et les confondre serait exactement l'erreur que
le §65.2 a déjà coûtée.

| | Question | État |
|---|---|---|
| 1 | Les deux implémentations du SDK divergent-elles ? | **Acquis.** Mesuré : 209 cas sur 8 000 000 où `1 - dot(v,v)` est strictement négatif en rapide et nul en exact, jamais l'inverse ; et `0xFFC00000` contre `0x7FC00000` sur les quatre entrées négatives de `vrsqrtefp`. Et désormais acquis au niveau du **générateur** : les cas de `tests/unit/codegen/vector_math_emission_test.cpp` font tourner le générateur et lisent ce qu'il écrit. |
| 2 | Le mode exact est-il conforme au matériel Xenon ? | **Non établi, et hors de portée ici.** Je n'ai pas de Xenon. Ce que je peux dire est que `kQNaN32 = 0x7FC00000` est la valeur que l'architecture PowerPC définit pour une opération invalide, et que l'implémentation exacte reproduit l'algorithme par table des estimations. « Exact » est le nom que le SDK donne à son chemin ; ce n'est pas une mesure de conformité. |
| 3 | Ces instructions s'exécutent-elles dans le chemin graphique concerné ? | **Non établi.** Les comptes statiques — 3 995 `vmsum*fp128`, 2 960 `vrsqrtefp` — disent qu'elles sont dans le binaire, pas qu'elles tournent dans le chemin qui remplit c64 à c223. Aucune analyse statique ne l'établira. |
| 4 | Sont-elles responsables de l'absence des joueurs ? | **Non établi.** Même les points 1 et 3 réunis ne donneraient qu'un mécanisme plausible. Seul un essai comparatif, à paramètre unique, pourrait trancher (§71). |

Les points 1 et 2 sont souvent pris l'un pour l'autre, et le §67 aurait pu glisser : dire « le mode
rapide est faux » suppose le point 2. Ce qui est mesuré est plus étroit et suffit : les deux
implémentations **du SDK** ne donnent pas le même résultat, et l'une des deux produit exactement les
valeurs que les tampons contiennent.

### 70.1 La limite du test de dépaquetage de 0051, et ce qui a été fait

Le porteur a relevé que ce cas reproduisait la règle du dépaquetage **dans le test lui-même** :

```cpp
const u32 unpacked = field == -32768 ? kQuietNaN : 0x40400000U + static_cast<u32>(field);
CHECK(unpacked == kQuietNaN);   // le test s'interroge lui-même
```

C'est juste, et cela ne vérifiait rien du SDK. Deux corrections :

1. **La réimplémentation est retirée.** Ce cas n'assertit plus que la moitié qu'il peut réellement
   éprouver — l'empaquetage, par `PackElements` du SDK — et la limite est écrite dans le test.
2. **L'autre moitié est éprouvée là où elle vit.** Le dépaquetage est émis en ligne par le
   générateur de code : ce n'est pas une fonction que la suite peut appeler. Le correctif 0052
   fait donc **tourner le générateur** et lit le texte qu'il écrit — avec les encodages pris dans
   `thirdparty/disasm/ppc-dis.c`, et un encodage erroné ne peut pas faire passer un cas, l'émission
   attendue n'apparaissant simplement pas.

Ce qui est désormais éprouvé par exécution, et non par lecture :

- `vector_math` vaut `kFast` par défaut pour les neuf instructions.
- `vrsqrtefp` est émis en `simde_mm_div_ps(simde_mm_set1_ps(1), simde_mm_sqrt_ps(` par défaut, et en
  `ReciprocalSqrtEstimate(` en mode exact.
- `vmaddfp` en `simde_mm_add_ps(simde_mm_mul_ps(` par défaut, `vnmsubfp` et lui en
  `MultiplyAdd(` / `NegativeMultiplySubtract(` en exact.
- `vmsum3fp128` en `simde_mm_dp_ps(` avec le masque `0xEF` par défaut, et en `DotProduct3(` en exact.
- `vupkd3d128` écrit bien `0x7FC00000` et `-32768`.

Et la limite qui reste : le point 2 du tableau ci-dessus. Rien de tout cela ne mesure le matériel.

## 71. Le protocole de l'essai comparatif, préparé sans régénérer

Mandat J4-21, point D. Écrit maintenant pour que l'autorisation éventuelle porte sur quelque chose
de défini. **Aucune génération n'est faite ni préparée.**

### 71.1 Ne faire varier que ce paramètre

C'est la seule exigence qui compte, et elle est plus difficile qu'elle n'en a l'air : une
régénération réécrit **tout** le code invité, donc rien ne garantit a priori que le seul changement
soit le mode. Ce qui le garantit :

| Ce qui doit rester identique | Comment c'est tenu |
|---|---|
| le commit de `rexglue-src` | épinglé dans `flake.lock`, non touché |
| la liste des correctifs du SDK | la même, dans le même ordre, vérifiable par `nix eval` |
| le manifeste de génération | **un seul fichier change**, et seulement par l'ajout d'une table `[vector_math]` |
| l'image originale et les données du jeu | intouchées (D-007) |
| l'hôte, la sonde, le harnais, la configuration | inchangés |
| les conditions graphiques | inchangées (O-4 reste reportée) |
| la navigation | manuelle, par le porteur, dans les deux essais |

Et la vérification qui ferme la porte : **comparer les deux arbres générés fichier par fichier** et
exiger que les seules différences soient les émissions des neuf instructions. Un `diff` des deux
dossiers générés, filtré sur les lignes qui ne contiennent aucune de ces émissions, doit être vide.
Si ce `diff` montre autre chose, la régénération n'a pas été à paramètre unique et l'essai ne
compare rien.

### 71.2 Portée minimale du changement

Les trois instructions que la mesure incrimine, et elles seules :

```toml
[vector_math]
vmsum3fp128 = "exact"
vmsum4fp128 = "exact"
vrsqrtefp = "exact"
```

Changer les neuf d'un coup serait moins informatif : si les joueurs apparaissent, on ne saurait pas
lesquelles comptaient. Et le §67.6 a mesuré que `vmaddfp` et `vnmsubfp` ne retournent aucun signe
sur la forme en cause, donc rien ne les justifie ici.

### 71.3 Les mesures à comparer

Dans les deux essais, aux mêmes endroits, et avec les instruments déjà en place :

| Mesure | Instrument | Ce qu'on en attend si le mode est la cause |
|---|---|---|
| mots non numériques par région de 32 constantes | 0029–0034 | c96–c191 cesse d'être à 100,000 % |
| valeurs distinctes rencontrées | 0049 | le recensement cesse d'être exclusivement les deux NaN canoniques |
| formes de paquets contaminées | 0039, 0040 | la bande indexée par destination disparaît ou se réduit |
| concordances discriminantes de contenu | 0049, 0050 | inchangé : le transport n'est pas en cause |
| images par seconde, dessins par image | 0015, 0022 | **dégradation attendue** : le mode exact est plus lent par construction |
| validation humaine | le porteur | les joueurs sont visibles, ou non |

### 71.4 Critères de validation, décidés à l'avance

- **La cause est établie** si, le reste étant identique, la bande c96–c191 cesse d'être
  intégralement non numérique **et** le porteur voit les joueurs.
- **La cause est écartée** si la bande reste à 100 % non numérique : le mode n'est alors pas ce qui
  la remplit, et le §67 reste un défaut réel sans être la cause.
- **Rien n'est conclu** si la comparaison du §71.1 montre une différence autre que les neuf
  émissions, ou si l'essai ne tient pas son budget, ou si les compteurs de saturation ne sont pas
  nuls.
- Un résultat intermédiaire — la bande diminue sans disparaître — se lit comme **un** contributeur
  parmi d'autres, et non comme la cause.

### 71.5 Le retour en arrière

| | |
|---|---|
| Avant toute génération | un jalon est pris, portant le nom du mode et la date, ce qui fait **neuf** jalons |
| Ce que le jalon contient | le commit du dépôt, le chemin du SDK, les binaires et l'empreinte des correctifs — `tools/milestone.py` le vérifie |
| L'arbre généré actuel | conservé sous un nom horodaté, comme les six générations précédentes déjà gardées |
| Le retour | `tools/milestone.py restore --name <jalon>` ; les huit jalons existants ne sont pas touchés |

La génération actuelle n'est donc jamais perdue, et la comparaison reste possible dans les deux sens.

### 71.6 Ce que je ne fais pas

Aucune génération, aucune préparation de génération, aucune modification du manifeste. Le protocole
ci-dessus est un document. L'autorisation sera demandée **après** les résultats de l'essai de mesure
physique, comme le mandat le prévoit — et cet essai pourrait la rendre inutile, en montrant que les
tampons sources sont déjà contaminés en amont de tout calcul vectoriel.

## 72. Les quatre réserves du porteur sur les protocoles, et l'état des réserves antérieures

Mandat J4-21, point B. Les protocoles du §68 sont retenus avec ces quatre réserves, qui en
modifient les conditions de lecture.

### 72.1 Les réserves, et ce qu'elles changent

| Réserve | Ce que le §68 disait | Ce qu'il faut lire désormais |
|---|---|---|
| Une concordance discriminante de contenu **ne prouve pas** la provenance | le protocole 1 s'ouvrait sur « la correspondance est démontrée quand `matched_discriminating` est non nul » | elle est **nécessaire et non suffisante**. Deux tampons peuvent porter la même suite de mots sans que l'un alimente l'émission. Ce qu'une concordance discriminante établit est que ces mots exacts, dans cet ordre, **existent** dans ce tampon ; la provenance demande en plus que rien d'autre ne les porte, ce que l'instrument ne mesure pas |
| Une absence de concordance exige **couverture suffisante et absence de saturation** | le protocole 3 posait déjà la condition | elle est renforcée en condition d'**entrée** : si `calls != measured`, ou si l'un des compteurs de saturation est non nul, ou si `compared_before_any_claim` est comparable à `compared`, c'est le protocole 4 qui s'applique et **rien** n'est conclu sur l'émetteur |
| Une concordance sur des données **uniformes** reste non discriminante | déjà compté séparément (§64.3) | et doit être **exclue du dénombrement** qui ouvre le protocole 1. Or c'est le cas qui nous attend : des tampons entièrement remplis de NaN canonique ne donneront que des concordances uniformes |
| La stabilité du premier indice divergent **n'est pas nécessaire** | le protocole 2 en faisait sa condition de validation | une divergence instable reste une divergence. La condition devient : **la divergence existe** ; sa stabilité n'est plus qu'un indice sur sa nature. Un indice qui change d'une occurrence à l'autre désigne une donnée ; un indice stable désigne une position dans le code |

La troisième réserve est la plus lourde en pratique : combinée au §65.2, elle dit que l'essai pourra
très bien établir que les tampons sont contaminés **sans** établir qu'ils alimentent les paquets
mesurés. Ce serait un résultat, et il faudra le dire tel quel.

### 72.2 L'état des réserves antérieures sur les empreintes et les recensements

| Réserve | Où | État |
|---|---|---|
| le recensement d'avant et celui d'après doivent correspondre à leurs empreintes respectives | J4-19, contrôle 2 | **traité.** C'était un défaut réel : le recensement n'était lu qu'avant l'appel et attaché aux deux empreintes. Il y a maintenant `census_before` et `census_after`, chacun lu de ses propres mots, et le second n'est publié que si la seconde lecture est comparable à la première. Un cas le vérifie en séparant les deux suites et en contrôlant que chacune porte ses propres comptes |
| contenu contre attribution causale | J4-19, contrôle 3 | **traité.** `Known::discriminating()` par suite, et le rapport sépare les concordances qui discriminent de celles qui ne montrent qu'un accord de contenu |
| saturations des deux tables | J4-19, contrôle 4 | **traité.** Par forme et en total, pour les 64 formes et les 24 empreintes par forme |
| charges utiles consommées avant publication | J4-19, contrôle 5 | **traité.** `Compare` ouvre la forme à la demande et compte `compared_with_no_claims`, pour qu'« aucune réclamation » ne se lise pas comme « ne vient pas de cette source » |
| représentativité et couverture | J4-19, contrôle 6 | **traité.** La couverture est passée à **tous** les appels, et `calls` contre `measured` reste rapporté |
| collisions d'empreintes | J4-21, point A implicite | **traité.** Cinq quantités doivent concorder — le hachage, un second hachage sur une autre base, le compte de mots, le premier et le dernier mot. Test de rupture : en ne comparant que le hachage, quatre assertions tombent |
| coût des instruments | J4-19, contrôle 7 | **traité et mesuré.** 6,4 ms par seconde de la charge réelle, sur deux fils, 0,64 % |

## 73. L'essai du 6 décembre, et le défaut d'instrument qui l'a rendu inexploitable

Essai autorisé et exécuté le 2026-12-06, 09:19 à 09:25. Seize contrôles passés, aucun échec, 362 s
sur les 600 autorisées, 120 s de match collectées après le signalement du coup d'envoi, aucun
plantage, aucune ressource résiduelle.

### 73.1 Ce que l'essai a établi, et qui tient

Trois mesures, complètes et non saturées :

| Mesure | Résultat |
|---|---|
| Couverture de la sonde | **5 045 535 appels, 5 045 535 mesurés** — 100 % |
| Lectures hors mémoire physique | **0** |
| Lectures tronquées en fin de mémoire | **0** |
| Sources modifiées par l'appel | **0** — `sub_827399C0` ne réécrit pas sa source |
| Sources lisibles par le chemin **virtuel** | **0 sur 3 106 531** |

Ce dernier chiffre règle le §62 : **le chemin virtuel refuse la totalité des tampons sources, le
chemin physique les lit tous.** L'instrument du mandat B était le bon et sa convention était juste.

### 73.2 Le défaut, et il est de moi

```
64 shapes of 64,  320 696 shapes past the bound,  116 055 runs past the bound
8 262 170 charges utiles comparées avant que leur forme ait une réclamation
2 037 003 comparées alors que la table était pleine
0 matched,  158 670 mismatched
```

**58 des 64 emplacements contenaient zéro suite de mots.** Seules 6 formes avaient une réclamation.

La cause est ma correction du contrôle 5 de J4-19. J'avais fait en sorte que `Compare` **ouvre la
forme à la demande**, pour qu'une charge utile consommée avant publication soit comptée contre sa
forme plutôt que de disparaître dans un total global. Mais le processeur de commandes compare
10 457 843 fois contre 3 109 228 publications de la sonde : il a rempli les 64 emplacements avant
que la sonde puisse publier quoi que ce soit. `base 4100` — c64, la bande contaminée — a bien reçu
des emplacements, **vides**.

Ma correction d'un contrôle a détruit la capacité qu'un autre exigeait. Les deux mécanismes se
disputaient la même table, et la suite ne l'avait pas vu parce que chaque cas antérieur employait
une poignée d'entrées.

### 73.3 Ce qui n'est donc pas conclu

Rien sur les émetteurs. Rien sur les tampons de la bande c64–c223. Les 55 suites effectivement
publiées sont intégralement propres — 0 NaN canonique, 0 autre NaN, 0 infini, 380 finis, 676 zéros —
mais ce sont de petites formes d'environ dix-neuf mots, **pas** les formes contaminées. La troisième
réserve du §72 s'applique telle quelle.

### 73.4 La correction, et pourquoi elle ne peut pas se reproduire

Trois tables, avec des stockages et des bornes séparés :

| Table | Propriétaire | Capacité | Taille mesurée |
|---|---|---|---|
| `SourceCensusTable` | la sonde **seule** | 256 formes, 8 phases | 52 440 octets |
| `SourceClaimTable` | la sonde **seule** | 64 formes, 24 empreintes | inchangée |
| `ComparisonTable` | le processeur **seul** | 512 formes, 8 phases | 24 952 octets |

Et `Compare` **n'ouvre plus rien** : il consulte. Le comptage pour lequel il ouvrait vit dans la
table du consommateur, qui a sa propre borne.

Le recensement **accumule sur chaque lecture** au lieu de retenir la première suite, donc il ne
dépend plus ni de la conservation des empreintes ni de la réussite de la jointure. Une saturation
des empreintes coûte la jointure et **rien** au recensement : c'est l'exigence du mandat A, qu'une
saturation n'invalide que ce qui en dépend.

**La garantie est tenue par le typage, pas par la discipline.** Deux `static_assert` vérifient qu'il
n'existe aucune fonction par laquelle le consommateur pourrait allouer dans la table du producteur,
ni l'inverse. Si quelqu'un ouvrait cette porte, la suite cesserait de **construire**.

Test de rupture, dans sa forme la plus forte :

| | Résultat |
|---|---|
| Défaut réintroduit (une porte rendue au consommateur) | table du producteur remplie à 256 formes, **6 342 093 au-delà** — propriété **BROKEN** |
| En-tête réel | le même programme **ne compile pas** |

### 73.5 Les six cas à charge réelle

`tests/unit/gpu/source_census_load_test.cpp` fait tourner les volumes que l'essai a mesurés :
**10 000 000 de comparaisons contre 3 000 000 de publications**, les comparaisons arrivant avant
toute publication, 700 formes distinctes contre 512 emplacements, empreintes répétées et distinctes,
données propres et contaminées, les deux côtés sur leurs propres fils à travers le verrou réel.

Un de ces cas a trouvé une incohérence que je n'avais pas vue : les compteurs globaux n'étaient pas
complets quand la table se saturait. Les totaux globaux et par phase sont maintenant mis à jour
**d'abord et toujours**, et seule la ventilation par forme peut être incomplète — ce que
`shapes_past_the_bound` dit.

Et deux compteurs que `Compare` ne nourrissait plus ont été **supprimés** plutôt que laissés
lisibles : un compteur qu'on peut lire sans qu'il soit alimenté est pire qu'absent.

### 73.6 Les phases, et la question qu'elles tranchent

Le mandat C demande de corréler l'activité du moteur d'animation à la contamination. Les deux tables
comptent donc **par phase**, et la sonde suit un chiffre que le harnais écrit, relu à son tic d'une
seconde.

Quatre phases sont prévues, et la quatrième est celle qui décide :

| Phase | Scène | Animation |
|---|---|---|
| 1 | menu principal | aucun joueur dessiné — référence |
| 2 | match, joueur immobile | les vingt-et-un autres s'animent |
| 3 | match, en sprint | animation maximale |
| **4** | **match en pause** | **joueurs dessinés, animation arrêtée** |

Un match automatique ne donnerait pas de phase statique : **même quand le porteur reste immobile,
les vingt-et-un autres joueurs s'animent.** La pause, elle, arrête le moteur en laissant les joueurs
à l'écran. Si la contamination cesse alors, elle suit l'animation ; si elle persiste, elle ne la suit
pas. Reste à savoir si la pause du titre fige réellement les joueurs à l'écran, ce que seul le
porteur peut dire.

Et une phase sans assez de lectures ne se compare à rien : le rapport donne le nombre de lectures de
chaque phase à côté de ses comptes.

## 74. Le protocole statique contre dynamique, et la réserve qui le gouverne

Mandat J4-23. Cinq phases validées par le porteur, et une réserve qui change ce que la mesure peut
dire.

### 74.1 La réserve, et comment l'instrument la porte

> **La persistance des NaN pendant une pause ne démontre pas leur indépendance vis-à-vis de
> l'animation.**

C'est exact, et cela aurait pu me faire conclure à faux. Si rien n'est réécrit pendant la pause, des
constantes qui tiennent du NaN ne disent qu'une chose : personne ne les a écrasées. Chaque phase
sépare donc **trois** choses :

| Mesuré | Ce que cela distingue |
|---|---|
| lectures, et l'intervalle de tics hôtes couvert | les **nouvelles écritures**, et un **débit** plutôt qu'un total |
| part des lectures rendant la **même suite de mots** que la précédente lecture de leur forme | la **réutilisation** des valeurs antérieures |
| les comptes de mots non finis | ce que les mots **sont** |

La démonstration, mesurée :

```
phase 4 : 10 lectures,  9 identiques à la précédente (90 %), 90 tics
phase 5 : 10 lectures,  0 identique                  ( 0 %), 90 tics
les deux phases montrent les mêmes mots : 160 NaN canoniques chacune
```

**Lire les seuls comptes de mots rendrait ces deux phases indiscernables.** Un cas de test le fixe
sur dix mille lectures de chaque sorte : recensements identiques, 99 % contre 0 % de réutilisation.

Donc une phase 4 montrant des NaN persistants **avec** une réutilisation proche de 100 % ne
démontrera rien, et le rapport le dira ainsi.

Pour le nombre par image, la mesure donne les lectures par seconde de chaque phase ; l'instrument
d'échange (correctif 0015) donne les images par seconde des mêmes secondes. Le quotient est à faire
à la lecture : je n'ai pas joint les deux instruments, et je ne prétends pas qu'ils le sont.

### 74.2 Les cinq phases

| Phase | Scène | Ce qu'on en attend |
|---|---|---|
| 1 | menu principal | aucun joueur dessiné, référence |
| 2 | coup d'envoi avant engagement | joueurs sur le terrain, mouvement minimal |
| 3 | match CPU contre CPU, **si disponible** | animation soutenue sans intervention |
| 4 | pause, ou replay figé si la pause masque le terrain | moteur arrêté, joueurs à l'écran |
| 5 | reprise du mouvement | retour au régime de la phase 3 |

L'existence du mode CPU contre CPU vient d'une discussion de 2010 citée par le porteur — manette
laissée au centre de la sélection des camps, en Kick Off — et **reste à vérifier pendant l'essai**.
Si elle n'existe pas, la phase 3 devient « match joué par le porteur » et sera consignée comme
telle. De même, nul ne sait encore si la pause du titre conserve les joueurs et le terrain : la
phase 4 devient alors un replay figé.

### 74.3 Les trois saturations, séparément

Une ligne par table, nommée, parce qu'une saturation n'invalide que ce qui en dépend :

```
saturations, one line for each of the three tables:
  source census    N of 256 shapes, M past the bound
  source claims    N of  64 shapes, M past the bound
  comparison tally N of 512 shapes, M past the bound
```

Et le recensement des sources reste exploitable quoi qu'il arrive à la jointure : ce n'est pas une
intention, c'est tenu par le typage (§73.4).

### 74.4 Ce que l'essai ne pourra pas dire

- Qu'une corrélation entre phase et contamination soit une causalité. Une phase diffère d'une autre
  par bien plus que l'animation.
- Que la bande c64–c223 soit concernée, si les formes contaminées n'entrent toujours pas dans les
  tables — les trois compteurs de saturation en décideront.
- Quoi que ce soit, si une phase n'a pas assez de lectures propres. Le nombre de lectures de chaque
  phase est rapporté à côté de ses comptes pour cette raison.

Et la décision du porteur, consignée : **cet essai est la dernière tentative de cette approche
instrumentale.** S'il ne permet pas de progresser, l'autorisation à soumettre est celle de la
régénération comparative en mode exact du §71.

### 74.5 Une CI qui a échoué sans dire pourquoi, et ce que j'en ai fait

Le contrôle n°1 du mandat J4-19 est d'attendre la réussite de la CI du dernier commit. Deux commits,
deux conclusions :

| Commit | Contenu | CI |
|---|---|---|
| `5d68d70` | le correctif 0054 et cette section | **échec** à `nix flake check`, 33 min |
| `0ae2adf` | `5d68d70` plus la seule section D-045 de `docs/DECISIONS.md` | **succès**, 21 min |

Le second porte le code du premier à l'identique. Un échec puis un succès sur le même code signifie
que l'échec n'est pas déterministe — ce n'est pas une raison de le qualifier de passager et de
passer à autre chose.

**Je n'ai pas pu lire la cause.** Le téléchargement des journaux répond `Must have admin rights to
Repository`, l'artefact de preuves répond `Requires authentication`, et l'annotation ne dit que
« Process completed with exit code 1 ». Aucune preuve directe n'est à ma portée.

**Ce que la mesure locale donne.** `nix flake check -L` passe en entier, et le journal de ctest donne
les durées :

| Cas | Durée locale (débogage, huit cœurs au repos) | Échéance |
|---|---|---|
| `le consommateur ne peut épuiser la capacité du producteur` | **9,33 s**, le plus lent des 2 460 | 60 s |
| `le coût des tables est borné` | 0,87 s | 60 s, et un seuil interne de 30 s |

Mon premier soupçon était le seuil interne de 30 s. **Il est faible** : 34 fois la durée mesurée.
Le soupçon sérieux est l'échéance ctest de 60 s commune à tous les tests unitaires, face à un cas
qui prend 9,33 s ici — les volumes que le porteur a exigés. Sur un exécutant partagé à deux cœurs,
en build de débogage, lancé en parallèle du reste, 6,4 fois n'est pas une marge ; et l'essai qui a
échoué a duré 33 min contre 21, donc son exécutant était lent. **Cela reste une hypothèse.**

**Correctif 0055.** Les volumes ne bougent pas : ils sont l'exigence du porteur. Ce qui change :

- les cas marqués `[load]` sont découverts à part, avec **leur propre échéance** de 900 s ;
- le coût en temps est **rapporté et non plus asserté**. Un seuil d'horloge murale fait dépendre le
  verdict de la charge de la machine, et une suite qui échoue pour cette raison ne dit plus rien du
  code. Reste asserté ce qui est déterministe : la mémoire, en tableaux fixes, et les comptes.

Vérifié : 2 449 tests, 0 échec, et **chacun des six cas de charge enregistré exactement une fois** —
si l'exclusion avait manqué, ils auraient été enregistrés deux fois et le total serait de 2 455.

Deux limites consignées. Le chiffre du coût est émis par le cas mais ctest ne montre la sortie des
tests réussis qu'en mode détaillé : il est lisible en lançant le cas seul, pas dans le journal de la
CI. Et l'hôte mis en scène n'a **pas** été reconstruit : 0055 ne touche que `tests/`, donc le code
exécuté est le même qu'au commit validé par la CI, et je préfère ne pas perturber une mise en scène
dont les contrôles passent à la veille de l'essai autorisé.
