/* hello: first QNX program for Referee milestone 1.
 * Proves the host can build with qcc, copy, run on the target and read the exit code.
 * Exit code = argv[1] (default 0).
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    int exit_code = argc > 1 ? atoi(argv[1]) : 0;
    printf("hello from QNX (pid %d)\n", getpid());
    return exit_code;
}
