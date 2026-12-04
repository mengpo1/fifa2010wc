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

### 10. Réserves H8 à H14 de la seconde revue indépendante

Le texte numéroté des réserves ne m'a pas été transmis ; la correspondance ci-dessous est donc
**ma lecture** des six puces du mandat et de la contrainte sur le cgroup, et elle est écrite pour
être contestée. La revue menée en parallèle a produit les mêmes constats, ce qui conforte la lecture.

| Réserve | Ce qui n'allait pas | Ce qui le remplace | Cas |
|---|---|---|---|
| **H8** vérification de l'identité avant signalement | l'identité pouvait valoir `-`, et `guard_kill` **sautait alors le contrôle** et signalait quand même le groupe — la faille que le contrôle existe pour fermer, réouverte par sa propre valeur de repli | une identité inconnue vaut `unknown`, et `unknown` **interdit** tout signalement (code 3) | 14 |
| **H9** maîtrise de l'identité des groupes | un `pgid` est recyclé comme un PID ; le groupe était signalé même quand son chef était mort, donc sans preuve qu'il fût le nôtre | un groupe n'est signalé **que** tant que son chef est vivant et vérifié, et le `pgid` n'est plus deviné par `ps` mais égal au PID par construction de `setsid` | 15, 16 |
| **H10** nettoyage des descendants des prédicats | seul le sous-shell était tué ; ce qu'il avait engendré devenait orphelin, non enregistré, signalé par rien | l'arbre des descendants est parcouru et tué du plus profond au plus haut, avec un second balayage | 18 |
| **H11** persistance des identifiants de cgroups | les noms d'unités vivaient dans une **variable shell**, donc `pid=$(guard_spawn …)` — l'écriture documentée — les perdait, et le sous-arbre survivait en silence | `guard.scopes` sur disque | 21 |
| **H12** conservation du registre | partiellement fait ; les formes de lignes différaient entre ce qu'écrivait `guard_spawn` et ce que réécrivait le nettoyage, et une seconde lecture les analysait de travers | un fichier par nature, une forme par fichier, vérifiée par un cas | 19, 29 |
| **H13** refus d'ouvrir sur un registre non résolu | `guard_begin` tronquait le registre, oubliant des processus encore vivants | il **refuse** (code 2) et renvoie à `guard_resolve`, étape explicite | 20 |
| **H14** cgroup obligatoire, sans repli silencieux | le test de disponibilité était calculé puis **jeté**, donc la branche cgroup était prise sans gestionnaire de session, `systemd-run` échouait et le registre enregistrait le lanceur mort | `GUARD_SCOPE=require` est le défaut ; un scope impossible **fait échouer** l'allumage (code 3). `off` doit être demandé par son nom | 22 |

Quatre réserves de la revue parallèle, hors de cette liste, sont également traitées : les gestionnaires
de signaux sont **réarmés** après un nettoyage, faute de quoi une session en deux phases perdait toute
protection pour la seconde (cas 23) ; une commande qui ne peut pas s'exécuter **fait échouer**
l'allumage au lieu de renvoyer un succès (cas 24) ; les sockets sont enfin **enregistrées**, la règle
les concernant étant jusque-là vide de contenu puisque rien n'écrivait la liste que le nettoyage
lisait (cas 25) ; et une étiquette contenant une espace ou une barre oblique est refusée, car elle
produisait un nom d'unité impossible à arrêter (cas 26).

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
