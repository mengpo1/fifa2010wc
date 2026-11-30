# Étape B2 — diagnostic du deuxième essai réel : `guard-written-outside` et `codegen-log-refused`

> Mandat de l'orchestrateur : [ticket #32, commentaire 7261851098](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7261851098).
> Revues : [PR #40, commentaire 7263059484](https://github.com/mengpo1/fifa2010wc/pull/40#issuecomment-7263059484)
> (R01 à R03 : conclusions du postflight, parcours du dossier privé, rapprochement du
> journal) et [commentaire 7277184349](https://github.com/mengpo1/fifa2010wc/pull/40#issuecomment-7277184349)
> (le dossier privé ouvert depuis `/`, les montages, la borne réelle, la condition finale).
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

> Revue : [PR #40, commentaire 7263059484](https://github.com/mengpo1/fifa2010wc/pull/40#issuecomment-7263059484)
> (R01 : complétude et attribution ; R02 : lecture du dossier privé).

### 3.1 Deux parties : ce que l'essai a laissé, puis l'état actuel

- **`postflight record (the run)`** : ce que l'essai a laissé, contrôlé pour sa cohérence
  (§3.2).
- **`postflight state now`** : les métadonnées lues le jour du diagnostic (§3.3). C'est une
  observation de l'état actuel, **jamais une preuve** de ce qui s'est passé pendant
  l'essai.

### 3.2 Ce que l'essai a laissé : la cohérence du rapport et de la sortie du garde

| Ligne | Ce qui est vérifié |
|---|---|
| `findings in the report` | les constats de l'étape `postflight` du rapport, par code : `guard-written-outside`, `guard-incomplete`, `guard-error`, autres |
| `guard output` | la sortie du garde (`postflight.txt`), lue en entier par `RunFolder`, sans lien, bornée à 64 Mio : nombre de lignes, lignes de forme inconnue, lignes de constat, et leur total, qui doit être celui que le garde imprime (`N finding(s)`) |
| `correspondence` | autant de lignes `written outside` que de constats dans le rapport, et **les mêmes détails** : chaque chemin de la sortie, expurgé comme le rapport l'a été (`$HOME`, `$REPO`, `$WC2010_PRIVATE_DIR`), doit être un détail du rapport, en même nombre |
| `distinct paths` | chaque chemin une seule fois : le garde n'en répète aucun |

- **Le découpage est celui du rapport.** La sortie est découpée en lignes comme
  `guard_step` l'a fait pour le rapport (`splitlines`).
- **Un nom qui contient un saut de ligne** donne donc, en général, une ligne de forme
  inconnue, qui empêche toute conclusion globale.
  - Ce n'est pas garanti : un nom qui imite une ligne du garde après le saut ne se
    distingue pas d'une vraie ligne.
  - Rien ne garantit non plus que le chemin tronqué n'existe pas.
  - C'est une limite (§3.8).

### 3.3 L'état actuel : ce que l'outil lit, et comment

- **Pour chaque chemin, ses seules métadonnées** :
  - chaque dossier du chemin est ouvert depuis `/`, un par un, en `O_PATH | O_NOFOLLOW` ;
  - aucun lien n'est suivi, aucun fichier n'est ouvert ;
  - rien n'est écrit, pas même une date d'accès.
- **Les dates de modification**, et seulement elles :
  - de `b2.marker` ;
  - des sorties de `codegen` ;
  - de la sortie du garde.
- **Le dossier privé, par descripteurs** (`private_index`) :
  - **il est atteint depuis `/`**, composant par composant (`open_from_root`) :
    - chaque composant est regardé depuis son parent ;
    - il doit être un dossier, et non un lien ;
    - il est ouvert depuis son parent en `O_NOFOLLOW | O_DIRECTORY` ;
    - il doit être l'entrée regardée.

    La chaîne des identités est gardée. Le chemin canonique calculé au départ ne suffit
    pas : un dossier du chemin remplacé ensuite par un lien serait suivi.
  - **après le parcours**, il est atteint de nouveau depuis `/`. La même chaîne
    d'identités et le même montage prouvent qu'il est toujours à sa place ;
  - **son montage est le seul parcouru.** L'identifiant de montage (`mnt_id`, lu dans
    `/proc/self/fdinfo`) de chaque dossier est lu sur un descripteur de chemin (`O_PATH`).
    - Un dossier d'un autre montage n'est jamais ouvert en lecture ni listé, montage lié
      du même système de fichiers compris, que `st_dev` seul ne distingue pas.
    - Un dossier d'un autre système de fichiers ne l'est pas davantage.
    - Si l'identifiant ne se lit pas, rien n'est parcouru ;
  - **chaque dossier est contrôlé** :
    - il est ouvert depuis son parent, sans jamais suivre de lien ;
    - avant d'être listé, il doit avoir la même identité et le même montage que l'entrée
      listée ;
    - il est listé une entrée à la fois (`scandir`) ;
    - après, il doit avoir la même identité, les mêmes dates de modification et de
      changement, et être toujours à sa place ;
  - **chaque entrée examinée compte pour la limite**, refusée ou non : 2 millions au plus.
    La profondeur est bornée à 128 ;
  - **seules les identités** (périphérique, inode) sont gardées. Aucun nom n'est gardé,
    aucun fichier n'est ouvert.
- **Tout écart rend l'index incomplet**, nommé dans une catégorie fixe :
  - illisible ;
  - chemin à travers un lien ;
  - remplacé ou modifié pendant le parcours ;
  - autre système de fichiers, autre montage, montages invérifiables ;
  - trop profond ;
  - limite atteinte.
- **La limite de concurrence est explicite.** Le parcours n'est pas atomique. Un
  changement entre deux lectures n'est vu que s'il change l'identité, le montage ou les
  dates d'un dossier.

### 3.4 Ce qu'il affiche sur l'état actuel

| Ligne | Catégories |
|---|---|
| `location now` | `private folder by path or identity`, `external`, `unknown` (§3.5) |
| `where` | dossier personnel, montage sous lui, `/tmp`, montage sous lui, dépôt, autre montage, aucun lieu surveillé ; nombre de montages touchés |
| `under home` | `.cache`, `.config`, `.local/share`, `.local/state`, autre `.local`, autre dossier caché, dossier visible, premier niveau |
| `now` | fichier ordinaire, lien, autre type, disparu, atteint par un lien, illisible, chemin non absolu ; entrées à plusieurs liens |
| `owner now` | l'utilisateur, `root`, un autre |
| `last change seen now` | avant le marqueur ; entre le marqueur et `codegen` ; pendant `codegen` ; après `codegen`, avant le postflight ; changé à nouveau depuis le postflight ; dans la fenêtre, dates de `codegen` inconnues ; inconnu |
| `identities now` | identités distinctes, identités partagées par plusieurs chemins |
| `private index` | entrées examinées, dossiers et autres entrées ; `complete`, ou `INCOMPLETE` et ses catégories |
| `relation now` | même identité qu'une entrée privée ; sous un alias du dossier privé |

Aucun chemin, nom, valeur, adresse ni empreinte n'est affiché (CP-5).

### 3.5 Les emplacements, aujourd'hui

Les trois catégories répondent aux emplacements « autorisés, externes, inconnus » du
mandat, mais elles décrivent l'état actuel seulement.
- **`private folder by path or identity`** : le chemin est sous le dossier privé, ou un
  de ses dossiers, ou lui-même, a aujourd'hui l'identité d'une entrée privée (un alias,
  un lien physique).
  - Cela ne prouve **ni une autorisation pendant l'essai, ni l'absence de copie**.
  - C'est un signal, qui donne `ATTENTION` (§3.7).
- **`external`** : un lieu surveillé, hors du dossier privé, dont l'entrée existe et se
  lit aujourd'hui.
- **`unknown`** : le reste :
  - aucun lieu surveillé ;
  - une entrée disparue ou illisible ;
  - un dossier du chemin devenu un lien ;
  - un chemin non absolu.

### 3.6 Observation temporelle, pas attribution causale

- **Le créneau de `last change seen now` est une observation** des métadonnées actuelles.
  « Pendant `codegen` » ne veut pas dire « écrit par `codegen` ».
- **Les bornes de `codegen`** :
  - la fin est la dernière écriture de ses sorties ;
  - le début est cette fin, moins sa durée dans le rapport (arrondie au dixième), moins
    une seconde.
- **Un fichier modifié depuis le postflight** a son propre créneau. Sa date au moment du
  constat est perdue.
- **Un fichier disparu** n'a plus de date : `not known`.

### 3.7 Ce que l'outil conclut

- **`postflight: ATTENTION`** dès qu'un chemin partage aujourd'hui une identité ou un
  dossier avec le dossier privé.
  - La ligne s'affiche **même si le reste est partiel**.
  - Les mesures conservatoires sont **non destructives** :
    - garder le dossier de l'essai, le dossier privé et ces fichiers tels quels ;
    - ne rien supprimer, ne rien déplacer, ne rien ouvrir ;
    - ne lancer aucun essai ;
    - transmettre les nombres au ticket #32 et attendre l'arbitrage.
- **Une conclusion globale** n'est donnée que si toutes ces conditions sont réunies :
  - la sortie du garde est lue en entier, chaque ligne est d'une forme connue, et son
    total concorde ;
  - les constats et leurs détails sont ceux du rapport, sans répétition ;
  - le rapport n'a ni `guard-incomplete` ni `guard-error` ;
  - l'index du dossier privé est complet ;
  - **chaque chemin est `external` aujourd'hui**. Cette condition est vérifiée
    explicitement : un chemin sous le dossier privé par son seul chemin, même sans
    identité partagée, empêche la conclusion ;
  - aucune identité n'est partagée.

  Elle se limite alors à l'état actuel : `postflight: now, the N paths of a consistent
  record are outside the private folder and share no identity with it; this is the state
  now: it proves neither what was written during the run nor by whom, nor that no copy
  was made`.
- **Sinon** : `postflight: no global conclusion:`, suivi de ses raisons, en mots fixes.
- **Si la sortie du garde ne se lit pas en entier**, aucun chemin n'est classé, et aucun
  signal ne peut donc être cherché. Il faut alors tout garder en l'état.

### 3.8 Limites

- **Les métadonnées sont celles du jour du diagnostic**, pas celles du postflight.
- **Les lieux sont ceux de la commande `diagnose`** : son `HOME`, son `--tmp-watch` et son
  `--repo`, comme pour l'expurgation qui sert à comparer les détails. Le porteur doit les
  reprendre tels qu'ils étaient pour l'essai (par défaut, aucun `--tmp-watch`).
- **Une copie d'un fichier privé (autre inode) n'est pas reconnue.** Noms et contenus ne
  sont pas comparés, à dessein. [H] Le bac à sable rend une telle copie impossible pour
  `codegen`.
- **Une ambiguïté de format n'est pas toujours détectable.**
  - Un nom qui imiterait, après un saut de ligne, une ligne du garde ne se distingue pas
    d'une vraie ligne. Rien ne garantit que le tronçon qu'il laisse soit `unknown`.
  - La correspondance avec le rapport n'y peut rien : `guard_step` a découpé la même
    sortie de la même façon.
  - C'est une limite, pas une garantie.
- **Le parcours du dossier privé n'est pas atomique** (§3.3). Un montage dans le dossier
  privé le rend incomplet. Il demande `/proc/self/fdinfo` (Linux) ; sans lui, rien n'est
  parcouru.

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

### 4.4 Ce que l'outil affiche (section `c21 log refusal`, R03)

L'outil sépare trois choses :
- ce que l'essai a laissé ;
- ce qu'on observe aujourd'hui ;
- le rapprochement des deux, quand il est vérifiable.

| Ligne | Contenu |
|---|---|
| `refusals in the report` | le nombre de refus du rapport, et leur catégorie (§4.1) |
| `fingerprint of the log` | **aucune empreinte du journal n'a été gardée par l'essai** |
| `log now` | lignes ; `complete`, ou `PARTIAL` : plus grand que la lecture, dernière ligne coupée, lignes non UTF-8 ; modifié ou non après le rapport, par sa date |
| `parser now` | la catégorie du refus que donne aujourd'hui `parse_log`, ou `accepts the log` |
| `concordance` | `the same refusal as the report`, `NOT the refusal of the report`, ou `not established` (plusieurs refus, ou journal modifié après le rapport) |
| `refused line now` | seulement en cas de concordance sur un refus de ligne : la famille de la ligne refusée |
| `lines by level`, `known lines`, `no known format` | les comptes, marqués `complete` ou `partial` |

- **`parse_log` est rejoué** avec les arguments de l'étape `c21` :
  - la fin de `codegen` sur 0 ;
  - le résumé de stderr, relu par le diagnostic de stderr.

  Ses contrôles globaux passent donc avant les lignes, comme dans l'essai : UTF-8, journal
  vide, dernière ligne, `Codegen summary`. Le refus d'aujourd'hui est le premier refus réel
  du parseur, pas la première ligne suspecte.
- **Le refus est dit reproduit** seulement si toutes ces conditions sont réunies :
  - le rapport n'en a qu'un ;
  - le journal n'a pas été modifié après le rapport ;
  - le parseur donne aujourd'hui exactement le même texte.

  Même alors, faute d'empreinte, c'est le journal lu aujourd'hui, pas la preuve que c'est
  celui de l'essai.
- **Sinon, aucune cause n'est conclue.** La catégorie du rapport reste la seule
  information sur l'essai.
- **Des comptes partiels ne confirment pas C2.1 et n'excluent aucun autre diagnostic.**
  L'outil le dit chaque fois.
- **L'hypothèse du §4.3** n'est retenue que si le refus est reproduit, sur la même ligne,
  et que cette ligne appartient à l'une des six familles du constructeur.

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
- **Arbitrage** (2026-11-30, D-024) : le diagnostic réel a reproduit le refus sur une ligne
  du constructeur. Le porteur a choisi la seconde voie, l'option B : les six formats sont
  reconnus strictement, comptés à part et bloquants (`docs/J2_B2_C21_BUILDER.md`).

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
   mesures du §3.7.

## 6. Essais sans données du jeu [V]

Dans `tools/test_b2_codegen.py`, en `nobody`, exigés par `b2-codegen-selftest` :
- **`PostflightTest`** (11 essais, R01) :
  - les lieux, la nature, le propriétaire et le créneau, de bout en bout par `diagnose`.
    Avec des chemins disparus, atteints par un lien ou non absolus : pas de conclusion
    globale ;
  - un rapport cohérent, dont chaque chemin est connu : conclusion sur l'état actuel
    seulement ;
  - chacun des sept créneaux de temps ;
  - le rapport et la sortie qui diffèrent :
    - autant de constats, mais d'autres chemins ;
    - un constat de plus ;
    - un chemin répété ;
    - un total faux ;
  - un nom avec un saut de ligne : ligne de forme inconnue, chemin disparu ;
  - un chemin sous le dossier privé par son seul chemin, sans identité partagée : pas de
    conclusion ;
  - `guard-incomplete`, un index incomplet, une sortie absente, un dossier illisible : pas
    de conclusion ;
  - les identités partagées et les liens physiques ;
  - un lien physique vers un fichier privé, sur un rapport partiel : `ATTENTION` quand
    même ;
  - un alias du dossier privé : `ATTENTION` ;
  - un essai sans constat.
- **`PrivateIndexTest`** (7 essais, R02) :
  - le parcours compte les entrées examinées, les dossiers et les autres entrées, et ne
    suit aucun lien ;
  - la limite compte les dossiers, la profondeur est bornée, et un dossier privé absent
    ou atteint par un lien n'est pas lu ;
  - un dossier remplacé, et un dossier modifié pendant le parcours, sont vus ;
  - un dossier du chemin remplacé par un lien, et le dossier privé remplacé à sa place
    pendant le parcours, sont vus ;
  - un montage du même système de fichiers (identifiant de montage simulé) n'est ni
    listé ni compté ; sans identifiant lisible, rien n'est parcouru ;
  - les entrées refusées comptent pour la limite ;
  - un dossier sur un autre système de fichiers n'est pas parcouru.
- **`LogRefusalTest`** (7 essais, R03) :
  - chaque refus réel de `parse_log` et de `c21` reçoit sa catégorie ;
  - les lignes sont comptées par famille, dont les six messages du constructeur ;
  - le même refus, sur la même ligne, est reproduit, de bout en bout, sans divulgation ;
  - pas de rapprochement :
    - quand le rapport nomme une autre ligne ;
    - quand il a plusieurs refus ;
    - quand le journal a été modifié après lui ;
  - un refus global passe avant les lignes : dernière ligne coupée, encodage,
    `Codegen summary` absent ; les comptes sont alors partiels ;
  - un journal plus grand que la lecture : refus reproduit, comptes partiels ;
  - un journal illisible : rien n'est reproduit.
- **Sur le vrai `codegen`**, `b2-codegen-selftest` vérifie aussi les deux nouvelles
  conclusions sur le dossier que l'échec synthétique laisse, et que `diagnose` n'écrit
  rien.

Les chemins, noms et adresses des essais sont fabriqués. Aucune sortie ne les montre.

## 7. Ce qui suit

- Le porteur lance le diagnostic (§5) et en transmet les deux sections.
- L'orchestrateur décide de la suite :
  - pour le postflight, selon la cohérence du rapport, `location now`, `where` et
    `relation now` ;
  - pour C2.1, l'arbitrage du §4.5, si le refus est reproduit sur une ligne du
    constructeur.
- D'ici là : aucun essai, aucune suppression, aucune restauration, aucun changement du
  garde ni des règles.
