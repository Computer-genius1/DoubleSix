/* /usr/lib/doublesix_ble.dylib, inserted into BTServer only (MobileBluetooth-85.10.1, armv7s). Two fixes, both by replacing a pointer in BTServer's data:
 * 1. BTServer knows 29 products by a hash of their name; any other one gets a generic description of the hardware, which answers "no" to "does it have Bluetooth LE?", so every app is
 *    told LE is unsupported. Give the generic description the iPhone 5's answer.
 * 2. The iPhone 6's radio firmware puts flags in the upper half of an advertisement's type (seen: 0x10, 0x20, 0x23). BTServer handles types 0-4 and crashes on any other. */
#include <stdint.h>
#include <string.h>
#include <syslog.h>
extern const char *getprogname(void); extern intptr_t _dyld_get_image_vmaddr_slide(uint32_t);
enum { kAnswer = 0x158cb8 + 0x4c, kNo = 0x10469, kYes = 0x104dd, kFound = 0x1557a4, kFoundCall = 0x9ec2d, kLastType = 4 };
static void (*real_found)(uint8_t *, void *);
static void found(uint8_t *advert, void *context) { advert[0] &= 0xf; if (advert[0] <= kLastType) real_found(advert, context); }
__attribute__((constructor)) static void init(void) {
    const char *n = getprogname(); if (!n || strcmp(n, "BTServer")) return;
    uint32_t s = _dyld_get_image_vmaddr_slide(0), *answer = (uint32_t *)(kAnswer + s), *call = (uint32_t *)(kFound + s); const uint16_t *yes = (const uint16_t *)(kYes - 1 + s);
    int ok = *answer == kNo + s && *call == kFoundCall + s && yes[0] == 0x2001 && yes[1] == 0x4770;      /* movs r0, #1; bx lr */
    if (ok) { real_found = (void *)*call; *call = (uint32_t)found; *answer = kYes + s; }
    syslog(LOG_NOTICE, ok ? "doublesix_ble: Bluetooth LE on" : "doublesix_ble: unknown BTServer, nothing changed");
}
