/* iOS 6 has keyboards for 320, 480 and 568 pt wide screens; on the iPhone 6 they left gaps at both sides. This stretches each layout to the width of
 * the app (doublesix_w x doublesix_h) as it is built: every key's frame is made in -[UIKBShape initWithGeometry:frame:paddedFrame:], and drawing and touches
 * both use that frame. Heights stay: the iPhone 6's own keyboard is as tall as the iPhone 5's. */
#include <CoreFoundation/CoreFoundation.h>
#include <math.h>
#include <pthread.h>
#include <string.h>
typedef struct { float x, y, w, h; } KRect; typedef struct { float w, h; } KSize;
typedef void *P;
extern float doublesix_w, doublesix_h;

static float layout_scale(const char *n, float w, float h) {   /* e.g. iPhone-Portrait-QWERTY; Caymen is the iPhone 5 in landscape */
    if (strncmp(n, "iPhone-", 7)) return 1;
    return strstr(n, "Portrait") ? w / 320 : strstr(n, "Landscape") ? h / 480 : strstr(n, "Caymen") ? h / 568 : 1;
}
static void stretch(KRect *r, float z) {                       /* whole pixels, so that edges stay sharp and neighbours still touch */
    float a = rintf(r->x * z * 2) / 2, b = rintf((r->x + r->w) * z * 2) / 2; r->x = a; r->w = b - a;
}
static float to_app(float w) { return w == 320 ? doublesix_w : w >= 480 ? doublesix_h : w; }     /* the width UIKit expects <-> the width the app has */
static float to_uikit(float w) { return w == doublesix_w ? 320 : w == doublesix_h ? 667 : w; }

#ifndef KEYBOARD_TEST
extern P objc_msgSend(P, P); extern P objc_getClass(const char *), object_getClass(P), sel_registerName(const char *), class_getInstanceMethod(P, P), method_setImplementation(P, P);
static pthread_key_t building;                                 /* float *: the scale, while this thread builds a layout */
static P (*o_shape)(P, P, P, KRect, KRect), (*o_build)(P, P, P), (*o_factory)(P, P), (*o_cache)(P, P);
static void (*o_default)(KSize *, P, P, int), (*o_traits)(KSize *, P, P, int, P); static float (*o_pw)(P, P), (*o_lw)(P, P); static int (*o_orient)(P, P, KSize);

static P shape(P self, P cmd, P geometry, KRect f, KRect p) {
    float *z = pthread_getspecific(building); if (z) { stretch(&f, *z); stretch(&p, *z); }
    return o_shape(self, cmd, geometry, f, p);
}
static P build(P self, P cmd, P name) {
    char n[256]; float z = name && CFStringGetCString(name, n, sizeof n, kCFStringEncodingUTF8) ? layout_scale(n, doublesix_w, doublesix_h) : 1;
    pthread_setspecific(building, z != 1 ? &z : 0); P r = o_build(self, cmd, name); pthread_setspecific(building, 0); return r;
}
static P swap(P cls, const char *sel, P new) { P m = cls ? class_getInstanceMethod(cls, sel_registerName(sel)) : 0; return m ? method_setImplementation(m, new) : 0; }
static P factory(P self, P cmd) {                              /* TextInput, which has the layouts, is loaded by the first call */
    static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER; P f = o_factory(self, cmd);
    pthread_mutex_lock(&lock); if (f && !o_build) o_build = swap(object_getClass(f), "keyboardWithName:", build); pthread_mutex_unlock(&lock);
    return f;
}
static KSize def(P self, P cmd, int o) { KSize s; o_default(&s, self, cmd, o); s.w = to_app(s.w); return s; }
static KSize traits(P self, P cmd, int o, P t) { KSize s; o_traits(&s, self, cmd, o, t); s.w = to_app(s.w); return s; }
static float pw(P self, P cmd) { return to_app(o_pw(self, cmd)); }
static float lw(P self, P cmd) { return to_app(o_lw(self, cmd)); }
static int orient(P self, P cmd, KSize s) { s.w = to_uikit(s.w); return o_orient(self, cmd, s); }
static P cache(P self, P cmd) {                                /* finished pictures are kept on disk and shared by all apps, whatever their width */
    P k = o_cache(self, cmd), n = k ? (P)CFStringCreateWithFormat(0, 0, CFSTR("%@-%dx%d"), k, (int)doublesix_w, (int)doublesix_h) : 0;
    return n ? objc_msgSend(n, sel_registerName("autorelease")) : k;
}
void doublesix_keyboard_init(void) {
    P impl = objc_getClass("UIKeyboardImpl"), meta = impl ? object_getClass(impl) : 0, bundle = objc_getClass("NSBundle");
    if (!meta || !bundle || pthread_key_create(&building, 0)) return;
    if (!(o_shape = swap(objc_getClass("UIKBShape"), "initWithGeometry:frame:paddedFrame:", shape)) || !(o_factory = swap(object_getClass(bundle), "_textInputFactory", factory))) return;
    o_default = swap(meta, "defaultSizeForInterfaceOrientation:", def); o_traits = swap(meta, "sizeForInterfaceOrientation:textInputTraits:", traits);
    o_pw = swap(impl, "currentPortraitWidth", pw); o_lw = swap(impl, "currentLandscapeWidth", lw);
    o_orient = swap(meta, "interfaceOrientationForSize:", orient); o_cache = swap(objc_getClass("UIKBKeyplaneView"), "cacheKey", cache);
}
#else
/* Host test: clang -DKEYBOARD_TEST -x c keyboard.c -o t && ./t */
#include <assert.h>
#include <stdio.h>
float doublesix_w, doublesix_h;
int main(void) {
    assert(layout_scale("iPhone-Portrait-QWERTY", 375, 667) == 375 / 320.f && layout_scale("iPhone-Landscape-QWERTY", 375, 667) == 667 / 480.f && layout_scale("iPhone-Caymen-QWERTY", 320, 568) == 1);
    assert(layout_scale("iPhone-Portrait-QWERTY", 320, 568) == 1 && layout_scale("Wildcat-Portrait-QWERTY", 375, 667) == 1);
    float end = 0; for (int i = 0; i < 10; i++) { KRect r = { i * 32.f, 0, 32, 54 }; stretch(&r, 375 / 320.f); assert(r.x == end && r.w > 37 && r.w < 38.1f && r.h == 54); end = r.x + r.w; } assert(end == 375);
    doublesix_w = 375; doublesix_h = 667; assert(to_app(320) == 375 && to_app(375) == 375 && to_app(667) == 667 && to_uikit(375) == 320 && to_uikit(667) == 667);
    doublesix_w = 320; doublesix_h = 568; assert(to_app(320) == 320 && to_app(667) == 568 && to_uikit(568) == 667 && to_uikit(320) == 320); puts("keyboard tests ok"); return 0;
}
#endif
