# Description de la PR nº 43 — D-025 : le match se charge, et la cause de l'absence des joueurs est localisée

> Texte destiné à remplacer la description de la PR nº 43 sur GitHub. Il est versionné ici parce
> que la clé de déploiement de cette machine n'atteint pas l'API GitHub : c'est le porteur, ou
> ChatGPT, qui l'y recopie — après vérification.

Exécution par Remote Control sur la machine du porteur, du 2026-11-30 au 2026-12-04.
**96 commits** sur `claude/j2-b5-host`, sommet **`d45b28c`**. **Aucune fusion sur `main`.**
PR à garder en brouillon. Rapport complet : `docs/reports/J2_D025_RESULT.md`.

## Où en est le jeu, validé par le porteur

| Étape | État |
|---|---|
| Démarrage, chargement des deux modules, 5 595 constructeurs | franchi |
| Erreur de stockage de la sauvegarde | **corrigée** (correctif 0016, un usage après libération) |
| Menu principal, navigation, sélection des équipes | **franchis** (G-7) |
| Chargement d'un match | **franchi** (G-8) |
| Terrain affiché, chronomètre qui défile | oui |
| **Joueurs affichés** | **non — cause localisée, voir ci-dessous** |
| Saccades audio, clignotements des tribunes, écran noir d'intro | ouverts |

## La cause de l'absence des joueurs, mesurée

Le titre **écrit activement des valeurs qui ne sont pas des nombres** dans la bande `c64` à `c191`
du bloc des constantes flottantes de sommet : **100 %** des écritures dans `c96-c191`, 95,9 % dans
`c64-c95`, des millions de mots par seconde, pendant tout le match. Au lanceur, le même compteur
voit des écritures dans toutes les régions et **zéro** valeur non finie.

Toute famille de dessins qui déclare ses constantes **statiquement** n'en déclare **aucune** dans
cette bande — et ce sont toutes des familles que le porteur voit à l'écran. Les **sept** familles
dont la forme est celle d'un joueur — 42 à 44 dessins chacune, sept tailles de maillage distinctes,
toutes à indexation dynamique, ce que fait un maillage à squelette pour ses matrices d'os — ne
déclarent rien statiquement et **peuvent** atteindre la bande. Un sommet transformé par un
non-nombre donne un triangle que le GPU élimine : le dessin est soumis, rien n'apparaît.

**Le chemin GPU est innocenté**, mécanisme par mécanisme et par mesure : dessins non soumis (0 dans
le match), constantes de sommet invalides (0 avertissement), textures au type perdu (écartées *par
expérience* : réglage actif, 38 avertissements → 0, aucun changement à l'écran), shader jamais
employé (80 shaders de sommet créés, 80 dessinés), cible de rendu (la même que le terrain visible),
les six mécanismes de rastérisation (découpage, profondeur, mélange, masque, ciseau, fenêtre de
vue : identiques au terrain visible), et le chargement de constantes perdu en silence (0 jeté sur
744 fenêtres).

Ce qui reste est **en amont du GPU**, dans le code invité. Et l'audit statique de la recompilation
flottante et vectorielle montre que la production du NaN est probablement de l'arithmétique
**fidèle** : une donnée non écrite vaut zéro ici comme sur la console, `vrsqrtefp(0)` rend `+∞` sur
les deux, et `0 × ∞` un NaN sur les deux. Ce qui diffère n'est pas le calcul, c'est qu'une étape
antérieure n'a pas produit la donnée.

## Ce que les correctifs 0022 à 0031 sont

Dix correctifs **de diagnostic seul** — aucune sortie ne change, aucun dessin n'est ajouté, retiré
ni réordonné, aucune valeur n'est remplacée, et **aucun NaN n'est masqué par un zéro ou une matrice
identité**. Ils ont servi à fermer, une par une, neuf lectures possibles de l'absence des joueurs.
Le correctif 0031 est le premier de la série à porter ses **tests synthétiques** : douze cas sur la
classification d'un flottant par ses bits, les bornes de la fenêtre, le dépassement compté et la
première apparition capturée une seule fois.

Le recensement de cette dette — objectif, coût mesuré, utilité restante, caractère temporaire ou
pérenne, et un ordre de retrait en cinq étapes — est au §31 du rapport. Rien n'est retiré tant que
le défaut n'est pas traité.

## Défauts de ma part, consignés plutôt que corrigés en silence

- Une lecture de 1 165 lignes de rapport prise pour 1 165 dessins écartés, alors que le compte
  d'écartés était zéro.
- Une comparaison de 38 avertissements sur 45 minutes contre 2 sur 35 secondes, présentée comme un
  effet ; à durée égale, 2 et 2.
- Un compteur posé trop haut dans l'arbre d'appels, qui mesurait deux chemins sur plusieurs et se
  lisait comme un fait sur le titre, contredit par les constantes finies présentes dans `c0-c31`.
- Un espace de noms `rex::gpu::xenos` qui masquait `rex::xenos` et cassait la bibliothèque GPU.
- Une empreinte annoncée sur 64 constantes qui en couvre 16 — facteur quatre dans la description,
  rien dans la mesure.
- Un de mes tests synthétiques faux, que le test a lui-même attrapé.
- Une fenêtre de jeu laissée ouverte 42 minutes au lieu d'être arrêtée, signalée par le porteur.

## Un défaut du SDK, et un piège de configuration

`app.config_file` est résolu **avant** `ApplyEnvironment()`, donc le jeton `{app.root}` vaut encore
le dossier de l'exécutable et non `REX_APP_ROOT` : **la configuration de lancement n'était jamais
lue**. Démontré, puis corrigé en nommant le fichier en ligne de commande — avertissements 2 → 0,
lignes debug 0 → 1 798, pipelines créés 0 → 20 visibles. La condition de réversibilité exigée par
D-033 E3 ne fonctionnait pas ; elle fonctionne.

## Harnais et gouvernance

`nix flake check` : **all checks passed**. `nix build .#rexglue-sdk` passe la suite complète à
chaque étape. **Huit jalons restaurables**, et les arbres `project` et `generated` sont
**identiques octet pour octet** au jalon G-8 validé : aucune régénération du code invité. Aucune
donnée originale modifiée, aucune donnée privée publiée, aucun contrôle neutralisé, aucune fusion.

---

*Ce qui suit est la description précédente, conservée pour l'historique.*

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

**L'essai utilisateur du 2026-12-03 n'est pas terminé.** **Quatorze fenêtres** ouvertes à l'heure
de cette rédaction, **treize plantages interactifs** (une fenêtre encore ouverte), comptés par
rapport de plantage — un rapport de plantage par fenêtre, registres identiques à chaque fois.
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

## 4. Le stockage : ce qui est démontré, et ce qui ne l'est pas

**La chaîne de stockage du SDK fonctionne.** Ordre réel, mesuré à la milliseconde (§13) :

```
.225  titre     sonde 'rmcsave:\'  ->  0xc0000034   (rien n'est monté : attendu)
.244  titre     ENTRÉE XamContentCreateEx, racine 'rmcsave', overlapped
.244  différé   volume monté ; disposition 2 (ouverture) -> 0x00000000  (succès)
.325  titre     XamContentClose('rmcsave') -> 0x00000000
~.33  titre     SIGSEGV, lecture de l'adresse invitée 0 dans sub_83036F90 +0x78
```

**Opérations effectivement démontrées** — et rien au-delà :

- La **sonde** d'un volume non monté échoue, et elle **précède de 19 ms la demande du titre** :
  son échec est le comportement attendu, pas un défaut.
- `XamContentCreateEx` appelé avec `OPEN_EXISTING` sur un conteneur qui existe **réussit**
  (`0x00000000`), choisit la disposition « ouverture », et **monte la racine** `rmcsave:` — dans
  la même milliseconde que l'entrée de l'appel, avec 0020.
- `XamContentClose` sur cette racine **réussit** (`0x00000000`).
- `XamContentCreateEnumerator` est appelé quatre fois par exécution et répond.

**Opérations non démontrées** : l'écriture d'une sauvegarde par le jeu, sa relecture, et donc la
persistance de bout en bout. Deux conteneurs écrits par le jeu le 2026-12-02 à 20:27:36 et
20:51:41 existent dans le dossier privé — **la persistance côté disque est observée** — mais
**aucun conteneur neuf n'a été écrit pendant les essais du 2026-12-03**, et rien n'établit que le
jeu relit le sien. `XamContentOpenFile` **n'est jamais appelé** par ce titre : c'est une lacune
réelle du SDK — il rend « fichier introuvable » quoi qu'on lui demande — mais pas sur ce chemin.

**Le plantage suit une création *et* une fermeture réussies** : **0020 ne résout pas le défaut**,
comme le porteur l'avait relevé. Les modifications supplémentaires de la couche de stockage sont
**suspendues** faute de preuve qui les justifie.

**Suspicion de corruption de registre, et ce qui la sépare d'une cause** : le site d'appel calcule
`r3 = r28 + 20`, et au plantage `r3`, `r29` et `r30` sont nuls — donc un registre non volatil a
été perdu entre la sauvegarde du prologue et l'appel, **ou** le chemin exécuté n'est pas celui
reconstruit statiquement. C'est une **suspicion étayée**, de la même famille que les défauts de
J3 ; **la cause exacte n'est pas établie** : ni la fonction fautive, ni l'instant de la perte, ni
le rôle du découpage de `sub_82FFA5E0` — qui est sur ce chemin et dont la seconde moitié porte la
libération du cadre, ce qui **ne suffit pas à l'incriminer**. L'instrumentation qui tranchera est
écrite (sonde privée, six points : registres avant et après chaque appel, `r3` à l'entrée,
première divergence, équilibre de pile, chemin exécuté, rôle du découpage) et **non construite** :
l'essai en cours interdit la reconstruction.

## 5. Réserves de la relecture indépendante (R1–R4)

Verdicts argumentés au §14. Les correctifs R1 à R3 portent sur des **tests** et sont **écrits,
non compilés** : l'essai en cours interdit la reconstruction, et une assertion qui n'a pas tourné
n'est pas vérifiée.

| | Objet | Verdict | Correctif |
|---|---|---|---|
| **R1** | 0020 : seuil absolu de 60 ms dans le test | **fondée** — la durée mesurée comprend la mise en file, le réveil du fil et la boucle d'attente, qu'aucun réglage ne borne | n'affirmer que la **différence** : `slow >= 100` et `fast + 100 <= slow` ; le seuil absolu disparaît |
| **R2** | 0020 : course entre la complétion et l'assertion `IO_PENDING` | **fondée** — sans délai, le travail peut s'achever entre deux instructions du test | le travail est retenu dans une **barrière que le test ouvre** ; l'observation devient déterministe |
| **R3** | 0012 : le chevauchement lecture/reconfiguration n'était pas démontré | **fondée** — un lecteur pouvait lire avant la première écriture et après la dernière | le rédacteur reconfigure jusqu'à ce que chaque lecteur ait lu **deux fois** et ait **vu la fréquence changer** ; les deux sont affirmés |
| **R1-b** | 0020 : la différence de deux mesures d'horloge reste sensible à l'ordonnancement | **fondée** | la politique est vérifiée **sans mesurer de temps** : le répartiteur compte les millisecondes qu'il *demande* à dormir, dans un en-tête privé, et le test affirme ce nombre exactement — zéro par défaut, sept quand le réglage dit sept |
| **R2-b** | 0020 : un `REQUIRE` pouvait interrompre le test avant l'ouverture de la barrière, laissant le travail différé sur une pile morte | **fondée, défaut réel du test** | la barrière est détenue par un `shared_ptr` que le travail capture **par valeur**, et un garde l'ouvre dans son destructeur : tout chemin de sortie, échec d'assertion compris, libère le travail sur de la mémoire vivante |
| **R3-b** | 0012 : le compteur de changements était partagé et **écrasé** par chaque lecteur | **fondée, défaut réel du test** | un compteur **par lecteur**, le test vérifie le **minimum** — donc la participation de chacun — et la campagne de reconfiguration est bornée par un plafond en plus de l'échéance |
| **R4** | 0012 : croissance des `ClockAnchor` | **fondée comme devoir de documentation** ; ne pas libérer est juste | borne **comptée** : **4 ancrages, ~224 octets, par lancement de titre** ; seuls appelants = 3 lignes de `CreateSubsystems` ; `SetGuestSystemTime` sans appelant ; `NtSetSystemTime` est une souche ; pire cas = le binaire de test (~290 Ko). **Aucune libération introduite.** |

## 6. État de l'intégration continue — à ne pas confondre

- **Contrôle Nix local** : `nix flake check` → **all checks passed**, au commit `ec3c1f3`.
- **CI GitHub nº 138 au commit `ec3c1f3`** : **en échec**. Run 46992130901, job `linux-x86_64`,
  2 269 tests sur 2 270 ; test 2086 « Many threads read the guest clock while it is
  reconfigured », `CHECK( reads.load() > 0 )` → `0 > 0`.
- **CI GitHub nº 142 au commit `c94fa68`** : **en échec également**. Run 47066310417, test 1931,
  `overlapped_test.cpp:174`, expansion **`0 == 997`**. L'assertion était
  `CHECK(result == IO_PENDING)` : le travail différé **avait déjà abouti** et écrit succès (0) là
  où le test attendait « en attente » (997). **La réserve R2 est donc démontrée
  expérimentalement** — et le même échec prouve que le délai retiré par 0020 a bien disparu.
- **CI GitHub nº 145 au commit `c144a27`** : **en échec**. Run 47071224680, test 1398,
  `clock_test.cpp:227`, `CHECK(few.observed_changes > 0)` → `0 > 0`. Cause : le compteur de
  changements était **partagé et écrasé** par chaque lecteur, donc un lecteur n'ayant rien vu
  effaçait un lecteur ayant vu. **La réserve R3-b est démontrée expérimentalement.**
- **Trois échecs CI, trois causes dans mes propres tests**, non dans le code mesuré, et toutes de
  même nature : une propriété de concurrence ou de temporisation vérifiée en espérant un
  entrelacement. Les correctifs cessent d'espérer : la temporisation est vérifiée **sans mesurer
  de temps**, et le chevauchement par un **test déterministe** qui place le lecteur dans la fenêtre
  au lieu d'attendre qu'il y tombe.
- **Les deux ne se contredisent pas** : le test était sensible à l'ordonnancement. Il passait ici
  et échouait là, et il ne testait presque rien dans les deux cas — un tour descendu à **quatre
  lectures**. Épinglé sur un seul processeur, il est vide **39 fois sur 40**. **Un contrôle local
  vert n'est donc pas une preuve que la CI passe.**
- **Au sommet actuel** : les amendements R1–R3 puis R1-b–R3-b sont écrits et **ne sont pas
  compilés** — l'essai utilisateur interdit la reconstruction, et une assertion qui n'a pas tourné
  n'est pas une assertion vérifiée. L'état réel de la CI GitHub **n'est pas connu de
  l'assistant**, qui n'a pas d'accès à l'API GitHub. **À vérifier avant publication.**

## 6 bis. Décisions validées, et ce qu'elles ont produit (D-033)

Huit arbitrages validés par le porteur le 2026-12-03, consignés en **D-033** : C1 à C5 (contrôle
statique par chaîne ; outil d'investigation ; reconstruction depuis le code généré ; conserver le
stock et prioriser les chemins exécutés ; documenter les chemins non analysables) et E1 à E3
(réglage global ; délai nul par défaut ; réglage inscrit dans la configuration et les journaux).

**Produit depuis** :

- `tools/chain_audit.py` — audit **par chaîne** de la conservation des registres non volatils et
  de l'équilibre des cadres de pile, en lecture seule, 19 tests synthétiques couvrant les douze
  cas demandés. Une passe sur le module : **26 012 candidats bruts → 102 violations démontrées,
  1 389 faux positifs démontrés, 24 521 indéterminés, 0 non analysable**, sur **89 673 chaînes**
  (13 069 continuations démontrées, 9 104 vrais sauts en queue, 2 234 rattachements ambigus,
  56 cycles fermés). Aucun saut en queue n'est compté comme une continuation sans preuve ; les
  ambigus tombent en indéterminé, **jamais** en faux positif. Mode différentiel informatif,
  **aucun seuil bloquant**, aucune transformation d'amorce, aucune modification du générateur.
- **Ce que cet audit dit du plantage** : `sub_82FFA5E0` — la fonction coupée en deux que la
  section 4 soupçonnait — est un **faux positif démontré** (sa chaîne restaure et équilibre), et
  les autres fonctions du chemin ne sont **même pas candidates**. La suspicion n'est pas
  confirmée, et n'est pas reportée comme si elle l'était.
- 0020 conservé : réglage **inscrit** dans la configuration de lancement du dossier privé et
  **journalisé une fois par titre**. Le comportement antérieur se retrouve en portant la valeur à
  **100**, sans reconstruction.

## 7. Défauts résiduels

| Défaut | État |
|---|---|
| **Sauvegarde** | **Treize** plantages interactifs au même point. La chaîne XAM est correcte. Le pointeur nul **reste inexpliqué** : l'audit par chaîne ne trouve aucune perte de registre sur le chemin reconstruit, donc la cause est un appelé transitif, un appel indirect, ou un chemin d'exécution différent de celui reconstruit. **Non résolu, cause non établie.** |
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
