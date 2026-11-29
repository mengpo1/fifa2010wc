# Étape B2 — diagnostic du deuxième essai réel : `guard-written-outside` et `codegen-log-refused`

> Mandat de l'orchestrateur : [ticket #32, commentaire 7261851098](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7261851098).
> **Diagnostic rétrospectif local, en lecture seule**, sur le dossier de l'essai
> `b2-run-20261129T194052Z` (`main` à `2c8bfb2`), que le porteur garde.
> - L'outil est la commande `diagnose` de `.#b2-codegen`, étendue de deux sections.
> - Il ne relance rien, n'écrit rien, ne supprime rien, ne restaure rien.
> - Le garde (`tools/private_guard.py`), ses règles et D-023 ne changent pas.
> - Aucun nouvel essai n'est autorisé. D-007, D-018 à D-023, G-3, F-a, T-a et L-a restent
>   en vigueur ; R-01 reste ouvert ; PB-2 n'est pas franchi.
>
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue. Les références
> `fichier:ligne` sans dossier `tools/` désignent les sources de ReXGlue v0.11.0
> construites par le flake.

## 1. Ce que l'on sait de l'essai [V, rapport relayé par l'orchestrateur]

- **La génération** : `codegen` sort avec 0. Les deux modules sont générés en entier.
  718 fichiers sont produits, dont 712 listés. Les deux tampons sont valides.
  `generation complete True`. Le fichier de dépendances a 8 entrées, aucune inattendue.
- **stderr** : séquence cohérente, 2 modules mesurés.
- **C2.1** : non mesuré, un constat `codegen-log-refused`.
- **Postflight** : 662 constats `guard-written-outside`, d'origine et de nature inconnues.
- **Le reste** est sans constat :
  - bac à sable 30/30, preuve D-018, préflight ;
  - jeu et configuration inchangés, montages inchangés ;
  - aucun core dump, aucune nouvelle correspondance CP-3, aucun remplacement privé.

Rien de ce qui suit ne présume de la cause : l'outil classe, il n'attribue pas.

## 2. `guard-written-outside` : d'où vient le constat [V, code]

### 2.1 Le mécanisme

`private_guard.postflight` et `changed_since` (`tools/private_guard.py:341-468`) :
- **Lieux surveillés** :
  - le dossier personnel (`~`, chemin canonique) ;
  - `/tmp` (`--tmp-watch`) ;
  - les points de montage retenus par `mount_plan`, gardés dans `state.json` (`watch`)
    (`tools/b1_extract.py:2571`).
- **Parcours** :
  - `os.walk`, sans jamais suivre un lien ;
  - sur le même système de fichiers ; `.git` est sauté ;
  - le dossier privé est écarté par son chemin canonique ;
  - les dossiers PrivateTmp de systemd vérifiés sont écartés.
- **Constat** : un fichier ou un lien est signalé si la plus récente de ses dates de
  modification et de changement d'état (`max(mtime, ctime)`) est postérieure au
  marqueur `b2.marker`. Le préflight écrit ce marqueur.
- **Unicité** : un constat par chemin ; deux lignes identiques ne sont pas répétées.
- **Fenêtre** : du marqueur au parcours. Elle couvre `before-extraction`, `codegen` et les
  contrôles qui le suivent, soit à peu près la durée de la génération.
- **Sorties** :
  - `postflight.txt`, brute, avec les chemins, reste dans le dossier de l'essai ;
  - `report.json` ne garde que des détails expurgés (`$HOME`, `$WC2010_PRIVATE_DIR`).

### 2.2 Ce que le constat dit, et ce qu'il ne dit pas

- **Il dit** : au moment du parcours, l'entrée avait changé après le marqueur.
- **Il ne dit pas qui l'a écrite.** Le garde n'attribue rien.
  - Tout processus de la session écrit dans le dossier personnel ou dans `/tmp` pendant
    la fenêtre : navigateur, bureau, éditeur, Nix, historique du shell, caches.
  - `ctime` change aussi sur un renommage, un `chmod` ou un lien : « écrit » couvre aussi
    les changements de métadonnées.
- **`codegen` tournait dans le bac à sable** : racine en `tmpfs`, dossier privé en lecture
  seule, seuls le dossier de l'essai et les dossiers privés inscriptibles liés
  (`tools/b1_extract.py:1428-1438`). Son `HOME` et son `/tmp` sont sur ce `tmpfs`.
  - [H] Il ne peut donc pas écrire dans les lieux surveillés.
  - C'est une propriété du bac à sable, vérifiée 30/30, pas une preuve pour chaque chemin.
- **662 constats sont 662 chemins distincts de la sortie du garde.** Ce ne sont pas
  forcément 662 fichiers distincts (liens physiques, plusieurs noms), ni une fuite.

## 3. L'outil : la section `postflight findings` de `diagnose` [V, essais synthétiques]

### 3.1 Ce qu'il lit, et comment

- **`report.json`** : l'étape `postflight` et ses constats.
- **La sortie du garde** (`postflight.txt`), par `RunFolder` :
  - sans suivre de lien ;
  - bornée à 64 Mio.

  Seules les lignes `FINDING: file written outside the private folder:` sont retenues.
- **Les dates de modification**, et seulement elles, de quatre éléments :
  - `b2.marker` ;
  - `codegen.stdout`, `codegen.stderr` et `codegen.log` ;
  - la sortie du garde.
- **Pour chaque chemin, ses seules métadonnées** :
  - chaque dossier du chemin est ouvert depuis `/`, un par un, en `O_PATH | O_NOFOLLOW` ;
  - aucun lien n'est suivi, aucun fichier n'est ouvert ;
  - rien n'est écrit, pas même une date d'accès.
- **Le dossier privé** : les seules identités (périphérique, inode) de ses entrées.
  - Il est parcouru sans suivre de lien, borné à 2 millions d'entrées.
  - Aucun nom n'est gardé, aucun fichier n'est ouvert.
  - Noms et contenus ne sont jamais comparés : l'accès aux données privées se limite à
    ces identités.

### 3.2 Ce qu'il affiche : des catégories fixes et des nombres

| Ligne | Catégories |
|---|---|
| `findings in the report` | écrits hors du dossier privé, contrôle incomplet, autres |
| `postflight output` | lignes lues ; autant que le rapport, ou non |
| `distinct paths` | chemins distincts, lignes répétées |
| `location` | `authorized`, `external`, `unknown` (§3.3) |
| `where` | dossier personnel, montage sous lui, `/tmp`, montage sous lui, dépôt, autre montage, aucun lieu surveillé ; nombre de montages touchés |
| `under home` | `.cache`, `.config`, `.local/share`, `.local/state`, autre `.local`, autre dossier caché, dossier visible, premier niveau |
| `now` | fichier ordinaire, lien, autre type, disparu, atteint par un lien, illisible, chemin non absolu ; entrées à plusieurs liens |
| `owner now` | l'utilisateur, `root`, un autre |
| `last change seen now` | avant le marqueur ; entre le marqueur et `codegen` ; pendant `codegen` ; après `codegen`, avant le postflight ; changé à nouveau depuis le postflight ; dans la fenêtre, dates de `codegen` inconnues ; inconnu |
| `identities` | identités distinctes, identités partagées par plusieurs chemins |
| `relation to private folder` | même identité qu'une entrée privée ; sous un alias du dossier privé |

Aucun chemin, nom, valeur, adresse ni empreinte n'est affiché (CP-5).

### 3.3 Emplacements autorisés, externes, inconnus

- **`authorized`** : le dossier privé lui-même, atteint par un autre chemin.
  - Un dossier du chemin a l'identité d'un dossier privé : c'est un montage lié, un
    alias.
  - L'écriture était permise ; le garde l'a vue de l'extérieur.
- **`external`** : un lieu surveillé, hors du dossier privé, dont chaque dossier du chemin
  est connu aujourd'hui.
- **`unknown`** : le reste :
  - aucun lieu surveillé ;
  - un dossier du chemin disparu, illisible, ou devenu un lien ;
  - un chemin non absolu.

### 3.4 Observation temporelle, pas attribution causale

- **Le créneau de `last change seen now` est une observation** des métadonnées actuelles.
  « Pendant `codegen` » ne veut pas dire « écrit par `codegen` ».
- **Les bornes de `codegen`** :
  - la fin est la dernière écriture de ses sorties ;
  - le début est cette fin, moins sa durée dans le rapport (arrondie au dixième), moins
    une seconde.
- **Un fichier modifié depuis le postflight** a son propre créneau. Sa date au moment du
  constat est perdue.
- **Un fichier disparu** n'a plus de date : `not known`.

### 3.5 Ce que l'outil conclut

- **Aucune relation avec le dossier privé**, et l'index privé est complet : `postflight:
  N paths outside the private folder, none with the identity or a folder of the private
  folder; …; which process wrote them is not known`.
- **Index privé incomplet** : `not concluded`.
- **Au moins une relation** (même identité, ou alias) : la ligne `postflight: ATTENTION`.
  Les mesures conservatoires sont alors **non destructives** :
  - garder le dossier de l'essai, le dossier privé et ces fichiers tels quels ;
  - ne rien supprimer, ne rien déplacer, ne rien ouvrir ;
  - ne lancer aucun essai ;
  - transmettre les nombres au ticket #32 et attendre l'arbitrage.

### 3.6 Limites

- **Les métadonnées sont celles du jour du diagnostic**, pas celles du postflight.
- **Les lieux sont ceux de la commande `diagnose`** : son `HOME`, son `--tmp-watch` et son
  `--repo`. Le porteur doit les reprendre tels qu'ils étaient pour l'essai (par défaut,
  aucun `--tmp-watch`).
- **Une copie d'un fichier privé (autre inode) n'est pas reconnue.** Noms et contenus ne
  sont pas comparés, à dessein. [H] Le bac à sable rend une telle copie impossible pour
  `codegen`.
- **Un chemin contenant un saut de ligne** compterait pour plusieurs lignes : l'écart
  apparaîtrait dans `postflight output`.

## 4. `codegen-log-refused` : la raison exacte

### 4.1 Le mécanisme [V, code]

- **L'étape `c21`** (`tools/b2_codegen.py`, `c21`) passe à `address_compare.parse_log`
  les octets du journal déjà lus pour le diagnostic (R02 de PR 39).
- **Le refus porte la raison de `parse_log`.** Le rapport la garde, expurgée.
- **`diagnose` la classe dans une catégorie fixe**, d'après le texte du refus :

| Catégorie | Refus de `parse_log` ou de `c21` |
|---|---|
| `read` | `codegen.log: absent`, `unreadable`, `not-regular` ; `cannot read` |
| `size` | `larger than the scan` |
| `encoding` | `not UTF-8` |
| `empty` | `the log is empty` |
| `format: a line about an entry in no known format` | `diagnostic in an unknown format` |
| `format: a [functions] key refused by ReXGlue` | `refused a [functions] key` |
| `summary: …` | dernière ligne coupée ; pas de `Codegen summary` après 0 ; deux `Codegen summary` ; un résumé d'échec après 0 |
| `inconsistency: …` | deux résumés d'échec différents ; journal et stderr en désaccord ; erreurs sans résumé ; comptes en désaccord |
| `other` | toute autre raison |

### 4.2 Ce que les faits de l'essai excluent déjà

- **Exclu [V, d'après le code et les faits relayés]** : `generation complete True` exige
  un journal lu en entier, pas plus grand que la lecture bornée, avec un seul
  `Codegen summary` aux bons comptes. Cela exclut :
  - `read`, `size` et `empty` ;
  - l'absence de `Codegen summary`, et les deux `Codegen summary`.
- **Peu probable [H]**, avec un code 0 : les résumés d'échec et les erreurs de
  validation. Elles n'apparaissent que sur un échec de validation, qui sort avec 1.
- **Restent** :
  - `encoding`, et la dernière ligne coupée ;
  - une clé `[functions]` refusée : ReXGlue l'écarte et continue (`config.cpp:227-228`),
    si bien que le code 0 ne l'exclut pas ; elle a sa propre catégorie ;
  - et surtout `format`.

### 4.3 L'hypothèse principale : les lignes du constructeur de code [H, sources]

Le constructeur de code de ReXGlue v0.11.0 écrit six messages quand il ne résout pas une
cible, **après une validation réussie**, pendant l'écriture :

| Message | Niveau | Source | Code écrit |
|---|---|---|---|
| `Unresolved bl target 0x… from 0x…` | ERROR | `builder/control_flow.cpp:94` | `REXCPU_FATAL` |
| `Unresolved b target 0x… from 0x…` | WARN | `builder/control_flow.cpp:64` | un appel à la cible |
| `Unresolved function 0x… from 0x…` | ERROR | `builder/context.cpp:340` | `REXCPU_FATAL` |
| `… (no CallTarget in FunctionNode)` | ERROR | `builder/context.cpp:346` | `REXCPU_FATAL` |
| `Unresolved conditional branch to 0x… from 0x… (no CallTarget)` | ERROR | `builder/context.cpp:385` | `REXCPU_FATAL` sous condition |
| `Unresolved conditional branch to 0x… from 0x…` | ERROR | `builder/context.cpp:393` | `REXCPU_FATAL` sous condition |

- **`codegen` sort quand même avec 0.**
- **Ces messages ne vont qu'au journal** : `main.cpp:72` coupe la console. Cela concorde
  avec un stderr cohérent.
- **`parse_log` ne les connaît pas.** ` from 0x` les rend suspects (`SUSPECT`), et aucun
  format connu ne les reconnaît. D'où le refus `diagnostic in an unknown format`.
- [I] **Pourquoi la validation laisse passer ces cibles** n'est pas établi ici.

### 4.4 Ce que l'outil affiche (section `c21 log refusal`)

| Ligne | Contenu |
|---|---|
| `reason in the report` | la catégorie du §4.1 |
| `log` | lignes ; fin de ligne finale ou non ; lignes non UTF-8 ; plus grand que la lecture ou non |
| `lines by level` | E, W, I, autre niveau, autre format |
| `known lines` | appels non résolus, erreurs *millicode*, résumés d'échec, `Codegen summary`, clés refusées, diagnostics connus |
| `lines in no known format` | par famille : les six messages du §4.3, autre |
| `first line refused` | la famille de la première ligne que `parse_log` refuse, dans son ordre de lecture |

Il compte les lignes dans l'ordre même de `parse_log` : résumé d'échec, clé refusée,
erreurs, diagnostics, puis suspects. Un journal qui n'est pas en UTF-8 est refusé en
entier, avant toute ligne, et l'outil le dit. Aucune ligne, adresse, nom ni valeur n'est
affiché.

### 4.5 Ce que cela change pour C2.1

- **Rien, sous D-023** : faute de preuve complète, C2.1 reste `not measured`. L'outil ne
  l'assouplit pas.
- **Si l'hypothèse se confirme**, deux voies sont à arbitrer, **aucune n'est appliquée** :
  - **garder la règle** : C2.1 reste non mesuré tant que le journal porte ces lignes, et
    PB-2 reste bloqué ;
  - **reconnaître ces six formats** comme une catégorie distincte, comptée et montrée.
    - Une valeur non nulle ne serait jamais un succès : ce sont des appels non résolus
      dans le code généré.
    - Ce serait un changement de règle : nouvelle décision, PR distincte, revue.

## 5. Procédure pour le porteur

Sur sa machine, depuis `main` une fois cette PR fusionnée, sans `sudo`, sans relancer de
génération, avec le même utilisateur et le même `HOME` que pour l'essai :

1. Construire l'outil :

   ```bash
   B="$(nix build --no-link --print-out-paths .#b2-codegen)/bin/fifa2010wc-b2-codegen"
   ```

2. Lancer le diagnostic sur le dossier de l'essai :

   ```bash
   "$B" --repo "$PWD" diagnose --run-folder b2-run-20261129T194052Z
   ```

   Ajouter `--tmp-watch` seulement si l'essai en avait un. La commande n'écrit rien, ne
   lance rien, ne supprime rien.
3. Relire la sortie (CP-5), puis transmettre les sections `postflight findings` et
   `c21 log refusal` : elles ne contiennent que des noms fixes et des nombres.
4. **Ne pas publier `postflight.txt` ni le journal**, ne rien supprimer, ne rien déplacer,
   ne rien relancer. Si la ligne `postflight: ATTENTION` paraît, appliquer les seules
   mesures du §3.5.

## 6. Essais sans données du jeu [V]

Dans `tools/test_b2_codegen.py`, en `nobody`, exigés par `b2-codegen-selftest` :
- **`PostflightTest`** (7 essais) :
  - les lieux, la nature, le propriétaire et le créneau, de bout en bout par `diagnose` ;
  - chacun des sept créneaux de temps ;
  - les lignes répétées, les liens physiques et les identités partagées ;
  - l'écart entre le rapport et la sortie ;
  - un lien physique vers un fichier privé, qui donne `ATTENTION` ;
  - un alias du dossier privé, `authorized`, qui donne `ATTENTION` ;
  - un index incomplet, une sortie absente, un dossier illisible, qui ne concluent rien ;
  - un essai sans constat.
- **`LogRefusalTest`** (3 essais) :
  - chaque refus réel de `parse_log` et de `c21` reçoit sa catégorie ;
  - les lignes sont comptées par famille, dont les six messages du constructeur ;
  - un journal non UTF-8 est refusé en entier ;
  - de bout en bout par `diagnose`, sans divulgation.
- **Sur le vrai `codegen`**, `b2-codegen-selftest` vérifie aussi les deux nouvelles
  conclusions sur le dossier que l'échec synthétique laisse, et que `diagnose` n'écrit
  rien.

Les chemins, noms et adresses des essais sont fabriqués. Aucune sortie ne les montre.

## 7. Ce qui suit

- Le porteur lance le diagnostic (§5) et en transmet les deux sections.
- L'orchestrateur décide de la suite :
  - pour le postflight, selon `location`, `where` et `relation to private folder` ;
  - pour C2.1, l'arbitrage du §4.5, si `format` et les familles du constructeur se
    confirment.
- D'ici là : aucun essai, aucune suppression, aucune restauration, aucun changement du
  garde ni des règles.
