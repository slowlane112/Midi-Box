/* File list orders (Shift + 5 in the file browser): folders stay first A-Z,
 * files by name, size or the order they were added, each way round. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sd.h"

static fs_list_t make(void)
{
    /* as the card lists them: in the order they were added */
    static const struct { const char *n; bool dir; uint32_t size; } in[] = {
        { "song b.mid", 0, 3000 }, { "Pop", 1, 0 }, { "alpha.mid", 0, 9000 },
        { "Classical", 1, 0 }, { "zed.mid", 0, 3000 }, { "middle.mid", 0, 500 },
    };
    fs_list_t l = { 0 };
    l.count = 6;
    l.items = calloc(6, sizeof(fs_entry_t));
    for (int i = 0; i < 6; i++) {
        l.items[i].name = strdup(in[i].n);
        l.items[i].is_dir = in[i].dir;
        l.items[i].size = in[i].size;
        l.items[i].order = (uint32_t)i;
    }
    l.ok = true;
    return l;
}

static int check(int sort, const char *want)
{
    fs_list_t l = make();
    fs_list_sort(&l, sort);
    char got[200] = "";
    for (int i = 0; i < l.count; i++) {
        strcat(got, l.items[i].name);
        if (i < l.count - 1) strcat(got, ", ");
    }
    int ok = !strcmp(got, want);
    printf("  %-11s %s%s\n", fs_sort_name(sort), got, ok ? "" : "   FAIL");
    for (int i = 0; i < l.count; i++) free(l.items[i].name);
    free(l.items);
    return !ok;
}

int main(void)
{
    int fails = 0;
    fails += check(FS_SORT_NAME, "Classical, Pop, alpha.mid, middle.mid, song b.mid, zed.mid");
    fails += check(FS_SORT_NAME_DESC, "Classical, Pop, zed.mid, song b.mid, middle.mid, alpha.mid");
    fails += check(FS_SORT_SIZE, "Classical, Pop, middle.mid, song b.mid, zed.mid, alpha.mid");
    fails += check(FS_SORT_SIZE_DESC, "Classical, Pop, alpha.mid, song b.mid, zed.mid, middle.mid");
    fails += check(FS_SORT_ADDED, "Classical, Pop, song b.mid, alpha.mid, zed.mid, middle.mid");
    fails += check(FS_SORT_ADDED_DESC, "Classical, Pop, middle.mid, zed.mid, alpha.mid, song b.mid");
    fails += check(99, "Classical, Pop, alpha.mid, middle.mid, song b.mid, zed.mid");   /* unknown: by name */
    printf(fails ? "%d FAILED\n" : "all passed\n", fails);
    return fails != 0;
}
