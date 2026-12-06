# app/ — application portable

Rôle (`docs/audit/LINUX_FEASIBILITY.md` §6.2, D-006) : l'application `TitleApp` du jeu,
en C++23 portable. Elle couvre les chemins, la configuration et les réglages GPU propres au
jeu (`allow_invalid_fetch_constants`, `execute_unclipped_draw_vs_on_cpu`).

Règles :
- aucun en-tête système, aucun appel direct à Vulkan, SDL ou POSIX ;
- les services du SDK (graphismes, audio, entrées, interface) s'utilisent par leurs
  interfaces (D-003, D-004) ; rien de ce que ReXGlue fournit n'est réimplémenté ici ;
- ce qui dépend du système passe par `platform/common/`.

## Hôte du jeu (D-025, lot 1)

- `wc2010_host.cmake` : l'hôte `wc2010`, comme `rexglue init` l'écrit, **sans étape de
  génération** : il compile ce que B2 a écrit dans `$WC2010_PRIVATE_DIR/generated`, et
  s'arrête si ce n'est pas là. Le second module (`fifadllzf`) devient
  `libwc2010_fifadllzf.so`, à côté de l'exécutable.
- `src/main.cpp`, `src/wc2010_hooks.cpp` : l'application `TitleApp` et ses crochets (aucun
  pour l'instant).
- Le dossier de construction est privé : `$WC2010_PRIVATE_DIR/host/`, voisin de
  `generated/`, avec le `CMakeLists.txt` de `config/private-template/host/`.

```bash
mkdir -p "$WC2010_PRIVATE_DIR/host"
cp -n config/private-template/host/CMakeLists.txt "$WC2010_PRIVATE_DIR/host/"
nix develop -c bash -c 'cmake -S "$WC2010_PRIVATE_DIR/host" -B "$WC2010_PRIVATE_DIR/host/build" -G Ninja \
  -DFIFA2010WC_SOURCE_DIR="$PWD" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=clang++ \
  -DCMAKE_CXX_FLAGS=-march=x86-64-v2 -DREXGLUE_LLD="$REXGLUE_LLD" \
  && cmake --build "$WC2010_PRIVATE_DIR/host/build"'
```

Essai sans données : le contrôle Nix `host-synthetic-chain` construit l'hôte sur un dossier
généré synthétique (`tests/host-chain/make_generated.py`).
