/* Google Maps 3.0.0 (2014) reads the first stroke's width of every line it draws, but Google's servers now send lines whose style has no strokes:
 * crash at address 0x18 when zooming in. Hand it one all-zero stroke instead; the count stays 0. */
#include <string.h>
#include <stdint.h>
extern void *objc_getClass(const char *), *sel_registerName(const char *), *class_getInstanceMethod(void *, void *), *method_setImplementation(void *, void *);
extern const char *_dyld_get_image_name(uint32_t);
typedef struct { const void *begin, *end; } Span;
static Span (*real_strokes)(void *, void *);
static const float no_stroke[7];                      /* the size of the app's Stroke (28 bytes); floats, because the app needs it 4-byte aligned */
static Span strokes(void *self, void *cmd) { Span s = real_strokes(self, cmd); if (!s.begin) s.begin = s.end = no_stroke; return s; }
__attribute__((constructor)) static void init(void) {
    const char *exe = _dyld_get_image_name(0); if (!exe || !strstr(exe, "/Google Maps.app/")) return;      /* other apps with Google's map code may use another layout */
    void *c = objc_getClass("GMSModelStyle"), *m = c ? class_getInstanceMethod(c, sel_registerName("strokes")) : 0;
    if (m) real_strokes = (Span (*)(void *, void *))method_setImplementation(m, (void *)strokes);
}
