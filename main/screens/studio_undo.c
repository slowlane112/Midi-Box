/*
 * studio_undo.c - Studio's Undo box (Shift + 4 in Edit and Notes) and the
 * Undo / Redo lines of the Song menu. The history itself is in song.c.
 */
#include <stdio.h>
#include "song.h"
#include "seq.h"
#include "dialog.h"
#include "ui.h"
#include "app.h"

static void (*s_after)(void);

/* the line for Undo (i = 0) or Redo (i = 1) */
void studio_undo_line(int i, char *out, int n)
{
    const char *what = i ? song_redo_name() : song_undo_name();
    if (what) {
        snprintf(out, (size_t)n, "%s (%s)", i ? "Redo" : "Undo", what);
    } else {
        snprintf(out, (size_t)n, "%s", i ? "Nothing to redo" : "Nothing to undo");
    }
}

/* undo (i = 0) or redo (i = 1) one step; returns its name, or NULL */
const char *studio_undo_do(int i)
{
    seq_stop();
    song_lock();
    const char *what = i ? song_redo() : song_undo();
    if (g_studio_track >= g_song.ntracks) {
        g_studio_track = g_song.ntracks - 1;   /* an added track was taken away again */
    }
    if (s_after) {
        s_after();
    }
    song_unlock();
    studio_select_track(g_studio_track);
    seq_send_setup();   /* instruments, channels and volumes may have changed */
    return what;
}

static bool box_enabled(int i) { return i ? song_can_redo() : song_can_undo(); }
static void box_do(int i) { studio_undo_do(i); }
static const char *box_key8(int i) { return i ? "Redo" : "Undo"; }

void studio_undo_box(void (*after)(void))
{
    s_after = after;
    dlg_actions_t a = {
        .title = "Undo", .count = 2, .sel = song_can_undo() ? 0 : 1,
        .item = studio_undo_line, .enabled = box_enabled, .on_do = box_do, .key8 = box_key8,
    };
    dlg_actions(&a);
}
