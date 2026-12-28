/* child KIND LOG [listen]: one child of the test. Writes a line when it starts, and for TERM, INT, HUP or QUIT
   the pid that sent the signal (si_pid), then ends. SIGKILL cannot be seen. Ends by itself after 600 s. */
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static const char *kind, *path;

static void line(const char *event, int sig, int sender) {
    char b[320];
    struct timeval t;
    gettimeofday(&t, 0);
    int n = snprintf(b, sizeof b, "{\"event\":\"%s\",\"kind\":\"%s\",\"pid\":%d,\"ppid\":%d,\"pgid\":%d,\"sid\":%d,"
                     "\"signal\":%d,\"sender\":%d,\"ts\":%ld.%03d}\n", event, kind, (int)getpid(), (int)getppid(),
                     (int)getpgrp(), (int)getsid(0), sig, sender, (long)t.tv_sec, (int)(t.tv_usec / 1000));
    int fd = open(path, O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (fd >= 0) { write(fd, b, n); close(fd); }
}

static void got(int sig, siginfo_t *si, void *u) {
    (void)u;
    line("signal", sig, (int)si->si_pid);
    _exit(128 + sig);
}

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    kind = argv[1];
    path = argv[2];
    struct sigaction a;
    memset(&a, 0, sizeof a);
    a.sa_sigaction = got;
    a.sa_flags = SA_SIGINFO;
    int sigs[] = {SIGTERM, SIGINT, SIGHUP, SIGQUIT};
    for (int i = 0; i < 4; i++) sigaction(sigs[i], &a, 0);
    if (argc > 3) {
        struct sockaddr_in s;
        memset(&s, 0, sizeof s);
        s.sin_family = AF_INET;
        s.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        int fd = socket(AF_INET, SOCK_STREAM, 0);
        if (fd < 0 || bind(fd, (struct sockaddr *)&s, sizeof s) || listen(fd, 1)) line("listen_failed", 0, 0);
        else line("listening", 0, 0);
    }
    line("start", 0, 0);
    alarm(600);
    for (;;) pause();
}
