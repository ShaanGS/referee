/* referee_load: Referee-owned background CPU load (runs on QNX).
 * Starts N SCHED_FIFO threads at a chosen priority, each busy for duty*q ms then
 * sleeping for the rest of a q ms window, for a fixed time. N=0 means one per CPU.
 * Separates "works on an idle box" from "meets deadlines under load".
 *
 * -c pins thread i to CPU i (with one thread per CPU), so every CPU, including the
 * controller's, has its own load thread waking on it every window. Unpinned, a waking
 * thread could land on a CPU running only the priority-1 keep-awake spinner and leave the
 * controller's CPU alone, so how hard a run was depended on how the threads happened to
 * line up (found by the 2026-11-29 benchmark). Referee pins the main load and leaves the
 * keep-awake spinner unpinned.
 *
 * A pinned thread can be starved for good by a higher-priority thread spinning on its
 * CPU (a controller can keep spinning after the plant has stopped). So the main thread
 * reports 200 ms after stopping (counting such threads as "starved_at_end") and then
 * waits for them, and run.sh waits only a few seconds for this process: a busy
 * controller must never be able to hang a run. The process never exits while a thread
 * is unfinished; it ends once Referee kills the controller and the thread can run.
 */
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>

static volatile int stop;
static double duty = 0.9;
static int q_ms = 10;
static uint64_t cps;

typedef struct { volatile uint64_t busy, start, total; volatile int done; int cpu; } stat_t;

static void *hog(void *arg)
{
    stat_t *st = arg;
    if (st->cpu >= 0 && st->cpu < 32 &&
        ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)(1u << st->cpu)) == -1)
        st->cpu = -2;   /* pinning failed; reported below */
    uint64_t busy = (uint64_t)(duty * q_ms / 1000.0 * (double)cps);
    struct timespec rest = { 0, (long)((1.0 - duty) * q_ms * 1e6) };
    st->start = ClockCycles();
    while (!stop) {
        uint64_t b = ClockCycles();
        while (ClockCycles() - b < busy && !stop) { }
        st->busy += ClockCycles() - b;
        if (rest.tv_nsec > 0) nanosleep(&rest, NULL);
    }
    st->total = ClockCycles() - st->start;
    st->done = 1;
    return NULL;
}

int main(int argc, char **argv)
{
    int threads = 0, prio = 20, c, pin_req = 0;
    double secs = 10;
    while ((c = getopt(argc, argv, "t:p:d:s:q:c")) != -1) {
        switch (c) {
        case 't': threads = atoi(optarg); break;
        case 'p': prio = atoi(optarg); break;
        case 'd': duty = atof(optarg); break;
        case 's': secs = atof(optarg); break;
        case 'q': q_ms = atoi(optarg); break;
        case 'c': pin_req = 1; break;
        default:
            fprintf(stderr, "referee_load [-t threads] [-p prio] [-d duty] [-s seconds] [-q window_ms] [-c]\n");
            return 64;
        }
    }
    if (threads <= 0) threads = _syspage_ptr->num_cpu;
    int pin = pin_req && threads <= _syspage_ptr->num_cpu;
    if (duty < 0) duty = 0;
    if (duty > 1) duty = 1;
    cps = SYSPAGE_ENTRY(qtime)->cycles_per_sec;

    pthread_t *tids = calloc((size_t)threads, sizeof *tids);
    stat_t *st = calloc((size_t)threads, sizeof *st);
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    struct sched_param sp = { .sched_priority = prio };
    pthread_attr_setschedparam(&attr, &sp);

    /* Keep the main thread above the hogs so it can always stop them. */
    struct sched_param mp = { .sched_priority = prio + 1 };
    pthread_setschedparam(pthread_self(), SCHED_FIFO, &mp);

    for (int i = 0; i < threads; i++) {
        st[i].cpu = pin ? i : -1;
        int rc = pthread_create(&tids[i], &attr, hog, &st[i]);
        if (rc) { fprintf(stderr, "pthread_create: %s\n", strerror(rc)); return 1; }
    }
    struct timespec run = { (time_t)secs, (long)((secs - (time_t)secs) * 1e9) };
    nanosleep(&run, NULL);
    stop = 1;

    const struct timespec tick = { 0, 1000000 };
    for (int waited = 0; waited < 200; waited++) {
        int all = 1;
        for (int i = 0; i < threads; i++) if (!st[i].done) { all = 0; break; }
        if (all) break;
        nanosleep(&tick, NULL);
    }
    uint64_t now = ClockCycles();
    double sum = 0;
    int pinned = 0, starved = 0;
    for (int i = 0; i < threads; i++) {
        if (st[i].cpu >= 0) pinned++;
        if (!st[i].done) starved++;
        uint64_t total = st[i].done ? st[i].total : (st[i].start ? now - st[i].start : 0);
        sum += total ? (double)st[i].busy / (double)total : 0;
    }
    printf("{\"threads\":%d,\"priority\":%d,\"duty_target\":%.2f,\"duty_actual\":%.3f,\"cpus\":%d,\"pinned\":%d,\"starved_at_end\":%d}\n",
           threads, prio, duty, sum / threads, _syspage_ptr->num_cpu, pinned, starved);
    fflush(stdout);
    for (int i = 0; i < threads; i++) pthread_join(tids[i], NULL);
    return 0;
}
