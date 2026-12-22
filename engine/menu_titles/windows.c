// Native title layout, FFTA US. All coordinates are relative to the window.
#include "labels.h"
#include "signatures.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned u32;
typedef volatile u16 Cell;
typedef volatile u32 Word;
#define BG(n) (*(Cell *)(0x04000008 + 2 * (n)))
#define MAP(n) ((Cell *)(0x06000000 + 2048 * (n)))
#define ART(t) ((Word *)(0x06008000 + 32 * (t)))

enum { DAYS = 21, IN_USE = 33, TOTAL = 34, COMPLETE = 44, PRICE = 45, ENDS = 46, SLOPE = 47 };
typedef struct {
    u16 body[3], edge;
    u32 occupied;
} Bank;
static Bank bank(unsigned block) {
    if (block == 28)
        return (Bank){{0x390, 0x398, 0}, 0x39e, 0};
    return (Bank){{0x316, 0x320, 0x328}, 0x336, 0};
}
static int same(Word *p, const u32 *a, unsigned n) {
    for (unsigned i = 0; i < n; i++)
        if (p[i] != (a ? a[i] : 0))
            return 0;
    return 1;
}
static void copy(Word *p, const u32 *a, unsigned n) {
    for (unsigned i = 0; i < n; i++)
        p[i] = a ? a[i] : 0;
}
// Read-only ownership check. Never infer a title from screen contents.
// Include hidden backgrounds, since they may be restored without reloading.
static unsigned map_blocks(unsigned first) {
    unsigned blocks = 0;
    if ((*(Cell *)0x04000000) & 7)
        return ~0u;
    for (unsigned n = 0; n < 4; n++) {
        unsigned cfg = BG(n), start = cfg >> 8 & 31, size = cfg >> 14;
        unsigned end = start + (1 + (size & 1)) * (1 + (size >> 1));
        if (end > 30 || ((cfg >> 2) & 3) == 3 || ((cfg & 128) && (cfg & 12)))
            return ~0u;
        if (first == 0x316 && start <= 28 && end > 28)
            return ~0u;
        if ((cfg & 12) == 8)
            for (unsigned b = start; b < end; b++)
                blocks |= 1u << b;
    }
    return blocks;
}

// Local extension tiles 64..79 share one aligned group. Read each configured
// map once per allocation, including hidden maps. Never cache across draws.
static unsigned users(unsigned first, unsigned count, unsigned wanted) {
    unsigned blocks = map_blocks(first);
    if (blocks == ~0u)
        return ~0u;
    unsigned busy = 0, mask = first == 0x316 ? 0x300 : first;
    unsigned group = first == 0x316 ? 0x3c0 : 0x3f0;
    for (unsigned b = 0; blocks; b++, blocks >>= 1) {
        if (!(blocks & 1))
            continue;
        const u32 *map = (const u32 *)MAP(b);
        for (unsigned k = 0; k < 512; k += 8) {
            unsigned bits = 0;
#pragma clang loop unroll(full)
            for (unsigned i = 0; i < 8; i++)
                bits |= map[k + i];
            if ((bits & mask) != mask && ((bits >> 16) & mask) != mask)
                continue;
            for (unsigned i = 0; i < 8; i++) {
                unsigned pair = map[k + i];
                if ((pair & group) != mask && ((pair >> 16) & group) != mask)
                    continue;
                for (unsigned j = 0; j < 2; j++, pair >>= 16) {
                    unsigned delta = (pair & 1023) - first;
                    if (delta >= count)
                        continue;
                    if (first == 64)
                        busy |= 1u << delta;
                    else if (first == 0x390)
                        busy |= delta < 8 ? 1 : delta < 14 ? 2 : 8;
                    else
                        busy |= delta < 10    ? 1
                                : delta < 18  ? 2
                                : delta < 26  ? 4
                                : delta >= 32 ? 8
                                              : 0;
                }
                if ((busy & wanted) == wanted)
                    return busy;
            }
        }
    }
    return busy;
}
enum { BANK_KNOWN = 16, FIXED = 32 };
static int free_slot(Bank *b, unsigned slot) {
    if (!(b->occupied & BANK_KNOWN))
        b->occupied |= BANK_KNOWN | users(b->body[0], b->edge + 2 - b->body[0], 15);
    return !(b->occupied & (1u << slot));
}
static unsigned size_of_art(Word *p, unsigned max) {
    if (!p[6])
        return 0;
    for (unsigned i = 3; i <= SLOPE; i++) {
        unsigned n = words_used[i];
        if (n && n <= max && labels[i][6] == p[6] && same(p, labels[i], n))
            return n;
    }
    return 0;
}
static unsigned capacity(Bank *b, unsigned slot) {
    if (slot == 3)
        return 16;
    if (b->body[0] == 0x390)
        return slot == 0 ? 64 : 48;
    return slot == 0 ? 80 : 64;
}
static int load(Bank *b, unsigned slot, unsigned id) {
    unsigned index = slot == 3 ? b->edge : b->body[slot], n = words_used[id];
    if (!index || n > capacity(b, slot))
        return 0;
    Word *p = ART(index);
    if (!same(p, labels[id], n)) {
        if (!free_slot(b, slot))
            return 0;
        unsigned old = (b->occupied & FIXED) ? 0 : size_of_art(p, capacity(b, slot));
        if (n > old && !same(p + old, 0, n - old))
            return 0;
        copy(p, labels[id], n);
        if (old > n)
            copy(p + n, 0, old - n);
    }
    b->occupied |= 1u << slot;
    return 1;
}
static void release(Bank *b) {
    // Stop as soon as every owned slot has a live reference. Two
    // overlapping file windows can close in the same VBlank.
    u8 sizes[4] = {0};
    unsigned owned = 0;
    for (unsigned i = 0; i < 4; i++) {
        unsigned index = i == 3 ? b->edge : b->body[i];
        if (index && (sizes[i] = size_of_art(ART(index), capacity(b, i))))
            owned |= 1u << i;
    }
    b->occupied = 0;
    if (!owned)
        return;
    unsigned busy = users(b->body[0], b->edge + 2 - b->body[0], owned);
    for (unsigned i = 0; i < 4; i++)
        if (sizes[i] && !(busy & (1u << i)))
            copy(ART(i == 3 ? b->edge : b->body[i]), 0, sizes[i]);
}
static int ends(const u32 *pixels, unsigned *used) {
    Word *p = ART(78);
    if (same(p, pixels, 16))
        return 1;
    if (!same(p, 0, 16) && !same(p, labels[ENDS], 16) && !same(p, labels[PRICE] + 48, 16))
        return 0;
    if (*used == 0x10000)
        *used = users(64, 16, 0xffff);
    if (*used & 0xc000)
        return 0;
    copy(p, pixels, 16);
    return 1;
}
static void release_ends(int owned) {
    Word *p = ART(78);
    if ((same(p, labels[PRICE] + 48, 16) || (!owned && same(p, labels[ENDS], 16))) &&
        (owned || !(users(64, 16, 0xffff) & 0xc000)))
        copy(p, 0, 16);
}

// Only buffered windows need to identify the graphic loaded by 08018524.
// Native descriptor windows provide the ID directly.
static unsigned graphic(unsigned tile) {
    Word *p = ART(tile);
    u32 first = p[0], middle = p[8], last = p[17];
    for (unsigned i = 3; i <= 32; i++)
        if (first == patterns[keys[i][0]] && middle == patterns[keys[i][1]] && last == patterns[keys[i][2]])
            return i;
    return 0;
}
static int local_body(unsigned tile, unsigned id, unsigned span, unsigned used, int fixed) {
    Word *p = ART(tile);
    if (same(p, labels[id] + 24, 24) && same(p + 24, labels[id], 24))
        return 1;
    if (span < 3 || span > 6 || graphic(tile) != id)
        return 0;
    unsigned n = 8 * (6 - span);
    if (n && !fixed && !same(p + 8 * span, 0, n)) {
        static const u32 fill[] = {0xcccccccc, 0xcccccccc, 0xcccccccc, 0xcccccccc,
                                   0xcccccccc, 0xcccccccc, 0xbbbbbbbb, 0x99999999};
        // A file caption can leave more than one native border tile.
        int safe = 1;
        for (unsigned j = span; j < 6; j++)
            if (!same(p + 8 * j, fill, 8))
                safe = 0;
        for (unsigned i = 3; !safe && i <= 32; i++)
            safe = words_used[i] && same(p + 8 * span, labels[i] + 24 - n, n);
        // The inventory packs the opposite half in the first slot.
        if (!safe && tile == 62 && same(p + 8 * span, labels[IN_USE] + 8 * span, n))
            safe = 1;
        if (!safe)
            return 0;
    }
    if (n) {
        if (tile + span < 64 || tile > 74)
            return 0;
        if (used == 0x10000)
            used = users(64, 16, 0xffff);
        if (used & (((1u << (6 - span)) - 1) << (tile + span - 64)))
            return 0;
    }
    copy(p, labels[id] + 24, 24);
    copy(p + 24, labels[id], 24);
    return 1;
}
static void body(Cell *top, Cell *row, unsigned first, unsigned second, unsigned width) {
    for (unsigned i = 0; i < width; i++) {
        top[i] = 0xc000 + first + i;
        row[i] = 0xc000 + second + i;
    }
}
// Descriptor windows and buffered windows share this layout operation.
static int title(Cell *top, Cell *row, unsigned room, unsigned id, unsigned tile, unsigned span,
                 unsigned block, Bank *b) {
    if (id < 3 || id > 32 || id == 9 || id == 12 || room < 5)
        return 0;
    unsigned width = id >= 30 ? 4 : 3;
    if (room < width + 2 || span > 7)
        return 0;
    unsigned paged =
        (block == 14 && (id == 23 || (id == 27 && tile == 62))) || (block == 11 && id == 27);
    if (paged && room < 6)
        return 0;
    unsigned local = (block == 15 && (b->occupied & FIXED) && id != 27) || block == 14 ||
                     (block == 11 && (id == 24 || paged)) ||
                     (block == 10 && BG(2) == 0x2b0a && BG(3) == 0x2a08);
    unsigned cap = b->edge, first = 0, second = 0;
    if (local && width == 3) {
        unsigned used = b->occupied & FIXED ? 0 : 0x10000;
        if (block == 14) {
            if (!load(b, 3, paged ? SLOPE : ENDS))
                return 0;
        } else {
            if (!ends(labels[ENDS], &used))
                return 0;
            cap = paged ? 79 : 78;
        }
        if (!local_body(tile, id, span, used, block == 15))
            return 0;
        first = tile + 3;
        second = tile;
    } else {
        unsigned slot = tile == 68 ? 1 : 0;
        if (!load(b, 3, ENDS) || !load(b, slot, id == 30 ? COMPLETE : id))
            return 0;
        first = b->body[slot];
        second = first + width;
    }
    unsigned start = paged ? 2 : 1;
    if (paged) {
        top[1] = 0xc400 + cap;
        top[5] = 0xc000 + cap;
        row[1] = 0xc008;
    } else {
        // Map duration uses the opposite edge. Flip only the slope and corner (bit 10).
        unsigned right = id == DAYS && tile == 68 && block == 15;
        top[0] = cap + (right ? 0xc401 : 0xc000);
        top[width + 1] = cap + (right ? 0xc400 : 0xc001);
        row[0] = 0xc007 + right;
    }
    body(top + start, row + start, first, second, width);
    for (unsigned j = start + width; j <= span && j < room - 1; j++)
        row[j] = 0xc008;
    return 1;
}

typedef struct {
    Cell *primary, *secondary;
    u8 reserved[8], x, y, width, height;
    u16 style;
    u8 stride, palette, options[5], first, second;
} Window;

static unsigned span(u8 id) { return ((unsigned (*)(unsigned))0x080185b9)(id & 127); }
static int mission(Cell *top, Cell *row, unsigned w, Bank *b) {
    if (w < 10 || !load(b, 3, ENDS) || !load(b, 0, 10) || !load(b, 2, PRICE))
        return 0;
    top[0] = 0xc000 + b->edge;
    top[4] = 0xc001 + b->edge;
    top[w - 5] = 0xc401 + b->edge;
    top[w - 1] = 0xc007 + b->body[2];
    body(top + 1, row + 1, b->body[0], b->body[0] + 3, 3);
    body(top + w - 4, row + w - 4, b->body[2], b->body[2] + 3, 3);
    return 1;
}

static void clear_label(unsigned tile, unsigned id) {
    unsigned n = words_used[id];
    if (same(ART(tile), labels[id], n))
        copy(ART(tile), 0, n);
}

// WriteNativeWindowDescriptorSpans, 08016E88. Select a layout before
// emitting either descriptor. Preserve the retail span and clipping rules.
void descriptors(Window *w, u16 offset, u8 width) {
    unsigned block = ((unsigned)w->primary - 0x06000000) >> 11;
    int overlay = w->style & 0x800;
    Cell *top = (overlay ? w->secondary : w->primary) + offset;
    Cell *row = overlay ? top : top + w->stride;
    int layout = w->stride == 32 && w->palette == 12 && !overlay &&
                 (block == 10 || block == 11 || block == 14 || block == 15 || block == 28) &&
                 offset < 19 * 32 && (offset & 31) + width <= 32;
    Bank b = bank(block);
    // The native width shrinks to zero at 08017180. Match the stable
    // planes and descriptors, not the animated rectangle.
    // Town planes 11/10 host one active descriptor. A shop has only the
    // price descriptor. The pub list pairs it with the list caption.
    // Rumor and mission details use the local edge pair at 78 instead.
    unsigned id = w->first;
    int town = block == 11 && w->secondary == MAP(10) &&
               ((w->second == 12 && (id == 10 || !id)) ||
                (!w->second && (id == 3 || id == 10 || id == 24 ||
                                id == 25 || id == 27 || id == 28)));
    if (layout && (town || (!w->second &&
        ((block == 28 && w->secondary == MAP(10) && id == 3 &&
          w->width == 8 && w->height == 11 && w->style == 0x140) ||
         (block == 15 && w->secondary == MAP(14) && id == 27 &&
          w->width == 26 && w->height == 19 && w->style == 0xc0))))) {
        if (!width) {
            if (town && (id == 24 || id == 27)) {
                clear_label(78, ENDS);
                return;
            }
            if (w->second)
                clear_label(b.body[2], PRICE);
            if (!id) {
                clear_label(b.body[0], IN_USE);
                clear_label(b.body[1], TOTAL);
            } else {
                clear_label(b.body[0], id);
                clear_label(b.edge, ENDS);
            }
            return;
        }
        b.occupied = BANK_KNOWN | FIXED;
    }
    if (!width) {
        if (layout) {
            release(&b);
            if (block == 11)
                release_ends(0);
        }
        return;
    }
    if (w->style & 0x1420)
        return;
    int pair = layout && block == 11 && w->first == 10 && w->second == 12;
    if (pair && mission(top, row, width, &b))
        return;
    if (layout && top == MAP(11) + 1 && width == 26 && w->width == 26 && !w->first &&
        w->second == 12 && load(&b, 2, PRICE)) {
        body(top + 22, row + 22, b.body[2], b.body[2] + 3, 3);
        top[25] = 0xc007 + b.body[2];
        return;
    }
    unsigned used = 0;
    for (unsigned i = 0; i < 2; i++) {
        u8 id = i ? w->second : w->first;
        if (!id)
            continue;
        unsigned n = span(id), x = 1;
        if (!i) {
            used = n;
            if (id & 128) {
                used += span(w->second);
                x = (u8)(width - used - 2);
            }
        } else {
            if (id & 128)
                used = 0;
            else
                x = (u8)(width - n - 1);
        }
        if (width <= used + (i ? n : 0) + 1)
            continue;
        unsigned tile = overlay ? 74 : i ? 68 : 62;
        if (layout && !pair && x == 1 && title(top, row, width, id & 127, tile, n, block, &b))
            continue;
        for (unsigned j = 0; j < n; j++)
            row[x + j] = (w->palette << 12) + tile + j;
    }
}

// UpdateNativeShopValuePair, 08070120. Only this routine owns the count
// fields. The window descriptor owns the price column.
void shop_values(Window *w, u16 first, u16 second) {
    Cell *top = w->primary + w->stride * w->y + w->x;
    Cell *row = top + w->stride;
    if (top == MAP(11) + 1 && first == 0x340 && second == 0x346 && w->width == 26 &&
        w->second == 12 && w->stride == 32) {
        Bank b = bank(11);
        // The same descriptor owns the two counts until width reaches zero.
        b.occupied = BANK_KNOWN | FIXED;
        if (top[22] == 0xc000 + b.body[2] && same(ART(b.body[2]), labels[PRICE], 64) &&
            load(&b, 0, IN_USE) && load(&b, 1, TOTAL)) {
            for (unsigned x = 13; x > 1 && top[x - 1] == 0xc006; x--)
                top[x - 1] = 0xc006 + b.body[2];
            body(top + 13, row + 13, b.body[0], b.body[0] + 3, 3);
            body(top + 16, row + 16, b.body[1], b.body[1] + 3, 3);
            for (unsigned x = 19; x < 22; x++) {
                top[x] = 0xc006 + b.body[2];
                row[x] = 0xc008;
            }
            return;
        }
    }
    for (unsigned i = 0; i < 3; i++) {
        row[13 + i] = (first + i) | 0xc000;
        row[17 + i] = (second + i) | 0xc000;
    }
}

typedef struct {
    u8 mode[8];
    u16 from, to;
    u16 reserved, text_tile;
    Cell *first, *second;
    Cell *source1, *source2;
    u32 buffers[2];
    u8 stride, rows, pad[14], width, height, tail[18];
} Layer;
_Static_assert(sizeof(Layer) == 76, "Window table layout");

// Fixed buffered layouts from 08074CE8, 08074DC4, 080753C8 and 081380B8..08138A3C.
// Use the full source dimensions: animation changes the clipped rectangle.
enum Layout { SHARED, STATUS, CONTINUE, PASSIVE, FILE_ONE, FILE_TWO };
static enum Layout layout(const Layer *l, unsigned i) {
    if (l->text_tile > 1023 || l->second != MAP(10) ||
        l->first != (i == 3 && l->stride == 27 ? MAP(12) : MAP(11)) ||
        BG(2) != 0x2b0a || BG(3) != 0x2a08)
        return SHARED;
    // Layer, ten-bit text slot, source width and source height.
    // 0808BA08 draws passive item statistics below the 0808BF24 counts.
#define SHAPE(layer, tile, width, height) \
        (((layer) << 26) | ((tile) << 16) | ((width) << 8) | (height))
    switch (SHAPE(i, (unsigned)l->text_tile, (unsigned)l->stride, l->rows)) {
    case SHAPE(4, 0x1a7, 14, 13):
    case SHAPE(4, 0x1a7, 12, 11): return STATUS;
    case SHAPE(3, 0x1d7, 27, 4):
    case SHAPE(3, 0x1d7, 16, 12):
    case SHAPE(2, 0x1ab, 28, 8): return PASSIVE;
    case SHAPE(2, 0x1ab, 13, 7): return CONTINUE;
    case SHAPE(4, 0x209, 13, 14): return FILE_ONE;
    case SHAPE(5, 0x269, 13, 14): return FILE_TWO;
    default: return SHARED;
    }
#undef SHAPE
}

static void close_file(enum Layout kind) {
    // Each file owns its caption. Only the two files share the edge pair.
    int left = kind == FILE_ONE;
    clear_label(left ? 0x316 : 0x320, left ? 31 : 32);
    unsigned other = left ? 32 : 31;
    if (!same(ART(left ? 0x320 : 0x316), labels[other], words_used[other]))
        clear_label(0x336, ENDS);
}

static int item_list(const Layer *l, unsigned i) {
    return i == 5 && l->text_tile == 0x229 && l->stride == 22 && l->rows == 11 &&
           l->first == MAP(11) && l->second == MAP(10);
}

static void counts(Cell *top, Cell *row, unsigned used) {
    if (!ends(labels[PRICE] + 48, &used))
        return;
    if (!same(ART(62), labels[IN_USE], 48) || !same(ART(68), labels[TOTAL] + 24, 24)) {
        if (graphic(62) != 6 || graphic(65) != 5 || graphic(68) != 6)
            return;
        copy(ART(62), labels[IN_USE], 48);
        copy(ART(68), labels[TOTAL] + 24, 24);
        copy(ART(71), labels[TOTAL], 24);
    }
    for (unsigned i = 14; i > 2 && top[i - 1] == 0xc006; i--)
        top[i - 1] = 0xc04e;
    body(top + 14, row + 14, 62, 65, 3);
    body(top + 17, row + 17, 71, 68, 3);
    top[20] = 0xc04e;
    top[21] = 0xc04f;
    row[20] = 0xc008;
}

// Change only the two source rows while the native blitter consumes them.
// Restore the RAM template so a later transfer starts from native IDs.
static void transfer(unsigned index, int h, int w, int animate) {
    Layer *l = (Layer *)0x030009e0 + index;
    unsigned block = ((unsigned)l->second - 0x06000000) >> 11;
    unsigned stride = l->stride;
    Cell *src = l->source2;
    // Both wide headers share a 22-cell source. Restore it before the next blit.
    u16 saved[44];
    unsigned count = 0;
    if ((block == 10 || block == 15 || block == 11 || block == 28) && (unsigned)src >= 0x02000000 &&
        (unsigned)src < 0x0203ff00 && stride >= 5 && stride <= 32 && l->height >= 2) {
        Cell *row = src + stride;
        int inventory = block == 10 && stride == 22 && row[14] == 0xc041 && row[18] == 0xc044;
        unsigned tile = row[1] & 1023;
        if (inventory || ((row[1] == 0xc03e || row[1] == 0xc044) && row[0] == 0xc007)) {
            // 0803AE80 and 0803BAE8 share a layout but load different left
            // labels. The city detail window uses the second slot alone.
            int map_panel = block == 15 && stride == 22 && l->rows == 14;
            int days = map_panel && row[17] == 0xc044 && tile == 62;
            count = inventory || days || stride < 8 ? stride : 8;
            for (unsigned i = 0; i < count; i++) {
                saved[i] = src[i];
                saved[count + i] = row[i];
            }
            if (inventory)
                counts(src, row, item_list(l, index) ? 0 : 0x10000);
            else {
                Bank b = bank(block);
                unsigned id = graphic(tile);
                if (!id) {
                    static const u8 local[] = {3, 4, 5, 15, 18, 22, 28, 29};
                    for (unsigned i = 0; i < sizeof(local); i++)
                        if (same(ART(tile), labels[local[i]] + 24, 24))
                            id = local[i];
                }
                enum Layout kind = layout(l, index);
                if ((map_panel && (id == 3 || id == 18 || id == 22)) ||
                    (kind == STATUS && tile == 62 && (id == 3 || id == 4 || id == 28 || id == 29)) ||
                    (kind == CONTINUE && tile == 62 && id == 3) ||
                    (kind == FILE_ONE && tile == 62 && id == 31) ||
                    (kind == FILE_TWO && tile == 68 && id == 32))
                    b.occupied = BANK_KNOWN | FIXED;
                if (id)
                    title(src, row, stride, id, tile, span(id), block, &b);
                if (days && (id == 3 || id == 18))
                    title(src + 17, row + 17, 5, DAYS, 68, 4, block, &b);
            }
        }
    }
    if (animate)
        ((void (*)(unsigned, int, int))0x0808add5)(index, h, w);
    else
        ((void (*)(unsigned))0x0808ac35)(index);
    for (unsigned i = 0; i < count; i++) {
        src[i] = saved[i];
        src[stride + i] = saved[count + i];
    }
}
void paint(unsigned i) {
    transfer(i, 0, 0, 0);
    // 08038324 assigns layers 2 and 3 on map 15 to funds and date.
    // Starting a save replaces both file windows without a close command.
    // Only clear their own artwork on this transition.
    if (i == 2 || i == 3) {
        Layer *l = (Layer *)0x030009e0 + i;
        if (l->second == MAP(15) && i == 2) {
            if (same(ART(0x316), labels[31], 64)) {
                close_file(FILE_ONE);
                close_file(FILE_TWO);
            }
        } else if (l->second == MAP(10)) {
            enum Layout kind = layout(l, i);
            // These windows own no file graphics. File layers 4 and 5
            // release their own tiles on close, independently of layer 3.
            if (kind == CONTINUE || kind == PASSIVE)
                return;
            Bank b = bank(10);
            release(&b);
            release_ends(0);
        }
    }
}
void animate(unsigned i, int h, int w) { transfer(i, h, w, 1); }
void close_layer(unsigned i) {
    Layer *l = (Layer *)0x030009e0 + i;
    ((void (*)(unsigned))0x0808aaf1)(i);
    if (l->second == MAP(15) && (i == 2 || i == 3))
        return;
    if (l->second == MAP(15) && l->stride == 22 && l->rows == 14) {
        if (i == 4)
            clear_label(78, ENDS);
        return;
    }
    if (l->second == MAP(10) || l->second == MAP(15)) {
        enum Layout kind = layout(l, i);
        if (item_list(l, i)) {
            release_ends(1);
            return;
        }
        if (kind != SHARED) {
            if (kind == FILE_ONE || kind == FILE_TWO)
                close_file(kind);
            else if (kind != PASSIVE)
                clear_label(78, ENDS);
            return;
        }
        // 0808B288 dispatches 14 consecutive layers in ascending order.
        // Adjacent close-only commands cannot allocate between closes.
        if (i < 13 && l->mode[0] == 1 && l[1].mode[0] == 1 && l[1].second == l->second)
            return;
        Bank b = bank(10);
        release(&b);
        release_ends(0);
    }
}
