# Journal des décisions

> Révisé le 2026-11-21 (mission 001, « Linux prioritaire »).
> Statuts : **Acceptée** (imposée par l'orchestrateur ou par une contrainte de mission),
> **Proposée** (recommandation de l'audit, à valider), **Ouverte** (à trancher, bloquante
> si indiqué), **Décision de projet clôturée** (tranchée par le porteur du projet ; les
> réserves qui subsistent sont indiquées), **Remplacée**.
> Les faits cités renvoient à `docs/audit/` (étiquettes [V], [H], [I]).

| ID | Sujet | Statut |
|---|---|---|
| D-001 | Linux x86_64 prioritaire, macOS ARM64 différé | Acceptée |
| D-002 | ReXGlue comme recompilateur et runtime | Proposée |
| D-003 | Vulkan comme backend graphique | Proposée |
| D-004 | SDL3 pour la fenêtre, l'audio et les entrées | Proposée |
| D-005 | C++23, CMake, Ninja, Clang ≥ 20 | Proposée |
| D-006 | Isolation des systèmes et règles de portabilité | Proposée |
| D-007 | Ressources propriétaires hors dépôt et hors magasin Nix | Acceptée |
| D-008 | Déchiffrement des XEX et protections techniques | **Décision de projet clôturée — O3 retenue** (2026-11-22) ; risque juridique résiduel ouvert (R-01) ; J2 autorisé le 2026-11-23 (D-015) |
| D-009 | Intégration NixOS (flake, SDK pur, jeu impur) | Proposée |
| D-010 | Politique de réutilisation des projets existants | Proposée |
| D-011 | Épinglage du SDK et série de correctifs | Acceptée (v0.11.0) |
| D-012 | Hébergement du projet | Acceptée |
| D-013 | Pas de lanceur graphique avant J5 | Proposée |
| D-014 | Xenia seulement comme oracle de développement | Proposée |
| D-015 | Lancement de J2 : autorisations PA-0 et PJ2-3, arbitrages de la phase A | **Acceptée** (2026-11-23) ; phase B soumise à PB-0, franchi le 2026-11-24 (D-017) |
| D-016 | Sortie de la phase A de J2 (PA-1) et règle des échecs intermittents des tests Debug | **Acceptée** (2026-11-24) ; PB-0 non franchi à cette date, franchi ensuite (D-017) |
| D-017 | Entrée en phase B de J2 : PB-0 franchi, B1 seulement | **Acceptée** (2026-11-24) ; PB-1 non franchi |
| D-018 | Arbitrages de B1 : plantages de l'extraction (option B) et rapport J0 local obligatoire | **Acceptée** (2026-11-25) ; ni fusion, ni extraction réelle, ni PB-1 |
| D-019 | Arbitrage de B1 : le bac à sable ne montre du magasin Nix que la fermeture de la commande empaquetée | **Acceptée** (2026-11-25) ; extraction réelle autorisée ensuite (D-020) |
| D-020 | Extraction réelle de B1 autorisée et exécutée ; B1 validée, PB-1 franchi | **Acceptée** (2026-11-27) ; B2 soumis à un mandat distinct |
| D-021 | Arbitrages de la procédure B2 : C-a, F-a, T-a, L-a, et G-3 pour le conflit entre C-a et F-a | **Acceptée** (2026-11-27) ; B2 toujours soumis à un mandat distinct |
| D-022 | Dérogation M-1 à C-a : retrait de la seule entrée de configuration refusée par le premier essai de B2 (`millicode-config`) | **Acceptée** (2026-11-29) ; application par le porteur après revue et fusion ; aucune génération autorisée |
| D-023 | C2.1 de B2 : S-2 renforcé, mesuré seulement sur la preuve complète de la validation de chaque module | **Acceptée** (2026-11-29) ; aucune génération autorisée |
| D-024 | C2.1 de B2 : les six messages du constructeur de code de ReXGlue v0.11.0 reconnus et comptés à part, chacun bloquant (option B) | **Acceptée** (2026-11-30) ; mise en œuvre soumise à revue ; aucune génération autorisée |
| D-025 | Démarche expérimentale accélérée : exécution par Remote Control, diagnostics en métadonnées, contrôles de B2 en diagnostics | **Acceptée** (2026-11-30) ; fusion toujours soumise à l'accord du porteur |
| D-026 | Dérogation G-4 à C-a : la copie de test fixe `function_table_base` à la valeur calculée, pour que la table de `default.xex` sorte de l'image de `fifadllzf.xex` | **Acceptée** (2026-12-01) ; appliquée par Remote Control, réversible par `table-base --restore` |
| D-027 | G-5 : les registres que ReXGlue garde en locales reviennent dans le contexte | **Acceptée (2026-11-30)** |
| D-028 | Arbitrages J3-01 à J3-11 de la revue indépendante | **Acceptée (2026-12-01)** |
| D-029 | Arbitrages J3-12 à J3-18, et dérogation locale G-6 à C-a | **Acceptée (2026-12-01)** |
| D-030 | Arbitrages J3-19 à J3-28 | **Acceptée (2026-12-01)** |
| D-031 | Validation humaine du jalon J3, et arbitrages J4-01 à J4-10 | **Acceptée (2026-12-02)** |
| D-032 | Essai utilisateur J4, anomalie CI, et travaux à instruire | **Acceptée (2026-12-02)** |
| D-033 | Arbitrages J4 : contrôle statique par chaîne et politique de temporisation 0020 | **Acceptée (2026-12-03)** |
| D-034 | Validation humaine après G-7 : menus, navigation, sélection des équipes | **Acceptée (2026-12-03)** |
| D-035 | Option B : énumérer la famille avant de corriger, et G-8 | **Acceptée (2026-12-03)** |
| D-036 | Validation humaine G-8 : le premier chargement de match est franchi | **Acceptée (2026-12-03)** |
| D-037 | Discipline de cycle de vie des processus du harnais, et retrait de l'injection globale de commandes | **Acceptée (2026-12-04) après INC-001** |
| D-038 | Dispositif de pilotage : O-3 retenue (interface privée interne au processus), O-4 reportée, O-1 écartée, O-2 en repli | **Acceptée (2026-12-04) ; reprise des lancements soumise à validation** |
| D-039 | Harnais de pilotage réduit : cycle de vie confié à systemd, aucun signal direct, aucune suppression, aucun repli | **Acceptée** (2026-12-05) après trois revues défavorables du harnais complet |
| D-040 | Identification dynamique des émetteurs de la route A : jointure mesurée entre un paquet et le site qui a réservé sa place ; route B dépriorisée | **Acceptée** (2026-12-05) sur la piste 1 soumise au porteur |
| D-041 | Remontée vers le producteur : recherche générale des émetteurs suspendue, priorité à l'inspection physique des tampons sources de `sub_827399C0` | **Acceptée** (2026-12-05) après l'échec mesuré de la jointure du §65 |
| D-042 | `vector_math = fast` crée des NaN que la console n'avait pas : constat mesuré, arbitrage de régénération réservé au porteur | **Constat** (2026-12-06), arbitrage **en attente** |
| D-043 | Arbitrages de sortie du mode nuit : essai de mesure physique autorisé, journal des réservations désactivé sélectivement, régénération en mode exact reportée | **Acceptée** (2026-12-06) |
| D-044 | Fiabilisation des mesures : tables du producteur et du consommateur séparées par le typage, recensement indépendant de la jointure, phases, et match automatique écarté au profit d'une phase de pause | **Acceptée** (2026-12-06) après l'essai inexploitable du §73 |
| D-045 | Protocole statique contre dynamique en cinq phases : séparer les nouvelles écritures, la réutilisation des valeurs antérieures et le débit, parce qu'une pause ne démontre rien à elle seule | **Acceptée** (2026-12-06) |

---

## D-001 — Linux x86_64 prioritaire, macOS ARM64 différé

- **Statut** : Acceptée (mission 001, modification de priorité).
- **Décision** : Linux x86_64 sous NixOS 26.05 est la seule cible des jalons J1 à J5.
  macOS ARM64 n'est abordé qu'au jalon J6, après une version Linux jouable et stabilisée.
- **Remplace** : la priorité macOS de la planification initiale.
- **Compatibilité future** : préservée par D-006. ReXGlue compile déjà pour `mac-arm64`
  en amont [V] (`EXISTING_PROJECTS.md` §C).

## D-002 — ReXGlue comme recompilateur et runtime

- **Statut** : Proposée.
- **Décision** : bâtir le portage sur ReXGlue (BSD 3-Clause), et non sur XenonRecomp avec
  un runtime maison.
- **Motifs** :
  - [V] Les deux ports existants du jeu reposent sur ReXGlue, et l'un est publié comme
    jouable sous Windows ;
  - [V] ReXGlue fournit le runtime complet (noyau, XAM, système de fichiers, GPU Xenos,
    APU XMA), et il compile sous Linux et Nix ;
  - [V] XenonRecomp (MIT) ne fournit aucun runtime et n'est plus actif depuis environ
    15 mois.
- **Conséquence** : la dépendance à une API instable est assumée (R-04, D-011).

## D-003 — Vulkan comme backend graphique

- **Statut** : Proposée.
- **Décision** : pilote `vulkan` de ReXGlue sous Linux, puis le même via MoltenVK sous
  macOS (J6). D3D12 sort du périmètre.
- **Motifs** : [V] le backend existe, il est choisi par défaut hors Windows, et il prend
  en charge les deux réglages GPU propres à FIFA. Aucun backend n'est à écrire, il est à
  valider (`LINUX_FEASIBILITY.md` §3).
- **Abstraction graphique** : celle du SDK (`IGraphicsDriver`, modules de pilotes).
  Le projet n'ajoute pas de couche au-dessus de Vulkan.

## D-004 — SDL3 pour la fenêtre, l'audio et les entrées

- **Statut** : Proposée.
- **Décision** : pilotes `ui-sdl3`, `apu-sdl3` et `hid-sdl3` du SDK, qui sont ses
  valeurs par défaut hors Windows [V].
- **Abstractions audio et entrées** : `IAudioSystem` et `IInputSystem` du SDK. Le
  projet n'en écrit pas d'autres.

## D-005 — C++23, CMake, Ninja, Clang ≥ 20

- **Statut** : Proposée.
- **Décision** : code du projet en C++23 (imposé par le SDK [V]) ; CMake ≥ 3.25 (testé
  avec 4.1.6 [V]) ; Ninja ; Clang ≥ 20 (imposé par ReXGlue v0.11.0 [V]) ; lld.
- **Outils annexes** : Python 3 accepté pour les outils d'analyse hors exécution (comme
  ceux du projet A).

## D-006 — Isolation des systèmes et règles de portabilité

- **Statut** : Proposée.
- **Décision** : architecture en couches `app/`, `hooks/`, `platform/{common,linux,macos}`
  au-dessus du SDK (`LINUX_FEASIBILITY.md` §6.2), avec ces règles :
  1. aucun en-tête système hors de `platform/<os>/` ;
  2. aucun appel direct à Vulkan, SDL ou POSIX dans `app/` et `hooks/` ;
  3. aucune hypothèse x86_64, taille de page ou modèle de code dans le code du projet ;
  4. aucune dépendance Windows dans le cœur portable ; pas de cible Windows prévue ;
  5. `platform/macos/` contient des bouchons qui compilent, mais n'est pas implémenté
     avant J6.

## D-007 — Ressources propriétaires hors dépôt et hors magasin Nix

- **Statut** : Acceptée (contrainte de mission), précisée par l'audit.
- **Décision** : ne jamais versionner, mettre en cache, envoyer en CI ni copier dans
  `/nix/store` l'ISO, les XEX, les images déchiffrées, le C++ généré, les caches de
  shaders, les captures, les sons, les sauvegardes et les DLC. Dossier privé local
  configurable (`ISO_REQUIREMENTS.md` §6). Contrôle automatique dès J1 (`ROADMAP.md`
  §4.5).
- **Autorisé** : empreintes, métadonnées d'en-tête, adresses et configuration d'analyse.

## D-008 — Déchiffrement des XEX et protections techniques

- **Statut** : **Décision de projet clôturée — O3 retenue** (2026-11-22). C'est une
  décision du porteur du projet, consignée dans le
  [ticket #8, commentaire 7086214621](https://github.com/mengpo1/fifa2010wc/issues/8#issuecomment-7086214621).
  **Le risque juridique résiduel reste ouvert** (R-01) : la décision tranche la voie
  technique, pas la question de droit.

  | Clos, au plan de la gouvernance du projet | Reste ouvert |
  |---|---|
  | La voie technique : **O3**, c'est-à-dire ReXGlue v0.11.0 amont tel quel. O1 et O2 sont écartées | La **qualification juridique** de trois actes : le déchiffrement des XEX, l'adaptation ou recompilation du jeu, et l'usage d'un SDK qui contient des clés. Aucun avis juridique n'a été obtenu et aucun droit n'est établi |
  | Le préalable interne « obtenir un avis juridique formel avant de retenir O3 ». Le porteur du projet l'a levé | L'**autorisation de commencer J2** (PJ2-3). Elle fera l'objet d'une décision distincte |
  | La reformulation de la contrainte de mission sur les protections techniques (ci-dessous) | Toute **distribution**. Elle est exclue du périmètre, et en envisager une demanderait une nouvelle décision |

- **Faits** :
  - [V] ReXGlue déchiffre les XEX avec des clés intégrées, à la génération de code et à
    chaque lancement ;
  - [V] l'outil `xeximage.py` du projet A contient la clé en clair ;
  - [V] (J0, 2026-11-22) les deux modules du disque de l'utilisateur, `default.xex` et
    `fifadllzf.xex`, sont chiffrés (AES) et compressés (LZX), d'après leur en-tête
    *file format info* lu en clair, sans déchiffrement
    (`docs/reports/J0_IDENTIFICATION.md`). Toute génération de code passera donc par
    l'image en clair des deux modules ;
  - [V] (lecture de la source de ReXGlue v0.11.0, `src/filesystem/xex.cpp`, sans
    exécution) un module non chiffré est accepté par `XEXImage::DecodeWith`, sans
    déchiffrement CBC. Mais `XEXImage::Decode` dérive toujours une clé de session à
    partir des clés intégrées avant de décoder. Avec l'option O2, ReXGlue tel quel
    garde donc une opération cryptographique sur l'en-tête, même si les données ne sont
    pas chiffrées ;
  - [I] la qualification juridique ;
  - pays des opérations : France, selon la déclaration de l'utilisateur du 2026-11-22,
    non vérifiée de façon indépendante.
- **Options examinées avant la décision** (`ISO_REQUIREMENTS.md` §5) :
  - O1 : attendre un avis juridique ;
  - O2 : l'utilisateur fournit des XEX non chiffrés, **avec l'intention** que le projet
    n'utilise ni n'embarque de clé. Ce n'est pas l'état actuel : il faudrait un
    correctif du SDK, qui n'a pas été réalisé (`docs/D-008_DECISION_NOTE.md` §3.3 et
    §3.4) ;
  - O3 : utiliser ReXGlue tel quel. **C'est l'option retenue.**
- **Historique de l'instruction**. Ces étapes sont conservées pour la traçabilité ; la
  décision ci-dessous les remplace.
  - *Recommandation de l'audit (2026-11-21), historique* : O1 jusqu'à décision. Elle
    n'est plus d'actualité depuis la décision du 2026-11-22.
  - *Constat de J0 (PR #4)* : le chiffrement est constaté, et la décision restait alors
    ouverte. Pour O2, des XEX non chiffrés ne pouvaient venir que d'une opération de
    l'utilisateur sur sa copie, hors du projet.
  - *Analyse préalable (PR #9, ticket #8)* : `docs/D-008_DECISION_NOTE.md` compare O1, O2
    et O3 sous les angles juridique, technique et opérationnel. Ce n'est ni une décision
    ni un avis juridique. La note établit, par lecture du code public de ReXGlue :
    - qu'il n'existe qu'un chemin de décodage, utilisé à la génération de code et à
      chaque lancement ;
    - qu'O2 n'est pas une voie sans clé avec ReXGlue tel quel ;
    - que le SDK compilé depuis J1 contient déjà le code de déchiffrement et ses clés.
  - *Choix et déclarations de l'utilisateur (PR #10)*, consignés dans le ticket #8. Ce
    sont des déclarations : aucun justificatif n'a été examiné, et aucun n'est demandé.

    | Point | Déclaration de l'utilisateur | Ticket #8 |
    |---|---|---|
    | Voie technique **O3**, c'est-à-dire ReXGlue tel quel, plutôt qu'O2 | « Je valide O3 » | [7084704229](https://github.com/mengpo1/fifa2010wc/issues/8#issuecomment-7084704229) |
    | Pays des opérations **France**, **usage personnel** uniquement, **aucune distribution** : ni jeu recompilé, ni code généré, ni ressource propriétaire | « Oui en France pour mon usage personnel et sans distribution » | [7084729825](https://github.com/mengpo1/fifa2010wc/issues/8#issuecomment-7084729825) |
    | Jeu **acheté en magasin sur DVD original**, ISO **extraite par l'utilisateur** lui-même | « Oui je l'ai acheté en magasin en DVD puis rippé moi-même » | [7084744556](https://github.com/mengpo1/fifa2010wc/issues/8#issuecomment-7084744556) |
    | **Accord personnel** de l'utilisateur pour la voie O3 | « Je l'autorise » | [7084775427](https://github.com/mengpo1/fifa2010wc/issues/8#issuecomment-7084775427) |

    Ces déclarations ne sont ni une conclusion de légalité, ni un avis juridique, ni
    une autorisation des titulaires de droits, ni une preuve d'achat. La possession d'un
    exemplaire original, l'usage personnel et l'absence de distribution ne suffisent
    pas, à eux seuls, à rendre les opérations licites.

    État consigné alors : O3 retenue, mise en œuvre suspendue à deux conditions, la
    qualification juridique de trois points et une décision sur la contrainte de
    mission. **Cet état est remplacé par la décision ci-dessous.**
- **Décision du porteur du projet (2026-11-22)**,
  [ticket #8, commentaire 7086214621](https://github.com/mengpo1/fifa2010wc/issues/8#issuecomment-7086214621).
  - **Déclaration citée** : « Nous resterons dans un flou juridique ici. Je possède le
    jeu et je ne le redistribuerai pas. Peut-on valider O3 ? » L'orchestrateur l'a
    consignée comme une décision de projet.
  - **Voie** : O3 est la voie technique définitive. ReXGlue v0.11.0 amont (`a3e1d82`,
    D-011) déchiffre lui-même les modules, à la génération de code et à chaque
    lancement, sur la machine de l'utilisateur et pour sa copie. Le correctif « sans
    clé » d'O2 et son test synthétique (`docs/D-008_DECISION_NOTE.md` §3.3) ne sont pas
    prévus.
  - **Préalable levé** : l'obligation interne d'obtenir un avis juridique formel avant
    de retenir O3 est levée **par décision du porteur du projet**. Elle n'est pas levée
    parce qu'une autorisation légale aurait été établie.
  - **Incertitude juridique résiduelle, reconnue explicitement**. Elle porte sur :
    1. le déchiffrement des XEX par ReXGlue, à la génération de code et à chaque
       lancement ;
    2. l'adaptation, c'est-à-dire la recompilation, du code du jeu ;
    3. le SDK compilé par le flake, qui contient les clés et le code de déchiffrement.

    La décision n'est **ni un avis juridique, ni une autorisation des titulaires de
    droits, ni une démonstration de licéité**. Que le porteur accepte personnellement le
    risque ne modifie pas le droit applicable. Aucun document du projet ne doit dire que
    le déchiffrement est « légalement validé » ni « légalement autorisé ».
  - **Contrainte de mission reformulée.** La contrainte initiale était : « ne pas engager
    de contournement des protections techniques ». Elle devient :

    > Le projet n'écrit, ne versionne ni ne diffuse aucune clé, ni aucun code ou outil
    > de déchiffrement qui lui soit propre. Le seul déchiffrement est celui du SDK public
    > amont ReXGlue v0.11.0 (voie O3). Il est exécuté localement, sur la machine de
    > l'utilisateur et pour sa copie, sous réserve des règles de droit applicables.

    Cette reformulation désigne une voie technique. Elle ne confère aucun droit de
    contourner une protection. Elle exclut notamment `xeximage.py` du projet A,
    XenonRecomp et tout outil de déchiffrement écrit pour le projet.
  - **SDK déclaré** [V] : le SDK compilé par le flake contient les clés maîtresses et le
    code de déchiffrement. Ils viennent de `src/filesystem/xex.cpp` et de
    `thirdparty/excrypt`, compilés dans `librexfilesystem.so`
    (`docs/D-008_DECISION_NOTE.md` §3.4). L'exécutable du portage, lié à ce SDK, en
    dépendra à chaque lancement. Le projet ne présente jamais ce SDK comme dépourvu de
    déchiffrement. Aucune valeur de clé n'est reproduite dans le dépôt. Aucun cache
    binaire public du SDK n'est prévu : la CI n'en alimente aucun.
  - **D-007 impérative**. Restent dans le stockage privé local de l'utilisateur :
    - l'ISO et les XEX ;
    - les images décodées et le code généré ;
    - les caches, les journaux et toute autre sortie issue du jeu.

    Rien de cela ne va dans Git, dans les journaux publics, en CI ni dans le magasin Nix.
  - **Périmètre déclaré** : France, usage strictement personnel, aucune distribution, DVD
    original acheté en magasin et ISO extraite par l'utilisateur. Ce sont des
    déclarations, non des faits certifiés.
- **Conséquences sur les autres statuts** :
  - **C0.5** est atteint au sens de la gouvernance, puisque la voie est décidée. Ce n'est
    pas une attestation de conformité juridique. Pour la clôture de J0, voir
    `docs/reports/J0_IDENTIFICATION.md` §5 ;
  - **PJ2-1** est levé au même titre (`docs/J2_PREREQUISITES.md` §2) ;
  - **L'autorisation PJ2-3 n'était pas donnée** : cette décision ne lançait pas J2.
    Aucun XEX n'est traité, aucun code n'est généré, rien n'est déchiffré. *Suite : PJ2-3
    est accordée le 2026-11-23 (D-015) ; le traitement des fichiers du jeu attend
    PB-0.*
  - **R-01** reste un risque élevé (`docs/audit/RISKS.md`).
- **Éléments de droit** : les sources officielles sont listées aux §9.2 et §10 de
  `docs/D-008_DECISION_NOTE.md`. Elles ne remplacent pas une consultation juridique.
- **Engagement** : le dépôt ne contiendra jamais de clé, ni de code de déchiffrement
  écrit par le projet. La contrainte reformulée reprend cet engagement.

## D-009 — Intégration NixOS

- **Statut** : Proposée.
- **Décision** :
  - `flake.nix` épinglé sur nixos-26.05, avec `flake.lock` ;
  - dérivation *pure* du SDK depuis les sources : `llvmPackages_20.stdenv`, sous-modules
    épinglés, bibliothèques X11 explicites, `hardeningDisable = [ "fortify" "fortify3" ]`
    (ou correctif en amont), rpath corrigé ;
  - `devShell` *impur* pour la génération de code et la compilation du jeu, depuis le
    dossier privé ;
  - enveloppe d'exécution qui fournit les bibliothèques chargées par `dlopen` et les ICD
    Vulkan.
- **Motifs** : constats faits en compilant le SDK sous Nix (`LINUX_FEASIBILITY.md` §1.1
  et §5) ; protection des données (D-007).
- **Rejeté** : utiliser le SDK précompilé avec `nix-ld` ou `steam-run` (dépendances
  FHS et libstdc++ de GCC 13), sauf pour une comparaison ponctuelle.

## D-010 — Politique de réutilisation des projets existants

- **Statut** : Proposée.
- **Projet A** (CalinGraphics, BSD 3-Clause) : réutilisation autorisée **avec notice**
  pour la configuration d'analyse (si elle est revalidée sur le code du disque de
  l'utilisateur, `docs/J2_PREREQUISITES.md` §3 ; les empreintes diffèrent depuis J0),
  les correctifs du SDK
  (à transposer), les correctifs du jeu, les réglages GPU et les outils Python.
  **Exclus** : le lanceur WPF et les scripts PowerShell, qui ne sont pas portables, ainsi
  que `xeximage.py` (déchiffrement, D-008). Les outils d'analyse qui chargent l'image par
  `xeximage.load` ne sont réutilisables qu'avec une autre source de l'image, à décider
  (`docs/J2_PREREQUISITES.md` §3.3).
- **Projet B** (RamiChaaben8, MIT) : réutilisation ciblée avec notice, après
  clarification de la titularité (la notice porte le nom d'un autre auteur [V]) :
  connaissances de débogage, correctifs XAM, outil DLC (à J5). **Exclus** :
  `Settings.exe`, `sounds/*.wav` et tout binaire.
- **Principe** : ne forker aucun des deux projets ; importer des éléments précis, avec
  leur provenance indiquée dans un fichier `THIRD_PARTY.md`.

## D-011 — Épinglage du SDK et série de correctifs

- **Statut** : Acceptée par l'orchestrateur (mission 002) : **ReXGlue v0.11.0**, épinglé
  sur `a3e1d82678ca20d68d4837a8e9ee4652ff073745`, le commit désigné par l'étiquette
  `v0.11.0` [V]. Le commit de fusion « Release v0.11.0 » de `main`
  (`ebac1cf0d04bab0042a5dd6148b34ab3953e9c0d`), lu pendant l'audit, a exactement le même
  arbre source (`bd12f1aa8e972f0f4c608a7d23a6971acfaf6c35`) [V].
- **Options examinées** :
  - v0.11.0 : compilation sous Nix vérifiée [V], API actuelle ; correctifs du projet A à
    transposer (0003 et 0002 au minimum ; 0001 et 0006 semblent déjà en amont [V]).
    *Établi à l'étape A2 (`docs/J2_A2_SDK_PATCHES.md`) : 0001, 0004 et 0007 sont déjà en
    amont, et 0006 l'est en partie. 0003 est candidat pour J2, à confirmer en A3.
    0002 sera d'abord essayé par configuration en phase B. 0008 est reporté à J4 ;*
  - `bd833a2` avec les correctifs du projet A : base Windows connue, mais compilation
    Linux non vérifiée et API ancienne.
- **Règle commune** : commit exact épinglé ; correctifs numérotés dans
  `patches/rexglue-sdk/` ; montée de version seulement à un jalon validé.
- **Série (2026-11-23, soumise à la revue)** : `0001-function-table-base.patch`, le 0003
  du projet A réécrit pour v0.11.0 (étape A3, `docs/J2_A3_FUNCTION_TABLE.md`). Sa
  provenance est dans son en-tête et dans `THIRD_PARTY.md` (D-010). Le contrôle
  `sdk-patches` de `nix flake check` liste les fichiers touchés et refuse tout fichier
  des XEX ou du déchiffrement (O3, D-015).
- **Option de construction (2026-11-24, soumise à la revue)** :
  `-DCMAKE_INSTALL_LIBDIR=lib` dans `nix/rexglue-sdk.nix`. Ce n'est pas un correctif du
  SDK. Elle rend justes les emplacements des modules fournisseurs du paquet, faux avec
  le dossier absolu que passe nixpkgs (étape A7, `docs/J2_A7_SYNTHETIC_CHAIN.md` §4).

## D-012 — Hébergement du projet

- **Statut** : Acceptée (choix de l'utilisateur).
- **Décision** : le projet a son dépôt dédié, `mengpo1/fifa2010wc`, qui ne contient que
  ce projet. Son `.gitignore` et sa CI peuvent être réglés pour D-007 sans gêner un
  autre projet.

## D-013 — Pas de lanceur graphique avant J5

- **Statut** : Proposée.
- **Décision** : configuration par fichier TOML et par la ligne de commande jusqu'à J4 ;
  un lanceur portable éventuel au jalon J5.

## D-014 — Xenia seulement comme oracle de développement

- **Statut** : Proposée.
- **Décision** : Xenia peut servir, sur la machine du développeur, à produire des
  comportements et des captures de référence. Il n'est jamais lancé par le portage, ni
  distribué avec lui. Cela respecte l'exigence « sans émulateur lors de son utilisation ».

## D-015 — Lancement de J2 : autorisations PA-0 et PJ2-3, arbitrages de la phase A

- **Statut** : **Acceptée** (2026-11-23). Sources :
  - [ticket #14](https://github.com/mengpo1/fifa2010wc/issues/14) et son
    [commentaire 7099561807](https://github.com/mengpo1/fifa2010wc/issues/14#issuecomment-7099561807) ;
  - instruction directe du porteur du projet à Claude Code.
- **Déclaration citée** : « oui je l'autorise et AVEC les fichiers du jeu ».
- **Autorisations**. Une autorisation enregistrée n'est pas un prérequis technique
  satisfait.

  | Point | État | Portée |
  |---|---|---|
  | **PA-0** | **Accordée** | Phase A (A1 à A8), sans ISO, XEX, ressource du jeu, code généré ni donnée propriétaire |
  | **PJ2-3** | **Accordée sur le principe** | J2, phase B comprise : traitement local de l'exemplaire privé de l'utilisateur, **sur sa machine uniquement** |
  | **PB-0** | **Non franchi** | Conditions techniques d'entrée en phase B, sans nouveau consentement : PA-1, CP-1 à CP-7 exécutés et consignés, méthode de validation des adresses décidée après A8 (`docs/J2_PLAN.md` §2) |

- **Arbitrages de l'orchestrateur sur `docs/J2_PLAN.md` §6** (ticket #14) :
  1. **Image en clair et validation des adresses** :
     - on ne choisit ni n'exécute de nouveau moyen de produire une image ;
     - la priorité va à une méthode fondée sur les diagnostics, les sorties et les
       interfaces existants de ReXGlue, évaluée par lecture du code en A1 et A8 ;
     - si elle ne suffit pas, A8 compare les autres méthodes, leurs risques et les
       dérogations qu'elles demanderaient ;
     - **aucun programme nouveau produisant une image décodée n'est autorisé
       implicitement**. La méthode est décidée après A8, avant PB-0.
  2. **« O3 tel quel »** désigne le mécanisme de décodage et de déchiffrement des XEX
     de l'amont, inchangé.
     - Les correctifs fonctionnels sans lien avec le déchiffrement sont permis, avec des
       tests. C'est le cas de 0002 et 0003 s'ils sont nécessaires.
     - Toute modification de `src/filesystem/xex.cpp`, de `thirdparty/excrypt`, des clés
       ou du comportement de déchiffrement est exclue.
     - Aucun correctif ancien n'est présumé compatible.
  3. **PA-0 est distinct de PJ2-3.**
  4. **Le ticket #11 (J1-bis) est remplacé par la phase A.** La couche Linux générique
     relève de A1, puis de A6. Rien n'est réimplémenté de ce que fournit ReXGlue sans
     inventaire ni besoin démontré.
- **Ce qui ne change pas** :
  - D-007 est impérative : tout contenu ou artefact privé reste sous
    `$WC2010_PRIVATE_DIR`, et rien ne va dans GitHub, en CI, dans le cloud ni dans
    `/nix/store` ;
  - R-01 reste une incertitude juridique non résolue. Ce consentement n'est ni une
    autorisation des titulaires de droits, ni un avis juridique ;
  - la fusion de chaque PR, le choix de la méthode A8 et les points d'arrêt PA-1, puis
    PB-1 à PB-4, restent des actes de revue distincts.

## D-016 — Sortie de la phase A de J2 (PA-1) et règle des échecs intermittents des tests Debug

- **Statut** : **Acceptée** (2026-11-24). Sources :
  - le rapport de phase A, `docs/reports/J2_PHASE_A.md`, fusionné par la
    [PR #27](https://github.com/mengpo1/fifa2010wc/pull/27) ;
  - les revues de l'orchestrateur
    [6039494135](https://github.com/mengpo1/fifa2010wc/pull/27#pullrequestreview-6039494135)
    et [6043202272](https://github.com/mengpo1/fifa2010wc/pull/27#pullrequestreview-6043202272)
    de cette PR ;
  - la décision du porteur du projet, donnée à Claude Code le 2026-11-24 : « PA-1
    franchi, règle confirmée ».
- **Décision 1 : PA-1 est franchi.**
  - Les critères de `docs/J2_PLAN.md` §3.9 sont remplis (rapport, §1).
  - A1 à A8, et A8-bis, sont fusionnées dans `main`, chacune après une CI verte sur sa
    tête exacte.
  - La CI de `main` porte la réserve du rapport, §4.1.
- **Décision 2 : la règle des échecs intermittents des tests Debug de ReXGlue** est
  confirmée. C'est l'option 2 du rapport (§4.1), proposée par l'orchestrateur ; son suivi
  se fait dans le [ticket #28](https://github.com/mengpo1/fifa2010wc/issues/28).
  - Tous les tests Debug et leur parallélisme sont gardés. **Aucun test n'est
    désactivé, ignoré ni relancé automatiquement.**
  - Un échec isolé de la suite Debug peut être relancé **une fois au plus**, à la main,
    sur le même commit. Les journaux et l'identifiant des deux tentatives sont gardés.
  - **Un second échec bloque**, et doit être examiné.
  - Pour chaque incident, on consigne :
    - le SHA ;
    - le contexte de la machine ;
    - le nom du test ;
    - le signal ou le délai dépassé ;
    - les traces.
  - On réévalue la règle si la fréquence augmente, ou si un test devient reproductible.
  - Les options écartées pour l'instant :
    - signaler les cas à ReXGlue : seulement avec un accord explicite et distinct du
      porteur, à partir d'informations publiques, sans aucun journal du jeu ;
    - réduire le parallélisme, sans mesure préalable ;
    - écrire un correctif du SDK, tant qu'aucun test ne reproduit la cause.
  - La cause, liée à la durée de vie d'un thread, reste une **hypothèse**.
- **Ce qui ne change pas** :
  - **PB-0 n'est pas franchi.** PA-1 n'est pas PB-0.
  - La phase B attend encore les contrôles CP-1 à CP-7, exécutés et consignés **sur la
    machine du porteur du projet**, dont la vérification des *core dumps* transmis par
    tube (rapport, §4.3). Elle attend ensuite la décision PB-0, distincte.
  - **Aucune opération sur l'ISO ni sur les XEX n'a lieu avant PB-0.** Rien du jeu ne va
    dans GitHub, en CI, dans le cloud ni dans `/nix/store` (D-007).
  - Les limites consignées dans le rapport (§4.2 à §4.6) restent à respecter en phase B.

## D-017 — Entrée en phase B de J2 : PB-0 franchi, B1 seulement

- **Statut** : **Acceptée** (2026-11-24). Sources :
  - la décision consignée par l'orchestrateur dans le
    [ticket #14, commentaire 7143518212](https://github.com/mengpo1/fifa2010wc/issues/14#issuecomment-7143518212) ;
  - le bilan des contrôles CP-1 à CP-7 présenté au porteur du projet, dans le
    [commentaire 7143470897](https://github.com/mengpo1/fifa2010wc/issues/14#issuecomment-7143470897)
    du même ticket ;
  - la réponse du porteur, dans la conversation d'orchestration, à la question
    « autorises-tu formellement le passage à la phase B et le traitement local des
    fichiers du jeu sur ton NixOS ? » : **« oui »**.
- **Décision : PB-0 est franchi**, sous les conditions déjà documentées.
- **Prérequis présentés au porteur**, tels que le ticket #14 les consigne :
  - PJ2-3 accordée (D-015) ; PA-1 franchi (D-016) ; méthode des adresses : M1 d'abord, M3
    en repli, sans présumer un code identique à celui du projet A ;
  - **CP-1** : `private_guard check-dir` et `private-project init` passent sur la machine
    du porteur ; l'ISO est en lecture seule ;
  - **CP-2** : aucun dossier privé en entrée Nix, d'après la revue des fichiers Nix ; CI
    publique verte, sans données du jeu. Le `nix flake check` local a répondu
    `all checks passed!`, mais avec `running 0 flake checks` ;
  - **CP-3** : avant l'opération, la seule grande correspondance du magasin est le fichier
    `nl2dwawyxdkljdkiay1nd4fiwp98qckw-claude`, déjà relevé et non ouvert. Aucun `*.xex`,
    aucune grande `*.iso`. Contrôle non exhaustif ;
  - **CP-4** : essai à blanc de `preflight` et `postflight` réussi, avec la surveillance du
    dossier personnel, de `/tmp`, de 31 montages Btrfs persistants, du dépôt et du SDK ;
    6 dossiers `PrivateTmp` de systemd exclus et nommés (#30) ; aucun constat.
    - Un `SIGSEGV` synthétique sous `ulimit -c 0` a donné `COREFILE none`. Ce n'est pas
      une preuve pour tous les plantages.
    - `kernel.core_pattern` reste un tube vers systemd-coredump ;
  - **CP-5** : `logs/share` vide, aucun fichier à partager. Analyse et relecture
    obligatoires avant tout partage ;
  - **CP-6** : `main` à `fda9971`, propre ; crochet `.githooks` actif ; 57 fichiers du dépôt
    analysés sans donnée propriétaire ; aucun fichier indexé ;
  - **CP-7** : manifeste public sans adresse ; comparaison obligatoire avant toute
    réutilisation des adresses du projet A.
- **Portée exacte** :
  - **B1 seulement**, sur la machine NixOS du porteur, avec son propre exemplaire, et
    exclusivement dans `$WC2010_PRIVATE_DIR` : ni dépôt, ni cloud, ni CI, ni magasin Nix ;
  - B1 est l'extraction par `rexglue vfs dump`, sans décodage des XEX
    (`docs/J2_A1_SDK_INVENTORY.md` §3.3). Sa procédure versionnée et sa revue
    indépendante sont préparées **sans aucune donnée du jeu**
    ([ticket #32](https://github.com/mengpo1/fifa2010wc/issues/32),
    `docs/J2_B1_EXTRACTION.md`) ;
  - avant et après chaque opération privée :
    - CP-3 et CP-4 ;
    - la surveillance explicite des montages d'impermanence ;
    - des journaux confinés au dossier privé ;
    - refus du root, `umask 077`, `ulimit -c 0` ;
    - l'ISO en lecture seule ;
  - aucune sortie ni aucun contenu propriétaire dans les PR ou en CI.
- **Ce qui n'est pas décidé** :
  - **PB-1 n'est pas franchi.** Après B1, on compare 49 fichiers, 8 dossiers, les SHA-256
    des deux XEX et celui de l'ISO avec J0, et l'on s'arrête en cas d'écart.
    L'orchestrateur décide sur les résultats locaux ;
  - **B2 ne commence pas avant la décision PB-1** ;
  - aucune décision PB-2, PB-3 ou PB-4 n'est anticipée ;
  - aucune PR n'est fusionnée sans un consentement distinct du porteur ;
  - le risque juridique résiduel **R-01 reste ouvert** ;
  - pas de distribution, ni de modification du déchiffrement de ReXGlue.
- **Limite** : le passage de PB-0 autorise le travail local dans ce cadre. Il ne prétend
  pas garantir l'absence de fuite hors du périmètre couvert par les contrôles
  (`docs/J2_PHASE_B_CONTROLS.md` §3, « Limite »).

## D-018 — Arbitrages de B1 : plantages de l'extraction et rapport J0 local

- **Statut** : **Acceptée** (2026-11-25). Source : la décision du porteur du projet,
  consignée dans la PR #33,
  [commentaire 7161970968](https://github.com/mengpo1/fifa2010wc/pull/33#issuecomment-7161970968).
  Elle répond aux questions posées après la revue
  [7158108520](https://github.com/mengpo1/fifa2010wc/pull/33#issuecomment-7158108520) (B1-R03 et
  B1-R06).
- **Décision 1 : option B pour les plantages de l'extraction** (`docs/J2_B1_EXTRACTION.md`
  §6) :
  - `RLIMIT_CORE` exactement à `1` pour le seul processus d'extraction, dans le bac à
    sable ;
  - sous réserve d'une **validation synthétique** sur le noyau et le mode `core_pattern`
    effectivement utilisés ;
  - `private_guard` adapté de façon ciblée, sans affaiblir les autres contrôles. Dans
    l'implémentation, aucun de ses contrôles n'a dû changer : l'outil garde une limite
    souple de `0`, que `private_guard` contrôle, et seul le processus confiné reçoit `1` ;
  - **seul le mode tube est accepté** ; le mode socket, ou tout mode non validé, est refusé ;
  - **`run` reste bloqué** tant que la preuve locale n'est pas acquise ;
  - aucun `sudo`, aucune modification globale de NixOS ;
  - les cas négatifs et le protocole local, sans données propriétaires, sont documentés et
    testés.
- **Décision 2 : pas de B1 sans rapport J0 local.** Le rapport valide et concordant est
  obligatoire ; son absence, une erreur ou une discordance bloquent l'extraction
  (`docs/J2_B1_EXTRACTION.md` §7).
- **Ce qui ne change pas** :
  - ces arbitrages ne valent **ni autorisation de fusion, ni autorisation d'extraction
    réelle** ;
  - **PB-1 n'est pas franchi**, et B2 reste interdit ;
  - D-017 reste en vigueur : B1 seulement, sur la machine du porteur.

## D-019 — Arbitrage de B1 : accès du bac à sable au magasin Nix

- **Statut** : **Acceptée** (2026-11-25). Source : la décision du porteur du projet,
  consignée dans la PR #33,
  [commentaire 7172181035](https://github.com/mengpo1/fifa2010wc/pull/33#issuecomment-7172181035).
  Elle répond à la question posée après la revue de la version 3
  ([7164470853](https://github.com/mengpo1/fifa2010wc/pull/33#issuecomment-7164470853), R02 ;
  `docs/J2_B1_EXTRACTION.md` §3.4).
- **Décision : option B.** Le processus confiné n'accède qu'aux seules dépendances
  nécessaires, en lecture seule, et non à tout `/nix/store` :
  - la **fermeture transitive des dépendances Nix** de la commande empaquetée et du SDK
    nécessaires à l'extraction et aux sondes, **calculée lors de la construction**, sans
    liste de bibliothèques maintenue à la main ;
  - **provenance et validité des chemins vérifiées** ; le démarrage est refusé si la liste
    est absente, invalide ou incomplète ;
  - **aucun montage global du magasin en guise de repli** ;
  - aucune donnée propriétaire dans les dérivations ou les artefacts Nix.
- **Mise en œuvre** (`docs/J2_B1_EXTRACTION.md` §3.4) :
  - `closureInfo` de nixpkgs, sur Python, le SDK et le fichier de l'outil, passée par la
    commande empaquetée (`--store-closure`) ;
  - chaque chemin de la fermeture est lié en lecture seule, et rien d'autre du magasin ;
  - la preuve de l'option B (D-018) est liée à cette fermeture.
- **Critères demandés** : vraie extraction synthétique et sonde dans le confinement
  restreint ; test négatif d'accès à une entrée synthétique du magasin extérieure à la
  fermeture ; test de dépendance manquante et de refus avant extraction ; maintien des
  contrôles existants.
- **Ce qui ne change pas** :
  - D-018 reste en vigueur, dont le rapport J0 local obligatoire ;
  - cet arbitrage ne vaut **ni autorisation de fusion, ni autorisation d'extraction
    réelle** ;
  - **PB-1 n'est pas franchi**, et B2 reste interdit ;
  - aucun `sudo`, aucune modification globale de NixOS ;
  - une nouvelle revue indépendante est demandée avant toute approbation.

## D-020 — B1 exécutée et validée : PB-1 franchi

- **Statut** : **Acceptée** (2026-11-27). Sources, dans le ticket #32 :
  - l'autorisation explicite du porteur d'exécuter l'extraction réelle, et l'avis favorable
    de l'orchestrateur sur la répétition :
    [commentaire 7218617373](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7218617373) ;
  - la validation de l'orchestrateur :
    [commentaire 7218840297](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7218840297).
- **Exécution** : par le porteur seul, sur sa machine NixOS, avec B1 v6 (`main` à
  `773d1a8`), dans le même démarrage que la répétition, avec une preuve de moins de 24 h,
  sans `sudo` ni modification du système.
- **Résultats** (`docs/reports/J2_B1_RESULT.md`) : aucun constat ; 49 fichiers, 8 dossiers,
  58 nœuds racine comprise ; empreintes des deux modules et de l'image concordantes avec
  J0, avant et après ; sonde 26 sur 26, fermeture de 273 chemins, preuve reconnue ;
  aucun changement de montage, aucun *core dump*, aucune nouvelle correspondance CP-3.
- **Décision : B1 est validée, et PB-1 est franchi.**
- **Limites** : les résultats viennent du résumé transmis par le porteur. Il n'y a ni
  accès indépendant aux données privées, ni garantie exhaustive d'absence de fuite. La
  preuve de l'option B est une observation, pas une garantie absolue.
- **Ce qui ne change pas** :
  - D-007, D-018 et D-019 restent en vigueur ; R-01 reste ouvert ;
  - aucun fichier du jeu, aucun rapport brut ni aucune empreinte privée n'est publié ;
  - **B2 reste soumis à un mandat distinct** : ni analyse des modules, ni génération de
    code n'est autorisée par cette décision ;
  - l'orchestrateur demande la consignation de ce résultat et une **proposition de
    procédure pour B2**, sans données du jeu, dans une PR brouillon distincte
    (`docs/J2_B2_COMPATIBILITY.md`). Aucune fusion sans revue et accord explicite.

## D-021 — Arbitrages de la procédure B2 : C-a, F-a, T-a, L-a, et G-3

- **Statut** : **Acceptée** (2026-11-27). Le porteur déclare : « Je valide les arbitrages
  C-a, F-a, T-a et L-a pour B2. » Décision relayée par l'orchestrateur dans la PR #35,
  [commentaire 7223364424](https://github.com/mengpo1/fifa2010wc/pull/35#issuecomment-7223364424).
  Options de `docs/J2_B2_COMPATIBILITY.md` §11.
- **C-a, la configuration de test** : celle du projet A
  (`CalinGraphics/fifa-world-cup-2010-recompiled`) au commit de l'audit,
  **`498d18ae09175d4991b24b633a9a5f2e0e1cc73e`** (2026-10-26, abrégé `498d18a`), sans ses
  correctifs C++ (`pc/fixes/`).
  - Le SHA complet est celui relevé lors de l'audit du dépôt public. `stage-config` le
    vérifie sur le clone du porteur.
  - Fichiers : ceux que le manifeste du projet A (`pc/fifawc10_manifest.toml`) inclut pour
    chaque binaire, et leurs inclusions en cascade. Au commit épinglé [V, lecture lors de
    l'audit] : `config/codegen_options.toml`, `config/default.toml`,
    `config/default_pointers.toml` pour `default.xex` ; `config/codegen_options.toml`,
    `config/fifadllzf.toml`, `config/fifadllzf_pointers.toml` pour `fifadllzf.xex`.
  - Récupération **par le porteur seul, sur sa machine**, depuis un clone local, par
    `private_project.py stage-config`. Aucun contenu du projet A n'entre dans le dépôt
    (CP-7) ; seuls l'identifiant du commit et les chemins, publics, y figurent.
- **F-a, `function_table_base`** : aucune valeur imposée, selon
  `J2_A3_FUNCTION_TABLE.md` §7 (étape 1 : relever d'abord les tailles de code).
  - Contrôle : B2 refuse de lancer la génération si une configuration consommée fixe la
    clé, même à `0`, car `0` ne remplace pas une valeur héritée (`table-base-conflict`).
  - **Conflit constaté avec C-a** [V, lecture lors de l'audit, et
    `J2_A3_FUNCTION_TABLE.md` §1] : `pc/config/default.toml` du projet A, inclus pour
    `default.xex`, fixe `function_table_base`. Avec C-a tel qu'épinglé, F-a n'est donc pas
    tenable.
  - Conformément à la décision, la configuration épinglée n'a pas été modifiée en
    silence, et ni F-b ni F-c ne lui a été substitué. Le conflit a été documenté
    (`J2_B2_COMPATIBILITY.md` §11.5), et soumis à un arbitrage distinct.
- **G-3, l'arbitrage du conflit** (2026-11-27) : le porteur déclare « Je valide
  l'arbitrage G-3. » Décision relayée par l'orchestrateur dans la PR #35,
  [commentaire 7223839067](https://github.com/mengpo1/fifa2010wc/pull/35#issuecomment-7223839067).
  - **Unique dérogation documentée à C-a** à cette date (une seconde, M-1, est décidée
    ensuite : D-022), pour respecter F-a : dans la copie privée de
    `default.toml` destinée au test, seule la ligne du paramètre `function_table_base` est
    retirée.
  - **Original conservé, intact** : `project/config/original/default.toml`, copie octet pour
    octet du fichier au commit `498d18ae09175d4991b24b633a9a5f2e0e1cc73e`. Aucune
    inclusion ne l'atteint : il reste hors des entrées consommées.
  - **Vérifiée automatiquement**, par `stage-config` à la copie et par chaque `prepare` de
    B2 : la copie de test est l'original moins **une seule ligne entière**, de la forme
    `function_table_base = <entier>`, au premier niveau, et rien d'autre ; la table lue
    est celle de l'original moins cette seule clé.
  - **Refusés** : ligne absente, clé nommée plusieurs fois, ligne d'une autre forme ou
    dans une table, tout autre écart, une autre valeur héritée dans un autre fichier, un
    original absent ou consommé. Rien n'est jamais écrasé.
  - Aucun contenu ni aucune empreinte de ces fichiers n'est publié.
- **T-a, délai et ressources** : deux heures au plus. `--timeout` au-delà, ou nul, bloque
  `run` (`timeout-above-t-a`). `prepare` relève la mémoire, l'espace d'échange et le
  disque libre du dossier privé, en Mio, sans prétendre connaître les besoins d'une vraie
  génération, qui ne sont pas mesurés.
- **L-a, journal** : niveau `info`, strictement local, qui permet le contrôle de
  complétude (`J2_B2_COMPATIBILITY.md` §6.2). Ni `debug` ni `trace`.
- **Avant toute demande de mandat réel** : préparation des entrées par `stage-config`, qui
  applique G-3 ; répétition de B2 propre au profil (`rehearse`) ; puis un `prepare` final
  sans constat (`J2_B2_COMPATIBILITY.md` §9).
- **Ce qui ne change pas** :
  - D-007, D-018, D-019 et D-020 restent en vigueur ; R-01 reste ouvert ;
  - **B2 reste soumis à un mandat distinct** ; aucune génération réelle n'est autorisée
    par cette décision ;
  - la revue de l'orchestrateur sur `2a683e8` est favorable sur les corrections
    examinées, mais ciblée : ce n'est pas un avis final de fusion. Aucune fusion sans la
    revue finale et l'accord explicite du porteur.

## D-022 — Dérogation M-1 à C-a : retrait d'une seule entrée de configuration

- **Statut** : **Acceptée** (2026-11-29). Le porteur valide explicitement M-1, à la suite
  de la corrélation réelle consignée au
  [commentaire 7257143970](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7257143970).
  Arbitrage et mandat relayés par l'orchestrateur au ticket #32,
  [commentaire 7257220285](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7257220285).
  Options de `docs/J2_B2_MILLICODE.md` §7.
- **Le constat** :
  - le premier essai réel de B2 (`b2-run-20261128T194208Z`) a échoué au stade
    `analysis`, raison `millicode-config` : ReXGlue v0.11.0 refuse une entrée
    `[functions]` posée sur une entrée millicode ;
  - `diagnose` a établi la corrélation, sur les octets mêmes que l'essai a consommés :
    module 1, inclusion 3, profondeur 1, une seule entrée à l'adresse, champ `name` seul,
    nom de la forme `sub_<son adresse>`, clé canonique, dans une liste de pointeurs du
    projet A, hors autofix ; entrypoint 0, couche partagée 0.
- **La décision** : **deuxième dérogation documentée à C-a**, après G-3 ; aucune autre
  sans nouvel arbitrage. Dans la copie privée de test, seule la ligne entière de cette
  entrée est retirée.
  - **Original conservé, intact** : `project/config/original/<fichier>`, copie octet pour
    octet du fichier au commit `498d18ae09175d4991b24b633a9a5f2e0e1cc73e`, à côté de celui
    de G-3. Aucune inclusion ne l'atteint.
  - **Vérifiée** par la même fonction (`private_project.m1_verify`), à trois endroits :
    l'outil M-1, chaque `prepare` de B2, et `stage-config --check`, qui n'écrase jamais.
    La copie est l'original moins une seule ligne entière, de la forme
    `0x<adresse> = { name = "sub_<adresse>" }` ; la table lue est celle de l'original
    moins cette seule clé ; aucune autre clé ne désigne la même adresse.
  - **Liée à la preuve de l'essai autorisé** (revue de `6839953`,
    [PR #38, commentaire 7258486404](https://github.com/mengpo1/fifa2010wc/pull/38#issuecomment-7258486404),
    R01) :
    - les paramètres du mandat sont inscrits dans le code : l'essai
      `b2-run-20261128T194208Z`, le module 1, l'inclusion 3 ; tout autre est refusé ;
    - l'adresse n'est jamais inscrite dans le dépôt : elle est relue, à chaque contrôle,
      sur l'unique ligne « Failed: » complète de cet essai, dans le dossier privé ;
    - le retrait n'est accepté qu'avec son journal privé d'application, cohérent avec
      l'essai, le module, l'inclusion, le fichier que le manifeste privé nomme à cette
      place, l'original gardé, la ligne et la copie ;
    - refusés : le retrait d'une autre graine, même unique ; un retrait fait à la main,
      même de la bonne ligne ; une seconde application, y compris après une restauration.
  - **Un outil local à part**, `.#b2-m1` (`docs/J2_B2_M1.md`), distinct de `diagnose` et
    de `run` : contrôle sans écriture par défaut ; `--apply` sur commande explicite du
    porteur seulement, après revue et fusion ; `--restore` sans perte de preuve.
  - **Transaction ou refus**, sans état partiel prétendu défait (R02, R03) :
    - le fichier et la copie sont échangés d'un coup (`renameat2`, `RENAME_EXCHANGE`) ;
      le fichier remplacé est relu, et l'échange est refait en sens inverse si un autre
      processus l'a changé ;
    - un retour en arrière n'est annoncé que vérifié ; sinon, comme après tout échec
      postérieur à l'échange, l'état est « interrompu » et tous les contrôles refusent
      jusqu'à la restauration ;
    - la restauration n'écrase jamais une modification étrangère et ne supprime rien ;
    - un verrou consultatif commun exclut l'outil, `prepare` et `stage-config --check`
      entre eux ; l'exclusivité envers d'autres processus reste une hypothèse, documentée ;
    - journal privé minimal dans `logs/`, à garder comme le dossier de l'essai.
  - **Refusés** : corrélation non établie, inclusion non lue, configuration changée
    depuis l'essai, plus d'une entrée à l'adresse, entrée non canonique ou avec d'autres
    champs, autre module ou autre inclusion, copie privée différente du commit hors G-3,
    lien ou fichier spécial, dossier illisible, original déjà gardé, application répétée,
    écrasement.
- **Ce qui n'est pas présumé** : que ce conflit soit le seul. ReXGlue n'en signale qu'un
  par essai.
- **Toute autre suppression** demande un nouvel arbitrage. Aucune boucle automatique :
  les trois contrôles refusent un second fichier amputé d'une ligne.
- **Sorties partageables** (CP-5) : catégories fixes et nombres. Aucune adresse, clé, nom
  de fonction, chemin, valeur ni empreinte privée. Aucun contenu du projet A n'entre dans
  le dépôt (CP-7).
- **Ce qui ne change pas** :
  - SDK v0.11.0 ; D-007, D-018 à D-021 ; G-3, F-a, T-a et L-a ;
  - R-01 reste ouvert ; PB-2 n'est pas franchi ;
  - **aucune génération réelle** n'est autorisée par cette décision ; un nouvel essai de
    B2 demande un mandat distinct ;
  - le défaut de C2.1 sur stderr est traité dans une PR distincte
    (`docs/J2_B2_C21_STDERR.md`) ;
  - aucune fusion sans la revue et l'accord explicite du porteur.

## D-023 — C2.1 de B2 : S-2 renforcé

- **Statut** : **Acceptée** (2026-11-29). Arbitrage explicite du porteur, relayé dans la
  PR #39, [commentaire 7258506080](https://github.com/mengpo1/fifa2010wc/pull/39#issuecomment-7258506080),
  sur la proposition S-2 de `docs/J2_B2_C21_STDERR.md` et la revue de `4e4c72d`
  ([commentaire 7258486859](https://github.com/mengpo1/fifa2010wc/pull/39#issuecomment-7258486859)).
  Numéro suivant D-022 (dérogation M-1, PR #38), sans collision.
- **Le constat** : le résumé du premier essai réel montrait des comptes de C2.1 à `0`,
  `match`, alors que la validation du module 1 n'avait pas eu lieu ; la raison et le
  résumé « Validation failed » ne vont que sur stderr.
- **La décision** :
  - C2.1 ne peut être déclaré mesuré, ni atteint, sur le seul code de sortie 0 ;
  - il faut une preuve **complète, non ambiguë et cohérente** de la validation de chacun
    des modules attendus, sur un stderr complet : la séquence du SDK, module par module
    (`measure_sequence`) ;
  - les autres critères de C2.1 et les contrôles de sortie sont inchangés : code 0,
    journal complet, aucun résumé « Validation failed », aucune erreur d'analyse ni de
    configuration, et, à part, la complétude de la génération ;
  - si la preuve est insuffisante : `not measured`, jamais un zéro présenté comme une
    mesure complète ; les erreurs effectivement observées sont conservées et montrées.
- **Ce qui ne change pas** :
  - SDK v0.11.0 ; D-007, D-018 à D-022 ; G-3, F-a, T-a et L-a ;
  - R-01 reste ouvert ; PB-2 n'est pas franchi ; aucune génération réelle n'est autorisée
    par cette décision ;
  - la PR #39 est intégrée à `main` après la fusion autorisée de la PR #38, avec les
    contrôles combinés rejoués ; aucune fusion sans l'accord explicite du porteur.

## D-024 — C2.1 de B2 : les messages du constructeur de code, comptés et bloquants

- **Statut** : **Acceptée** (2026-11-30). Arbitrage explicite du porteur (option B), relayé
  au ticket #32, [commentaire 7278605328](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7278605328),
  après le diagnostic réel du deuxième essai
  ([commentaire 7278576962](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7278576962)).
  Numéro suivant D-023, sans collision. Mise en œuvre : `docs/J2_B2_C21_BUILDER.md`.
- **Le constat** :
  - le deuxième essai réel (`b2-run-20261129T194052Z`) sort avec 0 ;
  - son journal est refusé pour C2.1 : une ligne d'un format inconnu ;
  - le diagnostic reproduit ce refus sur le journal actuel, à la même ligne. Celle-ci est
    un message du constructeur de code de ReXGlue v0.11.0 sur une cible non résolue, et le
    journal en porte 1 801.
- **La décision** :
  - les **six messages** du constructeur, épinglés dans les sources (`builder/control_flow.cpp:64`
    et `:94`, `builder/context.cpp:340`, `:346`, `:385` et `:393`), sont **reconnus
    strictement** : ligne du journal, catégorie `codegen`, niveau épinglé, texte entier ;
  - ils sont **comptés à part**, par famille, chaque occurrence comptée, avec leur niveau :
    ce sont des diagnostics de construction, distincts des diagnostics de validation ;
  - **chacun est bloquant**, avertissements compris (`unresolved b`, niveau W) : une seule
    occurrence suffit pour que C2.1 ne soit pas atteint ;
  - D-023 est préservé : C2.1 n'est mesuré que sur la preuve complète et cohérente de la
    validation de chaque module, dans un journal complet et lisible ; les contrôles
    globaux et les rapprochements restent ;
  - un format inconnu reste refusé, y compris un format proche des six ; aucun zéro
    implicite ; aucun critère antérieur n'est affaibli.
- **Ce qui ne change pas** :
  - SDK v0.11.0 ; D-007, D-018 à D-023 ; G-3, F-a, T-a et L-a ;
  - le comparateur A8-bis et la reproduction du refus historique gardent l'ancienne
    lecture ;
  - les rapports des essais déjà faits ne sont pas réécrits ; une mesure rétrospective en
    lecture seule est distincte de leur décision ;
  - R-01 reste ouvert ; PB-2 n'est pas franchi ; aucune génération réelle n'est autorisée
    par cette décision ; aucune fusion sans l'accord explicite du porteur.

## D-025 — Démarche expérimentale accélérée

- **Statut** : **Acceptée** (2026-11-30). Mandat du porteur « Accélération expérimentale du
  portage » (premier match jouable visé sous trois semaines, sans garantie), puis trois
  arbitrages du porteur dans la session de travail, le même jour.
- **Exécution** : les essais sur les données du jeu (compilation, lancement) sont exécutés
  par l'assistant sur la machine du porteur, par Remote Control, sur le dossier du dépôt
  que le porteur partage. Les opérations sensibles restent isolées : la génération de code
  ne tourne que dans le bac à sable de B2, jamais pendant la compilation de l'hôte.
- **Ce qui peut sortir de la machine du porteur vers l'assistant** : les métadonnées de
  diagnostic, c'est-à-dire les messages du compilateur et du SDK, les noms et adresses des
  fonctions, et les noms des fichiers générés. **Jamais** le corps du code généré, des
  ressources du jeu, une clé, ni le contenu des XEX ou de l'ISO. Rien de cela ne va dans
  le dépôt, en CI ou dans le magasin Nix (D-007 inchangé).
- **Contrôles de B2** :
  - C2.1 (D-023, D-024) et les constats du garde restent mesurés et signalés, mais ne
    bloquent plus la compilation ni les nouvelles générations ;
  - les 718 fichiers du deuxième essai peuvent être compilés tels quels ;
  - la copie de test de la configuration peut être enrichie (débuts de fonctions, à la
    manière de l'outil `autofix_codegen.py` du projet A), au-delà de G-3 et M-1 (C-a) :
    copie privée, original intact, chaque ajout compté et réversible ;
  - une nouvelle génération passe toujours par B2, dans son bac à sable.
- **Ce qui ne change pas** : D-007, D-008 (O3) et R-01 ; aucune donnée propriétaire publiée ;
  aucune fusion sans l'accord explicite du porteur ; une validation humaine pour toute
  modification du périmètre juridique, tout affaiblissement des protections, toute opération
  destructive ou toute décision fonctionnelle majeure.

## D-026 — Dérogation G-4 à C-a : `function_table_base` au jalon J3

- **Statut** : **Acceptée** (2026-12-01). Le porteur déclare : « je valide G-4, applique et
  relance la chaîne. » Troisième dérogation documentée à C-a, après G-3 (D-021) et M-1
  (D-022). Le mécanisme est contrôlé et réversible (`table-base --restore`).
- **Le constat**, au premier démarrage de l'exécutable natif (D-025, lot 2), journal au
  niveau *debug* : la table de répartition de `default.xex` occupe `0x821F0000-0x82430CF8`
  et l'image de `fifadllzf.xex` `0x82300000-0x83B50000`. Elles se recouvrent, et le
  chargement du second module s'arrête sur « XEX image range 82300000-83B50000 is in use ».
  Le jeu affiche alors sa propre erreur de disque (`XamShowDirtyDiscErrorUI`).
- **Pourquoi** : ReXGlue v0.11.0 place la table d'un module à `image_base + image_size`, à
  moins que `function_table_base` ne la déplace ; c'est le besoin que le correctif 0001 du
  dépôt (A3, D-021) couvre déjà côté SDK. La clé n'est pas fixée, parce que G-3 l'a retirée
  de la copie de test pour tenir F-a pendant B2.
- **La valeur** : `0x86C10000`, celle de l'étape 2 de `docs/J2_A3_FUNCTION_TABLE.md` §7, qui
  vaut quelles que soient les deux tailles de code. Celles-ci sont maintenant relevées :
  `c_def = 0x11067C` (journal du démarrage) et `c_dll = 0x1288DD4` (`REX_CODE_SIZE` du code
  généré). Le calcul du §7 montre aussi que la valeur du projet A, `0x86100000`, tiendrait
  (`0x83B50000 + (c_dll + 0x10000) × 2 = 0x86081BA8 ≤ 0x86100000`) ; elle n'est pas reprise,
  conformément au §7, et **la valeur héritée n'est jamais acceptée telle quelle** : c'est ce
  que protège F-a.
- **La forme** : la copie de test de `config/default.toml` n'a que deux formes admises, et
  l'outil les écrit toutes deux depuis l'original conservé :
  - **G-3** : la ligne retirée, pour B2 (inchangé) ;
  - **G-4** : la même ligne, avec la valeur épinglée dans le dépôt
    (`tools/private_project.py`, `TABLE_BASE_J3`), et rien d'autre de modifié.
- **Contrôles** : `private_project.table_base_state` dit laquelle des deux formes la copie
  porte, et refuse tout le reste ; `stage-config --check` et chaque `prepare` de B2 la
  lisent. F-a devient : aucune clé consommée sans G-4, exactement celle de G-4 avec elle
  (`table_base_settings`, `table_base_state` dans les faits de `prepare`).
- **Réversible** : `private_project.py table-base --restore` réécrit la forme G-3. L'original
  de `config/original/` n'est jamais touché.
- **Ce qui ne change pas** : C-a pour tout le reste, G-3 pour B2, M-1 (D-022), O3 (D-015) et
  D-007. Aucune donnée propriétaire ne sort ; la valeur et les deux tailles sont des
  métadonnées que D-025 autorise à partager.

## D-027 — G-5 : les registres que ReXGlue garde en locales reviennent dans le contexte

**Statut** : acceptée le 2026-12-01 (D-025, J3), réversible d'une ligne.

- **Le constat**, mesuré : le correctif 0007 rend sa marche à la liste des constructeurs du
  second module, qui en franchit 2174 au lieu de 142. Le 2174e, `sub_8389ADA8`, pose
  `ctr = 2` et un pointeur, puis **tombe** dans la moitié suivante, `sub_8389ADB8`, qui y
  déroule une boucle `bdnz`. Une amorce de la moisson de pointeurs sépare les deux moitiés.
  Le code écrit passe donc de l'une à l'autre par un appel, et `ctr` est une **variable
  locale** de chaque fonction : la boucle démarre à zéro, décompte vers quatre milliards et
  finit par écrire à l'adresse invitée 0. Le titre meurt là.
- **Pourquoi** : `config/codegen_options.toml` de la copie de test, reprise du projet A
  (C-a), pose `ctr_as_local`, `xer_as_local` et `cr_as_local`. Son commentaire dit
  l'hypothèse : « des registres qui ne survivent pas à une fonction ». Cette hypothèse est
  fausse ici, parce que la configuration porte des milliers d'amorces qui coupent des
  fonctions en deux : à chaque coupure, une chute traverse une frontière de fonction et
  l'état gardé en locale ne la traverse pas. La synchronisation que le SDK prévoit
  (`share_registers`) ne couvre que `r14-r31`, `f14-f31`, les vecteurs et `cr2-cr5` — ni
  `ctr`, ni `xer`.
- **La décision** : les trois options passent à `false` dans la copie de test. `ctr`, `xer`
  et `cr` vivent alors dans le contexte, que tout appel transporte, et une chute conserve
  l'état complet de la machine. C'est le défaut du SDK v0.11.0 lui-même
  (`ctr_as_local_variable = false`, `xer_as_local_variable = false`).
- **Le coût** : de la vitesse, pas de la justesse. Il n'est pas mesuré ; la priorité de J3
  est que le jeu avance.
- **Ce qui reste ouvert** : un correctif de SDK qui synchroniserait l'état complet sur une
  chute — `ctr` et `xer` compris — rendrait la localisation possible à nouveau. Il n'est pas
  écrit : l'option de configuration suffit et ne touche pas le générateur.
- **Divergence assumée avec C-a** : C-a reprend la configuration du projet A ; G-5 en écarte
  trois options, et rien d'autre. Le projet A porte les mêmes amorces ; son portage démarre,
  sans que l'on sache si son générateur écrit la même chute.
- **Réversible** : remettre `true` aux trois lignes de
  `$WC2010_PRIVATE_DIR/project/config/codegen_options.toml`. L'original de `config/original/`
  n'est jamais touché.

## D-028 — Arbitrages J3-01 à J3-11

**Statut** : validés par le porteur le 2026-12-02, dans le cadre de D-025.

La numérotation est de l'assistant : le porteur a validé « les arbitrages J3-01 à J3-11 » sur
la base de l'état des lieux du 2026-12-02 et de son mandat de reprise. Les onze arbitrages
sont ceux-ci, dans l'ordre du mandat, chacun avec son état à l'ouverture.

| N° | Arbitrage | État à l'ouverture |
|---|---|---|
| J3-01 | Reprise du portage sous D-025. Objectif prioritaire : **premier affichage significatif, puis les menus**. J3 n'est **pas** tenu pour franchi sur la seule initialisation | ouvert |
| J3-02 | Compléter `guard-written-outside` **sans réduire sa couverture ni ses exigences** | fait : les systèmes de fichiers montés sous une place surveillée deviennent des places surveillées (`submounts`, option `--no-submounts` pour s'en passer). 31 « vérifications incomplètes » → 0, 36 places ajoutées, exigences inchangées |
| J3-03 | Fiabiliser et automatiser la symbolisation des plantages : segments exécutables, inlining, correspondance exacte rapport ↔ binaire exécuté | fait : `tools/symbolize_crash.py` lit les en-têtes de programme de l'ELF (le décalage est **déduit**, jamais supposé), nomme le symbole dont l'**étendue** contient l'adresse et refuse de nommer quand aucune ne la contient, et exige l'empreinte du binaire enregistrée au lancement |
| J3-04 | Corriger la documentation erronée du correctif 0009 sur le pointeur de pile | fait : l'en-tête disait « 0x170 est `r1 + 0x58` d'un épilogue, donc `r1` valait 0x118 ». La mesure dit `r1 = 0x7086F2F0`, sain ; l'instruction fautive est `lwz rA,368(rB)` avec `rB` nul. L'en-tête porte la mesure et dit que la première lecture était fausse |
| J3-05 | Reprendre le diagnostic du pointeur nul de `sub_836601A8` : provenance, cycle de vie, conditions d'initialisation, état au plantage. **Causes racines, sans contourner l'initialisation du jeu** | ouvert |
| J3-06 | Enchaîner les cycles sans s'arrêter à chaque obstacle franchi, sauf décision structurante | ouvert, permanent |
| J3-07 | Renforcer les tests de 0007 et 0008 : branchements arrière, arêtes absentes, conservation des registres, accumulation de cadres de pile | fait : 0007 passe à 5 cas (dont un corps **coupé de son épilogue par une amorce du manifeste**, et la vérification que l'épilogue qui rend `r31` est bien atteint) ; 0008 à 6 cas (dont un **branchement arrière** qui doit être un saut en queue, une amorce **au milieu d'un autre corps**, et le refus maintenu quand aucune fonction ne commence à la cible) |
| J3-08 | Auditer progressivement les 4083 amorces supplémentaires | ouvert |
| J3-09 | Classifier les 479 185 diagnostics d'entrée **par famille et par gravité**, sans les résoudre un par un | ouvert |
| J3-10 | Examiner le dernier site fatal et les 25 messages restants **sans présumer qu'ils bloquent** ; maintenir 0004 sous surveillance ; **reporter** les optimisations de performance | ouvert |
| J3-11 | Gouvernance : harnais conservé, aucune donnée propriétaire modifiée, aucune donnée privée publiée, **aucun contrôle neutralisé**, hypothèses et mesures documentées, agents spécialisés et relectures indépendantes, commits publiés régulièrement, **PR 43 en brouillon**, **aucune fusion sur `main`** | ouvert, permanent |

**Ce que ces arbitrages ne changent pas** : D-007, D-015 (O3), C-a hors G-5, G-3, G-4 (D-026),
G-5 (D-027), M-1 (D-022). Aucune donnée propriétaire n'est modifiée ni publiée.

## D-029 — Arbitrages J3-12 à J3-18, et dérogation locale G-6 à C-a

**Statut** : validés par le porteur le 2026-12-02, dans le cadre de D-025. Numérotation de
l'assistant, dérivée du mandat de reprise.

| N° | Arbitrage | État |
|---|---|---|
| J3-12 | **Voie 1 retenue en priorité** : rattacher les blocs de code à leur fonction parente par le mécanisme de *chunks* de ReXGlue. Dérogation locale à C-a autorisée, **contrôlée, documentée, réversible** (G-6 ci-dessous) | ouvert |
| J3-13 | Étudier l'implémentation réelle des chunks et du paramètre `parent` dans la version épinglée : cadre commun, branchements internes, registres, entrées indirectes, interactions 0002-0010, compatibilité harnais et invariants | **fait** : rapport §11.6. Verdict : `parent` ne rattache rien dans v0.11.0 |
| J3-14 | **tenu** (rapport §11.8) : expérimentation bornée à `0x8365B530-0x8365B700`, état de référence reproductible, variantes A (actuelle), B (retrait ciblé des coupures injustifiées), C (rattachement au parent). Pas de retrait aveugle d'entrées nécessaires aux appels indirects. Vérification **dynamique** de `r1` et des non volatils, `r31` en particulier. Succès = chemin valide retrouvé **et** cadre libéré par le code d'origine | **fait** : variante C éprouvée sur deux zones, cadre libéré par le code d'origine (cinq sentinelles, aucune perte), aucune entrée retirée ; variante B non exercée car C a réussi et ne retire rien |
| J3-15 | Nouveau run B2 par le mécanisme existant, **sans réutilisation accidentelle** d'un run terminé ; aucun contrôle neutralisé ; prévenir le porteur quand le bureau doit être au repos | **fait** : trois runs neufs obtenus (identifiants distincts), aucun contrôle touché, aucune intervention nécessaire — le bureau était calme. Un essai a été refusé sur `repo-invalid` parce que je modifiais le dépôt pendant la répétition : ma faute, corrigée en consignant d'abord |
| J3-16 | Généralisation **sur preuve seulement**, avec une méthode de classification des amorces | **outil fait** : `tools/seed_audit.py`, six familles, 11 tests, câblé dans les contrôles ; appliqué à une seconde zone, qui s'est révélée n'être pas la cause. Aucune transformation massive engagée |
| J3-17 | Voie 2 en repli : elle doit **restaurer la sémantique du flot de contrôle d'origine**, non compenser une corruption de pile | ouvert |
| J3-18 | Corriger les conclusions périmées du §11.7 et les incohérences numériques ; distinguer mesuré, hypothèse et à démontrer ; conserver la branche, la PR en brouillon et toutes les protections ; aucune fusion | **fait** : §11.8 et §11.9 du rapport, numérotation 11.4-11.8 remise continue |

### Ce que l'étude a établi, et ce qu'elle impose

Dans ReXGlue v0.11.0, `parent` **ne rattache rien** : chaque entrée de `[functions]` devient un
nœud de fonction, un chunk est dans `known_functions`, donc il borne la marche de son parent,
et `chunks_by_parent` n'est jamais relu. `parent` n'apporte que trois exemptions de validation,
dont celle du contrôle de recouvrement — c'est elle qui rend la voie 1 *déclarable*.

La voie 1 demande donc **un correctif de SDK** : qu'un chunk cesse de borner son parent, et que
le parent soit déclaré sur son étendue réelle. Ce n'est pas un réglage de configuration.

Et elle n'est pas une préférence : la fuite nommée au §11.7 est un `bdnz` vers une adresse
**intérieure** d'un morceau voisin, qui n'est pas une entrée de fonction. Aucune émission
locale ne peut la corriger — on ne saute pas au milieu d'une autre fonction en C++. Le seul
remède fidèle est que les morceaux redeviennent une fonction.

### G-6 — dérogation locale à C-a

- **Objet** : dans la copie de test, déclarer `0x8365B530` sur son étendue réelle
  (`end = 0x8365B7F8`) et marquer les quinze amorces intérieures `parent = 0x8365B530`.
- **Portée** : cette seule zone, le temps de l'expérimentation J3-14.
- **Ce qui n'est pas fait** : aucune amorce n'est supprimée — les entrées restent résolubles
  pour un appel indirect, conformément à J3-14.
- **Réversible** : `b2_autofix forget` sur les entrées ajoutées ; l'original de
  `config/original/` n'est jamais touché, et la configuration du projet A n'est pas modifiée.
- **Ce qui ne change pas** : C-a pour tout le reste, D-007, D-015 (O3), G-3, G-4 (D-026),
  G-5 (D-027), M-1 (D-022). Aucune donnée propriétaire modifiée ni publiée.

## D-030 — Arbitrages J3-19 à J3-28

**Statut** : validés par le porteur le 2026-12-02, dans le cadre de D-025. Numérotation de
l'assistant, dérivée du mandat.

| N° | Arbitrage | État |
|---|---|---|
| J3-19 | Conserver **0011 et G-6 à titre expérimental** | tenu : marqués tels quels, réversibles |
| J3-20 | Vérifier les quatre constats de la revue indépendante et traiter les risques **avérés** | **fait** : les quatre sont réels. (1) exclusion globale des chunks → corrigée, l'exclusion est par **parent déclaré** ; (2) les tests portaient sur le texte émis → dit franchement, le harnais ne peut pas compiler-exécuter sa sortie ; (3) et (4) fenêtre de 64 entrées et chute non prouvée → remplacées par une **contiguïté mesurée** |
| J3-21 | Tests synthétiques : plusieurs parents indépendants, recouvrements, appels indirects vers les chunks, conservation du cadre | **fait** : cinq cas pour 0011 (dont « un chunk d'une autre fonction borne toujours celle-ci » et « deux parents gardent leurs chunks séparés »), plus la libération du cadre dans le même corps et la survivance du corps et de l'enregistrement du chunk |
| J3-22 | Aucune transformation massive des amorces | tenu : trois zones traitées, chacune sur preuve |
| J3-23 | Dix exécutions comparables, relevé complet, classement par famille, conservé en privé | **fait** : 10/10 une seule famille ; `baseline.json` et le binaire de référence conservés. **Correction** : mon affirmation de « non déterminisme » venait d'un binaire **instrumenté** |
| J3-24 | Diagnostic de la corruption de `r31` dans `sub_836BDF50` ; analyser aussi la lecture à `0x04` ; ne pas présumer une cause commune | **fait** : chaîne remontée jusqu'à `sub_8369C860`, dont une seconde sortie en milieu de corps saute dans un morceau qui rend la main sans épilogue. La lecture à `0x04` n'existe que sous sonde : causes **distinctes**, comme le mandat le supposait |
| J3-25 | Classifier les 48 retours muets restants, familles, portée, pertinence | **fait** : 49 occurrences, 35 corps ; **49/49 visent une adresse intérieure à un autre corps** ; 27 en blocs internes (morts après rattachement), 18 indéterminés, 4 dans une seule vraie fonction |
| J3-26 | Étudier les mécanismes de synchronisation pertinents | **fait** : hors cause sur cette frontière (dix essais, même fil, même offset) ; le traçage de 0005 reste en place |
| J3-27 | Vérifier la faisabilité de Xenia comme référence | **fait** : praticable (`nixpkgs#xenia-canary`, téléchargé, 261 Mio), périmètre juridique déjà validé, deux réserves posées ; non employée — la frontière a cédé sans elle |
| J3-28 | Poursuite autonome, plusieurs essais par correction, ne pas bloquer sur une dette sans rapport, relectures indépendantes, branche et PR en brouillon, aucune fusion | tenu : chaque correction validée sur trois essais au moins |

### Ce que ce cycle a produit

Le jeu passait de 1,3 s à 35 s au cycle précédent ; il **ne meurt plus** dans la fenêtre
observée : trois essais sur trois tournent 152 s jusqu'au minuteur, avec 2 min 28 de rendu
continu, une seule erreur GPU — à la terminaison — et aucune ligne critique.

Ce qui reste à établir est **ce que l'écran montre**. Je ne dois pas regarder l'image du jeu,
même localement : ce serait faire entrer une donnée propriétaire dans le modèle (D-007). Cette
observation revient au porteur.

## D-031 — Validation humaine du jalon J3, et arbitrages J4-01 à J4-10

**Statut** : jalon **J3 validé par le porteur** le 2026-12-02, sur observation directe de
l'écran. Arbitrages validés le même jour, dans le cadre de D-025. Numérotation de l'assistant,
dérivée du mandat.

### La validation, telle que le porteur l'a rapportée

- **Menu principal visible.**
- **Commandes apparemment fonctionnelles.**
- Audio **déformé**.
- Fluidité estimée à **environ 10 images par seconde**.
- **Message d'erreur** concernant l'accès au stockage pour la sauvegarde.

C'est la première observation visuelle du jeu d'origine depuis le début du portage. Elle est
rapportée telle quelle : l'assistant n'a pas regardé l'image et ne doit pas la regarder — faire
entrer l'image du jeu dans le modèle serait une donnée propriétaire (D-007).

**Ce que la validation ne clôt pas** : les défauts de stockage, d'audio et de performance ne
sont **pas** tenus pour résolus (J4-01).

### Ce que l'essai validé a aussi montré, mesuré après coup

L'exécution a duré **6 min 23 s** puis s'est arrêtée sur un `SIGSEGV` : lecture à l'adresse
invitée `0`, fil principal, `r3 = 0`, dans `sub_83036F90 +0x78`. Dans la minute qui précède,
**six** avertissements `XamAlloc: the title workspace has no room for 0x30 bytes`. Hypothèse de
travail, à démontrer : la zone de travail du titre s'épuise, `XamAlloc` rend un pointeur nul, le
jeu ne le vérifie pas — et c'est le même épuisement qui produit le message de stockage que le
porteur a vu. `XamFree` est implémenté et libère bien cette zone, donc la cause n'est pas une
libération absente du SDK.

| N° | Arbitrage | État |
|---|---|---|
| J4-01 | **Préserver** le binaire fonctionnel, son empreinte, sa configuration, sa version du SDK et les sorties B2 ; point de référence **reproductible et réversible** avant toute modification ; défauts non tenus pour résolus | **fait** : `tools/milestone.py`, jalon `j3-menu-2026-12-02` (commit `630d4c8`, SDK épinglé, 11 correctifs, binaires `fb99a4fc…`, 740 fichiers générés, configuration privée), 15 tests, `restore` met l'état précédent de côté au lieu de l'écraser |
| J4-02 | Diagnostiquer le message de stockage : services XAM, profils, sélection de périphérique, volumes virtuels, chemins de sauvegarde, droits, fonctions non ou partiellement implémentées | en cours |
| J4-03 | **Ne jamais simuler** une réussite de sauvegarde ; les sauvegardes restent dans le dossier privé, indépendantes des données d'origine | tenu |
| J4-04 | Aller jusqu'au **premier match jouable** : choisir deux équipes, charger, jouer ; relever les obstacles des menus, des chargements et du moteur ; prévoir des validations humaines intermédiaires | ouvert |
| J4-05 | Trouver la cause réelle de la **déformation audio** : décodage XMA, fréquences, canaux, tampons, synchronisation, fichiers AST manquants ; dire si elle dépend des performances ou non | ouvert |
| J4-06 | **Référence de performance mesurée** sur la machine du porteur : images par seconde et temps de trame, CPU par fil, GPU, attentes, appels graphiques, coût de la journalisation répétitive, coût éventuel de G-5, points chauds | ouvert |
| J4-07 | **Ne pas présumer** que G-5 est responsable ; aucune optimisation architecturale majeure sans mesure | tenu |
| J4-08 | Analyser les **12 608 signalements** de constante de texture invalide : origine, fréquence réelle, conséquences ; **ne pas masquer** les avertissements pour gagner de la vitesse | ouvert |
| J4-09 | Poursuivre chunks, retours muets et corruptions de registres **quand ils affectent des chemins exécutés** ; relectures contradictoires et tests de non-régression | ouvert, permanent |
| J4-10 | Gouvernance : harnais, données d'origine intactes, données privées hors du dépôt, périmètre juridique, commits publiés, PR 43 en brouillon, **aucune fusion sur `main`** | tenu, permanent |

## D-032 — Essai utilisateur J4, anomalie CI, et travaux à instruire

**Statut** : mandat du porteur du 2026-12-03, dans le cadre de D-025. Numérotation de
l'assistant.

### A — Essai utilisateur autorisé

Lancement autorisé du binaire corrigé **au commit `ec3c1f3`**, fenêtre laissée ouverte, pour
vérifier : disparition du message de stockage ; création, chargement et persistance d'une
sauvegarde ; fluidité réelle des animations ; qualité audio ; présence des éléments graphiques ;
navigation et commandes ; sélection des équipes ; chargement et déroulement d'un premier match.
Diagnostics conservés, sans instrumentation excessive. **Binaire non modifié pendant l'essai.**

Empreintes de l'essai, vérifiées : `wc2010` `3f63c34e501d6c3a…`, `libwc2010_fifadllzf.so`
`6d8c1355dd9bb84d…`, identiques au jalon `j4-draws-2026-12-03`.

**Ce que l'essai a donné** : quatre fenêtres, quatre plantages au **même point**, registres
identiques à chaque fois (`r1 0x7018D610`, `lr 0x830380A8`, `r3 = 0`, lecture de l'adresse
invitée 0 dans `sub_83036F90 +0x78`), deux secondes après

```
E filesystem no mount covers 'rmcsave:'
W kernel     NtCreateFile failed path='rmcsave:\' -> 0xc0000034
```

Le titre ouvre son volume de sauvegarde par son nom, rien n'y est monté, l'ouverture ne rend
rien, et il lit à travers. Aucun conteneur de sauvegarde n'a été créé pendant l'essai, donc
`CreateContent` n'a jamais été atteint. **La validation fonctionnelle du stockage est donc
bloquée par ce défaut**, qui n'est pas celui corrigé par 0016 : aucun échec de zone de travail
n'apparaît dans ces journaux.

### B — Anomalie CI, tranchée avec preuves

Échec signalé par la revue indépendante sur le SHA `ec3c1f39…` : CI nº 138, run 46992130901,
job `linux-x86_64`, 2 269 tests sur 2 270, test 2086 « Many threads read the guest clock while
it is reconfigured », `clock_test.cpp:143`, `CHECK( reads.load() > 0 )` → `0 > 0`.

**Cause établie : le protocole de mon propre test**, ni l'ordonnancement comme hasard, ni un
défaut de 0012. Le test lançait quatre lecteurs puis le rédacteur aussitôt ; les deux cents
reconfigurations du rédacteur durent 42 à 78 µs sur cette machine, bien moins que le démarrage
de quatre fils. Reproduit par un banc autonome sur le même code : libre sur tous les cœurs, 0
tour vide sur 40 mais **un tour descendu à quatre lectures** — le test ne testait presque rien
même quand il passait ; **épinglé sur un seul processeur, 39 tours vides sur 40**.

**Correctif minimal** : le rédacteur attend que chaque lecteur soit entré dans sa boucle, et
chaque lecteur lit au moins une fois. Résultat : 0 tour vide sur 40 dans les deux
configurations, 48 178 lectures au pire sur un seul processeur. **Aucune assertion affaiblie,
aucun test désactivé** : `reads > 0` demeure, et `reads >= une par lecteur` est ajouté.

**Et le banc a trouvé un défaut réel de 0012 que le test ne voyait pas.** Un rédacteur se
réancre sur l'instant où il passe ; un lecteur qui détenait l'ancien ancrage et lit l'horloge
hôte après cet instant calcule avec l'ancien rapport — et si le nouveau rapport est le plus
lent, sa réponse est en avance sur toutes les lectures suivantes : le temps invité **recule**.
La forme accumulative que 0012 remplace ne pouvait pas le faire. Seize lecteurs contre deux
mille reconfigurations, trois répétitions : **37, 45 et 34 occurrences avant, 0 après**.
Correctif : un compteur de génération porté à une valeur impaire **avant** que le rédacteur lise
l'horloge et à une valeur paire après publication, le lecteur recommençant s'il bouge. Le chemin
de lecture n'écrit toujours rien de partagé.

### C — Travaux à instruire

| N° | Arbitrage | État |
|---|---|---|
| C-1 | **Textures** : remonter au producteur des deux constantes et établir l'origine des bits de type anormaux ; §6 reste partiellement ouvert | ouvert |
| C-2 | **Performances** : distinguer fréquence de présentation, renouvellement effectif du contenu, cadence des animations et cadence de simulation ; **les 60 images présentées ne valent pas validation de la fluidité** | ouvert |
| C-3 | **Audio** : poursuivre après le retour utilisateur | en attente du retour |
| C-4 | **G-5** : le coût non isolé reste consigné comme dette technique | consigné |
| C-5 | **`db16cyc`** : régénération **reportée** jusqu'à un mandat explicite et une fenêtre de disponibilité de la machine | reporté |

### D — Gouvernance

Description de la PR 43 à actualiser (elle présente encore l'état J3). Distinguer faits mesurés,
hypothèses, validations utilisateur et défauts résiduels. Conserver les trois jalons
restaurables et les protections des données privées. Aucune nouvelle génération, aucune
modification des données originales, aucun affaiblissement du harnais, aucune fusion sur `main`,
PR 43 en brouillon.

## D-033 — Arbitrages J4 : contrôle statique par chaîne et politique de temporisation 0020

**Statut** : **validés par le porteur le 2026-12-03** ; mise en œuvre et validation technique
à réaliser. Dans le cadre de D-025 et D-032. Les identifiants C1–C5 et E1–E3 sont ceux
du formulaire d'arbitrage du porteur ; ils ne remplacent pas les travaux C-1 à C-5 de D-032.

Sources : `docs/J4_STATIC_CHECK_FEASIBILITY.md`, §7 ; `docs/reports/J2_D025_RESULT.md`, §15.4 ;
validation explicite du porteur après revue indépendante de `770d569`.

### C — Contrôle statique général

| N° | Choix validé | État |
|---|---|---|
| C1 | A — Registres non volatils et équilibre de pile, par chaîne | à mettre en œuvre |
| C2 | A — Outil d'investigation dans un premier temps | à mettre en œuvre |
| C3 | A — Reconstruction depuis le code généré existant | à mettre en œuvre |
| C4 | A — Conserver le stock, prioriser les chemins exécutés et surveiller les nouvelles anomalies | à mettre en œuvre |
| C5 | A — Accepter et documenter explicitement les chemins non analysables | à mettre en œuvre |

L'analyse est en lecture seule sur le code généré existant, avec tests synthétiques publics
et résultats spécifiques au titre conservés en privé. Elle distingue les candidats bruts,
les violations démontrées dans le modèle analysé, les faux positifs démontrés et les chemins
indéterminés ; elle ne confond pas un saut en queue avec une restauration prouvée.
Le classement par chemin exécuté sert à prioriser, non à déclarer le reste sain.
Le suivi différentiel est informatif ; aucun nouveau seuil bloquant ni transformation massive
du stock n'est autorisé par cette décision. Toute promotion en barrière de non-régression,
extension du périmètre ou modification du générateur demande un arbitrage distinct.

### E — Correctif 0020

| N° | Choix validé | État |
|---|---|---|
| E1 | A — Réglage global | retenu ; validation technique à compléter |
| E2 | A — Délai nul par défaut | retenu ; validation technique à compléter |
| E3 | A — Inscrire explicitement le réglage dans la configuration de lancement et les journaux | à mettre en œuvre |

Conserver 0020 et le réglage global `kernel.deferred_overlapped_delay_ms`, à zéro par défaut,
y compris pour les dialogues, sans délai particulier par famille. Préserver la possibilité
de restaurer l'ancien délai de 100 ms par configuration. Tracer la valeur effective sans
données privées. Ce choix ne vaut ni validation du contrat complet de complétion asynchrone,
ni résolution du plantage interactif, ni validation de la sauvegarde de bout en bout.

### Périmètre et gouvernance

Ces huit décisions ne valent pas autorisation de reconstruire le SDK, de relier l'hôte,
de lancer une campagne de charge pendant l'essai utilisateur ou de régénérer le code invité.
L'autorisation de reprendre les constructions reste distincte. Préserver les quatre jalons
restaurables, D-007, les protections du harnais, les données originales et privées,
la PR 43 en brouillon et l'absence de fusion sur `main`. J4 reste non validé ;
le premier match jouable reste la priorité. Les réserves de la revue indépendante et la sonde
privée des registres restent à traiter selon les mandats correspondants.

## G-7 — Dérogation locale à C-a : rattachement des fragments de `sub_83030C88`

**Statut** : **autorisée par le porteur le 2026-12-03**, dans le cadre de D-025, D-029 (voie 1) et
D-033. Dérogation **locale** à C-a, **limitée à la région `0x83030C88`–`0x83030F48`**. Même forme
que G-6, étendue à une seconde région.

### Pourquoi

Le plantage interactif du jalon J4 a une cause mesurée (rapport §17) : `sub_83030C88` alloue
`stwu r1,-224(r1)` et **rend la main sans libérer**, parce que deux mots adjacents des données du
jeu — `data @0x824D1D28` et `0x824D1D2C`, la forme d'une **table de saut** — pointent au milieu
d'elle et la font découper en trois corps. Le premier porte un `return` nu, une sortie sans
épilogue ; le troisième porte la libération des 224 octets. Son appelante `sub_83035C50` hérite du
déséquilibre, les registres non volatils sont restaurés depuis la mauvaise mémoire, et
`sub_83036F90` lit l'adresse invitée 0.

Preuves conservées dans le dossier privé (`evidence/g7-224-byte-loss/`) : deux exécutions de la
sonde mesurant `-224 octets`, et une exécution de contrôle sans entrée, 300 s, sans déséquilibre.

### Ce qui est déclaré

Dans la surcharge privée du module, **sans supprimer aucune amorce** :

```toml
0x83030C88 = { end = 0x83030F48, name = "sub_83030C88" }
0x83030EB0 = { name = "sub_83030EB0", parent = 0x83030C88 }
0x83030ED0 = { name = "sub_83030ED0", parent = 0x83030C88 }
```

L'`end` explicite du parent est nécessaire, comme en J3 : sans lui la normalisation abaisse
l'étendue au premier start suivant. Les deux morceaux restent déclarés dans le fichier des
amorces : ils conservent **leur corps et leur enregistrement**, donc les deux entrées indirectes
de la table de saut continuent de résoudre (exigence J3-14, couverte par les tests de 0011).

### Ce que la décision n'autorise pas

Aucune suppression d'amorce, aucune modification du générateur, **aucun correctif SDK compensant
artificiellement le décalage de pile** — c'est le code d'origine qui doit rendre son cadre. Aucune
autre région, aucun autre travail dans la même régénération : ni `db16cyc`, ni G-5, ni d'autres
amorces, ni d'autres optimisations.

### Conditions de validation

Les cinq du rapport §17.5 : différentiel `chain_audit` sans violation nouvelle ; `r1` équilibré
mesuré par la sonde ; le scénario START franchit l'écran ; suite SDK verte et CI GitHub verte sur
le SHA soumis ; jalon restaurable. Jalon de référence **avant** régénération :
`j4-before-g7-2026-12-03` (commit `e94e5c4`, 20 correctifs, arbre généré `f823209b…`).

## D-034 — Validation humaine après G-7 : menus, navigation, sélection des équipes

**Statut** : **validation humaine du porteur, 2026-12-03**, après l'application de G-7 et la
régénération ciblée. Rapportée telle quelle ; l'assistant n'a pas regardé l'image (D-007).

### Ce que le porteur a constaté

- **Accès au menu principal réussi.** L'écran de sauvegarde automatique est franchi.
- **Navigation fonctionnelle.**
- **Graphismes et animations des menus fluides.**
- **Sélection des équipes réussie.**
- **Lancement du match réussi.**
- **Arrêt du jeu pendant l'écran de chargement du match** (« les petits points »).
- Saccades toujours présentes.
- **Vidéo de démonstration ou d'entraînement saccadée, contrairement aux menus.**

### Ce que cela établit

G-7 a **franchi la frontière du jalon J4** : le défaut mesuré au §17 — les 224 octets de cadre
jamais rendus par `sub_83030C88` — était bien ce qui arrêtait le jeu à l'écran de sauvegarde. Le
jeu va désormais jusqu'au **chargement d'un match**, ce qui franchit la navigation, la sélection
des équipes et le lancement.

**Ce que cela ne clôt pas** : le premier match jouable n'est pas atteint ; les saccades
subsistent ; une **nouvelle frontière** apparaît au chargement, et elle n'est pas présumée de la
même famille — mesure au rapport §18.

### Point remarquable pour la suite

Le porteur distingue **menus fluides** et **vidéo saccadée**. C'est une observation que la mesure
doit respecter : les deux ne peuvent pas avoir la même explication si l'un est fluide et l'autre
non.

## D-035 — Option B : énumérer la famille avant de corriger, et G-8

**Statut** : **validée par le porteur le 2026-12-03**, dans le cadre de D-025, D-029, D-033 et
D-034. Elle arbitre la méthode, pas encore les corrections.

### Ce qui est décidé

Le porteur retient l'**option B** : énumérer d'abord les régions qui présentent le **défaut
structurel** mesuré trois fois — en J3, en G-7 et maintenant dans la région `sub_833AD4C8`
(**G-8**) — puis soumettre un **lot borné de corrections individuellement justifiées** avant toute
application.

Conditions posées :

1. **Traiter les réserves S1 à S4**, et notamment **S3** : définir ce qui fait qu'une
   conservation de registre non volatil est *démontrée*, et non supposée depuis des ensembles.
2. **Utiliser les défauts historiques de J3 et de G-7 comme cas de référence** du détecteur.
3. **Vérifier l'origine et l'étendue des fragments de la région `sub_833AD4C8`** (G-8).
4. **Rechercher les autres régions** présentant le même défaut structurel.
5. **Constituer un lot borné**, en **privilégiant les chemins exécutés**.
6. **Soumettre la liste, les preuves, les risques et les corrections proposées avant application.**
7. **Si l'investigation devient disproportionnée, revenir à l'option A**, limitée à G-8.

### Ce qui n'est pas autorisé

**Aucune régénération du code invité avant l'arbitrage du porteur sur les régions retenues.** Les
cinq jalons, le harnais et les protections existantes sont conservés. Aucune fusion sur `main`.

### Le défaut structurel, tel qu'il faut l'énumérer

Une **chaîne de fragments** — une fonction d'origine découpée par des amorces — où :

- un registre non volatil est **sauvegardé dans un morceau** et **restauré dans un autre** ;
- les morceaux sont reliés par des **sauts en queue**, parfois en **cycle** (la boucle de la
  fonction d'origine) ;
- et **au moins une sortie ne passe pas par la restauration** — ou, pour la variante G-7, par la
  libération du cadre.

Les trois occurrences connues :

| | région | ce qui n'est pas rendu | correction |
|---|---|---|---|
| J3 / G-6 | `0x8365B530` | cadre de 400 octets, `r31` | *chunks* du parent |
| G-7 | `0x83030C88` | cadre de 224 octets | *chunks* du parent |
| **G-8** | `0x833AD4C8` | **`r30` et `r31`** | *chunks* du parent, à arbitrer |

### Priorité

**Le premier match jouable, non l'exhaustivité du contrôle statique.** L'énumération sert à
borner un lot de corrections, pas à produire un audit complet du module.

## G-8 — Dérogation locale à C-a : rattachement des fragments de `sub_833AD4C8`

**Statut** : **autorisée par le porteur le 2026-12-03**, au titre du repli sur l'option A prévu
par D-035, **exclusivement pour cette région**. Même forme que G-6 et G-7, troisième et dernière
région autorisée à ce jour. Dérogation **locale** à C-a, limitée à
`0x833AD4C8`–`0x833AD590`.

### Pourquoi

Le jeu atteint désormais le chargement d'un match (D-034) et s'y arrête : lecture de l'adresse
invitée `0x00000009` dans `sub_833AD590`, qui calcule `(valeur << 2) + r31` où `r31` devrait être
la base d'une table de pointeurs de fonctions (`0x8356C8FC`, posée par la fonction elle-même) et
vaut **1**. Entre cette pose et la lecture fautive il y a **un seul appel** : `bl 0x833ad4c8`.
Donc `sub_833AD4C8` n'a pas rendu `r31` ; au plantage `r30 = 5` et `r31 = 1`, les valeurs de
travail d'une boucle.

La fonction d'origine sauvegarde `r30` et `r31` à l'entrée, mais ses sorties sont réparties sur
deux fragments, et les morceaux `0x833AD520` et `0x833AD504` **se renvoient l'un à l'autre** : la
boucle de la fonction d'origine est devenue un **cycle de sauts en queue**. `sub_833AD520` ne
porte que des restaurations et dépend de la sauvegarde faite par le parent. Sur le chemin
emprunté, la main revient sans elles. Rapport §18.4 et §19.

### Origine des fragments, établie

| adresse | origine |
|---|---|
| `0x833AD4C8` | découverte par le générateur : vrai début de fonction |
| `0x833AD504` | **notre propre surcharge autofix** (étape `seed`/`bound` de J2–J3) |
| `0x833AD520` | moisson de pointeurs, `# code lis @0x83318440` — plausiblement une cible indirecte |

Les trois fragments **pavent exactement** la région : 60 + 28 + 112 = **200 octets**.

### Ce qui est déclaré

```toml
0x833AD4C8 = { end = 0x833AD590, name = "sub_833AD4C8" }
0x833AD504 = { name = "sub_833AD504", parent = 0x833AD4C8 }
0x833AD520 = { name = "sub_833AD520", parent = 0x833AD4C8 }
```

**Aucune amorce supprimée.** Les deux morceaux gardent leur corps et leur enregistrement : le
branchement direct vers `0x833AD504` devient un saut interne partageant le cadre, et
`0x833AD520` reste résoluble pour un appel indirect.

### Ce que la décision n'autorise pas

Aucune autre région, aucune optimisation, aucune suppression d'amorce, aucune modification du
générateur, aucun correctif SDK compensant le défaut. L'option B reste un **chantier
complémentaire**, pas un préalable.

### Conditions de validation

Conservation effective de `r30` et `r31` ; équilibre du pointeur de pile ; restitution de la
boucle d'origine ; sauts en queue devenus branchements internes ; épilogues accessibles ; entrées
indirectes conservées ; aucune sortie prématurée nouvelle ; différences de code généré hors
région ; contrôles B2, suite SDK et CI GitHub sur le SHA soumis.

## D-036 — Validation humaine G-8 : le premier chargement de match est franchi

**Statut** : **validation humaine du porteur, 2026-12-03**, après G-8. Rapportée telle quelle ;
l'assistant n'a pas regardé l'image (D-007).

### Ce que le porteur a constaté

- **Le match démarre.**
- Nombreux **glitches graphiques**, notamment des **clignotements dans les tribunes**.
- Un **écran noir** pendant la séquence d'introduction — soupçon de la séquence où les entraîneurs
  se serrent la main, **sans certitude**.
- **Le terrain apparaît**, caméra au centre au moment de l'engagement.
- **Les minutes du match défilent.**
- **Rien ne bouge sur le terrain.**
- Les commandes ne produisent **aucun effet observable**.
- Les saccades audio persistent.

### Ce que cela établit

G-8 a franchi le chargement du match : la perte de `r30`/`r31` par `sub_833AD4C8` était bien ce
qui arrêtait le jeu. **Vérifié dans les traces** : la sonde, désormais armée sur tous les chemins,
ne rapporte **aucune perte de registre** et **aucun déséquilibre** autre que le couple bénin déjà
connu ; `sub_833AD4C8` n'apparaît **pas une seule fois** dans ses signalements.

### Ce que cela ne clôt pas

**J4 n'est pas validé.** Le chargement est franchi, le match **n'est pas jouable**. Trois chantiers
ouverts, mesurés au rapport §21 : la simulation figée (priorité absolue), les clignotements des
tribunes, et l'écran noir avec les saccades audio.

Jalon restaurable créé après G-8 : `j4-g8-match-2026-12-03`.

## D-037 — Cycle de vie des processus du harnais, et retrait de l'injection globale

**Acceptée** le 2026-12-04, à la suite de l'incident INC-001 (`docs/INCIDENTS.md`), signalé par le
porteur et non détecté par le harnais. Numérotée D-037 après correction : les numéros 027 et 028
étaient déjà pris par G-5 et par les arbitrages J3-01 à J3-11, et la table récapitulative, qui
s'arrêtait à D-026, ne le montrait pas.

### Ce qui est décidé

Tout processus lancé par le harnais de pilotage est enregistré par son **PID exact**, toute attente a
un **délai maximal**, aucune attente ne repose sur un motif de nom de processus susceptible de la
désigner elle-même, et les enfants sont nettoyés en sortie normale, en erreur et sur interruption.
La mise en œuvre est `tools/harness/drive_guard.sh`, vérifiée par le contrôle
`drive-guard-selftest` de `nix flake check` — douze cas, tous des chemins d'échec.

L'injection globale de commandes par `ydotool` est **retirée**. Le refus est inscrit dans le code du
garde, et non seulement dans un document : `guard_ydotoold_start` et `guard_inject` rendent 2 sans
`GUARD_ALLOW_YDOTOOL=1`, et un cas de test vérifie ce refus. Une injection dont la destination ne peut
pas être vérifiée est refusée, la vérification exigeant que le processus du jeu soit vivant **et** que
la fenêtre focalisée lui appartienne.

### Ce que la décision n'autorise pas

Aucun lancement automatisé du jeu, aucune injection, aucune modification des paramètres de sécurité
du système, jusqu'à l'arbitrage des options de `docs/J4_DRIVE_HARNESS_OPTIONS.md`. Les
investigations statiques se poursuivent.

### Pourquoi la règle porte sur la classe et non sur les cinq processus

Le défaut n'était pas un oubli d'arrêt. Chaque script avait été écrit pour l'exécution qui réussit :
une attente sans délai maximal reste invisible tant que ce qu'elle attend finit par arriver. Et le
harnais, qui contrôle avec soin les écritures, les modes, les objets de mémoire partagée et les
données propriétaires, ne regardait pas une seule fois les processus qu'il avait lancés. La règle
porte donc sur le cycle de vie, pas sur un incident.

## D-038 — Dispositif de pilotage du titre : O-3 retenue

**Acceptée** le 2026-12-04, sur la base de `docs/J4_DRIVE_HARNESS_OPTIONS.md`.

| Option | Arbitrage du porteur |
|---|---|
| **O-3** — interface privée de pilotage de l'hôte | **Validée** |
| **O-4** — session graphique de test isolée | **Reportée** ; conserver les conditions graphiques actuelles |
| **O-1** — manette virtuelle par `uinput` | **Définitivement écartée pour ce projet** |
| **O-2** — manette virtuelle interne à SDL | **Conservée en repli**, sans implémentation immédiate |

### Ce que cela autorise

L'implémentation d'un pilote HID privé **exclusivement interne au processus du jeu**, la
reconstruction du SDK et de l'hôte, et les tests synthétiques.

### Ce que cela n'autorise pas

La reprise des lancements et des navigations automatisés, qui reste soumise à validation après revue
indépendante du dispositif. `ydotool` n'est pas réintroduit, et O-4 ne doit pas être mise en œuvre :
les conditions graphiques actuelles sont conservées pour ne pas déplacer la référence des mesures en
cours sur les valeurs non numériques.

### Conséquence sur O-1

Écartée définitivement, elle cesse d'être une branche à maintenir : la bibliothèque de pilotage ne
doit contenir aucun chemin vers un périphérique d'entrée global, et le harnais doit le vérifier
plutôt que le documenter.

## D-039 — Harnais de pilotage réduit : le cycle de vie confié à systemd

**Acceptée** le 2026-12-05, sans attendre un quatrième refus de revue.

### Pourquoi

Trois revues indépendantes du harnais complet ont chacune trouvé au moins un chemin par lequel il
rapportait une machine propre au-dessus d'un processus qu'il avait laissé tourner. Le dernier défaut
trouvé avait été **créé** par la correction du précédent. La difficulté n'était pas une suite de
maladresses : prouver dans un shell qu'un PID, un groupe de processus, une unité et un inode sont
encore ceux qu'on a enregistrés demande des garanties qu'un script ne peut pas tenir.

### Ce que le harnais fait désormais

Quatre verbes : **créer**, **enregistrer**, **arrêter**, **constater**. Le cycle de vie appartient à
systemd.

Ce qu'il ne peut plus faire — par absence de code, non par consigne : envoyer un signal à un PID ou
à un groupe de processus, parcourir des descendants pour les terminer, supprimer un fichier ou une
socket, et se replier vers un confinement plus faible. Un contrôle du harnais le vérifie.

### Les points qui rendent cela sûr

| | |
|---|---|
| cgroup dédié **obligatoire** | sans gestionnaire de session utilisable, le lancement est **refusé** : il n'existe pas de mode plus faible |
| identifiant unique de session | dans le nom de chaque unité |
| **intention enregistrée avant** la création du scope | la fenêtre entre demander et savoir est la seule où ce shell peut mourir en laissant quelque chose ; une intention sans unité est un constat qu'une personne tranche |
| délai porté par **systemd** | `RuntimeMaxSec` sur le scope. **Mesuré** : un scope lancé avec `RuntimeMaxSec=5` a été terminé par systemd alors que son script de pilotage avait été tué par `SIGKILL`, donc sans aucun gestionnaire de signal pour agir |
| état inconnu | le registre est conservé, le défaut signalé, et la session suivante **refusée** |
| sockets | jamais supprimées : celui qui les crée les retire, et le harnais ne fait que constater |

### Ce que cela n'autorise pas

Le premier essai réel reste conditionné à une revue indépendante favorable de cette architecture
réduite et à la réussite des contrôles. Aucune navigation autonome prolongée. Le pilote O-3 n'est pas
rouvert : il est conservé tel quel, et seul un défaut concret le ferait reprendre.

### Ce qui est archivé, et non supprimé

`tools/harness/archive/` conserve le harnais complet et sa suite. Les fiches d'incident renvoient à ce
code ; l'effacer rendrait illisibles les réserves H8 à H14, HID-01 à HID-04, R1 à R3, F1 à F14 et
D1 à D3. Les cas de régression portant sur des propriétés conservées ont été repris dans la nouvelle
suite ; ceux portant uniquement sur les mécanismes retirés restent là-bas.

## D-040 — Identification dynamique des émetteurs de la route A

**Décidée le 2026-12-05 par le porteur**, sur l'option 1 des deux soumises au terme du §63.

### Ce qui la motive

Le §63 a mesuré que `sub_827399C0` alimente la route B, qui a porté 58 064 208 mots sans un seul qui
ne soit un nombre. L'hypothèse du dépassement de longueur de tampon n'est pas réfutée en général :
elle est **privée de son sujet** pour cet émetteur, et doit être revisée vers ce qui alimente la
route A. Trois recherches statiques exhaustives n'ont pas su nommer cet émetteur, les bases
contaminées étant calculées à l'exécution.

### Ce qui est décidé

| | |
|---|---|
| Piste retenue | instrumenter l'anneau de commandes et la fonction de réservation du titre, et joindre les deux par mesure |
| Route B | **dépriorisée** dans les conditions mesurées ; l'étude de ses tampons et de son allocateur reste reportée |
| Portée | observer **toutes** les formes qui touchent le bloc de constantes flottantes — contaminées comme propres — et non seulement c64 à c223 |
| Fiabilité | une correspondance d'adresse seule ne suffit pas : espaces physique et virtuel, alias, retours au début de l'anneau, réutilisation des adresses, tampons indirects, réservations à plusieurs paquets, ordre temporel et événements perdus sont traités par du code et non par des précautions de rédaction (§64.3) |
| Rôles | réservataire, émetteur effectif et producteur des données sont distingués, et le producteur n'est **pas** observé par cet instrument (§64.2) |
| Essai | un seul lancement, dix minutes au plus arrêt compris, cgroup obligatoire, pilote O-3 désactivé, navigation personnelle du porteur |

### Ce qui change dans la conduite de l'essai

Le marqueur de géométrie articulée **ne déclenche plus rien**. Il ne démontre ni l'apparition des
joueurs ni le début du match : lors de l'essai précédent il s'est déclenché à 17:24:52 et le
minuteur de soixante secondes qu'il armait a arrêté le jeu à 17:25:56, ce que le porteur a perçu
comme un plantage au coup d'envoi. La fenêtre de collecte commence désormais quand **le porteur**
signale le coup d'envoi, et rien d'autre ne ferme le jeu avant le budget.

### Ce que cela n'autorise pas

Aucun nouveau chantier de navigation automatisée. Aucune correction spéculative des longueurs de
tampon. Aucune présomption de dépassement de tampon, d'erreur de calcul vectoriel ni de corruption
des transformations du squelette : le mandat l'interdit explicitement, et la mesure est là pour
trancher.

## D-041 — Remontée vers le producteur des constantes invalides

**Décidée le 2026-12-05 par le porteur**, après l'essai du §65.

### Ce qui la motive

La jointure de D-040 n'a produit **aucune attribution**. Les trois causes sont mesurées (§65.1) :
le journal gardait 0,24 seconde d'historique pour 8 500 réservations par seconde, la fonction
instrumentée n'est pas l'allocateur du flux de constantes — 99 % de son trafic est un chargement de
shader par dessin — et les correspondances d'adresse restantes sont fortuites.

Savoir quelle fonction écrit le paquet n'explique plus rien : le paquet transporte ce qu'il reçoit.

### Ce qui est décidé

| | |
|---|---|
| Recherche générale des émetteurs | **suspendue** |
| Priorité | inspection des tampons sources de `sub_827399C0` par le chemin physique |
| Niveau de preuve | le passage au niveau 2 du §65.2 est **retiré** ; les trois niveaux restent distincts et quatre origines restent ouvertes — initialisation volontaire, propagation, réutilisation de données contaminées, erreur de recompilation |
| Correspondance | établie **par le contenu** et non par la forme ni par l'adresse |
| Identification des écrivains | **conditionnelle** : seulement si les sources sont contaminées *et* la correspondance démontrée, et bornée — pas de surveillance exhaustive de la mémoire |
| Allocateur, `vector_math = exact` | restent reportés |

### Ce que cela n'autorise pas

Aucune correction spéculative. Aucun remplacement des NaN par zéro ni par une matrice identité.
Un seul essai réel après confirmation de disponibilité : dix minutes, cgroup obligatoire, O-3
désactivé, navigation manuelle du porteur, 120 secondes de collecte après son signalement explicite
du coup d'envoi.

## D-042 — `vector_math = fast` crée des NaN que la console n'avait pas

**Constat du 2026-12-06, travail de nuit autonome. Aucun arbitrage pris : il appartient au
porteur.**

### Ce qui est mesuré

Le générateur de code offre deux émissions pour neuf instructions vectorielles flottantes, et le
défaut est `kFast`, documenté ainsi dans `src/codegen/config.h` : *« Host SSE arithmetic, rounding
and denormal results differ from the guest. »*

Le code invité de cette génération contient **3 995 `vmsum3fp128`/`vmsum4fp128`** et
**2 960 `vrsqrtefp`**, et **aucune instruction en mode exact**.

Sur huit millions d'essais déterministes, la seule différence entre les deux côtés étant l'émission
du produit scalaire, `1 - produit_scalaire(v, v)` sur un vecteur unitaire est **strictement négatif
du côté rapide et nul du côté Xenon** 209 fois pour `vmsum3fp128` — une fois sur 38 277 — et jamais
l'inverse. La racine carrée de ce négatif donne `0xFFC00000`, l'une des deux seules valeurs que le
§65 a trouvées dans les tampons de constantes.

Et `vrsqrtefp` d'un négatif rend `0xFFC00000` en mode rapide contre `0x7FC00000` sur le Xenon : le
bit de signe seul, sur les quatre entrées négatives essayées.

### Ce qui n'est pas démontré

Qu'un seul de ces 6 955 sites se trouve dans le chemin qui remplit les constantes c64 à c223.
Aucune analyse statique ne l'établira : il faut la mesure. Et rien ne démontre que corriger le mode
ferait apparaître les joueurs.

### L'arbitrage en attente

Le mandat J4-20 interdit explicitement l'activation de `vector_math = exact` pour une nouvelle
génération. Elle n'a donc **pas** été faite, ni préparée. C'est désormais l'arbitrage le plus
chargé de conséquences du dossier :

| | |
|---|---|
| Portée minimale | `vmsum3fp128`, `vmsum4fp128`, `vrsqrtefp` — les trois que la mesure incrimine |
| Coût | une régénération complète du code invité, et le mode exact est plus lent par construction |
| Risque | une régénération change tout le code invité ; les huit jalons sont la protection |
| Ce que cela testerait | si les joueurs apparaissent, la cause est établie ; sinon, le §67 reste un défaut réel mais pas la cause |
| Alternative moins coûteuse | poursuivre l'essai de mesure prévu, qui dira d'abord si les tampons sources sont contaminés (§68.2) |

Ma recommandation est de faire l'essai de mesure d'abord : il est déjà prêt, il coûte dix minutes,
et il distingue les protocoles 1 à 4 du §68 avant d'engager une régénération.

## D-043 — Arbitrages de sortie du mode nuit

**Décidés le 2026-12-06 par le porteur**, au vu des §67 à §69.

| | Arbitrage |
|---|---|
| A1 | correctif 0051 **conservé** |
| A2 | essai de mesure physique **autorisé** |
| A3 | journal des réservations 0047–0048 **désactivé sélectivement**, sans suppression du code ni des tests |
| A4 | autres instruments utiles **conservés** |
| A5 | régénération en mode exact **reportée** |
| A6 | étude de l'allocateur **reportée** |
| A7 | navigation manuelle **maintenue** |

### Ce qui est fait au titre de A3

Deux constantes, une de chaque côté : `kReservationJoinEnabled` dans le processeur de commandes et
`kPublishToJournal` dans la sonde. Les deux à faux. Le code, les vingt cas synthétiques et le
rapport restent compilés ; seuls la publication et la recherche cessent. Et les deux rapports
disent désormais que la jointure est **arrêtée**, pour que des zéros ne se lisent pas comme une
mesure.

Ce que cela rend : 0,8 ms par seconde et 2,6 millions de prises de verrou par essai. Ce que cela ne
perd pas : le recensement des réservataires côté invité, qui est une mesure en soi — il a nommé les
cinq sites qui réservent et leurs tailles, et c'est lui qui a établi que `sub_827337C8` n'est pas
l'allocateur du flux de constantes.

### Ce qui est ajouté au titre de A1, sur réserve du porteur

Le test de dépaquetage de 0051 reproduisait la règle **dans le test** puis s'interrogeait lui-même.
La réimplémentation est retirée, la limite est écrite dans le test, et l'autre moitié du
raisonnement est désormais éprouvée en faisant **tourner le générateur de code** et en lisant ce
qu'il écrit (correctif 0052). Voir §70.1.

### Les quatre questions à ne pas confondre

Le §70 les sépare : la divergence entre les deux implémentations du SDK est **acquise** ; la
conformité au matériel Xenon n'est **pas** établie et est hors de portée ici ; l'exécution de ces
instructions dans le chemin graphique concerné n'est **pas** établie ; leur responsabilité dans
l'absence des joueurs n'est **pas** établie.

### Ce qui reste interdit

Aucune régénération du code invité. Aucune correction spéculative. Le protocole comparatif du §71
est un document : aucune génération n'est faite ni préparée, et l'autorisation sera demandée après
les résultats de l'essai de mesure physique.

## D-044 — Fiabilisation des mesures et phases

**Décidée le 2026-12-06 par le porteur**, après l'essai du §73.

### Ce qui la motive

L'essai autorisé a réussi tous ses contrôles et n'a rien produit d'exploitable, et la cause était un
défaut de mon instrument, pas une propriété du titre : une table servait la sonde et le processeur de
commandes à la fois, et le consommateur — dix millions de comparaisons contre trois millions de
publications — l'a remplie avant que le producteur publie. Cinquante-huit emplacements sur
soixante-quatre étaient vides.

### Ce qui est décidé et fait

| | |
|---|---|
| Séparation | trois tables, stockages et bornes distincts ; `Compare` **n'ouvre plus rien** |
| Garantie | tenue par le **typage** : deux `static_assert` vérifient qu'aucune fonction ne permet au consommateur d'allouer chez le producteur. Défaut réintroduit : 6 342 093 formes au-delà de la borne et propriété **BROKEN** ; en-tête réel : **ne compile pas** |
| Indépendance | le recensement accumule sur chaque lecture et ne dépend ni des empreintes ni de la jointure ; une saturation n'invalide que ce qui en dépend |
| Capacités | 256 formes pour le producteur, 512 pour le consommateur, tirées des volumes mesurés (52 440 et 24 952 octets, fixes) |
| Validation | six cas à charge réelle — 10 000 000 de comparaisons, 3 000 000 de publications, accès concurrents, données propres et contaminées |
| Phases | les deux tables comptent par phase, pour corréler l'activité du moteur d'animation à la contamination |

### Le match automatique, écarté avec sa raison

Il ne donnerait **pas** de phase statique : même quand le porteur reste immobile, les vingt-et-un
autres joueurs s'animent. La **pause** du match arrête le moteur en laissant les joueurs à l'écran,
et c'est elle qui tranche la question. Si le titre n'offre pas une pause qui les conserve à l'écran,
la navigation manuelle est conservée et la phase 4 devient un ralenti de replay.

### La stratégie du porteur

Le prochain essai est **la dernière tentative de cette approche instrumentale**. Si les mesures
demeurent inexploitées, l'autorisation à soumettre en priorité est celle de l'essai comparatif en
mode exact du §71. Les corrections d'instruments ne sont pas à multiplier indéfiniment.

## D-045 — Protocole statique contre dynamique, et ce qu'une pause ne démontre pas

**Décidée le 2026-12-06 par le porteur**, mandat J4-23.

### La réserve qui la motive

> La persistance des NaN pendant une pause ne démontre pas leur indépendance vis-à-vis de
> l'animation.

Elle est juste, et elle m'aurait fait conclure à faux. Des constantes qui tiennent encore un motif
de NaN pendant une pause ne montrent qu'une chose : **personne ne les a réécrites**. Le recensement
des mots, seul, ne distingue pas une valeur fraîchement produite d'une valeur simplement survivante.

### Ce qui est décidé et fait

| Mesuré par phase | Ce que cela distingue |
|---|---|
| lectures, et l'intervalle de tics hôtes couvert | les **nouvelles écritures**, et un **débit** plutôt qu'un total |
| part des lectures rendant la **même suite de mots** que la lecture précédente de leur forme | la **réutilisation** des valeurs antérieures |
| comptes de mots finis, NaN canoniques, autres NaN | ce que les mots **sont** |

Mesuré sur dix mille lectures de chaque sorte : une phase figée et une phase en mouvement portent le
**même recensement** — même compte de NaN canoniques, même compte de mots — et se séparent à 99 %
contre 0 % de réutilisation. Un cas de test fixe cela, parce que lire les seuls comptes de mots
rendrait les deux phases indiscernables.

Pour le nombre par image, la mesure donne les lectures par seconde de chaque phase et l'instrument
d'échange donne les images par seconde des mêmes secondes. **Les deux instruments ne sont pas
joints** ; le quotient est à la charge du lecteur, et je ne prétends pas l'avoir établi.

### Les cinq phases

| Phase | Scène | Statut |
|---|---|---|
| 1 | menu principal | référence, aucun joueur dessiné |
| 2 | coup d'envoi avant engagement | joueurs présents, mouvement minimal |
| 3 | match CPU contre CPU | **existence à vérifier pendant l'essai** — manette laissée au centre de la sélection des camps, en Kick Off, d'après une discussion de 2010 citée par le porteur |
| 4 | pause, ou replay figé si la pause masque le terrain | **inconnu des deux côtés** : nul ne sait si la pause conserve les joueurs à l'écran |
| 5 | reprise du mouvement | retour au régime de la phase 3 |

Le porteur réalise personnellement la navigation, la sélection des camps et les changements de
phase. Un seul lancement, dix minutes maximum, arrêt compris.

### Les trois saturations

Consignées **une ligne par table**, nommées : recensement des sources (256 formes), revendications
(64), comparaisons (512). Une saturation n'invalide que les conclusions qui en dépendent. Le
recensement des sources reste exploitable même si la jointure échoue — tenu par le typage, pas par
l'intention (D-044).

### Ce que l'essai ne pourra pas dire

- Qu'une corrélation entre phase et contamination soit une causalité : une phase diffère d'une autre
  par bien plus que l'animation.
- Que la bande c64–c223 soit concernée, si ses formes n'entrent toujours pas dans les tables.
- Quoi que ce soit d'une phase comptant trop peu de lectures — leur nombre est rapporté à côté des
  comptes pour cette raison.

### La suite, déjà arbitrée

Aucune nouvelle modification importante des instruments. Si cet essai ne permet toujours pas de
progresser, l'autorisation à soumettre est celle de la régénération comparative en mode exact du
§71.
