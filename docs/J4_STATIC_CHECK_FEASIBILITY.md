# Étude de faisabilité — un contrôle statique général des fonctions recompilées

Demandée par le porteur le 2026-12-03 (D-032, C), puis **arbitrée** le même jour : D-033 retient
C1 à C5 en A. L'outil existe désormais — `tools/chain_audit.py`, 19 tests synthétiques — et le
§8 donne ses résultats réels sur le module. **Aucune transformation, aucune régénération, aucune
modification du générateur, aucun seuil bloquant.**

## 1. Pourquoi la question se pose

Trois défauts de J3 et celui de J4 ont la même forme : un **morceau** de fonction, découpé par une
amorce de pointeur, qui ne rend pas ce que son appelant lui a confié — un registre non volatil, un
cadre de pile, ou simplement la main. Les correctifs 0007, 0008, 0010 et 0011 traitent chacun une
sous-forme ; G-4, G-5 et G-6 ont posé le cadre dans lequel ils opèrent :

- **G-4 (D-026)** a rendu la table des fonctions adressable, donc le graphe des entrées connu.
- **G-5 (D-027)** a sorti `ctr`, `xer` et `cr` des variables locales, parce qu'une chute traverse
  une frontière de fonction et que ce qu'une locale garde ne la traverse pas. C'est la preuve que
  **l'état d'un morceau n'est pas un fait local**.
- **G-6 (D-029)** a fait d'un morceau un *chunk* rattaché à son parent, donc a introduit la
  notion dont un contrôle statique a besoin : **à quelle fonction un corps appartient-il**.

Le plantage de J4 montre que la famille n'est pas close. D'où la question du porteur : peut-on la
**détecter systématiquement** plutôt que la découvrir plantage par plantage ?

## 2. Ce qui serait contrôlé, et comment

Le contrôle porterait sur le **code généré** — les commentaires d'instructions, les étiquettes
émises, les appels et les sauts en queue — comme le font déjà `tools/seed_audit.py` et
`tools/symbolize_crash.py`. Il ne lit aucune donnée du jeu et n'exige aucune régénération.

| Propriété | Décision | Ce qui la rend décidable | Ce qui ne l'est pas |
|---|---|---|---|
| **Conservation des registres non volatils** | pour chaque corps, l'ensemble des r14-r31 (et f14-f31, v14-v127, cr2-cr5) qu'il **écrit** moins ceux qu'il **sauvegarde et restaure** | les paires `std`/`ld`, `stw`/`lwz` au même déplacement, et le millicode `__savegprlr_N`/`__restgprlr_N` | un morceau dont la restauration vit dans un autre fragment : il faut suivre la chaîne de sauts en queue avant de conclure |
| **Équilibre de pile** | `stwu r1,-N(r1)` contre `addi r1,r1,N`, `mr r1,…`, `lwz r1,0(r1)` et le millicode de restauration, sur **chaque sortie** | les sorties sont émises explicitement (`return`, `REX_MUSTTAIL`) | `bctr`, `longjmp`, et les sorties par exception |
| **Accessibilité des épilogues** | depuis le graphe de blocs du corps, toute sortie d'un corps qui a alloué atteint-elle une libération ? | les étiquettes et les cibles de branchement sont dans le texte généré | un branchement calculé ; une sortie vers un autre fragment dont l'épilogue est l'épilogue commun |
| **Branchements inter-fragments** | cible d'un branchement située **dans** un autre corps enregistré, sans être un *chunk* déclaré du même parent | la table d'enregistrement donne les bornes | un saut en queue légitime vers une vraie fonction |
| **Amorces** | les six familles de `seed_audit.py` (îlot de données, vraie fonction, épilogue partagé, entrée multiple, bloc interne, indéterminé) | déjà implémenté et testé | les 18 indéterminées restantes, par construction |
| **Sauts en queue** | cible : entrée de vraie fonction, ou fragment attendant un cadre partagé ? | `REX_MUSTTAIL` est explicite | l'intention du code d'origine |

## 3. Ce qu'un détecteur naïf donnerait — mesuré

Passe unique sur un **échantillon de 60 des 339 fichiers** du module, 18 355 corps, détecteur de
première main (lecture seule, rien écrit) :

| | échantillon | extrapolé au module (×5,7) |
|---|---|---|
| corps avec prologue | 10 360 (56 %) | — |
| **écrivent un registre non volatil qu'ils ne restaurent jamais** | **2 639 (14,4 %)** | **≈ 14 900** |
| … dont avec prologue | 1 689 | ≈ 9 600 |
| **allouent un cadre sans jamais le libérer** | **432** | ≈ 2 440 |
| … dont se terminant par un saut en queue | 415 | — |
| libèrent un cadre qu'ils n'ont pas alloué | 962 | ≈ 5 500 |
| portent au moins un saut en queue | 4 374 | — |

**Conclusion la plus importante de cette étude : un détecteur naïf est inutilisable comme
barrière.** Quinze mille candidats ne se trient pas à la main, et la quasi-totalité sont des
**faux positifs structurels** : 415 des 432 corps « qui n'libèrent pas » finissent par un saut en
queue, c'est-à-dire que la libération est dans le fragment suivant — exactement ce que 0007 a
rendu correct. De même, les 962 corps « qui libèrent sans avoir alloué » sont pour l'essentiel
des épilogues de fragments.

## 4. Ce qui rendrait le contrôle utilisable

Trois mécanismes, par ordre d'effet :

1. **Analyse par chaîne, pas par corps.** Suivre les sauts en queue et les *chunks* déclarés pour
   constituer l'**unité réelle** — la fonction d'origine — puis décider la conservation et
   l'équilibre **sur cette unité**. Les trois familles de faux positifs ci-dessus s'effondrent.
   C'est la notion que G-6 a introduite ; le contrôle la consommerait au lieu de la redécouvrir.
2. **Classement par chemin exécuté.** Le critère du porteur depuis J3 : les défauts comptent
   « quand ils affectent les chemins exécutés ». Croiser les candidats avec les preuves
   dynamiques déjà produites — rapports de plantage symbolisés, journaux de sonde, traces de
   trames et de dessins — donne une liste courte et pertinente. Sans ce croisement, le rang des
   candidats n'a pas de sens.
3. **Mode différentiel.** Enregistrer une empreinte des candidats d'un état connu, puis ne
   signaler que les **nouveaux**. C'est ce qui permet d'en faire une barrière de non-régression
   sans devoir d'abord traiter quinze mille cas. Le même procédé que `milestone.py` applique aux
   binaires.

## 5. Limites irréductibles

- **Statique ≠ exécuté.** Aucun contrôle de ce genre ne dit si un chemin est pris. Il produit des
  suspects, pas des défauts.
- **Appels indirects.** Les cibles ne sont pas connues statiquement ; le contrôle ne peut rien
  affirmer sur ce que l'appelé conserve. Le module porte des milliers de sites indirects.
- **Branchements calculés** (`bctr`, tables de saut) : même limite.
- **L'intention d'origine est perdue.** Le code généré dit ce que le traducteur a produit, pas ce
  que le compilateur d'origine voulait. Un corps peut violer l'ABI sans que cela nuise, si son
  appelant réel ne tient pas à ce registre.
- **Le contrôle ne valide pas le traducteur.** Un défaut *du générateur* qui produit un code
  cohérent mais faux passerait inaperçu.

## 6. Coûts

| Poste | Estimation |
|---|---|
| Implémentation (outil + tests, dans le style de `seed_audit.py`) | 700 à 1 000 lignes de Python, 25 à 40 tests sur arbres synthétiques, aucune donnée du jeu |
| Durée d'une passe complète | la passe échantillonnée (60 fichiers, 18 355 corps) a tenu en quelques dizaines de secondes ; le module entier est de l'ordre de la minute |
| Intégration | un contrôle `nix flake check` sur les arbres synthétiques ; la passe sur le module reste manuelle, le code généré étant privé |
| Maintenance | l'outil suit le format du code généré : chaque changement de codegen peut le casser, comme pour `seed_audit.py` |

## 7. Arbitrages rendus (D-033)

1. **Périmètre** → **C1 : A**, les deux propriétés qui ont réellement planté — conservation des
   registres non volatils et équilibre de pile — **par chaîne**.
2. **Usage** → **C2 : A**, outil d'investigation d'abord, sans autorité. Toute promotion en
   barrière demandera un arbitrage distinct.
3. **Où vit la vérité des chaînes** → **C3 : A**, reconstruction depuis le code généré existant.
   Le générateur n'est pas modifié. La limite de ce choix est assumée : les chaînes sont
   **inférées**, et les cas où l'inférence ne décide pas sont rangés comme tels, non devinés.
4. **Seuil de signalement** → **C4 : A**, conserver le stock, prioriser les chemins exécutés,
   surveiller les nouvelles anomalies. Le mode différentiel est **informatif** et ne bloque rien.
5. **Faux négatifs assumés** → **C5 : A**, accepter et **documenter explicitement** les chemins
   non analysables. L'outil les compte et les nomme à chaque passe : voir §8.

## 8. Ce que l'outil donne réellement (D-033, C1 à C5)

`tools/chain_audit.py`, une passe sur le module `fifadllzf`, en lecture seule. Les résultats
détaillés restent dans le dossier privé ; les nombres ci-dessous sont des métadonnées.

### 8.1 Couverture de la passe

| | |
|---|---|
| amorces enregistrées | 103 964 |
| corps générés | 103 679 |
| **chaînes reconstituées** | **89 673** |
| liens : continuations **démontrées** | 13 069 |
| liens : **vrais sauts en queue** vers une autre fonction | 9 104 |
| liens : **rattachements ambigus** | 2 234 |
| liens : aucune continuation | 79 272 |
| chaînes **cycliques** | 56 |
| chaînes propres (aucun corps suspect) | 63 425 |

### 8.2 Classification des candidats

| Catégorie | Nombre |
|---|---|
| 1. **candidats bruts** (ce qu'un détecteur corps par corps signalerait) | **26 012** |
| 2. **violations démontrées dans le modèle analysé** | **102** |
| 3. **faux positifs démontrés** | **1 389** |
| 4. **chemins indéterminés** | **24 521** |
| 5. **chemins non analysables** | **0** |

**C'est le résultat de l'étude** : l'analyse par chaîne ramène 26 012 candidats bruts à **102
violations démontrées** — une liste traitable — et refuse de se prononcer sur 24 521 chemins
qu'elle nomme au lieu de les ranger du bon côté. Les 1 389 faux positifs démontrés le sont parce
qu'une continuation **démontrée** rétablit la restauration ou l'équilibre ; aucun saut en queue
n'est compté comme une continuation sans preuve, et les 2 234 rattachements ambigus tombent en
catégorie 4, pas en 3.

Cela corrige aussi l'estimation du §3, qui extrapolait ~14 900 candidats « registres » depuis un
échantillon de 60 fichiers. Le chiffre réel, par chaîne et sur la totalité du module, est d'un
autre ordre : l'extrapolation d'un détecteur naïf ne prédit pas le résultat d'un détecteur par
chaîne, et le §3 doit être lu comme ce qu'il était — la mesure de ce qu'il **fallait éviter**.

### 8.3 Ce que la passe dit du plantage de J4

Sans que cela ait été cherché pour lui :

- **`sub_82FFA5E0`** — la fonction coupée en deux, soupçonnée au §13.4 — est classée **faux
  positif démontré** : sa chaîne de deux corps restaure ses registres et équilibre son cadre.
  **L'outil ne l'incrimine pas.**
- `sub_83038050`, `sub_83035C50`, `sub_83036F90` et `sub_82F01328` ne sont **même pas candidats** :
  aucun de leurs corps ne paraît suspect, ni seul ni en chaîne.

Dans ce modèle, donc, **aucune des fonctions du chemin de plantage reconstruit statiquement ne
perd de registre**. Trois lectures restent ouvertes, et la sonde privée est ce qui les séparera :
un appelé **transitif** hors de ce chemin ; un **appel indirect**, hors de portée du modèle ; ou
un chemin exécuté **différent** de celui reconstruit.

### 8.4 Limites de cette passe, explicitement

- **Les 24 521 indéterminés** ne sont pas « probablement sains » : ils portent un rattachement
  ambigu, un cycle, ou une sortie que le modèle ne suit pas (`bctr`, appel par registre).
- **Le croisement avec les chemins exécutés est faible aujourd'hui** : les seules preuves
  dynamiques disponibles sont des rapports de plantage, qui ne nomment qu'une poignée d'adresses
  invitées. Aucune des 102 violations n'est marquée « exécutée » avec ces sources. Les journaux
  de sonde, quand ils existeront, changeront cela — et c'est la seule façon de rendre la
  priorisation de C4 effective.
- **Le modèle ne valide pas le générateur** : un code cohérent mais faux passe.
- **Une violation « démontrée » l'est dans le modèle analysé**, pas dans l'exécution : elle dit
  qu'aucune sortie suivie ne restaure, pas que le chemin est pris.

## 9. Le modèle par chemins (D-035, réserves S1 à S4) — ce qu'il a produit, et pourquoi il n'est pas prêt

Le porteur a retenu l'option B : énumérer la famille avant de corriger. Le travail a commencé par
le modèle, puisque c'est lui que les réserves visent. Il a produit trois résultats, dont **deux
défauts réels de l'outil** et une limite structurelle.

### 9.1 Deux défauts du modèle, trouvés et corrigés

**Défaut 1 — les sauts en queue imbriqués étaient invisibles.** Les motifs étaient ancrés sur une
indentation d'un seul niveau (`^\t`). Un `REX_MUSTTAIL` émis **dans un bloc** — donc indenté
davantage — n'était pas vu. Conséquence : des chaînes étaient coupées court et des continuations
comptées comme absentes. C'est la réserve **S4** dans son sens le plus littéral : toutes les
sorties doivent être examinées, et certaines ne l'étaient pas du tout.

**Défaut 2 — les boucles n'avaient aucune sortie.** Le motif de branchement inconditionnel était
`^(?:b|ba)[a-z+-]* 0x…`, qui reconnaît aussi `bdnz`, `bne`, `beq` — et même `bl`. Tout
branchement conditionnel était donc traité comme inconditionnel, **sans chemin de continuation**,
de sorte qu'une boucle ne pouvait jamais se terminer et qu'aucun chemin n'atteignait d'épilogue.
Sur la chaîne de G-8, dont la réponse est connue, le moteur rapportait **zéro chemin**. La
reconnaissance passe maintenant par le mnémonique, et ce qu'elle ne reconnaît pas est **dit**.

**Effet mesuré de ces deux corrections** sur le module :

| | avant | après |
|---|---|---|
| chaînes | 89 673 | **89 509** |
| continuations démontrées | 13 069 | 13 093 |
| **rattachements ambigus** | 2 234 | **3 018** |
| **chaînes cycliques** | 56 | **828** |
| candidats bruts | 26 012 | 26 325 |
| violations démontrées | 102 | **102** |
| faux positifs démontrés | 1 389 | 1 343 |
| indéterminés | 24 521 | 24 880 |

**Les chiffres publiés au §8 étaient donc faussés** : environ 780 continuations échappaient au
modèle et 772 cycles n'étaient pas vus. Le nombre de violations démontrées, lui, ne bouge pas.
Toute lecture du §8 doit être remplacée par ce tableau.

### 9.2 La limite structurelle, et pourquoi l'énumération n'est pas prête

Le moteur par chemins posait les instructions d'une chaîne dans **un espace d'adresses plat**.
C'est faux : le générateur **duplique les blocs partagés** dans chaque corps qui peut les
atteindre. Sur la chaîne de G-8, 55 instructions occupent **50 adresses distinctes** — cinq
adresses (`0x833ad57c`–`0x833ad58c`, le bloc d'épilogue) existent **dans deux corps à la fois**.
Un dictionnaire indexé par adresse en perd une copie, et le flot interne d'un corps est confondu
avec celui d'un autre.

Le modèle juste est donc **un graphe par corps**, relié par les sauts en queue, avec des adresses
**portées par le corps** et non globales. C'est une refonte du moteur, pas un ajustement.

**Conséquence, et elle est honnête** : l'énumération de la famille n'est pas prête, et la rendre
sûre dépasse le temps que l'objectif prioritaire — le premier match jouable — peut lui consacrer
maintenant. C'est exactement le cas que le porteur avait prévu en autorisant le repli.

### 9.3 Ce que S1 à S4 valent à cette heure

| Réserve | État |
|---|---|
| **S1** — chaque chemin de sortie considéré | **partiellement** : le moteur par chemins le fait, mais il n'est pas sûr (§9.2). Le modèle par ensembles, lui, ne le fait pas. |
| **S2** — suivre le déplacement de pile, pas la présence d'une libération | **écrit** (déplacement suivi instruction par instruction), **non validé** faute d'un moteur sûr |
| **S3** — définir ce qui fait un verdict démontré | **défini** : une sortie suivie jusqu'au bout, un déplacement nul, et chaque registre sauvegardé restauré **depuis son emplacement**. Non encore appliqué au module. |
| **S4** — toutes les destinations de sortie | **corrigé en partie** : les sauts en queue imbriqués sont désormais vus (défaut 1), et les branchements conditionnels gardent leur chute (défaut 2) |
| S5, S6 | ouvertes |
