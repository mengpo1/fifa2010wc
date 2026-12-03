# Étude de faisabilité — un contrôle statique général des fonctions recompilées

Demandée par le porteur le 2026-12-03 (D-032, C). **Aucune implémentation, aucune transformation,
aucune régénération** : ce document mesure, délimite, chiffre, et présente les arbitrages.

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

## 7. Arbitrages à rendre avant toute implémentation

1. **Périmètre.** Les six propriétés, ou d'abord les deux qui ont réellement planté (conservation
   des registres non volatils et équilibre de pile) ? *Recommandation : les deux, par chaîne.*
2. **Usage.** Outil d'investigation (comme `seed_audit.py`, sans autorité) ou barrière de
   non-régression en mode différentiel ? *Recommandation : investigation d'abord ; barrière
   seulement une fois la liste courte stabilisée.*
3. **Où vit la vérité des chaînes.** Reconstruire les chaînes depuis le texte généré, ou demander
   au générateur de les **émettre** (une table « ce corps appartient à telle fonction ») ?
   La seconde voie est plus sûre et plus stable, mais c'est un correctif de codegen, donc une
   régénération — **exclue à ce stade** par le mandat.
4. **Seuil de signalement.** Avec ~15 000 candidats bruts, aucune barrière n'est possible sans le
   mode différentiel. Faut-il accepter de ne jamais traiter le stock et de ne surveiller que le
   flux ? *Recommandation : oui, explicitement, et le dire dans le rapport plutôt que de laisser
   croire à une couverture.*
5. **Faux négatifs assumés.** Appels indirects et branchements calculés resteront hors portée.
   Le contrôle doit **dire** ce qu'il ne regarde pas, à chaque passe, sous peine de rassurer à
   tort.
