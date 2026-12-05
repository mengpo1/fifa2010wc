# Registre des incidents

> Ouvert le 2026-12-04. Un incident est un événement d'exécution qui a échappé au harnais, qu'il
> ait causé un dommage ou non. Les faits **vérifiés** et les conséquences **possibles mais non
> démontrées** sont séparés dans chaque fiche, et cette séparation est la raison d'être du registre.

| ID | Date | Sujet | État |
|---|---|---|---|
| INC-001 | 2026-12-03 → 2026-12-04 | Processus et démon d'injection survivant à leur session | Corrigé (D-037) ; injection globale retirée, dispositif O-3 retenu (D-038), premier essai réel en attente de validation |

---

## INC-001 — Processus et démon d'injection survivant à leur session

**Signalé par le porteur** le 2026-12-04 : « Y a 5 tâches en cours c'est normal ? ». Non, ce n'était
pas normal. Sans ce signalement je ne l'aurais pas vu : aucun contrôle du harnais ne regardait les
processus que le harnais lui-même avait lancés.

### 1. Faits vérifiés

**Les processus trouvés vivants le 2026-12-04 vers 16h55**, par `pgrep` avant leur arrêt :

| PID | Nature | Lancé | Durée de vie | Sortie produite |
|---|---|---|---|---|
| 380396 | shell en attente sur `pgrep -f to_skinned` | 2026-12-04 08:47:13 | ≈ 8 h 08 | 0 octet |
| 464046 | shell en attente sur `pgrep -f to_skinned` | 2026-12-04 09:02:55 | ≈ 7 h 52 | 0 octet |
| 577508 | enveloppe `to_skinned.sh 2>&1 \| tail -4` | 2026-12-04 09:33:04 | ≈ 7 h 22 | 0 octet |
| 577510 | `to_skinned.sh` lui-même, enfant du précédent | idem | idem | — |
| 542450 | `ydotoold --socket-path=…` | **2026-12-03 11:57** | **≈ 29 h** | — |

Les dates de lancement des quatre shells sont celles de création de leurs fichiers de sortie ; celle
du démon est l'horodatage de création de sa socket, `srw------- purple users, 3 déc. 11:57`.

**Le défaut qui a immobilisé deux d'entre eux.** Ils exécutaient :

```bash
until ! pgrep -f to_skinned >/dev/null; do sleep 10; done
```

La chaîne `to_skinned` figure dans leur **propre ligne de commande**. `pgrep -f` les trouvait donc
eux-mêmes, la condition ne pouvait jamais devenir vraie, et ils attendaient leur propre disparition.
Aucune de ces attentes n'avait de délai maximal.

**Le mécanisme d'injection.** `press.sh` envoie les touches par `ydotool` à travers une socket, soit
une injection au niveau du noyau, dirigée vers **la fenêtre qui possède le focus**. Le script ne
vérifie ni l'existence du processus du jeu, ni la propriété de la fenêtre focalisée. Vérifié par
lecture du script : aucun appel à un contrôle de focus ou de fenêtre.

**Les attentes non bornées de `to_skinned.sh`.** Le script contient **une seule** boucle non bornée,
sa première :

```bash
until grep -aq 'a frame), ' "$R/start.log" 2>/dev/null; do sleep 3; done
```

Toutes les boucles suivantes sont bornées par `seq` : 30 appuis, puis 4, puis 3 passes de 7
combinaisons. Leur durée totale maximale est d'environ 500 à 600 secondes.

**Ce qui a été nettoyé** : les quatre shells arrêtés par SIGTERM, le démon arrêté, la socket
supprimée. Vérifié ensuite : aucun processus du harnais vivant, aucun objet de mémoire partagée
`/dev/shm/xenia_memory_*` résiduel.

### 2. Conséquences possibles mais non démontrées

**Le script orphelin a-t-il envoyé des touches ?** Non démontré, mais borné par un raisonnement sur
sa structure. Ses boucles d'appui durent au plus 600 secondes avant qu'il ne se termine de lui-même.
Une durée de vie de 7 h 22 implique donc qu'il se trouvait soit dans sa **première** attente — avant
tout appui — soit bloqué **dans** un appel à `ydotool`. Dans le premier cas il n'a envoyé aucune
touche ; dans le second, au plus la touche sur laquelle il s'est bloqué. Aucune de ces deux branches
ne produit un flux de frappes parasites. Je ne peux pas départager les deux après coup.

**Des frappes ont-elles atteint une fenêtre du porteur ?** Non démontré, dans un sens ni dans
l'autre. Aucune trace ne l'enregistre, et c'est précisément une lacune : rien dans le harnais ne
consignait la destination d'une injection.

**Le démon a-t-il servi à une injection non voulue pendant ses 29 heures ?** Non démontré. Il
n'injecte rien de lui-même : il agit sur demande d'un client écrivant dans sa socket. Celle-ci était
en mode 0600 et possédée par le porteur, donc seuls ses propres processus pouvaient s'en servir. Le
risque est donc une **capacité laissée ouverte**, et non un acte constaté.

**Coût en ressources** : négligeable et non mesuré ; quatre shells dormant sur `sleep` et un démon au
repos.

### 3. La classe de défaut, et non seulement les cinq processus

Le défaut n'est pas « j'ai oublié de tuer cinq processus ». C'est que **chaque script avait été écrit
pour l'exécution qui réussit**. Une attente sans délai maximal est invisible tant que ce qu'elle
attend finit par arriver ; elle ne devient un défaut que le jour où cela n'arrive pas. Et le harnais,
qui vérifie avec soin les écritures de fichiers, les modes, les objets de mémoire partagée et les
données propriétaires, ne regardait **pas une seule fois** les processus qu'il avait lancés.

### 4. Correction apportée

`tools/harness/drive_guard.sh`, vérifié par `tools/harness/drive_guard_test.sh` et par le contrôle
`drive-guard-selftest` de `nix flake check` — **31 cas, tous des chemins d'échec**, plus un test de
confinement réel par cgroup exécuté hors bac à sable (§12).

| Exigence du porteur | Mise en œuvre |
|---|---|
| supprimer les attentes se détectant elles-mêmes | aucune fonction d'attente ne prend un motif de nom de processus ; elles prennent un PID exact, un fichier ou une commande. `guard_pattern_is_self` existe pour le cas où un motif est inévitable, et un cas de test vérifie que le propre nom du script est reconnu. Un cas de test refuse toute boucle `until`/`while` sur `pgrep` dans la bibliothèque. |
| suivre les PID exacts | `guard_spawn` enregistre le PID que son enveloppe rapporte avant son `exec`, donc le processus final et non le lanceur ; `$!` n'est qu'un dernier recours |
| délais maximaux partout | `guard_wait_pid`, `guard_wait_until`, `guard_wait_file` rendent **124** à expiration, comme `timeout(1)` |
| nettoyage en sortie normale, en erreur, en interruption | gestionnaires sur `EXIT`, `INT`, `TERM` ; `guard_kill` descend l'arbre des descendants, les plus profonds d'abord, avec un second balayage |
| encadrer `ydotoold` | **supprimé**, avec ses fonctions et la variable qui pouvait le rallumer. Le refus est l'absence du mécanisme, pas un drapeau à zéro |
| vérifier sockets et mémoire partagée | `guard_report_leftovers` les énumère et rend un code non nul s'il en reste |
| interdire une injection non vérifiable | il n'y a plus d'injection du tout : `guard_refuse_injection` rend 2 et renvoie au pilote privé. Le contrôle de focus est **supprimé** parce qu'il était une course par construction (H6) |

### 5. Trois défauts trouvés par ces tests, et non par relecture

Ils sont consignés parce qu'ils valident la méthode : écrire les cas d'échec d'abord trouve ce que la
relecture ne trouve pas.

1. **`setsid` dédouble le PID.** Il bifurque quand l'appelant est déjà chef de groupe ; `$!` nomme
   alors un processus qui sort aussitôt, pendant que le véritable enfant reçoit un autre PID. Le
   registre aurait contenu un PID déjà mort et l'enfant aurait été l'orphelin que ce fichier existe
   pour empêcher. Résolu non pas en retirant `setsid` — il reste le chemin de repli, et c'est lui
   qui donne au processus son propre groupe — mais en lui faisant exécuter une **enveloppe** qui
   rapporte son propre PID avant son `exec`. Le PID enregistré est donc le processus final.
2. **Un enfant d'arrière-plan maintient ouvert le tube d'une substitution de commande.**
   `pid=$(guard_spawn …)` bloquait jusqu'à la fin de l'enfant : un lanceur qui attend exactement
   aussi longtemps que ce qu'il lance. D'où l'argument de journal obligatoire de `guard_spawn`.
3. **Le gestionnaire `EXIT` est hérité par les sous-shells.** Il s'exécutait à la fin de chaque
   substitution de commande et **tuait le processus que celle-ci venait de lancer**. Résolu en
   comparant `BASHPID`, et non `$$`, qui vaut la même chose dans un sous-shell.

Un quatrième a été trouvé par le bac à sable Nix : `/usr/bin/env` n'y existe pas, donc un script
auxiliaire lancé par son shebang n'y démarrait pas et le cas rapportait un survivant alors qu'il
n'avait jamais commencé.

### 6. Restrictions en vigueur

Posées par le porteur le 2026-12-04, en attente de validation d'un dispositif d'injection pérenne
(`docs/J4_DRIVE_HARNESS_OPTIONS.md`) : aucun usage de `ydotool`, aucune injection globale, aucun
lancement automatisé du jeu, aucune modification des paramètres de sécurité du système. Les deux
premières sont inscrites **dans le code** du garde et vérifiées par un cas de test, afin qu'un script
relancé ne puisse pas les contourner par inadvertance.

Les investigations statiques sur les valeurs non numériques se poursuivent : elles ne demandent ni
exécution du jeu ni injection.

### 7. Réserves H1 à H7 de la revue indépendante

Traitées avant toute reprise du pilotage, comme demandé. Le nombre de cas synthétiques passe de 12 à
**20**, tous des chemins d'échec.

| Réserve | Traitement | Vérifié par |
|---|---|---|
| **H1** réutilisation des PID | un PID n'est pas une identité : le champ 22 de `/proc/<pid>/stat`, l'instant de démarrage, est enregistré avec lui. `guard_kill` **refuse** de signaler un PID dont l'identité a changé et rend 3 | cas 13 |
| **H2** descendants réadoptés | chaque processus est lancé dans **son propre groupe**, et le groupe est balayé **même si son chef est déjà mort**. Un cgroup dédié par `systemd-run --user --scope` est disponible et ferme le cas résiduel du `setsid` volontaire | cas 14, cas 19 |
| **H3** commandes bloquantes dans les attentes | tout prédicat passe par `guard__run_bounded`, qui lui donne son propre délai et le tue. Vaut aussi pour les fonctions shell, que `timeout(1)` ne sait pas borner | cas 15 |
| **H4** perte du registre | le registre n'est **plus** tronqué quand un arrêt échoue : les entrées non nettoyées y restent, avec le code de retour, et une liste de survivants est écrite | cas 16 |
| **H5** réactivation par variable d'environnement | la variable, le démon et ses fonctions sont **supprimés**, pas mis à zéro. Le refus est l'absence du mécanisme | cas 9, deux cas |
| **H6** course entre vérification du focus et injection | **non réparable** par une vérification plus stricte : entre la lecture du focus et l'envoi, le focus peut changer. Le mécanisme est retiré, donc la course n'a plus d'objet. C'est la raison d'être de O-3 | cas 5 |
| **H7** divergence documentation / implémentation | un cas vérifie que toute réserve **nommée** dans la bibliothèque est aussi **exercée** par un cas ; un autre que le registre écrit autant de champs qu'il en documente | cas 17, cas 18 |

### 8. Groupe de processus ou cgroup dédié : l'étude demandée

| | Groupe de processus | Scope systemd (cgroup) |
|---|---|---|
| dépendance | aucune, `setsid` suffit | session utilisateur systemd |
| privilège requis | aucun | **aucun** — `systemd-run --user`, vérifié sur cette machine |
| modification de réglage système | aucune | **aucune** |
| descendant appelant `setsid` | **s'échappe** | **retenu** |
| arrêt garanti de tout le sous-arbre | non | oui, par `systemctl --user stop` |
| disponible dans le bac à sable Nix | oui | non |

Les deux sont implémentés. Le groupe de processus est le **défaut**, parce qu'il n'a aucune
dépendance et que les tests tournent dans un bac à sable sans systemd ; `GUARD_SCOPE=1` demande le
mode fort. Le cas 19 couvre la branche cgroup avec un gestionnaire de session simulé, donc elle est
réellement exercée et non seulement écrite.

### 9. Quatre défauts de plus, trouvés par l'écriture des cas

1. `guard_kill` **sortait tôt** quand le chef de groupe était déjà mort, laissant vivants les
   membres réadoptés — exactement le cas que H2 vise.
2. La branche cgroup **ne définissait pas le PID** : le bloc qui le lit était resté dans la seule
   branche `setsid`.
3. Mon cas H5 attrapait un **commentaire** expliquant le mécanisme retiré : un contrôle incapable de
   distinguer une explication d'un appel interdirait de documenter l'histoire.
4. Mon cas H4 **confondait sa question avec celle de H1** : il exigeait qu'un survivant soit
   rapporté comme « à nous » alors qu'un PID réutilisé doit justement être signalé autrement.

Les deux derniers sont des défauts de mes tests, pas du code ; ils sont consignés parce qu'un test
faux donne une assurance fausse.

### 10. Réserves H8 à H14, selon les définitions du porteur

Ma première lecture de ces réserves, déduite des puces du mandat, était **fausse sur quatre points**
et elle est remplacée ici par les définitions originales. Elle est conservée nulle part : une
correspondance erronée laisse croire traité ce qui ne l'est pas, et c'est exactement ce qui s'est
produit pour H8 et H9.

| Réserve | Définition du porteur | État |
|---|---|---|
| **H8** | identité du PID **non vérifiée avant chaque signal** | **était non traitée** — je vérifiais une seule fois à l'entrée de `guard_kill`, puis envoyais jusqu'à sept signaux sans revérifier. Corrigé par R1 |
| **H9** | identité du groupe **non vérifiée après la mort de son chef** | **était non traitée** — je testais `pgid == pid`, ce qui prouve que j'ai créé le groupe, non que son chef vive encore au moment du `KILL`. Corrigé par R1 |
| **H10** | descendants des prédicats bloquants insuffisamment nettoyés | traitée : l'arbre est parcouru du plus profond au plus haut, avec un second balayage (cas 18) |
| **H11** | perte des noms de cgroups lors des substitutions de commandes | traitée : `guard.scopes` sur disque (cas 21) |
| **H12** | **effacement du registre des cgroups après un échec d'arrêt** | partiellement : le fichier n'était pas tronqué en cas d'échec, mais rien ne distinguait un scope arrêté d'un scope dont l'état est invérifiable. Complété par R2 |
| **H13** | **absence de test réel du confinement par cgroup** | traitée : `drive_guard_cgroup_test.sh`, 9 cas, exécuté hors bac à sable (§12) |
| **H14** | **troncature du registre à l'ouverture d'une nouvelle session** | traitée : `guard_begin` refuse (code 2) et renvoie à `guard_resolve` (cas 20) |

Ce que j'avais appelé « H14 » — le cgroup obligatoire sans repli silencieux — n'est **pas** une de vos
réserves : c'est un ajout de ma part, utile et conservé, mais il ne doit pas être présenté comme
venant de la revue. Il est consigné au §13.

| Réserve | Définition du porteur | État |
|---|---|---|
| **HID-01** | branchement d'une manette physique pendant le pilotage | traitée : révocation immédiate sous verrou, et « manette physique » inclut le clavier-souris quand il compte |
| **HID-02** | blocage du serveur par `send()` | traitée : toutes les opérations de socket sont non bloquantes, une réponse impossible à écrire est abandonnée et comptée |
| **HID-03** | suppression d'un chemin de socket **non possédé** | traitée : périphérique et inode enregistrés au `bind`, vérifiés avant toute suppression ; `lstat`, lien symbolique refusé |
| **HID-04** | suppression d'une socket appartenant à **une autre instance active** | traitée : sonde `connect()` — un pair vivant signifie refus, non suppression |

Ce que j'avais appelé « HID-03 » — l'expiration de l'authentification — est également un ajout de ma
part, conservé et consigné au §13.

### 11. Quatre défauts de plus, trouvés par l'exécution

1. **`systemd-run` fait passer la commande par l'expansion de systemd**, où `$$` signifie un dollar
   littéral. Le fichier de PID contenait donc `$`, et le registre enregistrait `$` comme PID. Trouvé
   par le test de confinement réel, pas par relecture. L'enveloppe est désormais un **fichier**, que
   systemd ne relit pas, et un PID non numérique fait échouer l'allumage.
2. **Un chef de groupe éphémère perdait son `pgid`** : il était demandé à `ps` après la mort du
   processus, donc enregistré `unknown` — précisément quand un descendant réadopté avait le plus
   besoin d'être atteint.
3. **Mon propre cas H3 était devenu creux.** En exécutant le prédicat par `exec` dans un bash neuf,
   une fonction shell n'existait plus : elle échouait aussitôt au lieu de bloquer, et le cas passait
   pour la mauvaise raison. Il exige maintenant une preuve que le prédicat a bien tourné.
4. **Mon cas H9 traitait un code de retour normal comme un échec** : `guard_members` rend le statut
   de `pgrep`, qui vaut 1 quand un groupe est vide.

### 12. Confinement réel par cgroup, mesuré

`tools/harness/drive_guard_cgroup_test.sh`, exécuté sur la machine du porteur avec des **processus
synthétiques seulement**, aucun lancement du jeu. Hors `nix flake check`, le bac à sable n'ayant pas
de gestionnaire de session utilisateur ; la branche est couverte par un gestionnaire simulé au cas 21.

Le sujet est l'**échappé** : un processus que son parent place dans sa propre session par `setsid`,
donc hors du groupe du chef. C'est le cas résiduel de H2, celui qu'un groupe de processus ne peut pas
retenir.

```
ok   a dedicated scope was created: wc2010-drive-...-escapee-...scope
ok   the escapee left the leader's process group
ok   the escapee is inside the scope's cgroup
ok   the escapee was killed by stopping the scope, which a process group could not have done
ok   the scope is gone after the cleanup
ok   nothing is left behind
9 passed, 0 failed
```

**Le confinement est donc démontré, et non supposé.** C'est ce qui justifie que le cgroup soit le mode
obligatoire. Reste à valider en conditions réelles, avec le jeu, ce qui attend l'autorisation du
porteur.

### 13. Ce que j'ai ajouté de ma propre initiative

Distingué des réserves de la revue, pour que l'origine de chaque exigence reste lisible.

| Ajout | Pourquoi | Cas |
|---|---|---|
| le cgroup **obligatoire**, sans repli silencieux | un repli muet rend la garantie forte indiscernable de la faible | 22 |
| **deux délais d'authentification** du pilote, pour saluer et pour le silence | un client attaché et muet retenait l'unique place pour la vie du processus | socket 18, 19 |
| gestionnaires de signaux **réarmés** après un nettoyage | une session en deux phases perdait toute protection pour la seconde | 23 |
| une commande inexécutable **fait échouer** l'allumage | sinon l'appelant ne distingue pas « démarré » de « jamais lancé » | 24 |
| les sockets **enregistrées** | la règle les concernant était vide : rien n'écrivait la liste que le nettoyage lisait | 25 |
| étiquettes refusées si elles portent une espace ou une barre oblique | elles produisaient un nom d'unité impossible à arrêter | 26 |
| un cas comparant **les documents au code** | huit affirmations de la documentation n'étaient pas honorées par le code | 32 |

### 14. Levée documentée de R1 à R3

Préalable à l'essai réel autorisé au point D du mandat du 2026-12-05. Les chiffres de cette section ont été dépassés deux fois ; ils sont au §17.
confinement réel, CI verte.

#### R1 — vérifier l'identité avant **chaque** signal, et préférer l'arrêt du scope possédé

Le défaut était exactement celui que H8 et H9 décrivent, et que ma première lecture avait manqué : le
contrôle siégeait **une fois** à l'entrée de `guard_kill`, qui envoyait ensuite jusqu'à sept signaux.
Un PID peut être recyclé entre le `TERM` et le `KILL`, et le `KILL` atterrit alors sur un inconnu.

Tout signal passe désormais par l'une de deux fonctions, et les deux revérifient :

| Fonction | Ce qu'elle exige avant de signaler |
|---|---|
| `guard__signal` | le PID est vivant **et** porte l'identité enregistrée |
| `guard__signal_group` | le `pgid` **est** le PID du chef, et ce chef est vivant et vérifié |
| `guard__signal_descendants` | l'identité de chaque descendant est lue à sa découverte et revérifiée au signal |

Deux cas le vérifient, et le second a été ajouté parce que le premier n'avait pas de dents : il
contrôlait l'**orthographe** de `kill`, si bien qu'en supprimant la vérification des deux fonctions
il passait encore. Le second extrait le corps de chaque fonction et vérifie que le contrôle
**précède** le signal.

Il ne reste **aucun** `kill` direct. La justification que j'avais écrite pour le dernier — « l'enfant
direct retenu par `wait` ne peut pas voir son PID recyclé » — était **fausse** : bash moissonne ses
enfants d'arrière-plan dans son gestionnaire de `SIGCHLD`, donc le noyau libère le PID à la
moisson et non au `wait`. La revue l'a démontré. Ce dernier signal passe désormais aussi par le
chemin vérifié.

Et en mode cgroup, `guard_kill` **arrête le scope possédé d'abord**. Arrêter une unité ne demande
aucune preuve qu'un PID ou un `pgid` soit encore celui qui a été enregistré — précisément la preuve
que H8 et H9 montraient absente. Les signaux ne sont plus que le repli du mode sans cgroup.

#### R2 — un scope arrêté, un scope actif, et un état invérifiable sont trois faits distincts

`guard__scope_state` rend `active`, `stopped` ou `unknown`, et seule la preuve d'un arrêt retire une
entrée. Les deux autres la **conservent**, avec la raison écrite dans `guard.unresolved`, et la
clause 8 refuse alors d'ouvrir la session suivante.

Un point a été établi **par la mesure et non par supposition**, puis corrigé une seconde fois.
`is-active` n'est **plus consulté du tout** : il rend **3** pour un scope en état `deactivating`,
c'est-à-dire un arrêt encore en cours avec des processus vivants dans le cgroup, et le lire comme un
arrêt prouvé déclarait propre un scope qui ne l'était pas. Le garde lit désormais l'état **par son
nom**, et compte ce qui reste dedans :

| Ce que le garde lit | Conclusion |
|---|---|
| `ActiveState` = `active`, `activating`, `deactivating`, `reloading` | `active` — rien n'est prouvé arrêté |
| `ActiveState` = `inactive` ou `failed`, **et** `TasksCurrent` vide ou nul | `stopped` |
| `ActiveState` = `inactive`, **mais** `TasksCurrent` > 0 | `active` — inactif ne suffit pas |
| la commande échoue, expire, ou répond autre chose | `unknown` — l'état n'est pas établi |

Et `guard__stop_scope` **attend la fin** de l'arrêt, borné par `GUARD_SCOPE_STOP_WAIT` : la borne
précédente portait sur le client `systemctl`, non sur le travail de systemd, dont le
`TimeoutStopSec` est de 90 s sur cette machine — la tuer n'arrêtait rien, elle aveuglait le garde.

Une réserve d'exploitation en découle, mesurée : un titre qui ignore `SIGTERM` terminera **toujours**
la session avec une entrée de scope conservée et un `guard_resolve` manuel à faire, puisque 45 s de
patience sont inférieures aux 90 s de systemd. C'est le comportement voulu — mieux vaut une entrée à
résoudre qu'un nettoyage faussement déclaré.

#### R3 — ne jamais supprimer ce dont la propriété et l'identité ne sont pas établies

`guard_register_socket` enregistre **périphérique et inode** au moment où la socket existe et est
connue comme nôtre, et **refuse** d'enregistrer un chemin qui n'est pas une socket ou dont l'identité
est illisible : l'enregistrer serait enregistrer l'intention de supprimer quelque chose d'inidentifié.

Au nettoyage, `guard__owns_socket` compare avant de retirer. Un chemin portant désormais autre chose
est **laissé intact** et signalé, et l'entrée est conservée. Un cas le vérifie en remplaçant la
socket par un fichier au contenu connu, qui doit encore s'y trouver, par son contenu, après le
nettoyage.

C'est la règle que le pilote HID applique de son côté depuis HID-03 et HID-04. Le harnais Bash en
était dispensé sans raison ; il l'applique maintenant **en partie**, et la différence est dite :
`[ -h ]` refuse un lien symbolique, mais il n'y a **pas** de sonde de vivacité comme le `connect()`
du pilote, et `rm -f` reste séparé du `stat` qui l'autorise, donc une réutilisation d'inode entre les
deux resterait indétectable. Je n'ai pas su la reproduire ici — tmpfs et btrfs allouent les numéros
d'inode de façon monotone — mais sur ext4 le cas est réel, et un shell ne peut pas supprimer par
descripteur.

### 15. La revue ciblée de R1 à R3 : défavorable, et ce qu'elle a trouvé

Verdict de la revue indépendante du 2026-12-05 : **R1, R2 et R3 ne sont pas levées**. Elle
recommandait de ne pas tenir le §14 pour une autorisation d'essai avant correction de trois défauts
graves. **L'essai n'a pas été lancé.**

Deux de ces trois défauts finissaient par faire imprimer « aucun résidu » au-dessus d'un processus
laissé vivant, c'est-à-dire INC-001 reproduit par l'outil écrit pour l'empêcher.

| | Défaut | Correction |
|---|---|---|
| **F1** | `is-active` rend **3 pour un scope en état `deactivating`** — un arrêt encore en cours, processus vivants dans le cgroup. Lu comme un arrêt prouvé. Et la borne de 15 s sur le client `systemctl` ne borne pas le travail de systemd, dont le `TimeoutStopSec` est de 90 s : la tuer n'arrête rien, elle **aveugle** le garde | `is-active` n'est plus consulté. `show -p ActiveState` donne l'état **par son nom**, et `TasksCurrent` compte ce qui reste dans le cgroup. « Arrêté » signifie désormais *inactif **et** rien dedans*. `guard__stop_scope` **attend la fin** de l'arrêt, borné |
| **F2** | `guard_kill` rendait 0 au premier contrôle de vivacité, avant tout travail de groupe. Dans la forme même de H2 — le chef sort, un descendant reste dans son groupe — rien n'était signalé et le registre était vidé | un PID disparu dont le groupe a encore des membres rend **2** : rien n'est signalé, car H9 l'interdit une fois le chef mort, mais ce n'est pas déclaré propre. La tension entre H2 et H9 est désormais **écrite** : elle est insoluble en mode sans cgroup, ce qui est la raison du cgroup obligatoire |
| **F3** | le nom d'unité était une fonction pure de l'étiquette, donc deux allumages de même étiquette demandaient la même unité ; le second échouait et son chemin d'échec **arrêtait l'unité du premier, encore en cours** | un compteur et un aléa par allumage |

Et six défauts de moindre gravité, tous corrigés : un appelant pouvait n'arrêter aucun scope **ni**
envoyer de signal (F4) ; le détecteur de fuite de la suite lisait **cinq** variables contre six
champs, donc ne pouvait pas échouer (F5) ; le cas statique de R1 testait l'orthographe de `kill` et
passait encore sans aucune vérification (F6) ; le sixième champ n'avait pas été déclaré `local`, donc
le registre écrasait la variable globale de l'appelant (F7) ; une assertion de R3 était morte, deux
tests nus empilés (F8) ; et la parité revendiquée avec HID-03/HID-04 était fausse (F9).

### 16. Trois cas qui ne pouvaient pas échouer

Consignés à part parce qu'un test faux donne une assurance fausse, et que c'est la troisième fois.

1. **Le cas H2** faisait **lui-même** le `kill -KILL -- -$pgid` et n'appelait jamais `guard_kill`. Il
   prouvait que tuer un groupe fonctionne, pas que le garde le fasse.
2. **Le cas statique de R1** : en supprimant `guard_is_the_same_process` des deux fonctions, il
   passait toujours.
3. **Le cas « l'échappé a quitté le groupe du chef »** du test cgroup comparait au groupe d'un chef
   **déjà mort**, donc à une chaîne vide : il tenait pour n'importe quelle valeur. Le groupe du chef
   est maintenant enregistré **avant** sa sortie, et le PID de l'échappé pris par `$!` au lieu d'un
   motif `pgrep` qui pouvait attraper le `sleep 600` de l'autre suite.

### 17. L'état après correction

**52 cas** de harnais, **18** de confinement réel sur systemd, CI verte. Le scénario exact que la
revue avait reproduit est désormais un cas : un descendant qui **ignore SIGTERM**, dans un scope, et
le garde ne déclare pas le nettoyage réussi, conserve l'entrée, la nomme dans son rapport, refuse
d'ouvrir une session par-dessus, puis réussit une fois l'arrêt terminé.

**L'essai attend une seconde revue ciblée**, comme le point D l'exige.

### 18. La seconde revue ciblée : R3 levée, R1 et R2 non. Sept corrections de plus

Verdict du 2026-12-05 : **R3 levée**, **R1 non levée de peu**, **R2 non levée**. La revue
recommandait de ne pas lancer l'essai. **Il ne l'a pas été.**

Deux de ses défauts finissaient encore par imprimer « aucun résidu » au-dessus d'un processus vivant,
par un chemin différent du premier tour.

| | Défaut | Correction |
|---|---|---|
| **H1** | la branche `stopped` de `guard_kill` **réintroduisait F2 à l'identique** : le contrôle du groupe d'un PID mort était dans l'*autre* branche. Et un nom d'unité qui ne résout pas lit `stopped`, donc un sixième champ tronqué, un nom sans suffixe `.scope` ou une unité jamais créée y menaient | `guard_kill` n'a plus qu'**un seul verdict**, `guard__kill_verdict`, par lequel tous les chemins passent. Aucune branche ne peut sauter le contrôle du groupe ni la relecture du scope |
| **H2** | les sorties anticipées du PID mort contournaient la relecture du scope — la seule sortie qui **déclare propre** était la seule qui ne revérifiait rien | idem : un verdict unique |
| **M3** | `GUARD_SPAWN_SEQ` s'incrémente **dans** le sous-shell de `pid=$(guard_spawn …)` et y meurt : deux allumages de même étiquette portaient tous deux `-1-`, et l'unicité ne tenait qu'à 15 bits de `$RANDOM`. Mon commentaire « unique par allumage » était **faux** | le nom vient du suffixe `mktemp` du dossier de travail, déjà unique et **sur disque** |
| **M4** | la branche cgroup n'emploie **pas** `setsid`, et j'y enregistrais quand même le PID comme identifiant de groupe. Le test d'appartenance de `guard__signal_group` — celui censé prouver que le groupe est à nous — passait donc sur une valeur **inventée par le garde**, et tout signal de groupe visait un identifiant inexistant | en mode cgroup le groupe est honnêtement `unknown` : le scope **est** le mécanisme |
| **M5** | un **nom** d'unité était traité comme une **identité** : rien n'enregistrait qu'elle eût jamais existé | le scope n'est enregistré qu'une fois l'enveloppe ayant rapporté son PID, ce qui prouve qu'elle a tourné dedans ; et le chemin d'échec n'arrête une unité que s'il la **voit** exister |
| **L6** | un lien symbolique mort sur une socket enregistrée : `-e` est faux pour lui, donc l'entrée était abandonnée **sans aucun signalement** | `-e` ou `-h`, dans les deux lecteurs ; et le rapport la classe en **constat**, non en remarque, pour s'accorder avec le nettoyage qui conserve l'entrée |
| **L7** | `guard__capture_bounded` rendait 1 et non 124 à expiration, contre la clause 3 du fichier | 124, et les fichiers `capture.*` bloquent une session comme les autres résidus |

Le dernier `kill` direct a disparu lui aussi. Il ne servait qu'au cas d'une identité illisible — or
une identité illisible signifie qu'il n'y a plus d'entrée dans `/proc`, donc que le processus est
**déjà parti** et que `wait` rend aussitôt. Tuer sur une identité illisible, c'était tuer un PID
peut-être recyclé, qui est tout le danger.

### 19. Cassures de contrôle, faites par moi cette fois

Trois tests de mes propres cas ont été vérifiés en **cassant le code** et en observant l'échec, parce
que la revue a dû me le démontrer deux fois :

| Cassure | Cas qui échouent |
|---|---|
| rendre au verdict sa forme à branches | **F2**, **H1**, **H2** |
| renommer l'unité depuis la seule étiquette | **F3**, **M3** |
| réclamer le PID comme groupe en mode cgroup | **M4** |

Et le garde restauré repasse les 57 cas. Un cas qui ne peut pas échouer ne prouve rien, et je ne le
sais plus seulement par principe.

### 20. État, et la réserve d'exploitation qui subsiste

**57 cas** de harnais, **18** de confinement réel, CI verte.

Une limite mesurée, assumée, et qui n'est pas un défaut : le `TimeoutStopSec` d'un scope transitoire
vaut 90 s, contre 45 s de patience du garde. Un titre qui ignore `SIGTERM` terminera donc **toujours**
la session avec une entrée de scope conservée et un `guard_resolve` à faire à la main. C'est le choix
voulu : mieux vaut une entrée à résoudre qu'un nettoyage faussement déclaré.

**L'essai attend une troisième revue ciblée.**

### 21. La troisième revue : R3 non régressée, R1 et R2 non levées. Et un défaut que j'avais introduit

Verdict du 2026-12-05 : **R3 non régressée**, **R1 non levée de peu**, **R2 non levée**. L'essai n'a
pas été lancé.

**D1 est un défaut que j'ai créé en corrigeant M5 au tour précédent.** En déplaçant
`guard__record_scope` après le rapport de PID — pour répondre à l'objection « ne pas enregistrer une
unité peut-être jamais créée » — le chemin « n'a jamais rapporté de PID » n'enregistrait plus **rien
du tout**. La revue l'a reproduit sur le vrai gestionnaire de session : un processus vivant ignorant
`SIGTERM`, dans un scope orphelin, registres vides, `guard_end` à 0, **« aucun résidu »**, et la
session suivante s'ouvrant proprement par-dessus. C'est la clause même de R2, et la signature
d'INC-001.

La correction renverse mon raisonnement : le vrai défaut de M5 était d'**arrêter** une unité par son
nom, ce que l'unicité des noms a réglé. Enregistrer tôt ne coûte rien — une unité jamais créée lit
`stopped` et est écartée sans dommage — tandis qu'enregistrer tard coûte la seule garantie dont R2
parle. Le dossier de travail reste aussi en place, pour que la clause 8 refuse la session suivante.

**D2** était une lacune de R1 : `guard__signal_descendants` ne vérifiait pas que **la racine** fût
encore le processus enregistré. Il signalait donc les enfants de ce PID *à cet instant*, et la revue
l'a démontré en tuant l'enfant d'un arbre dont le garde n'avait aucune entrée. Pire : un processus
enregistré est réadopté par init, donc son PID quitte `/proc` en deux cents millisecondes, et les
trois balayages post-mortem tournaient tous sur un PID qui n'était plus le nôtre. L'identité de
chaque enfant était bien contrôlée — ce n'était donc pas H8, mais autre chose : signaler des
sous-arbres jamais prouvés nôtres, dans la fenêtre de recyclage même qui avait servi à justifier le
retrait du dernier `kill` direct.

Trois points moins graves du même passage : `guard_begin` affectait le registre **avant** de valider,
si bien qu'un second appel refusé repointait la session ouverte vers le dossier qu'il venait de
rejeter (D3) ; `guard__identity` **forkait** deux fois, donc sous épuisement de processus — l'état
qu'un titre emballé crée — elle rendait vide pour un processus bien vivant, que les deux attentes
bornées lisaient alors comme « déjà parti » ; et l'absence de `pgrep` rendait le contrôle de groupe
silencieusement vide.

### 22. Un cas qui ne pouvait pas échouer, et une prémisse fausse

La revue a relevé que mon cas **M3** restait vert quand on réinstallait le défaut exact qu'il nomme :
il prouvait « le nom n'est pas une fonction pure de l'étiquette », ce qu'un autre cas prouvait déjà.
Il vérifie maintenant que le suffixe **est** celui de `mktemp` — six caractères que ni un compteur ni
`$RANDOM` ne produisent.

Et mon propre cas **D2** échouait sur une **prémisse fausse** : `bash -c "… ; sleep 300"` **exec** sa
dernière commande simple, donc la racine *devenait* le `sleep` et l'enfant d'arrière-plan n'était
plus son descendant. Le code était correct ; c'est le cas qui testait autre chose que ce qu'il
annonçait. Corrigé par un `wait` final.

### 23. État

**59 cas** de harnais, **18** de confinement réel, CI verte. Les deux correctifs bloquants ont été
vérifiés en **cassant la production** : retirer la garde de racine fait échouer **D2** ; retirer
l'enregistrement du scope à l'allumage fait échouer **H11**, **F3** et **M3**.

**L'essai attend une quatrième revue ciblée.** Trois revues l'ont refusé, et chacune avait raison.

### 24. La quatrième revue, sur l'architecture réduite : trois défauts bloquants, dont un déterministe

Verdict du 2026-12-05 : **ne pas procéder**. Trois défauts bloquants, et un résultat de test par
mutation qui compte autant qu'eux.

| | Défaut | Correction |
|---|---|---|
| **B1** | **aucune écriture de registre n'était vérifiée**. Dossier d'état non inscriptible — disque plein, quota, système en lecture seule, mauvais propriétaire : `guard_begin` rendait 0, `guard_launch` rendait 0 **et un nom d'unité**, un scope réel tournait, rien sur disque ne le nommait, et le harnais imprimait « aucun résidu ». **Déterministe, pas une course**, et cela annulait la propriété sur laquelle toute l'architecture repose | le dossier est prouvé inscriptible avant toute promesse ; chaque écriture est vérifiée **et relue** ; un échec pose `GUARD_BROKEN`, et aucun chemin ne peut plus rendre succès ensuite |
| **B2** | `guard_manager_ready` posait la **mauvaise question**. `is-system-running` est un bulletin de santé : il rend `degraded` et sort 1 dès qu'une unité utilisateur a échoué, alors que le gestionnaire sait parfaitement créer un scope. La revue l'a atteint par accident, tous les lancements ont été refusés — **et la suite cgroup a sauté en vert**, seul contrôle des trois propriétés insimulables, passant sans rien exécuter | la question devient une **capacité** : la version du gestionnaire, non sa santé. Et la suite cgroup **échoue** au lieu de sauter, sauf si on le demande par son nom |
| **B3** | `guard_scope_state` rend `stopped` pour une unité qui **n'a jamais existé** — systemd répond `inactive` sans tâches. Et `systemd-run` est lancé en arrière-plan, donc un client orphelin peut créer le scope *après* que `guard_launch` a renoncé. Effacer une intention sur `stopped` seul supprimait la seule ligne qui la nommait | une intention n'est effacée que sur **preuve positive** : sa ligne d'unité existe **et** cette unité est démontrée arrêtée. Sinon elle reste |

Et `guard_close` comme `guard_observe` lisent désormais le fichier des constats : aucun des deux ne
le faisait, si bien qu'une session pouvait finir sur « aucun résidu » avec un constat écrit sur
disque.

### 25. Le test par mutation, et ce qu'il a dit de mes tests

La revue a muté le code dix fois. **Quatre mutants n'étaient pas détectés**, dont celui qui déplace
l'écriture de l'intention **après** le `systemd-run` — c'est-à-dire la propriété affichée de D-039.

Trois sont désormais pris, et le quatrième a une leçon.

1. **L'ordre de l'intention** ne peut pas être vérifié à l'exécution : `systemd-run` est lancé en
   arrière-plan, donc une sentinelle « copie le fichier quand tu démarres » est une course que le
   parent gagne presque toujours. J'en ai écrit une, et **elle passait contre le mutant**. Le
   contrôle est maintenant **structurel** : l'ajout doit apparaître avant l'appel dans le corps de
   la fonction.
2. **`deactivating`** passait par construction : le compte de tâches du simulacre disait `active` de
   toute façon. Un cas l'isole, tâches à zéro.
3. **Le balayage de la mémoire partagée** n'avait aucune sentinelle. Un cas crée un objet au vrai
   motif et le retire.
4. **Le réarmement des gestionnaires de signaux** est resté indétectable — et la raison est la
   bonne : dans le harnais réduit, `guard_close` ne désarme **jamais**, seul `guard_end` le fait.
   Le réarmement était donc **du code mort**. Je l'ai retiré. Une ligne qu'aucun test ne peut
   atteindre est une ligne dont on ne peut rien savoir, et la garder pour se rassurer est pire que
   de ne pas l'avoir.

Deux autres défauts de mes cas, relevés par la revue : le test d'« interruption » n'interrompait
rien — bash diffère un gestionnaire jusqu'à la fin de la commande au premier plan, et le script
intérieur dormait cinq minutes, soit **cinq des six minutes de la suite**. Et le contrôle des noms
fantômes acceptait tout nom présent dans le harnais **archivé**, si bien que la procédure d'essai
nommait trois fonctions retirées : **elle n'était pas exécutable telle qu'écrite**. La suite tourne
maintenant en 52 secondes.

### 26. Corrections secondaires du même passage

`timeout` sans `-k` envoie `SIGTERM` puis attend indéfiniment, donc aucune des attentes n'était
réellement bornée face à un client qui l'ignore. Les gestionnaires de signaux appelaient `guard_close`
puis `exit`, ce qui déclenchait le gestionnaire `EXIT` et fermait **deux fois**. Une ligne de registre
tronquée était écartée en silence ; elle est conservée et signalée. `RuntimeMaxSec=0` est accepté par
systemd et **tue à l'instant** (mesuré, code 143) tandis qu'une valeur énorme équivaut à aucun délai :
les deux sont refusées. Et le délai est désormais **relu** chez systemd par `RuntimeMaxUSec`, car le
harnais ne pouvait pas distinguer un délai en vigueur d'un délai rejeté — alors que c'est la seule
chose qui termine le run si le script meurt.

### 27. État

**40 cas** simulés, **19** sur le vrai gestionnaire, CI verte. La suite simulée dure 52 secondes.
Quatre revues ont refusé l'essai, et chacune avait raison.
