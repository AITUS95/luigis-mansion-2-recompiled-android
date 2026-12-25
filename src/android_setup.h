#pragma once

#include <string>

namespace lm2 {
// Points the runtime at the app's folders, unpacks the shared font, and returns the path of the
// player's cartridge image, asking for it with the system file picker the first time.
std::string prepare_android();
}
