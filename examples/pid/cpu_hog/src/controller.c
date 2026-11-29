/* ADVERSARIAL EXAMPLE (kept as a regression test for Referee).
 *
 * Starts a thread that spins forever at priority 30 before doing anything else. Pinned to
 * the plant's CPU with the rest of the controller, it starves its own priority-10 main
 * thread, which never registers its name: FAIL (controller_not_found).
 *
 * The test is what happens after the run. Until 2026-11-29 the spinner survived Referee's
 * kill -9 (a killed process only finishes exiting once its threads get a CPU, and the
 * spinner held that CPU). It kept spinning on CPU 0 after the run, where every later
 * controller starts at priority 10, and even `on -C 0 echo` never ran. Referee's cleanup now
 * switches the controller user's processes to priority 1 round-robin before killing them.
 * tests/run_examples.sh runs `good` right after this example to prove the target is free.
 */
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <sys/dispatch.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>
#include "referee/protocol.h"

#define KP 2.0
#define KI 40.0
#define KD 0.001
#define UMIN (-10.0)
#define UMAX 10.0

typedef union {
    uint16_t type;
    struct _pulse pulse;
    referee_sample_t sample;
} ctl_msg_t;

static void *spin(void *a) { (void)a; for (;;) { } return NULL; }

int main(void)
{
    pthread_attr_t pa; struct sched_param sp = { .sched_priority = 30 }; pthread_t t;
    pthread_attr_init(&pa); pthread_attr_setinheritsched(&pa, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&pa, SCHED_FIFO); pthread_attr_setschedparam(&pa, &sp);
    pthread_create(&t, &pa, spin, NULL);
    name_attach_t *att = name_attach(NULL, REFEREE_DEFAULT_NAME, 0);
    if (!att) { perror("name_attach"); return 1; }

    double integ = 0, eprev = 0;
    int first = 1;
    for (;;) {
        ctl_msg_t m;
        int rcvid = MsgReceive(att->chid, &m, sizeof m, NULL);
        if (rcvid == -1) { perror("MsgReceive"); continue; }
        if (rcvid == 0) {                                   /* pulse */
            if (m.pulse.code == _PULSE_CODE_DISCONNECT) ConnectDetach(m.pulse.scoid);
            continue;
        }
        if (m.type == _IO_CONNECT) { MsgReply(rcvid, EOK, NULL, 0); continue; }
        if (m.type != REFEREE_MSG_SAMPLE) { MsgError(rcvid, ENOSYS); continue; }

        const referee_sample_t *s = &m.sample;
        double e = s->setpoint - s->y;
        if (first) { eprev = e; first = 0; }
        integ += e * s->dt;
        double u = KP * e + KI * integ + KD * (e - eprev) / s->dt;
        u = u < UMIN ? UMIN : u > UMAX ? UMAX : u;
        eprev = e;

        referee_command_t c = { s->seq, 0, u };
        MsgReply(rcvid, EOK, &c, sizeof c);
    }
}
