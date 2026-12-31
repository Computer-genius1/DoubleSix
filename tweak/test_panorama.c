/* Host test: a start lost during a stop is sent again once, and nothing else is. Run: clang test_panorama.c -o /tmp/t && /tmp/t */
#include <assert.h>
#include <stdio.h>
#include "panorama.c"
static int starts, mode = 2; static const char *sent;
void *objc_getClass(const char *n) { return (void *)n; } void *sel_registerName(const char *n) { return (void *)n; }
void *class_getInstanceMethod(void *c, void *m) { return 0; } void *method_setImplementation(void *m, void *f) { return 0; }
void *objc_msgSend(void *o, void *m, ...) { return !strcmp(m, "cameraMode") ? (void *)(intptr_t)mode : !strcmp(m, "UTF8String") ? (void *)sent : o; }
static int r_stop(void *s, void *c) { return 0; } static int r_start(void *s, void *c) { return starts++, 0; } static void r_note(void *s, void *c, void *n, void *i) {}
static void got(const char *n) { sent = n; note("s", "c", (void *)n, 0); }
#define DONE got("Recorder_DidCompleteOutput")
#define STARTED got("Recorder_DidStartRecording")
int main(void) {
    real_stop = r_stop; real_start = r_start; real_note = r_note;
    stop("s", ""); start("s", ""); DONE; assert(starts == 2); STARTED; DONE; assert(starts == 2);                /* too early: sent again, once */
    starts = 0; stop("s", ""); DONE; start("s", ""); STARTED; DONE; assert(starts == 1);                         /* in time: left alone */
    starts = 0; stop("s", ""); DONE; DONE; assert(starts == 0);                                                  /* only stopped: stays stopped */
    starts = 0; mode = 1; stop("s", ""); start("s", ""); DONE; assert(starts == 1);                              /* video: left alone */
    puts("ok");
}
