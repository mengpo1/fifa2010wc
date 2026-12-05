# Le dispositif de pilotage privé

> Décision D-038, option O-3. Implémenté le 2026-12-04. **Premier essai réel soumis à la validation
> du porteur**, après la revue indépendante.

## 1. Pourquoi il est dans le processus du jeu

Tout mécanisme extérieur au processus était soit global, soit lié au focus. Un périphérique d'entrée
du noyau atteint la fenêtre qui possède le focus — c'est ainsi que l'incident INC-001 aurait pu, en
principe, taper dans une fenêtre du porteur. Et une vérification du focus ne répare pas cela : entre
la lecture du focus et l'envoi de la touche, le focus peut changer. Aucune version plus stricte de
cette vérification n'existe ; c'est une course par construction.

Un pilote **dans** le processus a le jeu pour destination **par construction**. Il n'y a ni fenêtre,
ni périphérique, ni focus dans le chemin.

## 2. Ce qui existe, et où

| Partie | Fichier | Rôle |
|---|---|---|
| grammaire et machine à états | `src/hid/private_drive.h` | **aucune entrée-sortie**, en-tête seul, 22 cas de test |
| socket et pilote | `src/hid/private_drive_pad.{h,cpp}` | `AF_UNIX`, un client, un fil de service, 11 cas de test |
| réglages | `include/rex/hid/input_system.h` | trois clés, toutes vides ou par défaut |
| enregistrement | `src/hid/input_system.cpp` | construit **seulement** si une socket est nommée |
| client | `$P/host/drive.py` (privé) | parle le protocole, toutes les attentes bornées |

Le partage est volontaire : la partie qui peut se tromper est celle qui n'a pas d'entrées-sorties,
donc elle est testable exhaustivement. La socket est la partie mince.

## 3. Désactivé par défaut, et pas seulement inerte

`hid.private_drive_socket` est vide par défaut, et dans ce cas le pilote **n'est pas construit**.
Rien n'écoute, aucune socket n'existe, et le titre voit exactement les périphériques qu'il voyait
avant que ce code soit écrit. Ce n'est pas un drapeau à zéro dans un chemin actif : c'est une absence.

`hid.private_drive_session` est le jeton qu'un client doit présenter. **Vide, il n'accepte personne** :
nommer une socket sans nommer de jeton laisse le pilote à l'écoute et inutile, et non ouvert. Les deux
clés sont `kStartupOnly`, donc rien ne peut apparaître sous un titre en cours d'exécution.

## 4. Le protocole, et ce qu'il ne contient pas

```
HELLO <jeton>                                      présenter le jeton
SET <boutons> <lt> <rt> <lx> <ly> <rx> <ry> [ms]   poser la manette, relâchée après ms
NEUTRAL                                            tout relâcher maintenant
PING                                               signe de vie, sans effet sur la manette
BYE                                                relâcher et se détacher
```

Cinq verbes, pas six. **Il n'existe aucun verbe qui exécute quoi que ce soit**, lise un fichier ou
nomme un processus — ce n'est pas une interdiction, c'est une absence de la grammaire.

L'analyse est stricte : un champ qui n'est pas un nombre entier, ou qui ne tient pas dans son type,
refuse la **totalité** de la requête au lieu d'en appliquer une partie. Une commande à moitié
appliquée est pire qu'une commande refusée, parce qu'elle bouge le jeu sans que le client sache ce
qu'il a envoyé. Une requête invalide **relâche** la manette : un bouton maintenu est le seul état qui
ne doit jamais survivre à une incertitude.

## 5. Le retour au neutre, qui est le point et non un agrément

Chaque état expire de lui-même. Un client qui meurt en pleine pression ne doit pas laisser un bouton
enfoncé pour le reste du match : la manette revient au neutre **toute seule**, et rien n'a besoin de
remarquer la mort pour que cela arrive. Une durée demandée au-delà de cinq secondes est **écrêtée**,
pas honorée.

Les quatre chemins couverts : déconnexion propre (`BYE`), déconnexion brutale (socket fermée),
expiration du délai, et commande invalide.

## 6. Les deux modes, explicitement séparés

**Mode 1, manuel** — la manette physique du porteur. C'est l'état par défaut, le pilote n'étant pas
configuré.

**Mode 2, automatisé** — les trois clés posées et un client lancé avec le même jeton.

Aucune prise de contrôle automatique : le pilote **refuse** un client tant qu'une manette physique
est présente, et répond `ERR manual`. C'est `RefreshDevicesLocked` qui le lui dit, étant le seul code
qui sache ce qui est connecté par ailleurs.

Et un seul client à la fois : un second est **refusé et prévenu** (`ERR busy`), jamais mis en attente,
pour que deux pilotes ne puissent pas entrelacer leurs appuis dans la même manette. Le refus a
d'ailleurs demandé un correctif : le serveur n'acceptait pas la seconde connexion, qui restait donc
connectée et muette — ce qui, pour un client, se lit comme une acceptation.

## 7. La navigation reproductible

`drive.py` remplace les attentes arbitraires par des conditions observables, avec un délai maximal
par étape **et** pour l'ensemble. Il distingue ses causes d'arrêt par son code de sortie : refus (3),
expiration (4), **état inconnu (5)**, jeu disparu (6).

Le point 5 est la consigne D du porteur : les dessins par trame et les empreintes de shaders restent
des **indices**, pas des identifiants d'écran démontrés. Ils ne servent donc qu'à décider « cela a
changé » ou « cela n'a pas changé », jamais « ceci est l'écran de sélection ». Devant un état inconnu,
la navigation **s'arrête** au lieu de multiplier les appuis à l'aveugle.

## 8. Ce qui reste à faire

Le premier essai réel. Il attend la revue indépendante et votre validation.

## 9. Le protocole du premier essai réel

Autorisé au point D du mandat du 2026-12-05, **limité à cinq minutes** et à ce protocole. Ce n'est
pas une autorisation de navigation autonome prolongée.

Le script vit dans le dossier privé, `host/trial_o3.sh`, parce qu'il nomme des chemins privés. Ses
huit vérifications, dans l'ordre demandé :

| | Vérification | Comment elle est mesurée |
|---|---|---|
| 1 | le scope dédié est créé | `guard_launch` rend le nom d'unité, et systemd en confirme le délai par `RuntimeMaxUSec` |
| 2 | la socket privée est créée | `guard_wait_exists`, bornée à 60 s, puis son mode doit être exactement `600`. Le harnais la **surveille** et ne la supprime jamais : c'est le pilote qui la retire |
| 3 | l'authentification réussit | `drive.py … PING` doit rendre 0 ; un refus rend 3 |
| 4 | le titre **reçoit effectivement** les commandes | le tracé du correctif 0021 journalise `last told buttons 0x1000` pour le bouton A. C'est une preuve directe, prise dans le titre et non dans le client |
| 5 | les boutons sont relâchés | le même tracé doit ensuite montrer `0x0000` |
| 6 | la navigation s'arrête | aucun client de pilotage ne subsiste |
| 7 | le jeu se termine | `guard_end` demande l'arrêt à systemd et vérifie l'état et le compte de tâches du cgroup |
| 8 | aucune ressource résiduelle | `guard_observe` : scopes, intentions sans unité, chemins surveillés, mémoire partagée, et le fichier des constats |

Tout échec **arrête** l'essai au lieu de poursuivre, et le jeu est arrêté par le garde dans tous les
cas, y compris sur un échec précoce.

### 9.1 Deux défauts trouvés par un essai à blanc, avant tout lancement

La génération de la configuration a été exécutée seule, sans le jeu. Elle a livré deux choses :

1. **La configuration produite était du TOML invalide** : elle ajoutait une seconde section `[hid]`,
   alors que celle du porteur en a déjà une. Le titre l'aurait refusée et l'essai aurait échoué pour
   une raison étrangère à ce qu'il mesure. Les clés sont désormais insérées **dans** la section
   existante, et un contrôle analyse le fichier avant le lancement.

2. **`mnk_mode = true` aurait fait refuser le pilote.** Avec le clavier en manette, le pilote compte
   une manette manuelle présente et répond `ERR manual` — correctement, puisque quelqu'un pourrait
   jouer au clavier. La configuration d'essai le met donc à `false`.

Ce second point n'est pas un défaut mais une **conséquence voulue** de l'exigence C, et il la rend
concrète : les deux modes sont réellement exclusifs, et une session automatisée doit éteindre le
clavier-manette. La configuration du porteur n'est pas modifiée ; l'essai écrit la sienne dans son
dossier de run.

## 10. Mise à jour après D-039

Le harnais a été réduit. Les vérifications de l'essai sont inchangées dans leur intention ; leurs
moyens ont changé :

| Avant | Maintenant |
|---|---|
| `guard_spawn`, un PID suivi, `timeout(1)` autour du jeu <!-- archived-names --> | `guard_launch`, **aucun PID**, `RuntimeMaxSec` porté par systemd |
| vivacité lue sur un PID | vivacité lue sur l'état du scope |
| `guard_register_socket` puis suppression au nettoyage <!-- archived-names --> | `guard_watch` : surveillée, **jamais** supprimée |
| `guard_report_leftovers` <!-- archived-names --> | `guard_observe` |

Le protocole lui-même, `host/trial_o3.sh` dans le dossier privé, a été adapté et ne nomme plus
aucune fonction retirée.
