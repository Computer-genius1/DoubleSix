/* /usr/lib/libgmalloc.dylib: backboardd (pref BKGuardMallocAlways) inserts this into every app. It links CoreFoundation, then skeuse_tweaks.dylib, so dyld
 * initialises CoreFoundation before the tweak loader reads its plists; inserted directly, the loader ran first and silently found nothing.
 * The constructor runs after both and logs the result. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>
extern uint32_t _dyld_image_count(void); extern const char *_dyld_get_image_name(uint32_t);
__attribute__((constructor)) static void init(void) {
    char b[300]; int n = snprintf(b, sizeof b, "%s[%d]:", getprogname(), (int)getpid());
    for (uint32_t i = 0; i < _dyld_image_count() && n < (int)sizeof b - 80; i++) { const char *p = _dyld_get_image_name(i), *q = p ? strstr(p, "/DynamicLibraries/") : 0; if (q) n += snprintf(b + n, 70, " %s", q + 18); }
    b[n++] = '\n'; int f = open("/private/var/tmp/doublesix_apploader.log", O_WRONLY | O_CREAT | O_APPEND, 0666); if (f >= 0) { write(f, b, n); close(f); }
}
