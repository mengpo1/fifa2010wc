# Description de la PR nº 43 — D-025 : le jeu affiche ses menus, et ce que la mesure en dit

> Texte destiné à remplacer la description de la PR nº 43 sur GitHub. Il est versionné ici parce
> que la clé de déploiement de cette machine n'atteint pas l'API GitHub : c'est le porteur, ou
> ChatGPT, qui l'y recopie.

Exécution par Remote Control sur la machine du porteur, du 2026-11-30 au 2026-12-03.
**60 commits** sur `claude/j2-b5-host` (sommet `da05220`). **Aucune fusion sur `main`.**
PR à garder **en brouillon**.

Rapport complet : `docs/reports/J2_D025_RESULT.md` — §11 pour J3, §12 pour J4.
Registre des décisions : D-026 (G-4), D-027 (G-5), D-028 (J3-01…11), D-029 (G-6),
D-030 (J3-19…28), **D-031** (validation humaine du jalon J3), **D-032** (essai utilisateur J4,
anomalie CI, travaux à instruire).

---

## 1. Validations utilisateur

Ce que le porteur a constaté **de ses yeux**, sur son écran. Ce sont des observations humaines,
pas des mesures ; elles sont rapportées telles quelles. L'assistant n'a pas regardé l'image et ne
doit pas le faire : l'y faire entrer serait une donnée propriétaire (D-007).

| Date | Constat |
|---|---|
| 2026-12-02 | **Menu principal visible.** Premier affichage identifiable du jeu d'origine. |
| 2026-12-02 | **Commandes apparemment fonctionnelles.** |
| 2026-12-02 | Audio **déformé**. |
| 2026-12-02 | Fluidité estimée **à environ 10 images par seconde**. |
| 2026-12-02 | **Message d'erreur** d'accès au stockage pour la sauvegarde. |

Le jalon **J3 est validé** sur cette base (D-031). L'objectif devient le premier match jouable.

**L'essai utilisateur du 2026-12-03 n'est pas terminé** : six fenêtres ouvertes, les cinq
premières interrompues par le même plantage à l'étape de sauvegarde (voir §4). La navigation, la
sélection des équipes, le chargement d'un match, l'audio et la fluidité réelle **restent à
valider**.

## 2. Faits mesurés

Chiffres produits sur la machine du porteur, reproductibles, avec l'outil qui les a produits.

### Ce que le jeu fait

- L'exécutable natif démarre, charge les deux modules, exécute **5 595 constructeurs** du second,
  `DllMain` rend `TRUE`, le jeu ouvre ses archives, crée son fil de rendu et **affiche ses
  menus**.
- **Le titre produit 61 images par seconde**, temps de trame **16,4 ms** médian, **17,4 ms** au
  95ᵉ centile, tenus sur 197 secondes consécutives (correctif 0015 ; le moteur n'avait aucun
  compteur d'images).
- **60 de ces images atteignent l'écran, aucune n'est jetée** (correctif 0017 ; une trame qui
  utilise un pipeline provisoire n'est pas présentée, et le message qui le dit n'était écrit
  qu'une fois par processus).
- **28 appels de dessin par trame**, environ **1 700 par seconde**, GPU occupé **22 %** du temps.
- Trois exécutions de **420 s** après le correctif de stockage : **aucun plantage**, arrêt par le
  minuteur. Avant, le binaire mourait à 18 s, 169 s, 177 s et 383 s.

### Où le temps passait

Profil `perf` à 997 Hz : **41 % de tous les échantillons** dans un seul mutex global pris autour
de chaque lecture d'horloge invitée, parce que le chemin de lecture **accumulait un état**. Le
titre interroge sa base de temps par `KeQueryInterruptTime`, qui lit le compteur *et* la
fréquence : deux prises par appel.

Le correctif 0012 publie un instantané immuable par pointeur atomique. Le mutex quitte le
profil. **Trois essais contre trois**, même fenêtre de 80 s :

| | essai 1 | essai 2 | essai 3 | médiane |
|---|---|---|---|---|
| sans 0012 | 44,6/s | 45,9/s | 47,7/s | **45,9/s** |
| avec 0012 | 51,9/s | 51,9/s | 52,7/s | **51,9/s** |

**+13 %** sur le débit de soumission de dessins, sans recouvrement entre les deux groupes. Un
premier essai isolé avait suggéré +125 % : c'était la variance. *Un seul essai ne prouve rien.*

### Ce que la mesure a écarté

- **Le GPU n'est pas le goulot** : 22 % d'occupation.
- **La journalisation répétitive ne coûte rien de mesurable** : aucun symbole de journalisation
  dans le profil, alors que 28 560 des 28 739 lignes du journal étaient un seul message.
- **Les fichiers audio « manquants » ne manquent pas** : les sept `*.ast` et `crowdstreams.big`
  n'existent dans aucune archive de l'image ; le jeu sonde un fichier libre qui surchargerait
  l'archive, ne le trouve pas, et lit l'archive. Les codes d'erreur le confirment.
- **Le correctif 0018 n'a aucun effet sur le débit** : 11,4 s contre 11,8 s de temps CPU des fils
  de travail sur 150 s, dans le bruit. C'est une correction de justesse, pas de vitesse.

## 3. Causes racines établies, et leurs correctifs

| | Défaut | Preuve | Correctif |
|---|---|---|---|
| **Stockage** | XAM gardait une référence sur une **zone de travail détruite** : `CreateSubsystems` la crée à 384 KiB, `CreateXAM` en donne la référence à XAM, puis `InitializeProcess` lit l'en-tête du titre — 2 MiB — et la remplace. `object_table_` est averti, XAM non. | Trace d'identité des zones (naissance, remplacement, mort) + `SIGSEGV` dans l'allocateur sur l'adresse `0x31343360`, qui n'est pas un pointeur mais les octets de ce qui a repris le bloc libéré. L'allocateur est sain : 200 000 pas aléatoires, invariants tenus. | **0016** : XAM reçoit un relais vers la zone en vigueur. Test qui **plante** sans le correctif (`***Exception: SegFault` dans `checkPhase`), passe avec. |
| **Volume de sauvegarde** | `XamContentCreateEx` **réussit** mais 115 ms trop tard : `CompleteDeferred` dormait **100 ms** avant d'exécuter le travail différé, et le titre avait déjà ouvert `rmcsave:\` entre-temps. | Trace du contenu, à la milliseconde : ouverture ratée à `.215`, montage à `.330`, fermeture à `.390`. | **0020** : le délai devient le réglage `kernel.deferred_overlapped_delay_ms`, par défaut **0**. |
| **Horloge invitée** | Un lecteur détenant l'ancien ancrage et lisant l'horloge après le réancrage calculait avec l'ancien rapport : **le temps invité reculait**. | Banc de charge : seize lecteurs contre deux mille reconfigurations, trois répétitions — **37, 45 et 34 occurrences avant, 0 après**. | **0012 révisé** : compteur de génération impair avant la lecture d'horloge du rédacteur, pair après publication ; le lecteur recommence s'il bouge. |
| **Temps noyau** | `KeTimeStampBundle` n'était entretenue qu'à un tiers : le temps d'interruption et le temps système restaient **à zéro pour toute la vie du titre**, alors que le commentaire annonce les trois. | Lecture du code et deux tests. | **0018**. |
| **CI** | Le test de concurrence de 0012 affirmait sur une exécution **vide** : le rédacteur finissait ses deux cents reconfigurations en 42 à 78 µs, avant que les quatre lecteurs n'atteignent un processeur. | Banc autonome : libre sur tous les cœurs, **un tour descendu à 4 lectures** ; épinglé sur un processeur, **39 tours vides sur 40**. Protocole corrigé : **0 sur 40** dans les deux cas. | **0012 révisé** : le rédacteur attend chaque lecteur, chaque lecteur lit au moins une fois. **Aucune assertion affaiblie, aucun test désactivé.** |

Les correctifs J3 (0004 à 0011, G-4, G-5, G-6) sont décrits au §11 du rapport : chute au-delà des
bornes, branchement conditionnel vers une fonction, branchement vers sa propre base, et le
rattachement des morceaux d'une fonction coupée à leur parent, qui a débloqué l'initialisation.

## 4. Défauts résiduels

| Défaut | État |
|---|---|
| **Sauvegarde** | L'essai utilisateur est interrompu cinq fois sur cinq au même point : lecture de l'adresse invitée 0 dans `sub_83036F90 +0x78`, registres identiques. 0020 retire la fenêtre de 115 ms qui l'explique ; **que la sauvegarde aboutisse reste à constater**. |
| **Fluidité perçue** | Dix images par seconde à l'œil contre 61 produites et 60 présentées, à cadence régulière. **Les 60 images présentées ne valident pas la fluidité réelle** : il reste à distinguer présentation, renouvellement du contenu, cadence des animations et cadence de simulation. |
| **Audio déformé** | Cause inconnue. L'hypothèse des fichiers AST est écartée. Un seul registre XMA inconnu, ignoré. Demande une écoute sur le binaire corrigé. |
| **Constantes de texture** | Deux constantes, cohérentes partout sauf leurs deux bits de type, au **créneau 0** ; la texture n'est donc pas liée sur ces dessins. **Le producteur des constantes n'est pas identifié.** |
| **Coût de G-5** | **Non isolé**, consigné comme dette technique. |
| **Attente active du fil de rendu** | `sub_82724130`, 32 % des échantillons, est une attente temporisée dont le repli `db16cyc` ne produit aucun code hôte. Correction possible (traduire `db16cyc` par une pause réelle) **reportée** : elle exige une régénération du code. |
| **Correctif 0004** | Utilité démontrée, innocuité non démontrée. Sous surveillance. |
| **Amorces** | 48 retours muets classés, 18 indéterminés ; aucune transformation massive engagée. |

## 5. Hypothèses, explicitement

- La fluidité perçue serait le **rythme du contenu** : l'animation avance au rythme de la logique
  du jeu, et le fil principal passe l'essentiel de son temps en attente active. Cohérent avec le
  profil (`Job Manager` passe de 6,3 s à 12,9 s quand 0012 accélère le fil principal), **non
  démontré**.
- Les bits de type anormaux viendraient du titre lui-même : un pas qui égale la largeur, deux
  fois, n'est pas ce à quoi ressemble un registre périmé. **Non démontré** ; le producteur reste
  à trouver.
- `KeTimeStampBundle` serait lue par l'attente du fil de rendu. **Non démontré.**

## 6. Harnais, gouvernance, périmètre

- `nix flake check` : **all checks passed**. La suite du SDK tourne à chaque construction
  (2 270 tests).
- **Trois jalons restaurables** conservés dans le dossier privé (`tools/milestone.py`) :
  `j3-menu-2026-12-02` (l'état que le porteur a validé), `j4-draws-2026-12-03`,
  `j4-save-window-2026-12-03`. Chacun porte le commit, le chemin du SDK, l'empreinte de chaque
  correctif, les deux binaires octet pour octet, le code généré et la configuration privée.
  `verify` dit ce qui diffère, `restore` remet l'état en place en mettant le précédent de côté.
- **Aucune donnée propriétaire modifiée, aucune donnée privée publiée, aucun contrôle neutralisé,
  aucune génération de code depuis le 2026-12-02.** Les sauvegardes du jeu restent dans le
  dossier privé, indépendantes des données d'origine.
- Une condition d'exploitation : `guard-written-outside` voit toute écriture hors dossier privé
  pendant une étape B2, et le cache du navigateur du porteur en produit. **Une génération propre
  demande un bureau au repos.**
- Relectures contradictoires indépendantes : celle de ChatGPT a relevé l'échec CI, dont l'analyse
  a trouvé **deux** défauts — le protocole du test, et un défaut réel de 0012 que le test ne
  voyait pas.
