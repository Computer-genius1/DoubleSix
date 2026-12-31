/* Host test: only 1, 2 or 3 is an app's size. Run: clang -framework CoreFoundation test_fullscreen.c -o /tmp/t && /tmp/t */
#include <assert.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdlib.h>
static char tp[] = "/tmp/skfsXXXXXX"; static int t_open(const char *p, int f, ...) { (void)p; return open(tp, f, 0600); }
#define open t_open
#include "DoubleSix.c"
#undef open
static void with(const char *s) { int f = open(tp, O_WRONLY | O_TRUNC); write(f, s, strlen(s)); close(f); }
#define PL(x) "<?xml version=\"1.0\"?><plist version=\"1.0\"><dict>" x "</dict></plist>"
void doublesix_keyboard_init(void) {}
static int size(const char *v) { char b[300]; snprintf(b, sizeof b, PL("<key>size-a.b</key>%s"), v); with(b); return doublesix_app_size(CFSTR("a.b")); }
int main(void) {
    close(mkstemp(tp)); assert(size("<integer>1</integer>") == 1 && size("<integer>2</integer>") == 2 && size("<integer>3</integer>") == 3 && doublesix_app_size(CFSTR("a.c")) == 0 && doublesix_app_size(0) == 0);
    assert(size("<integer>0</integer>") == 0 && size("<integer>4</integer>") == 0 && size("<integer>-1</integer>") == 0 && size("<string>2</string>") == 0);
    with("junk"); assert(doublesix_app_size(CFSTR("a.b")) == 0); with(""); assert(doublesix_app_size(CFSTR("a.b")) == 0);
    float w, h; with(PL("<key>size-a.b</key><integer>1</integer><key>size-a.c</key><integer>2</integer><key>size-a.d</key><integer>3</integer>"));   /* no art in these folders: 480 pt apps */
#define F(b, p, x, y) (doublesix_app_frame(CFSTR(b), p, &w, &h), w == x && h == y)
    assert(F("a.b", "/n/A.app", 320, 480) && F("a.c", "/n/A.app", 375, 562.5f) && F("a.d", "/n/A.app", 375, 667) && F("a.e", "/n/A.app", 375, 667) && F("a.e", "/n/MobileNotes.app", 375, 667) && F("a.b", "/n/MobileNotes.app", 320, 568) && F("a.b", 0, 375, 667));
    unlink(tp); assert(doublesix_app_size(CFSTR("a.b")) == 0); puts("fullscreen tests ok"); return 0;
}
