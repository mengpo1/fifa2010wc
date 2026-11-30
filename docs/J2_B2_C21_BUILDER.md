# Étape B2 — C2.1 et les messages du constructeur de code (D-024)

> Mandat : [ticket #32, commentaire 7278605328](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7278605328),
> arbitrage explicite du porteur (option B), après le diagnostic réel du deuxième essai
> ([commentaire 7278576962](https://github.com/mengpo1/fifa2010wc/issues/32#issuecomment-7278576962)).
> Décision : D-024 (`docs/DECISIONS.md`).
> - **Les six messages** du constructeur de code de ReXGlue v0.11.0 sur une cible non
>   résolue sont reconnus strictement, comptés à part, et **chacun bloque C2.1**.
> - D-023 est préservé, aucun critère antérieur n'est affaibli, un format inconnu reste
>   refusé.
> - Aucune génération n'est lancée ; aucun fichier privé n'est modifié ; le garde et le
>   SDK sont inchangés. R-01 reste ouvert ; PB-2 n'est pas franchi.
>
> Étiquettes : **[V]** fait vérifié, **[H]** hypothèse, **[I]** inconnue. Les références
> `fichier:ligne` sans dossier `tools/` désignent les sources de ReXGlue v0.11.0
> construites par le flake.

## 1. Le constat [V, diagnostic relayé]

Sur l'essai `b2-run-20261129T194052Z`, `codegen` sort avec 0. Le journal est refusé pour
C2.1, et `diagnose` reproduit ce refus aujourd'hui, à la même ligne :
- **le journal actuel** : 1 934 lignes, complet, sans empreinte gardée par l'essai ;
- **les messages du constructeur** : 1 801, répartis ainsi :

  | Famille | Nombre |
  |---|---|
  | `unresolved function, no call target` | 124 |
  | `unresolved function` | 0 |
  | `unresolved conditional branch, no call target` | 1 |
  | `unresolved conditional branch` | 1 549 |
  | `unresolved b` | 124 |
  | `unresolved bl` | 3 |

- **aucun autre format suspect** ;
- **les autres lignes E et W** : 29 E et 93 W ne sont rangées dans aucune famille ; elles
  relèvent de l'analyse séparée (§7).

Ce sont des **messages**, pas des sites ni des cibles uniques : une même cible peut
revenir plusieurs fois.

## 2. Les six formats [V, sources]

Le constructeur les écrit pendant l'écriture du code, après une validation réussie :
- **dans le journal seulement**, parce que `main.cpp:72` coupe la console ;
- **sans changer le code de sortie** : `codegen` sort quand même avec 0.

Les lignes du journal ont la forme du puits de fichier (`log_sink.cpp:48-70`) :
`<date> <heure>.<ms> <niveau> <catégorie sur 10> t<fil> <texte>`. La catégorie est
`codegen` (`codegen_categories.h:16`).

| Famille | Niveau | Source | Code écrit à cet endroit |
|---|---|---|---|
| `unresolved b` | W | `builder/control_flow.cpp:64` | un appel à la cible, puis un retour |
| `unresolved bl` | E | `builder/control_flow.cpp:94` | `REXCPU_FATAL` |
| `unresolved function` | E | `builder/context.cpp:340` | `REXCPU_FATAL` |
| `unresolved function, no call target` | E | `builder/context.cpp:346` | `REXCPU_FATAL` |
| `unresolved conditional branch, no call target` | E | `builder/context.cpp:385` | `REXCPU_FATAL` sous condition |
| `unresolved conditional branch` | E | `builder/context.cpp:393` | `REXCPU_FATAL` sous condition |

Le texte porte deux adresses écrites `0x{:08X}` : huit chiffres hexadécimaux majuscules.

## 3. Une reconnaissance stricte

> Revue : [PR #41, commentaire 7281022608](https://github.com/mengpo1/fifa2010wc/pull/41#issuecomment-7281022608)
> (R01 : les variantes proches ; R02 : la mesure rétrospective ; R03 : validation mesurée
> et C2.1 complet).

`address_compare.parse_log`, avec l'argument `builder` (D-024), reconnaît une ligne comme
l'un des six messages seulement si **tout** concorde :
- **la forme de la ligne** du puits de fichier : date, heure en millisecondes, niveau,
  catégorie complétée à dix caractères, fil sur cinq chiffres au moins ;
- **la catégorie** `codegen` ;
- **le niveau épinglé** de ce message : W pour `unresolved b`, E pour les cinq autres ;
- **le texte entier**, avec ses deux adresses en majuscules.

Le reste est refusé :
- **le texte de l'un des six sous une autre forme** (autre niveau, autre catégorie, autre
  remplissage) : `a message of the code builder in an unexpected form` ;
- **une ligne proche des six** (R01) : `a line near a message of the code builder`.
  - Elle est refusée par un détecteur prudent (`BUILDER_NEAR`), appliqué avant les
    diagnostics génériques, quels que soient les adresses, la casse, les espaces et le
    préfixe.
  - Il suffit de « unresolved » suivi d'un mot des six (`b…`, `function`, `conditional`,
    `target`, `call`), ou de « no call target », ou de « FunctionNode ».
  - `SUSPECT`, qui exige ` from 0x` et huit chiffres, laissait passer une adresse
    tronquée, un chiffre invalide ou une variante sans ` from 0x`.
- **les autres messages des sources** qui contiennent « unresolved » ne sont pas des
  variantes des six, et ne sont pas refusés pour autant :
  - `UnresolvedCall (N):` (`analyze.cpp:116`) ;
  - `N unresolved calls` (`phase_validate.cpp:198`) ;
  - `Jump target … unresolved at bctr …` (`builder/control_flow.cpp:170`) ;
- **sans l'argument `builder`**, rien ne change : les six restent des lignes d'un format
  inconnu, et le détecteur n'est pas appliqué. C'est le cas du comparateur A8-bis, et de
  la reproduction d'un refus d'avant D-024 par `diagnose`.

## 4. Le compte, et ce qu'il fait de C2.1

### 4.1 Deux mesures distinctes, et C2.1 complet

- **La validation du SDK (D-023)** est mesurée comme avant (`validation_measured`) :
  - sur stderr, module par module, selon la séquence du SDK ;
  - avec les erreurs d'analyse, les erreurs de configuration et le résumé
    « Validation failed ».
- **Les messages du constructeur** sont des diagnostics de construction, comptés à part :
  - par famille, chaque occurrence comptée, avec le niveau épinglé de la famille ;
  - ils ne changent pas la mesure de la validation, et elle ne les masque pas.
- **Leur compte n'est complet** (`builder_measured`) que pour un run qui a écrit tous les
  modules : une validation mesurée et un code 0, le journal étant alors entier.
- **C2.1 n'est mesuré** (`c21_measured`) que si les deux le sont (R03).
  - Une écriture arrêtée mesure la validation, pas tous les messages du constructeur.
  - C2.1 reste alors non mesuré (`c21-not-measured`), ou non atteint si un blocage est
    déjà vu (`c21-not-met`).

### 4.2 Un échec du constructeur avec le code 0 et sans « Validation failed »

C'est le cas du deuxième essai. Il est compté ainsi :
- **la validation est prouvée** : séquence complète et cohérente de chaque module, aucun
  résumé « Validation failed », aucune erreur d'analyse ;
- **le journal est complet** : dernière ligne terminée, un seul `Codegen summary` ;
- **les messages du constructeur sont comptés** en entier ; C2.1 est donc **mesuré** ;
- **une seule occurrence** suffit : C2.1 est **mesuré, non atteint** (`c21-not-met`).

Une incohérence de la validation n'est jamais masquée :
- **une validation non prouvée** (stderr incohérent, coupé, module manquant) : C2.1 reste
  `not measured`. Les messages vus sont montrés comme un minimum (`found at least N`),
  jamais comme un zéro ;
- **des messages du constructeur avec un échec de validation** (résumé
  « Validation failed » dans le journal ou sur stderr, ou erreurs de validation) : le
  journal est refusé comme **incohérent**. Le SDK n'écrit le code qu'après une
  validation réussie de tous les modules ;
- **un échec d'écriture** (code 1, sans échec de validation) : la validation est mesurée ;
  les messages déjà écrits sont un minimum ; C2.1 n'est pas mesuré.

### 4.3 Pas de zéro non mesuré, et des minimums gardés (R03)

> Seconde revue : [PR #41, commentaire 7281927408](https://github.com/mengpo1/fifa2010wc/pull/41#issuecomment-7281927408),
> point 2.

- **Les comptes de la validation** suivent la même règle :
  - validation prouvée : le groupe entier (`unresolved_calls`, `millicode_errors`,
    `config_errors`, `entry_diagnostics`, `validation_failed`), zéros compris ;
  - sinon, seules les valeurs vues, comme minimums (`unresolved_calls_at_least`,
    `millicode_errors_at_least`, `config_errors_at_least`, et `validation_failed` s'il est
    vrai). Jamais un zéro.
- **Compte complet du constructeur** : les six familles sont données, zéros compris
  (`builder_messages`, `builder_unresolved_b`…).
- **Compte incomplet** : aucun zéro par famille, ni dans le résumé, ni dans les faits.
  - Seules les familles vues sont données, comme minimums : `builder_messages_at_least`,
    `builder_at_least_unresolved_b`…
  - Rien n'est donné si aucune n'a été vue.
- **Journal refusé** : les messages lus avant le refus restent, comme minimums.
  - Dans le résumé : `messages of the code builder read before the refusal (D-024): at
    least N: DIFFERS`.
  - Ils ne rendent pas le journal valide, et C2.1 reste non mesuré.

### 4.4 Ce que le résumé et le rapport montrent

- **Le résumé** de `run` :
  - `validation measured (D-023, every module known from a complete stderr): yes|no, N
    of M modules`, puis les comptes de la validation ;
  - `messages of the code builder (D-024, each one blocks C2.1): expected 0, found N`,
    `match` ou `DIFFERS`, puis `by family:` ; sans mesure, `found at least N: DIFFERS` et
    les familles vues, ou `not measured` ;
  - `C2.1 measured (the validation, D-023, and every message of the code builder,
    D-024): yes|no` ;
  - `C2.1 met: yes|no`.
- **Les faits de l'étape `c21`** :
  - `validation_measured`, `builder_measured`, `c21_measured`, `c21_met` ;
  - les comptes ou les minimums (§4.3).

  Des nombres seulement : ni adresse, ni nom, ni extrait.
- **`C2.1 met`** exige une mesure complète, le code 0, un journal complet, aucune erreur
  de validation ni de configuration, et **aucun message du constructeur**.

## 5. La mesure rétrospective du run gardé [V, essais synthétiques]

`diagnose` ajoute la section `C2.1 under D-024, measured now` :
- **la portée** : lecture seule, aucune réécriture du rapport, aucun `codegen` ;
- **la nature du résultat** : une observation faite aujourd'hui, distincte de la décision
  que le rapport a gardée.

Elle ne mesure que si les sorties lues aujourd'hui redonnent la décision de l'essai (R02) :
- **les mêmes lectures** :
  - le journal et stderr sont les octets mêmes des lectures du diagnostic de stderr,
    avec l'identité de ces lectures (`codegen_diagnosis`, `raw` et `meta`) ;
  - le rapport est lu une seule fois, borné ;
  - après la mesure, aucun des trois ne doit avoir changé d'identité. Sinon :
    `… changed while it was read` ;
- **les dates** : le journal et stderr n'ont pas été modifiés après le rapport ;
- **un historique typé et conforme au profil de sa version** (seconde revue, point 1) :
  - chaque fait de `c21` a son type ; les faits obligatoires sont là ; les constats sont
    connus. Sinon : `invalid` ;
  - le profil est vérifié. Sinon : `contradictory`. Il exige :
    - un seul constat, sauf si C2.1 est atteint ;
    - atteint seulement s'il est mesuré, sans aucun compte positif ;
    - un refus sans mesure ni compte ;
    - le groupe des comptes de la validation entier, ou absent quand le profil le veut ;
    - pas de zéro d'un compte non mesuré ;
    - les comptes du constructeur entiers et cohérents, ou des minimums ;
    - `c21_measured` égal à « validation et constructeur mesurés » ;
    - `c21-not-met` et `c21-not-measured` à leur place ;
  - un historique d'avant D-024 (l'étape `c21` de la PR #39) se distingue d'un historique
    sous D-024 ;
- **la décision de l'essai refaite par ses propres règles** :
  - `c21_decision` est la fonction même de l'étape `c21` de cet outil. Elle garde aussi
    les règles d'avant D-024, pour rejouer ces historiques ;
  - elle refait la décision à partir du code de sortie, de la validation lue sur stderr
    et du parseur de la version de l'historique ;
  - la décision refaite est comparée **fait par fait et constat par constat**, booléens,
    `entry_diagnostics` et détail du constat compris. Sinon : `the decision of the report
    is not given again by its own rules` ;
  - **un compte absent n'est jamais lu comme un zéro** : la décision refaite dit s'il doit
    être absent ;
- **le code de sortie réel** : celui de l'étape `codegen` du rapport est celui de l'état de
  l'essai ;
- **le diagnostic de stderr**, refait, redonne les faits gardés : `codegen-reason`, et les
  modules mesurés par `c21` ;
- **le code de sortie** est connu et vaut 0, et la validation de chaque module est
  prouvée.

Sinon, C2.1 reste **non mesuré aujourd'hui**, avec ses raisons en mots fixes.
- **Les messages vus sont un minimum.**
- **Les erreurs de validation vues** sont données comme minimums (`validation errors seen
  now: at least …`), ou `none seen; not measured`. Jamais un zéro (point 2).
- **Aucun fait de l'historique n'est recopié dans la sortie** : seulement des mots fixes
  (`measured`, `not met`, `before D-024`, `invalid`, `contradictory`…) et des nombres.
- **Aucune empreinte** du journal ni de stderr n'a été gardée par l'essai. Même mesurée,
  c'est la mesure du journal lu aujourd'hui.
- **Le rapport garde sa décision** : la mesure d'aujourd'hui ne lève aucun blocage et ne
  franchit pas PB-2.
- **[H] Sur le deuxième essai**, le résultat attendu, si toutes les conditions tiennent,
  est `measured now on the kept run: not met (1801 messages of the code builder, each one
  blocking)`. Seul le diagnostic du porteur le dira.

## 6. Procédure pour le porteur (après revue et fusion)

Sur sa machine, depuis `main` à jour, sans `sudo`, sans génération, avec le même
utilisateur et le même `HOME` que pour l'essai :

```bash
B="$(nix build --no-link --print-out-paths .#b2-codegen)/bin/fifa2010wc-b2-codegen"
```

```bash
"$B" --repo "$PWD" diagnose --run-folder b2-run-20261129T194052Z
```

- Relire la sortie (CP-5).
- Transmettre la section `C2.1 under D-024, measured now`, avec les sections déjà
  demandées. Elles ne contiennent que des noms fixes et des nombres.
- Ne publier ni le journal ni stderr. Ne rien supprimer, ne rien relancer.

## 7. Limites, et ce qui reste hors de D-024

- **Six formats, pas davantage.** D'autres messages du constructeur ne font pas partie de
  D-024. Certains écrivent aussi un arrêt fatal dans le code, d'autres une instruction non
  implémentée ou un retour :
  - E, `REXCPU_FATAL` : `Jump target 0x… unresolved at bctr 0x…`
    (`builder/control_flow.cpp:170`), et `Jump target 0x… classified as function but not
    in graph at bctr 0x…` (`:159`) ;
  - W, `REX_UNIMPLEMENTED` : `Unimplemented: … at 0x…` (`instruction_dispatch.cpp:572`) ;
  - W, un retour : `… at … branches outside function to …` (`builder/control_flow.cpp:30`).

  Ils ne contiennent pas ` from 0x` : `parse_log` ne les voit pas comme suspects, ni avant
  ni après D-024. Les compter, ou les rendre bloquants, serait un **nouveau changement de
  règle**, à arbitrer. Il n'est pas fait ici ; l'analyse séparée (mandat 7278576962)
  classe les 29 E et 93 W restants.
- **Des messages, pas des cibles.** Le compte est celui des occurrences. Les sites et les
  cibles uniques relèvent de l'analyse séparée.
- **La forme est celle de ReXGlue v0.11.0.** Un autre SDK, ou un autre motif du journal,
  rendrait ces lignes inconnues : refusées, jamais comptées comme zéro.
- **La mesure rétrospective** dépend des dates des fichiers pour écarter une modification
  après le rapport. Elle ne prouve pas que le journal lu aujourd'hui est celui de
  l'essai.

## 8. Essais sans données du jeu [V]

- **`tools/test_address_compare.py`, `BuilderTests`** (9 essais, exigés par
  `address-compare-selftest`) :
  - chacun des six formats, avec sa famille ;
  - toutes les occurrences comptées, avertissements compris ; zéro par famille sans
    message, dans un compte complet ;
  - sans D-024, les six restent refusés ;
  - une autre forme : autre niveau, autre catégorie, autre remplissage ;
  - **les variantes proches, chacune dans un journal terminé sur 0 (R01)** : adresse
    tronquée, minuscules, chiffre invalide, suffixe, mot changé, sans ` from 0x`, autre
    casse et espaces, texte coupé, préfixe d'une autre forme, texte nu ;
  - **les autres messages qui contiennent « unresolved »** (`UnresolvedCall`, `unresolved
    calls`, `Jump target … unresolved`) ne sont pas pris pour des variantes ;
  - un échec de validation avec eux : résumé dans le journal, sur stderr, erreurs seules ;
  - un journal incomplet : dernière ligne coupée, sans `Codegen summary`, non UTF-8 ;
  - leur coexistence avec des diagnostics d'entrées, et après un échec d'écriture.
- **`tools/test_b2_codegen.py`** (exigés par `b2-codegen-selftest`) :
  - **`BuilderRunTest`** (7 essais) :
    - un `run` dont la validation est mesurée et le journal porte les six messages :
      C2.1 mesuré, non atteint, comptes par famille, rien de privé dans le résumé ;
    - sans message, un zéro mesuré et C2.1 atteint ;
    - une validation non prouvée : un minimum, ou `not measured`, jamais un zéro ;
    - **une écriture arrêtée (R03)** : la validation mesurée, C2.1 non mesuré, les
      messages vus comme minimums, aucun zéro par famille dans les faits ;
    - **des messages lus avant un refus (R03)** : gardés comme minimums, le journal
      refusé ;
    - **une validation incomplète (seconde revue, point 2)** : des minimums dans les faits,
      aucun zéro ;
    - un échec de validation avec eux : journal refusé.

    `RunTest.test_a_failure_after_the_validation_is_measured` est mis à jour : une écriture
    qui échoue mesure la validation, pas C2.1 (`c21-not-measured`).
  - **`MeasureNowTest`** (10 essais) :
    - la mesure d'aujourd'hui, distincte du rapport, qui n'est pas réécrit ;
    - non mesurée si le journal a changé après le rapport, si le diagnostic de stderr ou
      les modules diffèrent, si stderr est coupé, s'il n'y a pas d'étape `c21`, si le code
      n'est pas 0, ou si le refus du rapport n'est pas reproduit ;
    - **un historique sous D-024**, rejoué avec D-024, et ses comptes comparés (R02) ;
    - **un historique invalide ou contradictoire (R02)** : types, faits absents ou
      inconnus, constats inconnus, atteint sans mesure, refus avec comptes, comptes du
      constructeur incohérents ; aucune fuite d'un chemin ou d'une adresse glissés dans
      l'historique ;
    - **une substitution entre les lectures (R02)** : le journal, stderr ou le rapport
      remplacés ;
    - **la décision complète rejouée (seconde revue, point 1)** :
      - atteint avec un compte positif, sous D-024 et avant ;
      - groupes partiels de faits ;
      - zéro de validation sans sa mesure ;
      - verdict « non mesuré » contredit par la preuve ;
      - code de sortie divergent ;
    - **pas de zéro de validation sans sa mesure (point 2)** : aucune erreur vue, ou des
      minimums ;
    - un journal refusé même avec D-024 ;
    - un run propre, atteint aujourd'hui.
- **Sur le vrai `codegen`**, qui échoue avant la validation, `b2-codegen-selftest` vérifie :
  - les lignes `validation measured … no` et `C2.1 measured … no` du résumé, et les faits
    de `c21`, sans zéro par famille ;
  - la mesure d'aujourd'hui, `not measured now`.

Les adresses des essais sont fabriquées. Aucune sortie partageable ne les montre.
