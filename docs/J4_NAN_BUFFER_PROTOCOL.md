# Protocole : comparer le nombre déclaré aux données disponibles

> Demandé au point E du mandat du 2026-12-04. **Rien ici n'est exécuté** : les lancements
> automatisés attendent la validation du porteur. Ce document est le protocole, pas son résultat.
>
> L'hypothèse testée reste une **candidate**, jamais une cause démontrée.

## 1. Ce que le code donne déjà

Établi par lecture, rapport §61 : `sub_827399C0` parcourt une table d'enregistrements de huit
octets et téléverse, pour chacun, un bloc de constantes par paquet de type 0.

| Décalage | Taille | Contenu |
|---|---|---|
| +0 | `u16` | l'indice de la première constante |
| +2 | `u16` | le nombre de registres **déclaré** |
| +4 | `u32` | le décalage de la source, relatif au troisième argument |

L'en-tête émis vaut `((nombre − 1) << 16) | ((indice + 0x1000) × 4)`, et la charge est un `memcpy`
de `nombre × 4` octets depuis la source.

Rien, à cet endroit, ne vérifie que le nombre déclaré corresponde aux données réellement présentes.

## 2. Les cinq grandeurs à comparer

Le porteur en demande cinq. Voici, pour chacune, ce qui la fournit et ce qu'elle coûte.

| Grandeur | Où la prendre | Difficulté |
|---|---|---|
| **1. le nombre de constantes déclaré** | `r28` dans la boucle, soit `u16` à `enregistrement+2`, en registres ; divisé par quatre, en constantes | aucune : une lecture |
| **2. le nombre de mots effectivement disponibles** | de l'adresse source jusqu'à la fin de la région qui la contient | **c'est la grandeur difficile**, voir §3 |
| **3. la longueur des données initialisées** | non observable directement ; approchée par le décalage du **premier mot non fini** dans la source | indirecte, et c'est une approximation qu'il faut dire |
| **4. les limites du tampon** | l'allocation contenant `r24 + décalage` | demande l'en-tête de bloc du tas invité, voir §3 |
| **5. les valeurs réellement émises** | déjà mesurées côté GPU par le correctif 0040, par forme de paquet | acquis |

La grandeur 3 mérite une précision, parce qu'elle décide de la force de la conclusion. « Longueur
des données initialisées » n'est pas lisible en mémoire : rien ne distingue un flottant valide d'un
flottant valide laissé par un usage antérieur. Ce que l'on peut mesurer, c'est **où commencent les
non-nombres**. Si ce décalage est stable d'un enregistrement à l'autre et coïncide avec une frontière
de l'allocation, l'hypothèse se renforce beaucoup ; s'il varie sans rapport avec les bornes, elle
tombe.

## 3. Comment obtenir les bornes de l'allocation, sans deviner

Trois voies, de la plus sûre à la plus faible.

**A. L'en-tête du bloc du tas invité.** Le titre alloue par ses propres fonctions ; un bloc porte
presque toujours sa taille juste avant sa charge utile. À déterminer en lisant l'allocateur du jeu,
ce qui est un travail statique faisable dès maintenant et sans exécution. C'est la voie à préférer :
elle donne une borne **exacte**.

**B. La table elle-même.** Les enregistrements sont consécutifs et leurs décalages de source le sont
probablement aussi. Le décalage du *suivant* borne alors la source du *courant*. Faible, parce que
rien ne garantit l'ordre, mais gratuite, et vérifiable : si les décalages croissent régulièrement sur
tous les enregistrements d'une table, l'ordre est établi par la mesure.

**C. Les pages invitées.** Une borne supérieure grossière par la fin de la page ou de la région
allouée. Utile seulement pour écarter les cas absurdes.

**La voie A est à instruire en priorité, et elle est statique.** C'est donc le prochain travail
indépendant, sans attendre une autorisation d'exécution.

## 4. L'instrument, s'il est autorisé

Une passe de sonde privée sur `sub_827399C0`, qui pour chaque appel parcourt la table comme la
fonction le fait et enregistre, par enregistrement :

```
indice  nombre_déclaré  source  premier_mot_non_fini  nombre_de_non_finis  borne_du_bloc
```

Discipline du mandat D, les six points :

| Exigence | Comment |
|---|---|
| tests synthétiques | la logique de parcours et de comparaison dans un en-tête testable, sans entrées-sorties, comme `constant_watch.h` |
| contrôle positif | le compteur d'enregistrements parcourus doit être non nul dans une scène articulée |
| contrôle négatif | aucun enregistrement rapporté avant la première géométrie articulée |
| présence dans le binaire | la chaîne du compte rendu dans le module de la sonde |
| preuve d'exécution | une ligne par seconde sur le chemin étudié |
| limites documentées | nombre d'enregistrements retenus borné, dépassements comptés, et le caractère **approché** de la grandeur 3 |

Coût : une lecture de huit octets et une boucle bornée par appel. `sub_82739C48` a été mesuré entre
2 640 et 7 680 appels par seconde (§52) ; l'instrument doit donc agréger et ne rien journaliser par
appel.

## 5. Ce que chaque résultat conclurait

Il faut le dire **avant** la mesure, pour que le résultat ne soit pas interprété après coup.

| Observation | Conclusion |
|---|---|
| le premier mot non fini tombe exactement à la fin de l'allocation, sur plusieurs enregistrements | l'hypothèse est **fortement soutenue** : le nombre déclaré dépasse le tampon |
| il tombe à un décalage **constant** inférieur à la borne | le défaut est dans le remplissage de la source, pas dans le nombre |
| il varie sans rapport avec les bornes | l'hypothèse **tombe**, et il faut chercher qui écrit la source |
| aucun mot non fini à la source alors que le GPU en reçoit | la corruption naît **entre** la source et l'anneau, donc dans le `memcpy` ou le chemin recompilé |
| le nombre déclaré est toujours cohérent avec la source | l'hypothèse **tombe** |

La dernière ligne est la plus importante à écrire d'avance : ce protocole doit pouvoir **réfuter**
l'hypothèse, sans quoi il ne la teste pas.

## 6. Ce qui est explicitement exclu

Aucune correction spéculative du nombre de constantes, même si la mesure montrait un dépassement :
l'écrire à la main masquerait le producteur au lieu de l'identifier, et c'est la consigne du porteur.
Aucune régénération du code invité. Aucune modification des données originales.

## 7. L'instrument, préparé

`src/gpu/xenos/descriptor_watch.h`, correctif 0044, **15 cas synthétiques**. Aucune entrée-sortie :
il ne lit pas de mémoire, ne détient aucun pointeur vers l'invité, et ne peut donc pas être ce qui
faute. La sonde qui parcourra la vraie table lui passe des valeurs déjà décodées.

Les quatre consignes du porteur sont **imposées par la forme du code**, non confiées à la mémoire :

| Consigne | Comment elle est tenue |
|---|---|
| vérifier les bornes **avant** toute lecture | l'appelant doit présenter une étendue lisible explicite ; `ClipToReadable` dit combien de mots il peut prendre, et sans borne la réponse est **zéro**. Aucun chemin ne lit d'abord |
| ne pas assimiler le premier NaN à la fin des données initialisées | le champ s'appelle `first_non_finite_word`, et il n'existe **aucun** champ nommé pour une longueur de données initialisées : cette longueur n'est pas observable, et un nom ne doit pas la suggérer |
| ne pas assimiler une page à une allocation | `BoundOrigin` voyage avec la mesure — `kAllocation`, `kNextRecord`, `kPage`, `kUnknown` — et `IsExactBound` n'est vrai que pour la première. Une borne déduite d'une page ne peut pas être relue plus tard comme l'étendue d'une allocation |
| corréler avec les paquets réellement émis | `packet_header()` reconstruit l'en-tête que l'émetteur écrirait, qui est exactement la clé des formes de `PacketShapeTally`. Les deux mesures se **joignent** au lieu d'être supposées concordantes |

Les distinctions demandées sont des champs séparés : indice, nombre déclaré, décalage de source,
étendue lisible **et son origine**, mots effectivement classés, motifs par forme, premier motif non
fini et son décalage, et si la série non finie court jusqu'à la fin de ce qui a été lu.

Un cas vérifie aussi qu'un nombre de `65535` registres est traité sans broncher : le §61 a établi que
le champ est un `u16` et que rien ne le contraint à cet endroit. Cela fait 16 383,75 constantes — pas
même un nombre entier — ce qui mérite d'être remarqué si la mesure le rencontre, plutôt qu'écarté
comme impossible.

La table retient 64 enregistrements et **compte ce qu'elle laisse** : deux tables précédentes ont
saturé, à 24 puis à 128 formes, et une borne qui cache ce qu'elle écarte transforme une fraction en
apparence de totalité.

**Il reste la sonde invitée**, qui parcourra la table et appellera ceci. Elle demande une exécution,
donc votre validation.

## 8. La sonde, écrite et compilée

Neuvième passe de la sonde privée, accrochée à `sub_827399C0`. Elle **n'est pas exécutée** : les
lancements attendent la validation du pilotage.

L'en-tête testable a été **installé** pour qu'elle emploie ce code et non une copie : correctif 0045
déplace `descriptor_watch.h` vers `include/rex/gpu/`, et en extrait `FloatShape`/`ShapeOf` vers
`include/rex/gpu/float_shape.h`, que `constant_watch.h` inclut désormais au lieu de les déclarer. Il
n'existe donc qu'**un seul** test de bits dans le projet, couvert par une seule suite.

### Comment la consigne des bornes est tenue

`rex::kernel::be_ptr<u32>::TryGetHost()` rend null « quand l'adresse n'est dans aucun tas, que sa
page n'est pas lisible, ou que le fil appelant n'a pas de runtime ». C'est la vérification demandée,
et elle précède **toute** lecture : la marche s'arrête au premier refus, page par page, et aucune
lecture n'est tentée sur une adresse que le titre lui-même ne pourrait pas lire.

Sa granularité est la **page**. La borne est donc enregistrée comme `kPage`, pour laquelle
`IsExactBound` est faux — une page n'est pas une allocation, et le type l'empêche d'être relue comme
telle plus tard. Quand le décalage de l'enregistrement suivant est plus grand, cette borne plus
serrée est enregistrée comme `kNextRecord`, qui n'est pas non plus une allocation.

### Ce qu'elle rapportera

Une ligne par seconde — la fonction est appelée de 2 640 à 7 680 fois par seconde (§52), donc rien
n'est journalisé par appel — puis une ligne par enregistrement retenu :

```
descriptor: c<indice> + <nombre> registers from +<décalage>, header <en-tête>;
  seen N, bound W words by <origine> (exact: oui/non), read R, exceeded the bound K times;
  non-finite M of them, first at word F value <motif>, runs to the end K times
```

Les six grandeurs demandées y sont **séparées** : l'indice, le nombre déclaré, le décalage de source,
l'étendue lisible **et son origine**, les motifs par forme, et l'en-tête qui joint la mesure aux
paquets réellement émis.

### Bornes de l'instrument

256 enregistrements par appel au plus, les tables plus longues étant **comptées** ; 64 formes
retenues, le dépassement compté ; les adresses refusées comptées à part. Vérifié présent dans
`libwc2010_fifadllzf.so` avec ses symboles.
