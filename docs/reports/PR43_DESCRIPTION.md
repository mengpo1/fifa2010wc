# Description de la PR nº 43 — D-025 : le jeu affiche ses menus, et ce que la mesure en dit

> Texte destiné à remplacer la description de la PR nº 43 sur GitHub. Il est versionné ici parce
> que la clé de déploiement de cette machine n'atteint pas l'API GitHub : c'est le porteur, ou
> ChatGPT, qui l'y recopie — après vérification.

Exécution par Remote Control sur la machine du porteur, du 2026-11-30 au 2026-12-03.
**63 commits** sur `claude/j2-b5-host` au dernier commit de contenu, **`f711eac`** ; cette
description est le commit suivant, et les essais en cours ajoutent des journaux dans le dossier
privé sans rien ajouter au dépôt. **Aucune fusion sur `main`.** PR à garder **en brouillon**.

Rapport complet : `docs/reports/J2_D025_RESULT.md` — §11 (J3), §12 (J4), §13 (le stockage appel
par appel), §14 (les quatre réserves de relecture).
Registre : D-026 (G-4), D-027 (G-5), D-028, D-029 (G-6), D-030, **D-031** (validation humaine du
jalon J3), **D-032** (essai utilisateur, anomalie CI, réserves R1–R4).

---

## 1. Validations utilisateur

Observations **humaines**, rapportées telles quelles. L'assistant n'a pas regardé l'image et ne
doit pas le faire : l'y faire entrer serait une donnée propriétaire (D-007).

| Date | Constat |
|---|---|
| 2026-12-02 | **Menu principal visible.** Premier affichage identifiable du jeu d'origine. |
| 2026-12-02 | **Commandes apparemment fonctionnelles.** |
| 2026-12-02 | Audio **déformé**. |
| 2026-12-02 | Fluidité estimée **à environ 10 images par seconde**. |
| 2026-12-02 | **Message d'erreur** d'accès au stockage pour la sauvegarde. |

**Jalon J3 validé** sur cette base (D-031). L'objectif devient le premier match jouable.

**L'essai utilisateur du 2026-12-03 n'est pas terminé.** **Onze fenêtres** ouvertes à l'heure de
cette rédaction, **dix plantages interactifs** — un rapport de plantage par fenêtre, registres identiques à chaque fois.
La navigation, la sélection des équipes, le chargement d'un match, l'audio et la fluidité réelle
**restent à valider**.

## 2. Faits mesurés

### Ce que le jeu fait

- L'exécutable natif démarre, charge les deux modules, exécute **5 595 constructeurs** du second,
  `DllMain` rend `TRUE`, le jeu ouvre ses archives et **affiche ses menus**.
- **61 images par seconde produites**, temps de trame **16,4 ms** médian, **17,4 ms** au 95ᵉ
  centile, tenus sur 197 secondes consécutives (correctif 0015 ; le moteur n'avait aucun compteur
  d'images).
- **60 images par seconde atteignent l'écran, aucune n'est jetée** (correctif 0017).
- **28 à 68 appels de dessin par trame** selon l'écran, environ 1 700 à 4 000 par seconde ; GPU
  occupé **22 %** du temps.
- Un **creux objectif relevé pendant l'essai** : **51,3 images par seconde**, p95 à **33,6 ms**,
  sur un écran plus chargé (67 appels de dessin par trame). C'est le premier signe mesuré d'un
  à-coup ; **les 60 images présentées ne valident donc pas la fluidité réelle**.
- Trois exécutions de **420 s** après le correctif de zone de travail : **aucun plantage**, arrêt
  par le minuteur. Avant, le binaire mourait à 18 s, 169 s, 177 s et 383 s.

### Où le temps passait

Profil `perf` à 997 Hz : **41 % de tous les échantillons** dans un seul mutex global pris autour
de chaque lecture d'horloge invitée, parce que le chemin de lecture **accumulait un état**.

Correctif 0012 : instantané immuable publié par pointeur atomique. **Trois essais contre trois**,
même fenêtre de 80 s :

| | essai 1 | essai 2 | essai 3 | médiane |
|---|---|---|---|---|
| sans 0012 | 44,6/s | 45,9/s | 47,7/s | **45,9/s** |
| avec 0012 | 51,9/s | 51,9/s | 52,7/s | **51,9/s** |

**+13 %**, sans recouvrement. Un premier essai isolé avait suggéré +125 % : c'était la variance.

### Ce que la mesure a écarté

- **Le GPU n'est pas le goulot** (22 %).
- **La journalisation répétitive ne coûte rien de mesurable** : aucun symbole de journalisation
  dans le profil, alors que 28 560 des 28 739 lignes étaient un seul message.
- **Les fichiers audio « manquants » ne manquent pas** : ces chemins n'existent nulle part dans
  l'image ; le jeu sonde un fichier libre qui surchargerait l'archive, puis lit l'archive.
- **Le correctif 0018 n'a aucun effet sur le débit** (11,4 s contre 11,8 s, dans le bruit).

## 3. Causes racines établies

| Défaut | Preuve | Correctif |
|---|---|---|
| **Zone de travail détruite que XAM conservait** : créée à 384 KiB, référence donnée à XAM, puis remplacée par celle de 2 MiB que l'en-tête du titre réclame. `object_table_` averti, XAM non. | Trace d'identité (naissance, remplacement, mort) + `SIGSEGV` dans l'allocateur sur `0x31343360`, qui n'est pas un pointeur mais les octets de ce qui a repris le bloc. Allocateur sain : 200 000 pas aléatoires, invariants tenus. | **0016**. Test qui **plante** sans le correctif (`***Exception: SegFault` dans `checkPhase`). |
| **Délai de 100 ms** avant l'exécution de tout travail différé. | Trace de contenu à la milliseconde. | **0020** : réglage `kernel.deferred_overlapped_delay_ms`, défaut 0. **Fenêtre 115 ms → 15 ms → même milliseconde.** |
| **Temps invité qui recule** : un lecteur détenant l'ancien ancrage calculait avec l'ancien rapport. | Banc de charge : 16 lecteurs contre 2 000 reconfigurations, trois répétitions — **37, 45 et 34 occurrences avant, 0 après**. | **0012 révisé** : compteur de génération, impair avant la lecture d'horloge du rédacteur. |
| **`KeTimeStampBundle` à moitié entretenue** : temps d'interruption et temps système à zéro pour la vie du titre. | Lecture du code, deux tests. | **0018**. |

## 4. Le stockage : ce qui est établi, et ce qui reste

**La chaîne de stockage du SDK fonctionne.** Ordre réel, mesuré à la milliseconde (§13) :

```
.225  titre     sonde 'rmcsave:\'  ->  0xc0000034   (rien n'est monté : attendu)
.244  titre     ENTRÉE XamContentCreateEx, racine 'rmcsave', overlapped
.244  différé   volume monté ; disposition 2 (ouverture) -> 0x00000000  (succès)
.325  titre     XamContentClose('rmcsave') -> 0x00000000
~.33  titre     SIGSEGV, lecture de l'adresse invitée 0 dans sub_83036F90 +0x78
```

- **L'échec d'ouverture n'est pas la cause** : il précède de 19 ms la demande du titre.
- **Le plantage suit une création *et* une fermeture réussies** : **0020 ne résout pas le
  défaut**, comme le porteur l'avait relevé.
- **Ce que le pointeur nul est** : le site d'appel calcule `r3 = r28 + 20` ; au plantage `r3`,
  `r29` et `r30` sont nuls. Un registre non volatil a été perdu entre le prologue et l'appel —
  **la famille de défauts de J3**, non le stockage. Le site exact demande une exécution
  instrumentée, écrite mais non construite (l'essai interdit la reconstruction).
- **`XamContentOpenFile` n'est jamais appelé** par ce titre, sur les deux fenêtres où la trace
  était active. C'est une lacune réelle du SDK — il rend « fichier introuvable » quoi qu'on lui
  demande — mais pas sur ce chemin.
- **Persistance : observée sur le disque, lecture non validée.** Deux conteneurs écrits par le jeu
  le 2026-12-02 à 20:27:36 et 20:51:41 existent dans le dossier privé ; aucun conteneur neuf
  pendant les essais du 2026-12-03, et rien ne démontre que le jeu relit le sien.

## 5. Réserves de la relecture indépendante (R1–R4)

Verdicts argumentés au §14. Les correctifs R1 à R3 portent sur des **tests** et sont **écrits,
non compilés** : l'essai en cours interdit la reconstruction, et une assertion qui n'a pas tourné
n'est pas vérifiée.

| | Objet | Verdict | Correctif |
|---|---|---|---|
| **R1** | 0020 : seuil absolu de 60 ms dans le test | **fondée** — la durée mesurée comprend la mise en file, le réveil du fil et la boucle d'attente, qu'aucun réglage ne borne | n'affirmer que la **différence** : `slow >= 100` et `fast + 100 <= slow` ; le seuil absolu disparaît |
| **R2** | 0020 : course entre la complétion et l'assertion `IO_PENDING` | **fondée** — sans délai, le travail peut s'achever entre deux instructions du test | le travail est retenu dans une **barrière que le test ouvre** ; l'observation devient déterministe |
| **R3** | 0012 : le chevauchement lecture/reconfiguration n'était pas démontré | **fondée** — un lecteur pouvait lire avant la première écriture et après la dernière | le rédacteur reconfigure jusqu'à ce que chaque lecteur ait lu **deux fois** et ait **vu la fréquence changer** ; les deux sont affirmés |
| **R4** | 0012 : croissance des `ClockAnchor` | **fondée comme devoir de documentation** ; ne pas libérer est juste | borne **comptée** : **4 ancrages, ~224 octets, par lancement de titre** ; seuls appelants = 3 lignes de `CreateSubsystems` ; `SetGuestSystemTime` sans appelant ; `NtSetSystemTime` est une souche ; pire cas = le binaire de test (~290 Ko). **Aucune libération introduite.** |

## 6. État de l'intégration continue — à ne pas confondre

- **Contrôle Nix local** : `nix flake check` → **all checks passed**, au commit `ec3c1f3`.
- **CI GitHub au même commit `ec3c1f3`** : **en échec**. Run 46992130901, job `linux-x86_64`,
  2 269 tests sur 2 270 ; test 2086 « Many threads read the guest clock while it is
  reconfigured », `CHECK( reads.load() > 0 )` → `0 > 0`.
- **Les deux ne se contredisent pas** : le test était sensible à l'ordonnancement. Il passait ici
  et échouait là, et il ne testait presque rien dans les deux cas — un tour descendu à **quatre
  lectures**. Épinglé sur un seul processeur, il est vide **39 fois sur 40**. **Un contrôle local
  vert n'est donc pas une preuve que la CI passe.**
- **Au sommet actuel `f711eac`** : le correctif du protocole est en place, mais les amendements
  R1–R3 **ne sont pas compilés**. L'état réel de la CI GitHub à ce commit **n'est pas connu de
  l'assistant**, qui n'a pas d'accès à l'API GitHub. **À vérifier avant publication.**

## 7. Défauts résiduels

| Défaut | État |
|---|---|
| **Sauvegarde** | Neuf plantages interactifs au même point. La chaîne XAM est correcte ; le pointeur nul vient d'un registre non volatil perdu. **Non résolu.** |
| **Fluidité perçue** | 10 images/s à l'œil contre 61 produites et 60 présentées ; creux mesuré à 51,3/s, p95 33,6 ms. Reste à distinguer présentation, renouvellement du contenu, cadence des animations et cadence de simulation. |
| **Audio déformé** | Cause inconnue ; hypothèse AST écartée ; un registre XMA inconnu ignoré. En attente d'écoute. |
| **Constantes de texture** | Deux constantes, cohérentes sauf leurs bits de type, au **créneau 0** ; texture non liée sur ces dessins. **Producteur non identifié.** |
| **Coût de G-5** | **Non isolé**, dette technique consignée. |
| **`db16cyc`** | Attente active du fil de rendu, 32 % des échantillons ; correction **reportée** (exige une régénération). |
| **Correctif 0004** | Utilité démontrée, innocuité non démontrée. Sous surveillance. |
| **Amorces** | 48 retours muets classés, 18 indéterminés ; aucune transformation massive. |

## 8. Hypothèses, explicitement

- La fluidité perçue serait le **rythme du contenu**. Cohérent avec le profil, **non démontré**.
- Les bits de type anormaux viendraient du titre. **Non démontré** ; producteur à trouver.
- `KeTimeStampBundle` serait lue par l'attente du fil de rendu. **Non démontré.**
- Le registre perdu viendrait d'un appelé transitif de `sub_83038050` ; `sub_82FFA5E0`, coupée en
  deux par une amorce, est sur ce chemin. **Non démontré.**

## 9. Harnais, gouvernance, périmètre

- **Quatre jalons restaurables** dans le dossier privé (`tools/milestone.py`) :
  `j3-menu-2026-12-02` (l'état que le porteur a validé), `j4-storage-fixed-2026-12-03`,
  `j4-draws-2026-12-03`, `j4-save-window-2026-12-03`. Chacun porte le commit, le chemin du SDK,
  l'empreinte de chaque correctif, les deux binaires octet pour octet, le code généré et la
  configuration privée. `verify` dit ce qui diffère ; `restore` remet en place en mettant l'état
  précédent de côté.
- **Aucune donnée propriétaire modifiée, aucune donnée privée publiée, aucun contrôle neutralisé,
  aucune génération de code depuis le 2026-12-02.** Les sauvegardes du jeu restent dans le dossier
  privé, indépendantes des données d'origine.
- Condition d'exploitation : `guard-written-outside` voit toute écriture hors dossier privé
  pendant une étape B2, et le cache du navigateur du porteur en produit. **Une génération propre
  demande un bureau au repos.**
- Relectures contradictoires indépendantes : celle de ChatGPT a relevé l'échec CI — dont l'analyse
  a trouvé **deux** défauts, le protocole du test et un défaut réel de 0012 — puis les quatre
  réserves R1 à R4, toutes **fondées**.
