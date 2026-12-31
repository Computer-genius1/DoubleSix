/* /usr/lib/doublesix_appport.dylib, inserted into backboardd (com.apple.backboardd.plist). backboardd knows an app is alive by its task name port and kills the app when that port
 * dies or cannot be had. On iOS 6 the port lived as long as the process; the iOS 10 kernel replaces the task in every exec, so an app started by a script (iFile, PowerApp, ...)
 * was killed as soon as the script started the real program. Give backboardd a port of our own for each process instead, which dies when the process really exits. */
#include <errno.h>
#include <pthread.h>
#include <unistd.h>
#include <sys/event.h>
#include <mach/mach.h>
extern kern_return_t task_name_for_pid(mach_port_t, int, mach_port_t *);
static struct { int pid; mach_port_t port; } app[256];                  /* pid 0: free. When full, backboardd gets the kernel's own port, as before */
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER; static int kq = -1;

static void *watch(void *x) {
    for (;;) {
        struct kevent e; int n = kevent(kq, 0, 0, &e, 1, 0);
        if (n < 1) { if (n < 0 && errno != EINTR) usleep(100000); continue; }
        mach_port_t dead = 0;
        pthread_mutex_lock(&lock);
        for (int i = 0; i < 256; i++) if (app[i].pid && app[i].pid == (int)e.ident) { dead = app[i].port; app[i].pid = 0; }
        pthread_mutex_unlock(&lock);
        if (dead) mach_port_mod_refs(mach_task_self(), dead, MACH_PORT_RIGHT_RECEIVE, -1);     /* backboardd's rights become dead names: it is told */
    }
    return x;
}
static mach_port_t new_port(int pid) {                                  /* lock held */
    mach_port_t p = 0; pthread_t t;
    if (kq < 0) { if ((kq = kqueue()) < 0) return 0; if (pthread_create(&t, 0, watch, 0)) { close(kq); kq = -1; return 0; } pthread_detach(t); }
    if (mach_port_allocate(mach_task_self(), MACH_PORT_RIGHT_RECEIVE, &p)) return 0;
    struct kevent e; EV_SET(&e, pid, EVFILT_PROC, EV_ADD | EV_ONESHOT, NOTE_EXIT, 0, 0);
    if (kevent(kq, &e, 1, 0, 0, 0) < 0) { mach_port_mod_refs(mach_task_self(), p, MACH_PORT_RIGHT_RECEIVE, -1); return 0; }     /* already gone */
    return p;
}
static kern_return_t my_name_for_pid(mach_port_t self, int pid, mach_port_t *out) {
    mach_port_t p = 0; int slot = -1;
    pthread_mutex_lock(&lock);
    for (int i = 0; i < 256 && pid > 0; i++) { if (app[i].pid == pid) { p = app[i].port; break; } if (!app[i].pid && slot < 0) slot = i; }
    if (!p && slot >= 0 && (p = new_port(pid))) { app[slot].pid = pid; app[slot].port = p; }
    if (p && mach_port_insert_right(mach_task_self(), p, p, MACH_MSG_TYPE_MAKE_SEND)) p = 0;     /* one send right a call, like the real one */
    pthread_mutex_unlock(&lock);
    if (!p) return task_name_for_pid(self, pid, out);
    *out = p; return KERN_SUCCESS;
}
static kern_return_t my_task_info(task_name_t t, task_flavor_t f, task_info_t info, mach_msg_type_number_t *n) {     /* the CPU time backboardd's watchdog reads */
    int pid = 0; mach_port_t real = 0;
    pthread_mutex_lock(&lock);
    for (int i = 0; i < 256; i++) if (app[i].pid && app[i].port == t) pid = app[i].pid;
    pthread_mutex_unlock(&lock);
    if (!pid) return task_info(t, f, info, n);
    kern_return_t r = task_name_for_pid(mach_task_self(), pid, &real); if (r) return r;
    r = task_info(real, f, info, n); mach_port_deallocate(mach_task_self(), real); return r;
}
__attribute__((used, section("__DATA,__interpose"))) static const void *const swap[][2] = { { (void *)my_name_for_pid, (void *)task_name_for_pid }, { (void *)my_task_info, (void *)task_info } };
