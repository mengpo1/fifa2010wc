# Étude comparative des projets de recompilation existants

Mandat J4-24, 2026-12-06. Sept référentiels clonés dans un espace distinct
(`~/Dev/external-recomp`), commits épinglés dans `PINS.txt`. **Aucun script ni binaire externe n'a
été exécuté.** Chaque constat indique s'il est **lu**, **mesuré** ou **inféré**.

> Cette étude a conduit le porteur à réorienter le projet (voir le nouveau dépôt et son
> `docs/FEASIBILITY.md`). Elle est conservée ici comme référentiel technique.

## 1. Les commits épinglés

| Projet | Commit | Date | Licence |
|---|---|---|---|
| `CalinGraphics/fifa-world-cup-2010-recompiled` | `498d18ae` | 2026-10-26 | BSD 3-Clause |
| `RamiChaaben8/Fifa_World_Cup_2010_PC_Port` | `7ca2bea8` | 2026-11-04 | MIT |
| `Chrs2324/FIFA10Recomp` | `e90adb06` | 2026-11-29 | aucune à la racine |
| `ChunchunQ/fifa09-recomp` | `4dba1063` | 2026-10-23 | MIT |
| `shaneomac1337/Top-Spin-4-Recomp` | `85ff236b` | 2026-11-07 | aucune à la racine |
| `rexglue/rexglue-sdk` | `0834472e` (v0.13.1) | 2026-12-05 | BSD 3-Clause |
| `gymzatan/smt-nine-recomp` | `79c1439d` | 2026-11-17 | — |

Deux projets ne publient **aucune licence** à leur racine. Leurs correctifs ne sont donc pas
réutilisables en l'état : ils sont lus comme documentation, jamais copiés.

## 2. Priorité absolue — les joueurs invisibles

### 2.1 Le résultat qui compte : le même jeu tourne ailleurs

Le projet CalinGraphics joue des matchs à 60 i/s (**lu** : `README.md`), avec **huit** correctifs du
SDK dont **aucun** ne touche le calcul vectoriel ni les constantes GPU, et **treize** amorces de
début de fonction.

Cela ne laisse que quatre différences possibles avec nous : la version du SDK, le moteur de rendu
(Direct3D 12 contre Vulkan), la configuration d'analyse, et le disque. Les quatre sont examinées
ci-dessous, et **trois** donnent un résultat.

### 2.2 `vector_math = fast` n'est pas une régression — résultat négatif

**Mesuré.** Le SDK épinglé par le projet qui fonctionne est `bd833a2` (2026-10-01), antérieur de 334
commits à notre `v0.11.0`. À cette révision, **l'option `vector_math` n'existe pas** : il n'y a
qu'une implémentation.

Comparaison instruction par instruction entre cette implémentation unique et notre chemin `kFast` :

| Instruction | v0.10.1, implémentation unique | notre `kFast` |
|---|---|---|
| `vmaddfp` | `add_ps(mul_ps(…), …)` | **identique** |
| `vnmsubfp` | `xor_ps(sub_ps(mul_ps(…), …), 0x80000000)` | **identique** |
| `vmsum3fp128` | `dp_ps(…, 0xEF)` | **identique** |
| `vmsum4fp128` | `dp_ps(…, 0xFF)` | **identique** |
| `vrefp` | `div_ps(set1(1), …)` | **identique** |
| `vrsqrtefp` | `div_ps(set1(1), sqrt_ps(…))` | **identique** |
| `vexptefp` | le même polynôme, les mêmes six coefficients | **identique** |
| `fres` | `f64(f32(1.0 / x))` | **identique** |
| `frsqrte` | `f64(f32(1.0 / sqrt(x)))` | **identique** |

**Les neuf chemins rapides reproduisent caractère pour caractère ce que le portage qui fonctionne
exécute.** La divergence synthétique du §67 entre `fast` et `exact` reste réelle, mais le mode
rapide ne peut pas être à lui seul la cause de l'absence des joueurs : un portage du même jeu
l'exécute et dessine ses joueurs.

Cela réduit la priorité de l'essai comparatif du §71. Il n'est pas invalidé — il mesurerait toujours
une différence réelle — mais il n'est plus la piste la plus probable.

### 2.3 Un défaut Vulkan dans le translateur SPIR-V — la piste la plus forte

**Lu**, dans deux sources indépendantes.

Top Spin 4, qui expédie un moteur Vulkan, décrit son correctif `0032-spirv-fetch-exp-adjust-word` :

> Le translateur SPIR-V lisait l'ajustement d'exposant d'une lecture de texture dans le mot 4 de la
> constante de lecture (où les bits 12:21 sont le biais de LOD) au lieu du mot 3, donc chaque
> lecture était mise à l'échelle par 2^(bits de biais de LOD) : **le joueur du terrain
> d'entraînement était rendu en noir et les lignes du court disparaissaient.** Le translateur DXBC
> lisait déjà le mot 3.

Et en amont, ReXGlue a corrigé exactement cela : `71275d3`, *fix(gpu): use fetch_constant_word_3 for
the exponent bias*, 2026-10-15, qui clôt l'issue #542.

| | |
|---|---|
| Présent dans `bd833a2` (le SDK du portage qui fonctionne) | **oui** (`fetch_constant_word_4_signed`, **lu**) |
| Présent dans notre `v0.11.0` | **non** : nous avons le correctif (**lu**) |
| Visible en Direct3D 12 | **non** : le translateur DXBC lisait déjà le bon mot |

Donc : notre SDK porte déjà ce correctif, et ce n'est pas notre cause. Mais c'est la démonstration
que **le chemin Vulkan de ce SDK est nettement moins éprouvé que le chemin Direct3D**, et que les
défauts qu'il porte produisent précisément notre classe de symptôme. C'est un argument pour chercher
les autres correctifs Vulkan plutôt que du côté du calcul vectoriel.

Quatre candidats relevés entre `bd833a2` et `v0.11.0`, sujets **lus**, contenu **non lu** :
`cf75b89` (plage de mémoire partagée quand une lecture de sommets se désynchronise), `8f83821`
(constantes système de tessellation Vulkan), `11539bc` (cibles de rendu des tracés dont le test de
profondeur ne passe jamais), `0d5178c` (`SV_SampleIndex` pour les nuanceurs de pixels memexport).

### 2.4 Les deux réglages GPU que le jeu exige, et que nous n'avons jamais posés

**Mesuré.** Le portage qui fonctionne documente deux réglages comme *« les réglages dont le jeu a
besoin »*, et son application les pose elle-même (`pc/src/fifawc10_app.h`) :

| Réglage | Sa justification, dans ses mots | Notre configuration |
|---|---|---|
| `execute_unclipped_draw_vs_on_cpu = true` | les rectangles plein écran sont tracés sans découpage ; le moteur devine leur taille au ciseau, ce qui *« peut réclamer toute la mémoire des cibles de rendu et effacer ce que le jeu avait dessiné : l'écran est devenu noir pendant des secondes »* | **absent** ; défaut `false` |
| `gpu_allow_invalid_fetch_constants = true` | *« Beaucoup de ses textures sont liées par des constantes de lecture de type « invalide » (type 0), que la console échantillonne comme n'importe quelle texture. Sans cela elles sortent noires »* | **absent** ; défaut `false` |

Les deux existent dans notre `v0.11.0`, renommés `xenos.allow_invalid_fetch_constants` et
`xenos.execute_unclipped_draw_vs_on_cpu`, et sont honorés **sur le chemin Vulkan** (**lu** :
`src/gpu/xenos/vulkan/command_processor.cpp`, `src/gpu/xenos/pipeline/texture/cache.cpp`). Notre
configuration hôte compte quatre clés et aucune des deux.

*Correction d'un pas en arrière de cette étude : j'ai d'abord cherché les noms plats et conclu à
tort qu'ils n'existaient pas dans notre SDK. Ils existent, renommés.*

**Ce que cela vaut** : un réglage absent dont le projet de référence dit « sans cela elles sortent
noires » est une explication candidate directe, à coût nul et sans régénération. Ce n'est pas une
démonstration : nous n'avons pas mesuré que ce jeu lie ses textures ainsi **dans notre image**.

### 2.5 La configuration d'analyse, et les fonctions déchiquetées

**Mesuré.** C'est le constat structurel le plus lourd de l'étude.

| | Projet de référence | Nous |
|---|---|---|
| `config/default_pointers.toml` | 663 lignes | **octet pour octet identiques** |
| `config/fifadllzf_pointers.toml` | 17 027 lignes | 1 ligne de différence |
| `config/fifadllzf.toml` | 27 lignes, 13 amorces | **octet pour octet identiques** |
| amorces supplémentaires | **aucune** | **5 373** (`config/autofix/fifadllzf.toml`) |
| `ctr_as_local` / `xer_as_local` / `cr_as_local` | `true` | `false` (G-5, D-027) |

Sur nos 5 373 amorces : **1 045 sont à 4 octets de leur voisine**, 41 % des écarts sont de 16 octets
ou moins, et il y a 533 suites d'amorces espacées de 8 octets ou moins. Une fonction PowerPC réelle
ne fait pas quatre octets.

Dans le code généré du module de jeu : **103 442 fonctions**, dont **13 074 de deux instructions ou
moins**, et **1 146 qui sont une seule instruction se terminant par un appel terminal à l'adresse
située quatre octets plus loin** — la signature d'un corps de fonction coupé à un point arbitraire.

Le mécanisme est documenté dans notre propre outil : `b2_autofix.py` sème un début de fonction à
**chaque cible de branchement que ReXGlue refuse**, et son aide admet le mode de défaillance —
*« quand une amorce se révèle couper une fonction du jeu : le code généré boucle alors entre les
moitiés au lieu d'exécuter la boucle que la fonction porte »*. C'est aussi la raison de G-5 : si
rien ne reste dans un local, c'est parce que les corps sont coupés.

**La cause amont est le disque.** Nos empreintes XEX diffèrent de celles du projet de référence :

| | `default.xex` | `fifadllzf.xex` |
|---|---|---|
| Attendu par le projet de référence | `D0DF5465…337D` | `462676F9…905D` |
| Nous (**mesuré**) | `DCE08CE3…E287` | `788474D3…6485` |

Le remplissage de secteur ne l'explique pas (**mesuré** : le retrait des octets nuls de queue change
l'empreinte sans la faire correspondre). Et notre propre audit l'avait déjà tranché le 2026-11-22 :
*« empreintes différentes : la configuration du projet A ne peut pas être supposée valable »*
(`docs/audit/ISO_REQUIREMENTS.md` §3). Elle a été employée quand même, et les 5 373 amorces sont la
conséquence mesurable de ce choix.

**Ce que ce constat ne démontre pas** : qu'un corps coupé produise les NaN mesurés dans les
constantes GPU. Avec les locaux désactivés, tout l'état de registre vit dans le contexte, donc une
coupure est en grande partie neutre pour les GPR, FPR et VR. Les points dangereux restent les
boucles coupées, l'appariement du millicode `__savegprlr`/`__restgprlr`, et les registres vectoriels
v14–v31 à travers un appel à registres partagés (le correctif amont `e8f302d` traite ce dernier
point). C'est une anomalie structurelle grave et une piste forte, **pas une causalité établie**.

## 3. Autres anomalies connues

### 3.1 Le défaut de traduction des arguments de 64 bits — absent chez nous

**Mesuré.** Le projet RamiChaaben8 a établi par trois routes indépendantes (désassemblage invité,
source du marshaller, journal d'exécution) que son XUID était tronqué **par son propre
marshaller** : `GetIntegerArgumentValue` renvoyait `ctx.r3.u32`, donc tout argument entier de 64
bits d'un export perdait ses 32 bits hauts, ce qui ne se voit que sur une valeur qui les dépasse —
exactement le XUID. Le jeu enregistrait une sauvegarde neuve à chaque démarrage faute de voir les
précédentes.

Dans notre `v0.11.0`, `ArgTranslator::GetIntegerArgumentValue<Bytes>` est **gabarité sur la taille
de l'argument** et renvoie `.u64` quand `Bytes == sizeof(u64)` (`include/rex/ppc/call.h`), et le
comportement est **épinglé par un test** : *« A 64-bit argument reads its whole register and stack
slot »*, avec `0x0123456789ABCDEF`. **Le défaut n'existe pas chez nous.** Catégorie 4.

Le projet CalinGraphics, sur un SDK plus ancien, porte le même problème par l'autre bout : son
correctif `0008` fait que l'énumérateur agrégé liste aussi les sauvegardes de l'utilisateur connecté
quand le XUID demandé est *« coupé à ses 32 bits bas (ce jeu le fait) »*. C'est la même racine, vue
depuis le symptôme.

### 3.2 Correspondances rapides sur le reste du mandat C

| Sujet | Ce que les projets externes apportent | Chez nous |
|---|---|---|
| Sauvegardes et stockage | §3.1 ; plus le `RegisterSymbolicLink("fifadllzf.xex", "game:\\fifadllzf.xex")` au démarrage, là où nous passons par un `guest_path` de manifeste (**lu**) | marshaller sain ; la piste du lien symbolique reste à comparer |
| Profils et XUID | §3.1 | sain |
| Audio saccadé | rien de directement transposable ; Top Spin 4 traite le drain XMA (`0010`, `0011`) et le cadencement de présentation (`0004`, `0013`, `0045`) | non étudié ici |
| Cinématiques | Top Spin 4 : cadence des plans de coupe à 30 i/s et tenue des présentations répétées (`0045`) | non étudié ici |
| Clignotements | aucun correspondant trouvé pour des tribunes | notre anomalie C reste ouverte |
| Performances | `ctr/xer/cr_as_local = true` chez le projet de référence, `false` chez nous par nécessité (§2.5) | lié au §2.5 |
| Nuanceurs et textures | §2.3, §2.4 ; et chez Top Spin 4 : registres au-delà de r31, lecture de sommets sans élément déclaré, memexport | §2.3 et §2.4 sont les deux à retenir |

### 3.3 Les correctifs graphiques et vectoriels de Top Spin 4, examinés

Douze correctifs d'un **autre** translateur de nuanceurs (XenosRecomp, fork re:Blue), donc non
transposables directement — notre chemin passe par le translateur SPIR-V de ReXGlue. Lus pour leurs
classes de défaut :

| Correctif | Symptôme rapporté | Classe |
|---|---|---|
| `0003-dec3n-normals` | normales en `k_2_10_10_10` signé normalisé arrivant **comme bits bruts lus en flottant**, normale quasi nulle, *« le match a perdu tout le soleil »* | bits interprétés en flottant |
| `0004-blend-weight-halves` | **poids de skinning** USHORT4N dont les demi-mots étaient inversés après l'échange 32 bits : *« la mauvaise articulation dominait et les ramasseurs de balles, l'arbitre et le joueur ordinateur étaient dessinés tordus »* | **skinning** |
| `0010-registers-past-r31` | r32 et au-delà non déclarés, nuanceurs refusés | tracés manquants |
| `0011-vfetch-without-element` | lecture de sommets sans élément déclaré, lue à travers l'itérateur de fin : entrée non déclarée ou **plantage aléatoire** | lecture hors domaine |
| `0012-memexport-discard` | chaîne lue à travers l'itérateur de fin, **plantage aléatoire** du convertisseur | lecture hors domaine |
| `0005`–`0009` | test alpha, alpha vers masque, décalages de texels à l'échelle | fidélité, pas absence |

`0004` est la seule occurrence, dans tout le corpus lu, d'un **défaut de skinning** avec un symptôme
proche du nôtre — et son symptôme est « tordu », pas « absent ». À vérifier expérimentalement si la
piste du §2.5 et celle du §2.4 ne suffisent pas.

## 4. Classement en quatre catégories

### Catégorie 1 — Directement applicables

| | Quoi | Source | Coût | Preuve attendue |
|---|---|---|---|---|
| C1-a | Poser `xenos.allow_invalid_fetch_constants = true` et `xenos.execute_unclipped_draw_vs_on_cpu = true` dans notre configuration hôte | CalinGraphics `BUILDING.md`, `pc/src/fifawc10_app.h` (BSD 3-Clause, réutilisation autorisée avec notice) | **une ligne chacune**, aucune régénération, aucun correctif | les avertissements de constantes de lecture invalides cessent ; l'écran noir prolongé cesse |

C'est le seul élément de cette catégorie, et c'est aussi le moins coûteux de toute l'étude.

### Catégorie 2 — Nécessitant une adaptation

| | Quoi | Source | Adaptation | Risque |
|---|---|---|---|---|
| C2-a | Le lien symbolique `fifadllzf.xex` → `game:\fifadllzf.xex` posé au démarrage | CalinGraphics `fifawc10_app.h` | à comparer à notre `guest_path` de manifeste ; l'un ou l'autre, pas les deux | faible |
| C2-b | Les quatre correctifs Vulkan amont relevés au §2.3 | ReXGlue amont | déjà dans notre v0.11.0 — **à vérifier un par un**, contenu non lu | aucun : vérification, pas application |
| C2-c | L'appariement des demi-mots de poids de skinning | Top Spin 4 `xenosrecomp/0004` | translateur différent ; à chercher comme **classe** dans le translateur SPIR-V de ReXGlue | moyen ; projet sans licence publiée, donc à ne pas copier |

### Catégorie 3 — Pistes à vérifier expérimentalement

| | Piste | Comment la trancher |
|---|---|---|
| C3-a | **Les 5 373 amorces découpent une fonction du chemin d'animation** (§2.5) | mesurer la distance entre notre image et celle du projet de référence ; puis soit obtenir le disque exact, soit revalider la configuration avec les outils du projet de référence |
| C3-b | Le type de lien des textures de ce jeu dans **notre** image | poser C1-a et compter les constantes de lecture invalides rencontrées |
| C3-c | Les demi-mots de poids de skinning dans le translateur SPIR-V de ReXGlue | lecture statique du chemin `USHORT4N` / `k_16_16_16_16` |
| C3-d | L'essai comparatif `fast` contre `exact` du §71 | **priorité abaissée** par le §2.2 ; toujours valide, plus la piste la plus probable |

### Catégorie 4 — Non pertinentes ou déjà présentes

| | Quoi | Pourquoi |
|---|---|---|
| C4-a | Le défaut de troncature des arguments de 64 bits | **absent** de notre v0.11.0 et épinglé par un test (§3.1) |
| C4-b | Le correctif SPIR-V de l'ajustement d'exposant | **déjà présent** dans notre v0.11.0 (`71275d3`) |
| C4-c | `0001-build-usbcam-exports` de CalinGraphics | **absorbé en amont** : `xboxkrnl_usbcam.cpp` existe dans v0.11.0 |
| C4-d | `0003-function-table-base` de CalinGraphics | c'est **notre correctif 0001**, déjà porté sur v0.11.0 |
| C4-e | Tout correctif de `FIFA10Recomp` et de `Top-Spin-4-Recomp` | **aucune licence publiée à la racine** : lus comme documentation, jamais copiés |
| C4-f | `ctr/xer/cr_as_local = true` | inapplicable tant que les corps de fonction sont coupés (G-5, D-027) |

## 5. Lots de travail proposés, par impact sur le premier match jouable

| | Lot | Impact | Coût | Dépend de |
|---|---|---|---|---|
| L1 | Poser les deux réglages GPU (C1-a) et relancer un essai | **élevé**, direct sur le symptôme | minutes | rien |
| L2 | Mesurer la distance entre notre image et celle du projet de référence (C3-a) | **élevé** : décide de tout l'aval | 1–2 jours | rien |
| L3 | Selon L2 : obtenir le disque exact, ou revalider la configuration avec les outils du projet de référence | **le plus élevé** | d'un disque à quelques semaines | L2 |
| L4 | Vérifier un par un les quatre correctifs Vulkan amont (C2-b) | moyen | heures | rien |
| L5 | Chercher la classe « demi-mots de poids de skinning » dans le translateur SPIR-V (C3-c) | moyen | 1 jour | rien |
| L6 | L'essai comparatif `exact` du §71 | **abaissé** par le §2.2 | une régénération | autorisation |

L1 et L2 sont à faire d'abord parce qu'ils ne coûtent presque rien et qu'ils peuvent rendre tout le
reste inutile.

## 6. Ce que l'étude n'établit pas

- Qu'aucun des réglages, correctifs ou classes de défaut relevés soit **la** cause de l'absence des
  joueurs. Aucun n'a été essayé.
- Que les corps de fonction coupés produisent les NaN mesurés. Le raisonnement du §2.5 explique
  pourquoi la coupure est en grande partie neutre pour l'état de registre.
- Que notre image et celle du projet de référence diffèrent dans leur **code**. Les empreintes
  diffèrent ; la distance entre les deux images n'est pas mesurée (c'est L2).
- Quoi que ce soit sur le clignotement des tribunes, l'audio saccadé ou l'écran noir d'avant coup
  d'envoi : rien de transposable n'a été trouvé.

## 7. Provenance et licences

| Projet | Licence | Réutilisation |
|---|---|---|
| CalinGraphics | BSD 3-Clause | autorisée **avec notice** (D-0xx, `DECISIONS.md`) |
| RamiChaaben8 | MIT | autorisée avec notice ; rien n'en est repris, le défaut qu'il décrit est absent chez nous |
| ChunchunQ | MIT | autorisée avec notice ; non étudié en détail |
| rexglue-sdk | BSD 3-Clause | déjà notre dépendance |
| Chrs2324, shaneomac1337 | **aucune à la racine** | **lecture seule**, aucun emprunt |
| gymzatan | — | non étudié |
