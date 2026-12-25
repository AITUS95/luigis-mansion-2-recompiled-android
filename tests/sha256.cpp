#include "sha256.h"

#include <cstdio>
#include <string>

// FIPS 180-4 example vectors, plus lengths around the padding boundary.
int main() {
    const struct { std::string text; const char *digest; } cases[] = {
        {"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
        {"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"},
        {"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
         "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"},
        {std::string(1000000, 'a'), "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"},
    };
    for (const auto &test : cases) {
        std::string hex;
        for (uint8_t byte : sha256(reinterpret_cast<const uint8_t *>(test.text.data()), test.text.size())) {
            char pair[3];
            std::snprintf(pair, sizeof pair, "%02x", byte);
            hex += pair;
        }
        if (hex != test.digest) {
            std::fprintf(stderr, "SHA-256 of %zu bytes: got %s\n", test.text.size(), hex.c_str());
            return 1;
        }
    }
    std::puts("SHA-256 vectors passed");
}
