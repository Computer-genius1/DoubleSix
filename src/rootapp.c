/* Part of libSkeuSECompat, which every app loads through OpenGL. dyld ignores DYLD_INSERT_LIBRARIES in setuid-root apps (iFile, PowerApp), so they ran without tweaks and app sizes.
 * Load the same tweak loader here: a fixed file only root can change, nothing is taken from the environment. */
#include <string.h>
extern const char *_dyld_get_image_name(unsigned); extern void *dlopen(const char *, int), *dlsym(void *, const char *);
__attribute__((constructor)) static void rootapp(void) {
    int (*issetugid)(void) = (int (*)(void))dlsym((void *)-2 /* RTLD_DEFAULT */, "issetugid"); const char *exe = _dyld_get_image_name(0);
    if (issetugid && issetugid() && exe && strstr(exe, "/Applications/") && strstr(exe, ".app/")) dlopen("/usr/lib/libgmalloc.dylib", 2 /* RTLD_NOW */);
}
