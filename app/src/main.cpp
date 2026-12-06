// fifa2010wc: the game host (app/wc2010_host.cmake), as `rexglue init` of ReXGlue v0.11.0
// writes it (resources/templates/init/main_cpp.inja). kPPCImageConfig comes from the code that
// B2 generated in the private folder; this file holds nothing of the game.

#include <rex/app/title_app.h>

#include "wc2010_init.h"

class Wc2010App : public rex::app::TitleApp {
 public:
  Wc2010App() : TitleApp("wc2010", kPPCImageConfig) {}
};

REX_TITLE_APP(Wc2010App)
