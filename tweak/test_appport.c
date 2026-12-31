/* On the phone, as mobile: DYLD_INSERT_LIBRARIES=doublesix_appport.dylib test_appport <program that sleeps>. The port must outlive an exec, answer task_info, and die with the process.
 * Without the library the first check fails. */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
#include <sys/wait.h>
#include <mach/mach.h>
extern kern_return_t task_name_for_pid(mach_port_t, int, mach_port_t *);
static int dead(mach_port_t p) { mach_port_type_t t = 0; mach_port_type(mach_task_self(), p, &t); return (t & MACH_PORT_TYPE_DEAD_NAME) != 0; }
#define CHECK(x) do { int ok = (x); printf("%s  %s\n", ok ? "ok  " : "FAIL", #x); bad += !ok; } while (0)
int main(int c, char **v) {
    int bad = 0; if (c < 2) { sleep(6); return 0; }
    if (c == 3) { usleep(400000); execl(v[1], v[1], (char *)0); _exit(71); }
    pid_t k = fork(); if (!k) { execl(v[0], v[0], v[1], "x", (char *)0); _exit(72); }
    usleep(200000); mach_port_t a = 0, b = 0, z = 0, n = 0; int r1 = task_name_for_pid(mach_task_self(), k, &a), r2 = task_name_for_pid(mach_task_self(), k, &b);
    CHECK(!r1 && !r2 && a == b);
    mach_port_request_notification(mach_task_self(), a, MACH_NOTIFY_DEAD_NAME, 0, (mach_port_allocate(mach_task_self(), MACH_PORT_RIGHT_RECEIVE, &n), n), MACH_MSG_TYPE_MAKE_SEND_ONCE, &z);
    usleep(900000); CHECK(!dead(a));
    struct task_basic_info i; mach_msg_type_number_t m = TASK_BASIC_INFO_COUNT; CHECK(!task_info(a, TASK_BASIC_INFO, (task_info_t)&i, &m) && i.resident_size > 0);
    kill(k, 9); usleep(300000); CHECK(dead(a));
    struct { mach_msg_header_t h; char b[200]; } msg; CHECK(!mach_msg(&msg.h, MACH_RCV_MSG | MACH_RCV_TIMEOUT, 0, sizeof msg, n, 1000, 0) && msg.h.msgh_id == MACH_NOTIFY_DEAD_NAME);
    waitpid(k, 0, 0); CHECK(task_name_for_pid(mach_task_self(), k, &z) != 0);
    return bad;
}
