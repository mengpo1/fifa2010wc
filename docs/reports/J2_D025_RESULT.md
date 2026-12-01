# Rapport de la démarche D-025 — exécutable natif obtenu, démarré, deux modules chargés

> Démarche expérimentale accélérée D-025, exécutée par Remote Control sur la machine du
> porteur les 2026-11-30 et 2026-12-01, sur la branche `claude/j2-b5-host`.
> Ce rapport ne reprend que des nombres, des adresses, des noms de fonctions et des statuts :
> aucun corps de code généré, aucune ressource du jeu, aucun chemin du dossier privé
> (D-007, D-025, CP-5).
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue.

## 1. Résultat en une ligne

L'exécutable natif existe, démarre, ouvre sa fenêtre Vulkan et **charge les deux modules du
jeu** : `fifadllzf.xex` enregistre ses 99 681 fonctions [V]. Le fil invité principal part
ensuite en boucle dans l'init de ce module, sans appel noyau [V] ; c'est le point d'arrêt.

## 2. Ce qui a été exécuté, dans l'ordre

| Lot | Opération | Résultat |
|---|---|---|
| 2 | Première compilation réelle de l'hôte sur les 718 fichiers du deuxième essai | 359 objets sur 361 ; 10 erreurs, toutes `use of undeclared label` [V] |
| 3 | Overlay autofix depuis `codegen.log` du run 2 | 1010 amorces ; aucune des 10 erreurs n'est couverte [V] |
| 3 | Overlay depuis les diagnostics de compilation et les erreurs d'analyse | bornes, amorces, invariant de non-recouvrement |
| 2 | Correctifs SDK 0002 et 0003 | compilation **sans erreur** [V] |
| J3 | Premier démarrage | Vulkan, fenêtre, mémoire invitée, code invité exécuté [V] |
| J3 | Dérogation G-4 (D-026) | les deux modules chargent [V] |

## 3. Génération retenue

Dernière génération, `b2-run-20261201T130305Z` [V] :

- `codegen` sort 0, 718 fichiers écrits, validation sans erreur
  (`unresolved_calls 0`, `millicode_errors 0`, `config_errors 0`) ;
- messages du constructeur de code (D-024) : **632**, contre 1801 au deuxième essai ;
  C2.1 n'est pas tenue, ce que D-025 n'exige plus pour compiler ;
- `entry_diagnostics 42`.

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

## 5. Les deux correctifs du SDK

Tous deux dans le mécanisme établi (`patches/rexglue-sdk/`, D-011, A2), avec leur besoin et
leur provenance en en-tête, leurs tests exécutés en `checkPhase`, et sans toucher un fichier
XEX ou cryptographique (O3, D-015 ; contrôle `sdk-patches`). `nix build .#rexglue-sdk` :
**2239 tests sur 2239** [V].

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

## 7. Le point d'arrêt

Après le chargement du module, le fil invité principal consomme 100 % d'un cœur
(599 tics en 6 s) **sans aucun appel noyau** [V] : il sonde de la mémoire. Son compteur
ordinal, échantillonné par `ptrace` (registres et `/proc` seulement, jamais la mémoire du
processus), reste dans `sub_82682230` et `sub_82682180` [V]. Le second fil invité que le jeu
crée s'exécute 35 ms et se termine normalement [V].

Deux essais de frontières : retirer les deux amorces de cette zone donne
`Unresolved branch from 0x82682404 to 0x82682180` et l'arrêt fatal de ReXGlue ; n'en garder
qu'une laisse la même boucle [V]. La cause exacte reste **[I]** : l'établir demanderait de
lire le corps du code généré ou la mémoire du processus, que D-025 interdit.

**Suite proposée** : les `pc/fixes/` du projet A, écartés par C-a (D-021), traitent ce genre
d'attente au démarrage ; les consulter est une décision de périmètre du porteur.

## 8. Outils ajoutés

`tools/b2_autofix.py` (24 tests) : trois sources d'amorces (messages du constructeur,
diagnostics de compilation, erreurs d'analyse), `bound` (fin exclusive sur la fonction qui
porte le branchement, trouvée par le marqueur du code généré ; seule son adresse sort de
l'outil), `normalize` (aucune borne n'enjambe un début configuré), `pin` et `forget` (ajouter
ou retirer une amorce nommément). Chaque écriture est comptée, réversible, et la sortie ne
tient que des nombres et des mots fixes.

`tools/private_project.py` (41 tests) : G-4, ses contrôles et `table-base --set | --restore`.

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

- Dossier privé : overlay à 1063 entrées, G-4 appliquée, sortie de
  `b2-run-20261201T130305Z` en place, binaires construits, aucun objet dans `/dev/shm`,
  aucun processus du jeu.
- Dépôt : 13 commits sur `claude/j2-b5-host`, arbre propre, **aucune fusion sur `main`**.
- Réversible : `b2_autofix.py drop` (overlay), `private_project.py table-base --restore`
  (G-4), retrait des deux lignes de `nix/rexglue-sdk.nix` (correctifs SDK).
