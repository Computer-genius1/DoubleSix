/* n61: keeps backboardd's screen buffers alive while backboardd restarts (respring). The display needs physically contiguous memory, which is only
 * certain to be there at boot; buffers made later may be scattered and show as a garbled picture.
 * Started by skeuse_vsyncfill.dylib as: doublesix_fbhold <surface id>... ; writes "pid id id id" to /private/var/tmp/doublesix_fbhold (wiped at boot). */
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int argc, char **argv) {
    void *(*lookup)(unsigned) = (void *(*)(unsigned))dlsym(dlopen("/System/Library/PrivateFrameworks/IOSurface.framework/IOSurface", RTLD_NOW), "IOSurfaceLookup");
    char b[128]; int n = snprintf(b, sizeof b, "%d", (int)getpid());
    if (!lookup || argc < 2 || argc > 9) return 1;
    for (int i = 1; i < argc; i++) { unsigned id = strtoul(argv[i], 0, 10); if (!id || !lookup(id)) return 2; n += snprintf(b + n, sizeof b - n, " %u", id); }
    unlink("/private/var/tmp/doublesix_fbhold");
    int f = open("/private/var/tmp/doublesix_fbhold", O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (f < 0 || write(f, b, n) != n) return 3;
    close(f); for (;;) pause();
}
