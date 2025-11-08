#include "my_application.h"
#include <cstdio>

#ifndef APP_CHANNEL
#define APP_CHANNEL "main"
#endif

int main(int argc, char** argv) {
  // Log channel to stdout for native confirmation
  std::printf("Using native channel: %s\n", APP_CHANNEL);
  g_autoptr(MyApplication) app = my_application_new();
  return g_application_run(G_APPLICATION(app), argc, argv);
}
