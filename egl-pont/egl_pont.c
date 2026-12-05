/* Bridge libEGL.so.1 placed in front of the phone's Android (hybris) EGL
 * driver. ANGLE, Chromium's GL layer, loads "libEGL.so.1" and asks it for a
 * display in ways the hybris driver does not answer; this library forwards
 * every call to the real driver and adapts those few.
 * EGL_PONT_REEL: path of the real libEGL. EGL_PONT_DEBUG=1: trace on stderr.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*fn8)(void *, void *, void *, void *, void *, void *, void *, void *);
static void *reel;
static int debug = -1;

#include <signal.h>
#include <unistd.h>

/* Diagnostics: SIGUSR2 sent to a thread prints its stack (see veilleur.py).
 * Chromium has no unwind tables but keeps frame pointers: we follow them,
 * reading memory through process_vm_readv so that a bad pointer cannot crash.
 * Each frame is printed as module+offset, to be resolved with symbol files. */
#include <sys/uio.h>
#include <ucontext.h>

static int lire(unsigned long adresse, void *dest, size_t n)
{
    struct iovec local = { dest, n }, distant = { (void *)adresse, n };
    return process_vm_readv(getpid(), &local, 1, &distant, 1, 0) == (ssize_t)n;
}

static void cadre(int i, unsigned long pc)
{
    Dl_info info;
    /* Chromium overwrites its own name with its whole command line */
    if (dladdr((void *)pc, &info) && info.dli_fname)
        dprintf(2, "[egl-pont]  #%d %s+0x%lx %s\n", i,
                strncmp(info.dli_fname, "/app/obsidian", 13) ? info.dli_fname : "/app/obsidian",
                pc - (unsigned long)info.dli_fbase, info.dli_sname ? info.dli_sname : "");
    else
        dprintf(2, "[egl-pont]  #%d 0x%lx\n", i, pc);
}

static void pile(int s, siginfo_t *si, void *contexte)
{
    ucontext_t *uc = contexte;
    unsigned long fp = uc->uc_mcontext.regs[29], paire[2];
    int i = 2;
    (void)s; (void)si;
    dprintf(2, "[egl-pont] stack of thread %d\n", (int)gettid());
    cadre(0, uc->uc_mcontext.pc);
    cadre(1, uc->uc_mcontext.regs[30]);
    while (i < 48 && fp && !(fp & 7) && lire(fp, paire, sizeof paire)) {
        if (!paire[1])
            break;
        cadre(i++, paire[1]);
        if (paire[0] <= fp)
            break;
        fp = paire[0];
    }
}

static void *sym(const char *nom)
{
    if (!reel) {
        const char *chemin = getenv("EGL_PONT_REEL");
        reel = dlopen(chemin ? chemin : "/usr/lib/aarch64-linux-gnu/GL/host/lib64/libEGL.so.1", RTLD_NOW | RTLD_GLOBAL);
        if (!reel) {
            fprintf(stderr, "[egl-pont] %s\n", dlerror());
            abort();
        }
    }
    if (debug < 0) {
        debug = getenv("EGL_PONT_DEBUG") != NULL;
        {
            struct sigaction sa;
            memset(&sa, 0, sizeof sa);
            sa.sa_sigaction = pile;
            sa.sa_flags = SA_SIGINFO | SA_RESTART;
            sigaction(SIGUSR2, &sa, NULL);
        }
    }
    return dlsym(reel, nom);
}

#define TRACE(...) do { if (debug > 0) { fprintf(stderr, "[egl-pont] " __VA_ARGS__); fputc('\n', stderr); } } while (0)

/* Generic forwarding: every EGL entry point takes at most 8 integer or
 * pointer arguments, passed in registers on aarch64. */
#define RELAI(nom) \
    void *nom(void *a, void *b, void *c, void *d, void *e, void *f, void *g, void *h) \
    { static fn8 p; void *r; if (!p) p = (fn8)sym(#nom); \
      r = p(a, b, c, d, e, f, g, h); return r; }

RELAI(eglChooseConfig) RELAI(eglCopyBuffers) RELAI(eglCreateContext)
RELAI(eglCreatePbufferSurface) RELAI(eglCreatePixmapSurface) RELAI(eglCreateWindowSurface)
RELAI(eglDestroyContext) RELAI(eglDestroySurface) RELAI(eglGetConfigAttrib)
RELAI(eglGetConfigs) RELAI(eglGetCurrentDisplay) RELAI(eglGetCurrentSurface)
RELAI(eglGetError) RELAI(eglInitialize)
RELAI(eglQueryContext) RELAI(eglQuerySurface)
RELAI(eglTerminate) RELAI(eglWaitGL) RELAI(eglWaitNative)
RELAI(eglBindTexImage) RELAI(eglReleaseTexImage) RELAI(eglSurfaceAttrib)
RELAI(eglBindAPI) RELAI(eglQueryAPI)
RELAI(eglCreatePbufferFromClientBuffer) RELAI(eglReleaseThread) RELAI(eglWaitClient)
RELAI(eglGetCurrentContext) RELAI(eglCreateSync) RELAI(eglDestroySync)
RELAI(eglClientWaitSync) RELAI(eglGetSyncAttrib) RELAI(eglCreateImage)
RELAI(eglDestroyImage) RELAI(eglCreatePlatformWindowSurface)
RELAI(eglCreatePlatformPixmapSurface) RELAI(eglWaitSync)

static void *dernier_affichage;
static long mhz(void);

/* The driver's Wayland platform, with a swap interval above 0, blocks in
 * eglSwapBuffers until the compositor's frame callback arrives. Lipstick sends
 * none while the window is hidden, and Chromium's main thread then ends up
 * waiting for its graphics thread: the whole application freezes. Chromium
 * paces its frames itself, so the interval is always 0. */
long eglSwapInterval(void *affichage, long intervalle)
{
    long (*p)(void *, long) = (long (*)(void *, long))sym("eglSwapInterval");
    TRACE("eglSwapInterval(%ld) -> 0", intervalle);
    return p(affichage, 0);
}

long eglMakeCurrent(void *affichage, void *dessin, void *lecture, void *contexte)
{
    long (*p)(void *, void *, void *, void *) = (long (*)(void *, void *, void *, void *))sym("eglMakeCurrent");
    static void *dernier_dessin;
    long r = p(affichage, dessin, lecture, contexte);
    if (r && dessin && dessin != dernier_dessin) {
        long (*si)(void *, long) = (long (*)(void *, long))sym("eglSwapInterval");
        dernier_dessin = dessin;
        si(affichage, 0);
        TRACE("eglMakeCurrent(surface %p): swap interval 0", dessin);
    }
    return r;
}

void *eglGetDisplay(void *natif)
{
    void *(*p)(void *) = (void *(*)(void *))sym("eglGetDisplay");
    void *r = p(natif);
    TRACE("eglGetDisplay(%p) -> %p", natif, r);
    if (r) dernier_affichage = r;
    return r;
}

void *eglGetPlatformDisplay(long plateforme, void *natif, void *attributs)
{
    void *(*p)(long, void *, void *) = (void *(*)(long, void *, void *))sym("eglGetPlatformDisplay");
    void *r = p(plateforme, natif, attributs);
    TRACE("eglGetPlatformDisplay(0x%lx, %p) -> %p", plateforme, natif, r);
    if (!r) {
        /* surfaceless, GBM, device...: the driver only knows Wayland. If the
         * native display is a wl_display (its first field points to an
         * interface named so), the driver must share that connection. */
        void *wl = NULL;
        if (natif) {
            const char **interface = *(const char ***)natif;
            if (interface && *interface && !strcmp(*interface, "wl_display"))
                wl = natif;
        }
        TRACE("  native display is %s", wl ? "a wl_display" : "not a wl_display");
        r = p(0x31D8, wl, NULL);
        TRACE("  -> wayland: %p", r);
    }
    if (r) dernier_affichage = r;
    return r;
}

void *eglGetPlatformDisplayEXT(long plateforme, void *natif, void *attributs)
{
    return eglGetPlatformDisplay(plateforme, natif, attributs);
}

const char *eglQueryString(void *affichage, long nom)
{
    const char *(*p)(void *, long) = (const char *(*)(void *, long))sym("eglQueryString");
    const char *r = p(affichage, nom);
    static char clients[1024];
    TRACE("eglQueryString(%p, 0x%lx) -> %s", affichage, nom, r ? r : "(null)");
    if (!affichage && nom == 0x3055 && r) {
        /* ANGLE gives up unless the platform it wants is announced; any
         * platform is then answered with the Wayland display. */
        snprintf(clients, sizeof clients, "%s EGL_EXT_platform_base EGL_KHR_platform_gbm "
                 "EGL_MESA_platform_gbm EGL_MESA_platform_surfaceless", r);
        return clients;
    }
    return r;
}

/* Frame rate. Chromium draws through a wl_egl_window at a fixed 60 Hz,
 * whatever the screen's rate, and ANGLE offers no way to tell it otherwise.
 * The launcher lifts that limit (--disable-frame-rate-limit: a new frame as
 * soon as the previous one is swapped) and we pace the swaps here: two swaps
 * are never closer than one refresh period (EGL_PONT_MHZ, millihertz, e.g.
 * 90000). Frames then follow the screen's rate, and never run faster. */
#include <time.h>

static long mhz(void)
{
    static long v = -1;
    if (v < 0) {
        const char *e = getenv("EGL_PONT_MHZ");
        v = e ? atol(e) : 0;
        if (v < 20000 || v > 240000)
            v = 0;
    }
    return v;
}

static void cadencer(void)
{
    static __thread long long dernier; /* ns, per drawing thread */
    struct timespec t;
    long long maintenant, cible;
    if (!mhz())
        return;
    clock_gettime(CLOCK_MONOTONIC, &t);
    maintenant = (long long)t.tv_sec * 1000000000LL + t.tv_nsec;
    cible = dernier + 1000000000000LL / mhz();
    if (maintenant < cible) {
        t.tv_sec = cible / 1000000000LL;
        t.tv_nsec = cible % 1000000000LL;
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
        maintenant = cible;
    }
    dernier = maintenant;
}

long eglSwapBuffers(void *affichage, void *surface)
{
    static long (*p)(void *, void *);
    if (!p) p = (long (*)(void *, void *))sym("eglSwapBuffers");
    cadencer();
    return p(affichage, surface);
}

static long (*echange_dommages)(void *, void *, void *, long);

static long echanger_avec_dommages(void *affichage, void *surface, void *rectangles, long n)
{
    cadencer();
    return echange_dommages(affichage, surface, rectangles, n);
}

void *eglGetProcAddress(const char *nom)
{
    void *(*p)(const char *) = (void *(*)(const char *))sym("eglGetProcAddress");
    void *r;
    if (!strncmp(nom, "egl", 3)) TRACE("eglGetProcAddress(%s)", nom);
    if (!strcmp(nom, "eglGetPlatformDisplayEXT") || !strcmp(nom, "eglGetPlatformDisplay"))
        return (void *)eglGetPlatformDisplay;
    if (!strcmp(nom, "eglSwapBuffers"))
        return (void *)eglSwapBuffers;
    if (!strcmp(nom, "eglSwapBuffersWithDamageKHR") || !strcmp(nom, "eglSwapBuffersWithDamageEXT")) {
        void *reel = p(nom);
        if (!reel)
            return NULL;
        echange_dommages = (long (*)(void *, void *, void *, long))reel;
        return (void *)echanger_avec_dommages;
    }
    if (!strcmp(nom, "eglSwapInterval"))
        return (void *)eglSwapInterval;
    if (!strcmp(nom, "eglMakeCurrent"))
        return (void *)eglMakeCurrent;
    if (!strcmp(nom, "eglGetDisplay"))
        return (void *)eglGetDisplay;
    if (!strcmp(nom, "eglQueryString"))
        return (void *)eglQueryString;
    r = p(nom);
    if (!r && !strncmp(nom, "egl", 3))
        TRACE("eglGetProcAddress(%s) -> absent", nom);
    return r;
}
