/* Second Panorama freezes: after a Panorama the Camera app stops the frames, stitches, and starts them again. The iPhone 6 stitches in 0.13 s, but stopping takes 0.18 s,
 * and a start sent before the stop is complete is silently lost. Send that start again once the stop is complete. */
#include <string.h>
#include <stdint.h>
extern void *objc_getClass(const char *), *sel_registerName(const char *), *class_getInstanceMethod(void *, void *), *method_setImplementation(void *, void *), *objc_msgSend(void *, void *, ...);
extern const char *_dyld_get_image_name(uint32_t);
#define S sel_registerName
static int (*real_stop)(void *, void *), (*real_start)(void *, void *);
static void (*real_note)(void *, void *, void *, void *);
static volatile int stopping;                         /* 1 = stop sent, 2 = start sent too early */
static int stop(void *s, void *c) {
    stopping = (int)(intptr_t)objc_msgSend(objc_msgSend(objc_getClass("PLCameraController"), S("sharedInstance")), S("cameraMode")) == 2;      /* 2 = Panorama; videos have their own stop */
    return real_stop(s, c);
}
static int start(void *s, void *c) { if (stopping) stopping = 2; return real_start(s, c); }
static void note(void *s, void *c, void *name, void *info) {
    real_note(s, c, name, info);
    const char *n = name ? objc_msgSend(name, S("UTF8String")) : 0; if (!n) return;
    int done = !strcmp(n, "Recorder_DidCompleteOutput"), lost = done && stopping == 2;
    if (done || !strcmp(n, "Recorder_DidStartRecording")) stopping = 0;
    if (lost) start(s, S("_startRecording"));
}
static void *hook(void *cls, const char *name, void *f) { void *m = cls ? class_getInstanceMethod(cls, S(name)) : 0; return m ? method_setImplementation(m, f) : 0; }
__attribute__((constructor)) static void init(void) {
    const char *exe = _dyld_get_image_name(0); if (!exe || !strstr(exe, "/Camera.app/")) return;
    void *c = objc_getClass("AVCaptureSession");
    if (!c || !class_getInstanceMethod(c, S("_stopRecording")) || !class_getInstanceMethod(c, S("_startRecording")) || !class_getInstanceMethod(c, S("_handleNotification:payload:"))) return;
    real_start = (int (*)(void *, void *))hook(c, "_startRecording", (void *)start); real_note = (void (*)(void *, void *, void *, void *))hook(c, "_handleNotification:payload:", (void *)note);
    real_stop = (int (*)(void *, void *))hook(c, "_stopRecording", (void *)stop);
}
