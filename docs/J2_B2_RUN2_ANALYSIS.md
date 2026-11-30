# Étape B2 — analyse du deuxième essai : cibles du constructeur, lignes E/W, postflight

> Mandat d'analyse : [ticket #32, commentaire 7278576962](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7278576962),
> poursuivi **séparément** de la PR du comparateur C2.1 (D-024), comme le demande le
> [commentaire 7278605328](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7278605328).
> - Analyse hors données privées : les sources épinglées de ReXGlue v0.11.0 et les comptes
>   filtrés que le porteur a transmis.
> - Un ajout en lecture seule à `diagnose` : les lignes E et W par famille fixe, et les
>   cibles, sites et paires distincts du constructeur.
> - Des options et un protocole prospectif **sans exécution**, à arbitrer.
> - Rien n'est appliqué :
>   - aucune génération, suppression, restauration, reprise ni fusion ;
>   - aucune correction de configuration ;
>   - aucun changement du garde, du SDK ou de NixOS ;
>   - les 718 fichiers générés et toutes les preuves sont gardés.
> - Les 662 constats ne sont **pas** des faux positifs établis, et le blocage reste.
>   R-01 reste ouvert ; PB-2 n'est pas franchi.
>
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue. Les références
> `fichier:ligne` sans dossier `tools/` désignent les sources de ReXGlue v0.11.0
> construites par le flake.

## 1. Ce que l'on sait [V, diagnostic relayé]

Sur `b2-run-20261129T194052Z`, d'après la sortie filtrée du porteur :
- **C2.1** :
  - 1 801 messages du constructeur, en six familles (`docs/J2_B2_C21_BUILDER.md` §1) ;
  - 1 706 lignes E et 217 W en tout ;
  - 29 E et 93 W ne sont rangées dans aucune famille.
- **Postflight** : 662 chemins distincts, rapport et sortie concordants :
  - où : 606 dans le cache sous `HOME`, 56 dans la configuration, sur un montage sous
    `HOME` ;
  - état : 607 disparus, 55 présents ;
  - les 55 présents : externes, appartenant à l'utilisateur ; 12 datés de la fenêtre de
    `codegen`, 43 modifiés depuis ;
  - index privé complet, 980 entrées ; aucune identité ni alias partagé.

Ce sont des comptes de **messages** et de **chemins**, pas de sites ni de cibles uniques,
ni de processus.

## 2. L'origine des cibles du constructeur [V, sources ; H, interprétation]

### 2.1 Ce que la validation vérifie

`phase_validate.cpp:111-189` parcourt chaque instruction de chaque bloc de chaque fonction.
- **Elle n'examine que les branchements `b` et `bl` relatifs** : opcode 18, sans `AA`
  (`:122`).
  - Les branchements conditionnels (`bc`, opcode 16) ne sont **jamais** examinés.
  - Ni `bclr` ni `bcctr` ne le sont.
- **Une cible `b`/`bl` est acceptée** si elle est :
  - dans la fonction appelante (blocs ou bornes) ;
  - une entrée de fonction ;
  - un import ;
  - ou **à l'intérieur de n'importe quelle fonction** (`GetFunctionContaining`, `:160`),
    même au milieu.
- **Pour une cible hors de la fonction appelante**, l'absence d'arête d'appel n'est une
  erreur que si la cible n'est dans aucune fonction (`:176-179`).

### 2.2 Ce que le constructeur exige

`ClassifyTarget` (`function_graph.cpp:1478-1500`) range une cible :
- **parmi les imports**, si c'en est un ;
- **parmi les fonctions**, si c'est la base de l'appelante (pour un appel) ou **une entrée
  de fonction** (`:1490`) ;
- **parmi les étiquettes internes**, si elle est dans **un bloc** de l'appelante
  (`ContainsAddress`, `:1494`) ;
- **sinon, `kUnknown`**.

`ContainsAddress` (`function_graph.cpp:119-139`) n'accepte une adresse hors des blocs que
pour une fonction dont la taille vient de la configuration ou de `.pdata`.

### 2.3 Ce que cela donne, famille par famille

| Famille (nombre relayé) | Mécanisme [V, sources] | Ce que cela suggère [H] |
|---|---|---|
| `unresolved conditional branch` (1 549) | `bc` vers une cible `kUnknown` (`context.cpp:392-397`) ; jamais validé | un branchement conditionnel vers une autre fonction, hors d'une entrée, ou vers un trou de l'appelante |
| `unresolved conditional branch, no call target` (1) | `bc` vers une entrée de fonction sans cible d'appel au site (`:383-388`) | une arête d'appel conditionnelle non enregistrée |
| `unresolved b` (124) | `b` hors des bornes de l'appelante, vers `kUnknown` ; puis le constructeur émet l'appel (`control_flow.cpp:60-67`) | un saut terminal vers le milieu d'une autre fonction : la validation l'accepte (§2.1), pas le constructeur |
| `unresolved function, no call target` (124) | l'appel émis après chaque `unresolved b`, sans cible d'appel au site (`context.cpp:346`) | même nombre que les 124 `b` ; le relevé (§4) compte leurs paires de valeurs communes, ce qui ne prouve ni un ordre ni une cause |
| `unresolved bl` (3) | `bl` vers `kUnknown` (`control_flow.cpp:93-97`) | un appel vers le milieu d'une fonction, ou vers un trou de l'appelante |
| `unresolved function` (0) | — | — |

- **[H] L'origine commune** : des cibles qui sont **dans** une fonction sans en être une
  **entrée**. Le découpage en fonctions de ReXGlue v0.11.0 sur ce disque diffère de celui
  que supposait la configuration du projet A, écrite pour la base `bd833a2` :
  - des fonctions à fusionner (morceaux, épilogues partagés) ;
  - ou des entrées à déclarer.

  C'est cohérent avec le premier blocage (`millicode-config`), mais **non vérifié** sans
  les données privées.
- **[V] Une conséquence** : dans le code généré, chaque message E est un `REXCPU_FATAL` à
  cet endroit, sous condition pour les branchements conditionnels. Le code compile, mais
  s'arrête s'il passe par là.
- **[I] Combien de cibles uniques**, et dans quels modules : le relevé local du §4 le dira,
  sans montrer d'adresse.

### 2.4 Pistes de résolution — aucune appliquée, toutes à arbitrer

- **R-a, mesurer d'abord** : les cibles, sites et paires distincts (§4, ajoutés ici), puis
  leur rattachement aux modules (§4.2). Cela donne l'ampleur réelle, sans rien changer.
- **R-b, localiser dans la configuration**, en lecture seule, comme le localisateur de
  `millicode-config` :
  - chaque cible est-elle dans une fonction configurée, une fonction découverte, ou aucune ?
  - est-elle déclarée comme entrée ?

  Des comptes seulement. C'est un outil à écrire, sur proposition.
- **R-c, corriger la configuration** : déclarer des entrées ou des tailles. C'est interdit
  par C-a sans nouvelle dérogation, comme M-1 (D-022), et cela demanderait un nouvel
  essai, donc un mandat.
- **R-d, du côté du SDK** :
  - étendre la validation aux `bc` ;
  - ou aligner `ClassifyTarget` sur la validation.

  C'est interdit par l'épinglage (D-011). Ce serait un signalement amont, jamais un
  correctif local sans décision.
- **R-e, comparer avec le code du projet A** (B3) : R-01 reste ouvert, la comparaison
  n'est pas autorisée.

## 3. Les autres lignes E et W [V, sources ; I, sur l'essai]

Les 29 E et 93 W ne sont rangées dans aucune famille par le diagnostic actuel.
- **Les sources donnent le catalogue complet** des messages E/W de la catégorie `codegen` :
  67 appels, rangés ici par phase.
- **Les autres catégories du SDK** (`core`, `system`, `kernel`…) écrivent aussi, pendant
  le chargement des modules.

| Phase | Familles (sources) | Niveau |
|---|---|---|
| configuration | messages `config …` et `manifest …` ; clés et entrées `[functions]` invalides ; autres tables (`config.cpp`, `manifest.cpp`) | W, E |
| enregistrement | taille de cadre SEH (`phase_register.cpp:104,793`) ; imports (`:628,657`) ; `.rdata` absent (`vtable_scanner.cpp:51`) | W, E |
| analyse | entrées configurées (`phase_validate.cpp:57-78`) ; fonction hors du code (`phase_discover.cpp:78,94`) ; fonction sans blocs, bloc sans données, instruction non décodée, fin qui déborde (`function_graph.cpp:398,590,646,671,736`) ; table de sauts manuelle vers une entrée (`function_scanner.cpp:680`) ; **accès à un bloc de registres non routé** (`function_graph.cpp:530`, E) | W, E |
| validation | rapport d'erreurs (`phase_validate.cpp:195`, `analyze.cpp:108-128`) ; `--force` (`project_recompiler.cpp:546`) | E, W |
| construction (D-024) | les six messages | W, E |
| construction, hors D-024 | **cible de table de sauts non résolue** (`builder/control_flow.cpp:159,170`, E, `REXCPU_FATAL`) ; **instruction non implémentée** (`instruction_dispatch.cpp:572`, W, `REX_UNIMPLEMENTED`) ; **branchement hors de la fonction** (`builder/control_flow.cpp:30`, W, un retour) | E, W |
| écriture | `[shim]` sans fonction ; fonction plus grande qu'un fichier ; écriture ou suppression échouée ; tampon, partition ou modèle (`codegen_writer.cpp`, `output_*.cpp`, `template_registry.cpp`) | W, E |

- **[V] Le point important** : les familles de construction hors D-024 écrivent elles aussi
  un arrêt dans le code généré. Elles ne contiennent pas ` from 0x`, si bien que
  `parse_log` ne les voit pas comme suspectes, ni avant ni après D-024 : elles ne bloquent
  pas C2.1 aujourd'hui.
- **[I] Lesquelles sont dans les 29 E et 93 W** : le relevé local le dira (§4).
- **[H] Avec un code 0**, les E les plus probables sont :
  - la table de sauts non résolue ;
  - l'accès à un bloc de registres non routé ;
  - les catégories du chargement.

  Les W les plus probables sont les entrées configurées, les tailles de cadre SEH, les
  instructions non implémentées et les branchements hors de la fonction.
- **Proposition P-3** (§6) : arbitrer, comme pour D-024, si les familles de construction
  qui écrivent un arrêt doivent compter pour C2.1.

## 4. Le relevé local agrégé (ajouté à `diagnose`, lecture seule)

### 4.1 Ce qui est ajouté

> Revue préliminaire : [PR #42, commentaire 7281023637](https://github.com/mengpo1/fifa2010wc/pull/42#issuecomment-7281023637)
> (R01 : lignes mal formées ; R02 : valeurs d'adresses ; R03 : mêmes octets).

La section `log E and W lines` de `diagnose` (`log_families_lines`) :
- **lit les octets mêmes de la mesure sous D-024** (R03) : la lecture bornée du diagnostic
  de stderr. C'est une observation faite aujourd'hui, pas l'historique de l'essai, qui n'a
  gardé aucune empreinte.
- **classe chaque ligne E et W** du journal :
  - pour la catégorie `codegen`, par la famille des sources (§3), groupée par phase ;
  - les six de D-024 passent par la reconnaissance stricte du comparateur ;
  - une forme inattendue de l'un d'eux, et une ligne proche d'eux que C2.1 refuse (revue
    7281022608 de la PR #41, R01), ont chacune leur famille ;
  - pour les autres catégories du SDK, par catégorie ; toute autre catégorie reste sans
    nom ;
  - le reste : `codegen, no family`, compté par niveau.
- **compte toutes les autres lignes** (R01) :
  - critiques, autres niveaux du journal, niveaux inconnus ;
  - lignes d'aucune forme du journal (suite d'un message sur plusieurs lignes, ligne mal
    formée).

  Une ligne d'aucune forme, un niveau inconnu, un journal vide, coupé, non UTF-8 ou trop
  grand rendent le classement **incomplet**. Il ne classe alors rien avec certitude.
- **compte des valeurs d'adresses, pas des sites ni des cibles** (R02) :
  - pour les familles strictes seulement (les six, et la table de sauts), en nombres
    entiers ;
  - les valeurs de cible, les valeurs de site et les paires de valeurs distinctes ;
  - le module d'une valeur n'est pas connu (§4.2) : deux modules peuvent partager une
    valeur, et une même valeur n'est pas forcément un même site ;
  - une forme inattendue ou une ligne proche ne donne aucune valeur ;
- **compte les paires de valeurs communes** à `unresolved b` et à `unresolved function, no
  call target`. Ce sont des valeurs communes : elles ne prouvent **ni un ordre ni une
  cause**.

Seuls des noms fixes et des nombres sont affichés : ni ligne, ni adresse, ni nom, ni valeur.

### 4.2 Le rattachement aux modules : non vérifiable par le journal seul [V]

- **L'écriture est séquentielle**, module après module (`project_recompiler.cpp:554-592`),
  sans fil parallèle dans `codegen`.
- **Le journal ne marque pas le module** au niveau `info` : le passage est écrit en `TRACE`
  seulement (`:562`). Les marques de progression sont sur stderr, sans horodatage commun
  avec le journal.
- **Deux voies, à arbitrer** :
  - **M-a, par plages d'adresses** : la plage de chaque module, tirée localement de sa table
    `kPPCFuncMappings` (fichier d'entrée généré, privé). Le rattachement n'est vérifiable
    que si les plages ne se chevauchent pas, et seuls les comptes sont affichés. C'est un
    outil à écrire ; il lit des sorties générées privées, localement ;
  - **M-b, un futur essai au niveau `trace`** : il porterait les marques de module. Cela
    change le niveau du journal (D-021) et demande un nouvel essai : prospectif seulement.

## 5. Le postflight : attribuer avec les preuves existantes ?

### 5.1 Ce que l'essai a gardé [V]

- **La sortie brute du garde** (`postflight.txt`) : les 662 chemins, comme **chaînes**.
- **Le rapport, le marqueur, l'état, les montages** avant et après.
- **Rien n'enregistre le processus auteur** d'une écriture : le garde compare des dates à
  un marqueur. Aucune preuve gardée ne permet d'attribuer un fichier à un processus.
- **Les 607 disparus** n'ont plus que leur chemin. Leur contenu, leurs dates et leur auteur
  sont perdus, et l'on ne prétend pas les reconstituer.

### 5.2 Options, toutes en lecture seule, à arbitrer

- **O-1, s'en tenir au constat** : aucune attribution n'est possible. Les 662 restent un
  blocage, sans être déclarés faux positifs.
- **O-2, les familles d'applications**, sur les **chaînes de chemins gardées**, sans
  toucher au système de fichiers :
  - le premier dossier sous `.cache` ou `.config` comparé à une **liste fixe** de familles
    connues (outils Nix, polices, caches de shaders, navigateurs, bureaux…) ;
  - un nom hors liste reste `other` ;
  - comptes par famille seulement. Elle s'applique aussi aux 607 disparus, puisque c'est
    leur chemin qui est classé.
  - **[H]** Elle peut montrer que les écritures viennent de familles sans lien avec
    `codegen`, mais **sans le prouver** : une famille n'est pas un processus.
  - **Limite CP-5** : même filtrés par une liste fixe, ces noms révèlent les logiciels
    utilisés. À arbitrer avant tout ajout.
- **O-3, la chronologie actuelle** (déjà faite) : 12 dans la fenêtre, 43 modifiés depuis.
  C'est l'état d'aujourd'hui, pas une preuve historique.

### 5.3 Un protocole prospectif — **sans exécution**

Si la preuve reste insuffisante, un nouvel essai isolé pourrait se faire selon ce
protocole, chaque point étant à arbitrer. Les contrôles et le garde sont inchangés, les
sorties existantes gardées, et rien n'est lancé sans mandat.

1. **Une fenêtre témoin, sans `codegen`** :
   - préflight (marqueur), puis attente de la durée de l'essai réel, puis postflight ;
   - ce témoin mesure le **bruit de fond** des écritures de la session dans les lieux
     surveillés ;
   - c'est le garde seul, sans génération ni lecture du jeu ; il demande quand même un
     mandat.
2. **Une session au repos** : navigateurs, éditeurs et outils de synchronisation fermés ;
   le relevé des processus actifs, en nombres, avant et après.
3. **L'essai**, dans les mêmes conditions et pour la même durée.
4. **Comparer les deux postflights** par lieu, zone et famille (O-2 si arbitrée).
   - Un nombre comparable dans le témoin et l'essai **suggère** le bruit de la session.
   - Un excès dans l'essai demande une analyse ciblée.

   **Aucun des deux ne lève à lui seul le blocage.**

Une autre piste, un utilisateur Unix dédié avec son propre `HOME`, demande `sudo` et une
modification du système : elle est hors mandat, seulement mentionnée.

## 6. Propositions distinctes, pour revue

| N° | Proposition | Ce qu'elle demande |
|---|---|---|
| P-1 | Fusionner le relevé local agrégé (§4.1) et le lancer sur le run gardé | revue, puis `diagnose` par le porteur |
| P-2 | Écrire le localisateur des cibles dans la configuration (R-b) et le rattachement par plages (M-a) | mandat ; lecture locale de la configuration et des sorties générées privées, comptes seulement |
| P-3 | Arbitrer si les familles de construction hors D-024 qui écrivent un arrêt comptent pour C2.1 | décision du porteur (comme D-024) |
| P-4 | Arbitrer O-2 (familles d'applications) au regard de CP-5 | décision du porteur |
| P-5 | Arbitrer le protocole prospectif (§5.3), en commençant par la fenêtre témoin | mandat d'exécution distinct |
| P-6 | Signaler en amont l'écart entre la validation et le constructeur (R-d) | décision ; aucun correctif local |

## 7. Procédure pour le porteur (après revue et fusion, de la PR du comparateur puis de celle-ci)

```bash
B="$(nix build --no-link --print-out-paths .#b2-codegen)/bin/fifa2010wc-b2-codegen"
```

```bash
"$B" --repo "$PWD" diagnose --run-folder b2-run-20261129T194052Z
```

- Relire la sortie (CP-5).
- Transmettre les sections `log E and W lines` et `C2.1 under D-024, measured now`.
- Ne publier ni le journal ni `postflight.txt`. Ne rien supprimer, ne rien relancer.

## 8. Limites

- **Analyse sans données** : le mécanisme vient des sources [V]. Son application à ce
  disque reste une hypothèse [H] tant que le relevé local n'est pas transmis.
- **Le catalogue E/W est celui de ReXGlue v0.11.0** : un message d'une autre version reste
  `no family`, jamais rangé ailleurs.
- **Le relevé compte des messages et des valeurs d'adresses** dans le journal gardé, sans
  empreinte historique : il décrit le journal lu aujourd'hui. Ce ne sont ni des sites ni
  des cibles, et des valeurs communes ne prouvent ni un ordre ni une cause.
- **Le rattachement aux modules n'est pas fait** : il n'est pas vérifiable par le journal
  seul (§4.2).
- **Aucune option du postflight n'attribue un fichier à un processus.**

## 9. Essais sans données du jeu [V]

`tools/test_b2_codegen.py`, `LogFamiliesTest` (4 essais, exigés par
`b2-codegen-selftest`) :
- **chaque ligne reçoit sa famille** : les six de D-024, une ligne proche d'eux, la table de
  sauts, l'instruction non implémentée, le branchement hors de la fonction, une entrée
  configurée, SEH, registres, configuration, `[shim]`, deux messages d'une version future,
  trois autres catégories (dont une inconnue) ; de bout en bout par `diagnose`, sans
  divulgation ;
- **les lignes d'aucune forme, d'un niveau inconnu, critiques, et le journal vide** :
  comptées, et le classement dit incomplet quand il l'est ;
- **les valeurs d'adresses** des seules familles strictes : une forme inattendue et une
  ligne proche n'en donnent pas ; les mêmes valeurs dans deux familles font une paire ;
- **un journal coupé et non UTF-8** est dit incomplet ; **un journal absent** est dit
  absent.

Sur le vrai `codegen`, `b2-codegen-selftest` vérifie que la section est là, complète, et ne
montre rien de privé.
