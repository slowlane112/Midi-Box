/*
 * fs_sort.c - the orders a file list can be shown in (Shift + 5 in the file browser).
 * Kept apart from sd.c so the host tests can check it without a card.
 */
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "sd.h"

static int s_sort;   /* for the qsort compare */

static int entry_cmp(const void *a, const void *b)
{
    const fs_entry_t *x = a, *y = b;
    if (x->is_dir != y->is_dir) {
        return x->is_dir ? -1 : 1;
    }
    int byname = strcasecmp(x->name, y->name);
    if (x->is_dir) {
        return byname;   /* folders: always A-Z */
    }
    int c = 0;
    switch (s_sort) {
    case FS_SORT_NAME_DESC:
        return -byname;
    case FS_SORT_SIZE:
        c = (x->size > y->size) - (x->size < y->size);
        break;
    case FS_SORT_SIZE_DESC:
        c = (x->size < y->size) - (x->size > y->size);
        break;
    case FS_SORT_ADDED:
        return (x->order > y->order) - (x->order < y->order);
    case FS_SORT_ADDED_DESC:
        return (x->order < y->order) - (x->order > y->order);
    default:
        break;
    }
    return c ? c : byname;   /* same size: by name */
}

void fs_list_sort(fs_list_t *l, int sort)
{
    if (!l || l->count < 2) {
        return;
    }
    s_sort = (sort >= 0 && sort < FS_SORT_COUNT) ? sort : FS_SORT_NAME;
    qsort(l->items, (size_t)l->count, sizeof(fs_entry_t), entry_cmp);
    s_sort = FS_SORT_NAME;
}

const char *fs_sort_name(int sort)
{
    static const char *const names[FS_SORT_COUNT] = { "Name", "Name desc", "Size", "Size desc", "Added", "Added desc" };
    return (sort >= 0 && sort < FS_SORT_COUNT) ? names[sort] : names[0];
}

