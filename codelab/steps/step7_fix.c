/* Codelab step 7 exercise, solution: keep the worker, give it the plant's priority.
 * Same hand-off as step7_worker.c, but the worker is created with SCHED_FIFO at
 * WORKER_PRIO (40, the plant's priority), so the priority-20 load can't starve it.
 * Try WORKER_PRIO 41: one above the plant breaks Referee's priority ceiling, even
 * though the worker spends almost all its time blocked.
 */
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/dispatch.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>
#include "referee/protocol.h"

#ifndef WORKER_PRIO
#define WORKER_PRIO 40
#endif

#define KP 2.0
#define KI 40.0
#define KD 0.001

typedef union {
    uint16_t type;
    struct _pulse pulse;
    referee_sample_t sample;
} ctl_msg_t;

static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cv = PTHREAD_COND_INITIALIZER;
static int pending_rcvid = -1;          /* one slot: fine for one synchronous client */
static referee_sample_t pending;

static volatile sig_atomic_t stop;
static void on_term(int sig) { (void)sig; stop = 1; }

static volatile int worker_prio = -1;
static volatile unsigned worker_seq;

static void *worker(void *arg)
{
    (void)arg;
    double integ = 0, eprev = 0;
    int first = 1;
    for (;;) {
        pthread_mutex_lock(&mu);
        while (pending_rcvid == -1) pthread_cond_wait(&cv, &mu);
        int rcvid = pending_rcvid;
        referee_sample_t s = pending;
        pending_rcvid = -1;
        pthread_mutex_unlock(&mu);

        if (worker_prio == -1) {          /* record once, at the first sample we handle */
            struct sched_param p;
            int policy;
            pthread_getschedparam(pthread_self(), &policy, &p);
            worker_seq = s.seq;
            worker_prio = p.sched_curpriority;
        }

        double e = s.setpoint - s.y;
        if (first) { eprev = e; first = 0; }
        integ += e * s.dt;
        double u = KP * e + KI * integ + KD * (e - eprev) / s.dt;
        u = u < -10 ? -10 : u > 10 ? 10 : u;
        eprev = e;
        referee_command_t c = { s.seq, 0, u };
        MsgReply(rcvid, EOK, &c, sizeof c);
    }
    return NULL;
}

int main(void)
{
    struct sigaction sa = { 0 };
    sa.sa_handler = on_term;
    sigaction(SIGTERM, &sa, NULL);

    name_attach_t *att = name_attach(NULL, REFEREE_DEFAULT_NAME, 0);
    if (!att) { perror("name_attach"); return 1; }

    /* The worker starts with SIGTERM blocked, so the signal always lands on main,
     * interrupting its MsgReceive. */
    sigset_t term, old;
    sigemptyset(&term);
    sigaddset(&term, SIGTERM);
    pthread_sigmask(SIG_BLOCK, &term, &old);
    pthread_attr_t attr;
    struct sched_param sp = { .sched_priority = WORKER_PRIO };
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);   /* don't copy main's 10 */
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &sp);
    pthread_t t;
    int err = pthread_create(&t, &attr, worker, NULL);
    if (err) { fprintf(stderr, "pthread_create at priority %d: %s\n", WORKER_PRIO, strerror(err)); return 1; }
    pthread_sigmask(SIG_SETMASK, &old, NULL);

    while (!stop) {
        ctl_msg_t m;
        int rcvid = MsgReceive(att->chid, &m, sizeof m, NULL);
        if (rcvid == -1) {
            if (errno != EINTR) perror("MsgReceive");
            continue;
        }
        if (rcvid == 0) {
            if (m.pulse.code == _PULSE_CODE_DISCONNECT) ConnectDetach(m.pulse.scoid);
            continue;
        }
        if (m.type == _IO_CONNECT) { MsgReply(rcvid, EOK, NULL, 0); continue; }
        if (m.type != REFEREE_MSG_SAMPLE) { MsgError(rcvid, ENOSYS); continue; }

        pthread_mutex_lock(&mu);              /* hand off and go back to MsgReceive */
        pending = m.sample;
        pending_rcvid = rcvid;
        pthread_cond_signal(&cv);
        pthread_mutex_unlock(&mu);
    }

    if (worker_prio != -1)
        fprintf(stderr, "worker replying to sample %u: running at %d\n", worker_seq, worker_prio);
    return 0;
}
