# Dispositif de pilotage du titre — options soumises à arbitrage

> Demandé au point C du mandat « Sécurisation du harnais de pilotage » (2026-12-04), arbitré par
> **D-038**, à la suite de
> l'incident INC-001. **Rien de ce document n'est implémenté.** Les restrictions du point E restent
> en vigueur : aucun usage de `ydotool`, aucune injection globale, aucun lancement automatisé du jeu,
> aucune modification des paramètres de sécurité du système.

## 1. Le problème à résoudre

Le dispositif actuel injecte des touches par `ydotool`, donc par `uinput`, donc **au niveau du
noyau**, vers la fenêtre qui possède le focus. Il en découle trois défauts qui ne sont pas réparables
par de la prudence :

1. La destination n'est pas choisie mais héritée du bureau. Une perte de focus suffit à envoyer les
   frappes ailleurs.
2. Le mécanisme est global. **Isoler la session graphique ne le contient pas** : `uinput` agit
   au-dessus de tout compositeur.
3. Le pilotage dépend du temps mural — « le titre a besoin d'une dizaine de secondes entre deux
   appuis » — et non d'un état observable du jeu. Toutes les mesures de l'enquête sur les valeurs non
   numériques reposent donc sur une navigation qui a fonctionné par chance.

Le troisième point n'est pas une question de sécurité, mais il décide de la reproductibilité, et donc
de la valeur des mesures.

## 2. Ce que le code permet déjà

Vérifié dans les sources du SDK, pas supposé :

- `thirdparty/sdl3/include/SDL3/SDL_joystick.h` expose **`SDL_AttachVirtualJoystick`** : une manette
  virtuelle **interne au processus**, sans périphérique noyau.
- `SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS` existe (`SDL_hints.h:1265`) ; le SDK ne le pose pas
  aujourd'hui.
- La couche d'entrée est déjà factorisée : `rex::hid::IInputDriver` avec
  `GetState(u32 user) -> Result<PadReading>`, deux implémentations existantes — `IdlePad` et
  `KeyboardMousePad` (`src/hid/input_internal.h:145` et `:221`) — enregistrées par un simple
  `drivers_.push_back` (`src/hid/input_module.cpp:72`).
- `KeyboardMousePad` ne rapporte un état **que** si la fenêtre a le focus (mesuré précédemment).

`IInputDriver::GetState` est donc exactement la couture où un pilotage peut s'insérer, sans toucher
ni au code invité ni à la fenêtre.

## 3. Les quatre options

### O-1 — Manette virtuelle par `uinput`

Un périphérique noyau se présentant comme une manette, piloté par un script.

- **Sécurité** : nettement meilleure que l'injection clavier — les événements de manette ne vont pas
  dans un champ de texte, donc **aucun risque de taper dans une fenêtre du porteur**. Mais le
  périphérique reste **global** : toute application énumérant les manettes le voit.
- **Reproductibilité** : bonne, les événements sont scriptés.
- **NixOS / Niri** : exige l'accès à `/dev/uinput`, donc une règle udev ou une appartenance de groupe
  — **une modification des paramètres du système, que le point E interdit**.
- **Intrusion dans le titre** : nulle. C'est même l'entrée native du jeu.
- **Verdict** : écartée tant que la restriction E tient, et discutable ensuite, le périphérique
  restant global.

### O-2 — Manette virtuelle interne au processus (`SDL_AttachVirtualJoystick`)

La manette existe **uniquement dans l'instance SDL du jeu**. Aucun périphérique noyau.

- **Sécurité** : très bonne. Rien de global, aucune autre application ne peut la voir ni être
  atteinte par elle. Indépendante du focus par construction, puisqu'aucune fenêtre n'intervient.
- **Reproductibilité** : bonne. Il faut néanmoins un canal pour recevoir l'état voulu, donc en
  pratique O-2 se combine avec le canal de O-3.
- **NixOS / Niri** : aucune contrainte, aucun privilège, aucune règle udev.
- **Intrusion dans le titre** : faible mais réelle — un correctif de l'hôte attache la manette, et le
  titre voit un périphérique apparaître. Il faut aussi fournir une table de correspondance pour qu'il
  la reconnaisse comme une manette Xbox.
- **Verdict** : bonne solution de repli si un correctif de la couche HID paraît trop intrusif.

### O-3 — Interface privée de pilotage de l'hôte

Un `IInputDriver` supplémentaire qui lit l'état voulu sur une socket du dossier privé et le rend là
où `KeyboardMousePad` rendrait le sien.

- **Sécurité** : la meilleure des quatre. Socket en mode 0600 dans le dossier privé, rien de global,
  rien dans le noyau, le focus n'intervient pas. La destination est le processus du jeu **par
  construction**, et non par vérification.
- **Reproductibilité** : la meilleure, et c'est son principal intérêt au-delà de la sécurité. Le
  pilotage peut être conditionné au **compteur de trames** ou aux compteurs de diagnostic plutôt qu'à
  des `sleep` de dix secondes. Les balayages à l'aveugle du dispositif actuel disparaissent.
- **NixOS / Niri** : indépendante du compositeur, de Wayland et de X. Fonctionne aussi sans affichage.
- **Intrusion dans le titre** : la plus forte en volume de code, et c'est le point à arbitrer. Elle
  siège dans le binaire mesuré. Atténuation proposée : enregistrer le pilote **seulement** si une clé
  de configuration est posée, de sorte que sans cette clé le chemin d'entrée soit inchangé ; et placer
  le correctif en fin de série, pour ne pas déplacer le contexte des correctifs de diagnostic
  existants.
- **Verdict** : recommandée comme mécanisme de pilotage.

### O-4 — Session graphique de test isolée

Le jeu dans un compositeur imbriqué (`cage`, un Niri imbriqué) ou sans affichage.

- **Sécurité** : utile, mais **à ne pas surestimer**. Elle contient un injecteur agissant au niveau du
  protocole Wayland (`wtype` par l'extension clavier virtuel, qui vise un compositeur donné). Elle ne
  contient **pas** `ydotool`, qui passe par le noyau.
- **Reproductibilité** : bonne, et elle autorise des exécutions sans affichage.
- **NixOS / Niri** : faisable ; Vulkan fonctionne dans un compositeur imbriqué.
- **Intrusion dans le titre** : nulle sur le code, mais elle **change le chemin de présentation**, donc
  elle risque de perturber précisément les anomalies à l'étude — les clignotements, la cadence des
  trames. Les mesures existantes devraient être reprises depuis une nouvelle référence.
- **Verdict** : mesure de confinement orthogonale, utile en elle-même, mais pas une réponse au
  problème d'injection.

## 4. Comparaison

| | O-1 uinput | O-2 manette interne | O-3 interface hôte | O-4 session isolée |
|---|---|---|---|---|
| peut atteindre une fenêtre du porteur | non | non | non | selon l'injecteur |
| portée du mécanisme | système | processus | processus | session |
| dépend du focus | à configurer | non | non | non |
| privilège ou réglage système | **oui** | non | non | non |
| pilotage par état du jeu | non | possible | **oui** | non |
| fonctionne sans affichage | non | oui | **oui** | oui |
| code ajouté au binaire mesuré | nul | faible | **moyen** | nul |
| perturbe les mesures en cours | non | peu | peu | **oui** |

## 5. Recommandation

**O-3 pour le pilotage, O-4 comme confinement, O-2 en repli.** O-1 est écartée tant que la
restriction E tient.

L'argument décisif n'est pas seulement la sécurité : O-3 est la seule option qui remplace le temps
mural par un état observable du jeu. Toutes les mesures de l'enquête ont jusqu'ici dépendu d'une
navigation réussie au jugé ; c'est une fragilité du même ordre que celle qui a produit INC-001.

Coût estimé pour O-3 : un correctif de la couche HID d'environ 150 à 250 lignes, un pilote de ligne
de commande côté privé, et des tests synthétiques suivant la discipline en six points. Rien dans le
code invité, aucune régénération.

## 6. Ce que j'attends du porteur

Trois arbitrages, et je n'implémente rien avant :

1. **O-3 est-elle acceptable** malgré un correctif de la couche HID dans le binaire mesuré, sachant
   qu'il serait inerte sans clé de configuration ? Sinon, O-2 ?
2. **O-4 est-elle souhaitée** maintenant, au prix d'une reprise des références de mesure, ou plus
   tard ?
3. **O-1 est-elle définitivement écartée**, ou à reconsidérer si vous acceptez une règle udev ?
