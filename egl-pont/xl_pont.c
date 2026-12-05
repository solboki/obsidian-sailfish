/* libxl-pont.so: gives the phone's Android (hybris) Wayland EGL platform
 * Chromium's own copy of libwayland-client.
 *
 * Chromium links libwayland-client statically and creates the wl_display with
 * it. The hybris platform (eglplatform_wayland.so) calls the runtime's shared
 * libwayland-client on that same wl_display: two versions of the library, with
 * different private structures, then work on the same objects. Requests still
 * get through, but the object ids come from the server's range, nothing is
 * locked consistently, and the window stops updating once Lipstick creates
 * objects of its own (when the window is activated).
 *
 * prepare.py makes a copy of eglplatform_wayland.so whose wl_* imports are
 * renamed xl_* and resolved here; each xl_* function jumps to the function of
 * the same name inside the Obsidian binary, at the address listed in
 * adresses.txt (EGL_PONT_ADRESSES), made by adresses.py from Electron's symbols.
 */
#define _GNU_SOURCE
#include <link.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *const noms[] = {
    "wl_display_connect", "wl_display_create_queue", "wl_display_disconnect",
    "wl_display_dispatch_queue_timeout", "wl_display_dispatch_queue_pending", "wl_display_flush",
    "wl_display_get_error", "wl_display_roundtrip_queue", "wl_event_queue_destroy",
    "wl_proxy_add_listener", "wl_proxy_create_wrapper", "wl_proxy_destroy",
    "wl_proxy_marshal_flags", "wl_proxy_set_queue", "wl_proxy_wrapper_destroy",
};
#define N (sizeof noms / sizeof noms[0])

__attribute__((visibility("hidden"))) void *xl_table[N];

static int base_programme(struct dl_phdr_info *info, size_t taille, void *donnee)
{
    (void)taille;
    *(uintptr_t *)donnee = info->dlpi_addr; /* the first entry is the main program */
    return 1;
}

__attribute__((constructor)) static void charger(void)
{
    const char *chemin = getenv("EGL_PONT_ADRESSES");
    uintptr_t base = 0;
    char nom[128];
    unsigned long adresse;
    size_t i, trouvees = 0;
    FILE *f = chemin ? fopen(chemin, "r") : NULL;

    if (!f) {
        fprintf(stderr, "[xl-pont] EGL_PONT_ADRESSES: cannot open the address table\n");
        abort();
    }
    dl_iterate_phdr(base_programme, &base);
    while (fscanf(f, "%127s %lx", nom, &adresse) == 2)
        for (i = 0; i < N; i++)
            if (!strcmp(nom, noms[i])) {
                xl_table[i] = (void *)(base + adresse);
                trouvees++;
            }
    fclose(f);
    if (trouvees != N) {
        fprintf(stderr, "[xl-pont] incomplete address table (%zu/%zu)\n", trouvees, N);
        abort();
    }
}

/* Jumps that leave every register and the stack untouched, so that variadic
 * calls (wl_proxy_marshal_flags) go through unchanged. */
#define SAUT(nom, i) __asm__( \
    ".text\n.global xl_" #nom "\n.type xl_" #nom ", %function\nxl_" #nom ":\n" \
    "  adrp x16, xl_table\n  add x16, x16, :lo12:xl_table\n" \
    "  ldr x16, [x16, #" #i "*8]\n  br x16\n");

SAUT(display_connect, 0) SAUT(display_create_queue, 1) SAUT(display_disconnect, 2)
SAUT(display_dispatch_queue_timeout, 3) SAUT(display_dispatch_queue_pending, 4) SAUT(display_flush, 5)
SAUT(display_get_error, 6) SAUT(display_roundtrip_queue, 7) SAUT(event_queue_destroy, 8)
SAUT(proxy_add_listener, 9) SAUT(proxy_create_wrapper, 10) SAUT(proxy_destroy, 11)
SAUT(proxy_marshal_flags, 12) SAUT(proxy_set_queue, 13) SAUT(proxy_wrapper_destroy, 14)

/* Not in Chromium's copy as such. */
int xl_display_dispatch_queue(void *affichage, void *file)
{
    int (*f)(void *, void *, void *) = (int (*)(void *, void *, void *))xl_table[3];
    return f(affichage, file, NULL); /* no timeout */
}

/* struct wl_proxy (libwayland 1.23 and later): object (24 bytes), display,
 * queue, flags, refcount, user_data, dispatcher, then version at offset 64. */
uint32_t xl_proxy_get_version(void *proxy)
{
    return *(uint32_t *)((char *)proxy + 64);
}
