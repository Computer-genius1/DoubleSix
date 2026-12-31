/* doublesix_oscar: gives the iPhone 6's motion chip (M8 "Oscar": accelerometer, gyroscope, compass, barometer) its firmware. iOS 10's oscard does this, but it
 * needs iOS 10's launchd. The kernel publishes AppleOscarFirmware each time the chip has to start, and waits without a time limit for selector 0. */
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <mach/mach.h>
#define IMAGE "/usr/standalone/firmware/oscar/coremotion-oscar2-iphone7.image"
typedef mach_port_t io_object_t; typedef struct IONotificationPort *PortRef; typedef void (*Matched)(void *, io_object_t);
extern PortRef IONotificationPortCreate(mach_port_t); extern void *IONotificationPortGetRunLoopSource(PortRef);
extern void *IOServiceMatching(const char *);
extern kern_return_t IOServiceAddMatchingNotification(PortRef, const char *, void *, Matched, void *, io_object_t *);
extern io_object_t IOIteratorNext(io_object_t); extern kern_return_t IOObjectRelease(io_object_t);
extern kern_return_t IOServiceOpen(io_object_t, task_port_t, uint32_t, mach_port_t *), IOServiceClose(mach_port_t);
extern kern_return_t IOConnectCallStructMethod(mach_port_t, uint32_t, const void *, size_t, void *, size_t *);
extern void *CFRunLoopGetCurrent(void); extern void CFRunLoopAddSource(void *, void *, const void *), CFRunLoopRun(void); extern const void *const kCFRunLoopDefaultMode;
#define LOG(...) (fprintf(stderr, "%ld doublesix_oscar: ", (long)time(NULL)), fprintf(stderr, __VA_ARGS__), fputc('\n', stderr))
static const void *image; static size_t size;

static void *load(void *arg) {             /* own thread: the call returns only when the chip has taken the image */
    io_object_t service = (io_object_t)(uintptr_t)arg; mach_port_t c = 0;
    kern_return_t kr = IOServiceOpen(service, mach_task_self(), 0, &c); LOG("open %#x", kr);
    if (!kr) { kr = IOConnectCallStructMethod(c, 0, image, size, NULL, NULL); LOG("firmware (%zu bytes) %#x", size, kr); IOServiceClose(c); }
    IOObjectRelease(service); return NULL;
}
static void matched(void *ref, io_object_t it) {
    io_object_t s; pthread_t t; (void)ref;
    while ((s = IOIteratorNext(it))) { LOG("the motion chip wants its firmware"); if (pthread_create(&t, NULL, load, (void *)(uintptr_t)s)) load((void *)(uintptr_t)s); else pthread_detach(t); }
}
int main(void) {
    struct stat st; int fd = open(IMAGE, O_RDONLY);
    if (fd < 0 || fstat(fd, &st) || st.st_size <= 4096) { LOG("no %s", IMAGE); sleep(3600); return 1; }      /* 4096 bytes and less would not arrive as a memory descriptor */
    size = (size_t)st.st_size; image = mmap(NULL, size, PROT_READ, MAP_FILE | MAP_SHARED, fd, 0);
    if (image == MAP_FAILED) { LOG("mmap failed"); return 1; }
    PortRef port = IONotificationPortCreate(0); io_object_t it = 0;
    kern_return_t kr = IOServiceAddMatchingNotification(port, "IOServiceFirstMatch", IOServiceMatching("AppleOscarFirmware"), matched, NULL, &it); LOG("start %#x", kr);
    if (kr) return 1;
    CFRunLoopAddSource(CFRunLoopGetCurrent(), IONotificationPortGetRunLoopSource(port), kCFRunLoopDefaultMode);
    matched(NULL, it); CFRunLoopRun(); return 0;
}
