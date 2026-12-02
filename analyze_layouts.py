"""
Анализ клавиатурных раскладок: нажатия, пальцы, штрафы.

Раскладки: ЙЦУКЕН, Скоропись, Диктор, Русфонетика, Зубачев, Ант, Вызов.

Запуск:
    python analyze_layouts.py                      # встроенный пример текста
    python analyze_layouts.py text.txt             # свой текст (UTF-8 или cp1251)
    python analyze_layouts.py text.txt --no-show   # только сохранить картинки
    python analyze_layouts.py text.txt --weighted  # штраф = вес клавиши 0..4

Правила подсчёта:
  * пробелы и переводы строк не учитываются;
  * заглавная буква / «верхний» символ = Shift противоположной руки + клавиша
    (если в раскладке нет нужного Shift, берётся имеющийся); оба нажатия считаются;
  * штраф по умолчанию единичный: нажатие клавиши с весом > 0 даёт 1, с весом 0 — 0;
    с флагом --weighted штраф равен весу клавиши (0..4, таблица KEY_PRICE);
  * символ, которого нет в раскладке, пропускается и показывается в отчёте;
  * если символ есть на нескольких клавишах, берётся вариант с меньшим числом
    нажатий, затем с меньшим штрафом.

Картинки: fingers_comparison.png, penalty_results.png
"""

import argparse
from collections import Counter, defaultdict

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

# ============================================================================
# ДАННЫЕ
# ============================================================================

LAYOUT_ORDER = ['ЙЦУКЕН', 'Скоропись', 'Диктор', 'Русфонетика', 'Зубачев', 'Ант', 'Вызов']

LAYOUT_COLORS = {
    'ЙЦУКЕН':      '#e53935',   # красный
    'Скоропись':   '#fdd835',   # жёлтый
    'Диктор':      '#43a047',   # зелёный
    'Русфонетика': '#4fc3f7',   # голубой
    'Зубачев':     '#1e40af',   # синий
    'Ант':         '#8e24aa',   # фиолетовый
    'Вызов':       '#111111',   # чёрный
}

# Физические клавиши: (ряд, колонка, палец, <клавиша в каждой раскладке по LAYOUT_ORDER>)
# Клавиша = 'бС' (без Shift, с Shift) | 'ShiftL' / 'ShiftR' | None (клавиши нет).
# Палец: f5..f2 — мизинец..указательный, l/r — левая/правая рука.
#                     ЙЦУКЕН    Скоропись Диктор    Русфонетика Зубачев   Ант       Вызов
KEYS = [
    (0,  0, 'f5l', 'ёЁ'    , '**'    , 'ёЁ'    , 'юЮ'    , 'ёЁ'    , '\\_'   , '₽ю'    ),
    (0,  1, 'f4l', '1!'    , '··'    , '1Ъ'    , '1!'    , '1!'    , '!9'    , '%ё'    ),
    (0,  2, 'f3l', '2"'    , 'ёЁ'    , '2Ь'    , '2@'    , '2"'    , '?7'    , '7['    ),
    (0,  3, 'f2l', '3№'    , 'ъЪ'    , '3№'    , '3ё'    , '3№'    , "'5"    , '5{'    ),
    (0,  4, 'f2l', '4;'    , '??'    , '4%'    , '4Ё'    , '4;'    , '"3'    , '3}'    ),
    (0,  5, 'f2l', '5%'    , '!!'    , '5:'    , '5ъ'    , '5%'    , '=1'    , '1('    ),
    (0,  6, 'f2r', '6:'    , '  '    , '6;'    , '6Ъ'    , '6:'    , '+0'    , '9='    ),
    (0,  7, 'f2r', '7?'    , '--'    , '7-'    , '7&'    , '7?'    , '-2'    , '0*'    ),
    (0,  8, 'f3r', '8*'    , "''"    , '8"'    , '8*'    , '8*'    , '*4'    , '2)'    ),
    (0,  9, 'f4r', '9('    , '(('    , '9('    , '9('    , '9('    , '/6'    , '4+'    ),
    (0, 10, 'f5r', '0)'    , '))'    , '0)'    , '0)'    , '0)'    , '%8'    , '6]'    ),
    (0, 11, 'f5r', '-_'    , '——'    , '*_'    , '-_'    , '-_'    , '(«'    , '8!'    ),
    (0, 12, 'f5r', '=+'    , '««'    , '=+'    , 'чЧ'    , '=+'    , ')»'    , 'щ№'    ),
    (0, 13, 'f5r', None    , '»»'    , None    , None    , None    , None    , None    ),
    (1,  1, 'f5l', 'йЙ'    , 'цЦ'    , 'цЦ'    , 'яЯ'    , 'фФ'    , 'гГ'    , 'бБ'    ),
    (1,  2, 'f4l', 'цЦ'    , 'ьЬ'    , 'ьЪ'    , 'вВ'    , 'ыЫ'    , 'пП'    , 'ыЫ'    ),
    (1,  3, 'f3l', 'уУ'    , 'яЯ'    , 'яЯ'    , 'еЕ'    , 'аА'    , 'рР'    , 'оО'    ),
    (1,  4, 'f2l', 'кК'    , ',,'    , ',?'    , 'рР'    , 'яЯ'    , 'дД'    , 'уУ'    ),
    (1,  5, 'f2l', 'еЕ'    , '..'    , '.!'    , 'тТ'    , ',ь'    , 'мМ'    , 'ьЬ'    ),
    (1,  6, 'f2r', 'нН'    , 'зЗ'    , 'зЗ'    , 'ыЫ'    , 'йЙ'    , 'ыЫ'    , 'еЕ'    ),
    (1,  7, 'f2r', 'гГ'    , 'вВ'    , 'вВ'    , 'уУ'    , 'мМ'    , 'иИ'    , 'лЛ'    ),
    (1,  8, 'f3r', 'шШ'    , 'кК'    , 'кК'    , 'иИ'    , 'рР'    , 'яЯ'    , 'дД'    ),
    (1,  9, 'f4r', 'щЩ'    , 'дД'    , 'дД'    , 'оО'    , 'пП'    , 'уУ'    , 'яЯ'    ),
    (1, 10, 'f5r', 'зЗ'    , 'чЧ'    , 'чЧ'    , 'пП'    , 'хХ'    , 'хХ'    , 'гГ'    ),
    (1, 11, 'f5r', 'хХ'    , 'шШ'    , 'шШ'    , 'шШ'    , 'цЦ'    , 'цЦ'    , 'жЖ'    ),
    (1, 12, 'f5r', 'ъЪ'    , 'щЩ'    , 'щЩ'    , 'щЩ'    , 'щЩ'    , 'жЖ'    , 'цЦ'    ),
    (1, 13, 'f5r', None    , '""'    , None    , 'эЭ'    , '\\/'   , 'чЧ'    , 'ъЪ'    ),
    (2,  1, 'f5l', 'фФ'    , 'уУ'    , 'уУ'    , 'аА'    , 'гГ'    , 'вВ'    , 'чЧ'    ),
    (2,  2, 'f4l', 'ыЫ'    , 'иИ'    , 'иИ'    , 'сС'    , 'иИ'    , 'нН'    , 'иИ'    ),
    (2,  3, 'f3l', 'вВ'    , 'еЕ'    , 'еЕ'    , 'дД'    , 'еЕ'    , 'сС'    , 'эЭ'    ),
    (2,  4, 'f2l', 'аА'    , 'оО'    , 'оО'    , 'фФ'    , 'оО'    , 'тТ'    , 'аА'    ),
    (2,  5, 'f2l', 'пП'    , 'аА'    , 'аА'    , 'гГ'    , 'уУ'    , 'лЛ'    , ',;'    ),
    (2,  6, 'f2r', 'рР'    , 'лЛ'    , 'лЛ'    , 'хХ'    , 'лЛ'    , 'ьЬ'    , '.:'    ),
    (2,  7, 'f2r', 'оО'    , 'нН'    , 'нН'    , 'йЙ'    , 'тТ'    , 'оО'    , 'нН'    ),
    (2,  8, 'f3r', 'лЛ'    , 'тТ'    , 'тТ'    , 'кК'    , 'сС'    , 'еЕ'    , 'тТ'    ),
    (2,  9, 'f4r', 'дД'    , 'сС'    , 'сС'    , 'лЛ'    , 'нН'    , 'аА'    , 'сС'    ),
    (2, 10, 'f5r', 'жЖ'    , 'рР'    , 'рР'    , ';:'    , 'зЗ'    , 'кК'    , 'вВ'    ),
    (2, 11, 'f5r', 'эЭ'    , 'йЙ'    , 'йЙ'    , '\'"'   , 'жЖ'    , 'зЗ'    , 'зЗ'    ),
    (3,  0, 'f5l', 'ShiftL', 'ShiftL', 'ShiftL', 'ShiftL', 'ShiftL', 'ShiftL', 'ShiftL'),
    (3,  1, 'f5l', 'яЯ'    , 'фФ'    , 'фФ'    , 'зЗ'    , 'шШ'    , 'щЩ'    , 'шШ'    ),
    (3,  2, 'f4l', 'чЧ'    , 'эЭ'    , 'эЭ'    , 'ьЬ'    , 'ьЬ'    , 'йЙ'    , 'хХ'    ),
    (3,  3, 'f3l', 'сС'    , 'хХ'    , 'хХ'    , 'цЦ'    , 'юЮ'    , 'шШ'    , 'йЙ'    ),
    (3,  4, 'f2l', 'мМ'    , 'ыЫ'    , 'ыЫ'    , 'жЖ'    , '.ь'    , 'бБ'    , 'кК'    ),
    (3,  5, 'f2l', 'иИ'    , 'юЮ'    , 'юЮ'    , 'бБ'    , 'эЭ'    , ',;'    , '-_'    ),
    (3,  6, 'f2r', 'тТ'    , 'бБ'    , 'бБ'    , 'нН'    , 'бБ'    , '.:'    , '/?'    ),
    (3,  7, 'f2r', 'ьЬ'    , 'мМ'    , 'мМ'    , 'мМ'    , 'дД'    , ';;'    , 'рР'    ),
    (3,  8, 'f3r', 'бБ'    , 'пП'    , 'пП'    , ',<'    , 'вВ'    , 'юЮ'    , 'мМ'    ),
    (3,  9, 'f4r', 'юЮ'    , 'гГ'    , 'гГ'    , '.>'    , 'кК'    , 'эЭ'    , 'фФ'    ),
    (3, 10, 'f5r', '.,'    , 'жЖ'    , 'жЖ'    , '/?'    , 'чЧ'    , 'ёЁ'    , 'пП'    ),
    (3, 11, 'f5r', 'ShiftR', 'ShiftR', 'ShiftR', 'ShiftR', 'ShiftR', 'фФ'    , 'ShiftR'),
]

# Вес (штраф) клавиши по сканкоду: 0 — домашняя позиция, 4 — самые дальние клавиши.
KEY_PRICE = {
    0: {30, 31, 32, 33, 36, 37, 38, 39, 57},
    1: {16, 17, 18, 19, 22, 23, 24, 25, 34, 35, 40, 44, 45, 46, 47, 50,
        51, 52, 53},
    2: {2, 3, 4, 5, 8, 9, 10, 11, 20, 21, 26, 42, 48, 49, 54},
    3: {6, 7, 12, 27, 41},
    4: {13, 14, 43},        # 14 (Backspace-позиция, нужна «Скорописи») добавлена как 4
}
PRICE_OF_SCANCODE = {code: w for w, codes in KEY_PRICE.items() for code in codes}

FINGER_ORDER = ['f5l', 'f4l', 'f3l', 'f2l', 'f2r', 'f3r', 'f4r', 'f5r']
FINGER_TITLES = {'f5l': 'лев.\nмизинец', 'f4l': 'лев.\nбезымян.', 'f3l': 'лев.\nсредний',
                 'f2l': 'лев.\nуказат.', 'f2r': 'прав.\nуказат.', 'f3r': 'прав.\nсредний',
                 'f4r': 'прав.\nбезымян.', 'f5r': 'прав.\nмизинец'}
FINGER_NAMES = {'5': 'мизинец', '4': 'безымянный', '3': 'средний', '2': 'указательный'}
HAND_NAMES = {'l': 'левая', 'r': 'правая'}
SHIFT_LABELS = {'ShiftL': 'Shift←', 'ShiftR': 'Shift→'}

WEIGHTED = False     # переключается флагом --weighted

SAMPLE_TEXT = """
Москва — столица России, крупнейший город страны. Здесь живёт более двенадцати
миллионов человек. «Мы с тобой одной крови», — сказал Маугли. Что это? Где мы?
Как же так! Ответ: 42 (сорок два); цена — 15,5 рубля. Съешь же ещё этих мягких
французских булок, да выпей чаю. Широкая электрификация южных губерний даст
мощный толчок подъёму сельского хозяйства. Объём текста должен быть достаточным,
чтобы статистика нажатий выглядела правдоподобно и показательно.
"""

FINGER_OF = {(row, col): finger for row, col, finger, *_ in KEYS}


# ============================================================================
# РАСКЛАДКИ И ШТРАФЫ
# ============================================================================

def scancode(pos):
    """Сканкод физической клавиши (ряд, колонка) — для таблицы весов KEY_PRICE."""
    row, col = pos
    if row == 0:
        return 41 if col == 0 else col + 1
    if row == 1:
        return 43 if col == 13 else 15 + col
    if row == 2:
        return 29 + col
    return 42 if col == 0 else 54 if col == 11 else 43 + col      # ряд 3


def penalty_of(pos):
    """Штраф за одно нажатие клавиши: 1 (по умолчанию) или вес из KEY_PRICE."""
    weight = PRICE_OF_SCANCODE.get(scancode(pos), 0)
    return weight if WEIGHTED else int(weight > 0)


def build_layout(index):
    """
    Раскладка с номером index -> (план набора, подписи клавиш, заметки).
    План: {символ: (клавиша_1, клавиша_2)} — последовательность нажатий,
    клавиша = (ряд, колонка); при Shift первой идёт клавиша Shift.
    """
    shift_keys, letters, labels = {}, [], {}
    for row, col, finger, *cells in KEYS:
        cell, pos = cells[index], (row, col)
        if cell is None:
            continue
        if cell in SHIFT_LABELS:
            shift_keys[cell[-1]] = pos
            labels[pos] = SHIFT_LABELS[cell]
            continue
        base, shifted = cell
        labels[pos] = base if base.strip() else shifted
        letters.append((pos, finger, base, shifted))

    options = defaultdict(list)                   # символ -> варианты набора
    for pos, finger, base, shifted in letters:
        if base.strip():
            options[base].append((pos,))
        if shifted != base and shifted.strip():
            wanted = 'R' if finger.endswith('l') else 'L'      # Shift противоположной руки
            shift = shift_keys.get(wanted) or shift_keys.get('L' if wanted == 'R' else 'R')
            if shift:
                options[shifted].append((shift, pos))

    plan, notes = {}, []
    for char, variants in options.items():
        plan[char] = min(variants, key=lambda v: (len(v), sum(penalty_of(p) for p in v)))
        if len(variants) > 1:
            notes.append(f'«{char}» есть на {len(variants)} клавишах — выбран самый дешёвый вариант')
    return plan, labels, notes


def count_presses(text, plan):
    """(нажатия по клавишам, не найденные символы, число набранных символов)"""
    presses, missing, typed = Counter(), Counter(), 0
    for char in text:
        if char.isspace():                         # пробелы не учитываем
            continue
        keys = plan.get(char)
        if keys is None:
            missing[char] += 1
            continue
        typed += 1
        presses.update(keys)
    return presses, missing, typed


def read_text(path):
    raw = open(path, 'rb').read()
    for encoding in ('utf-8-sig', 'cp1251'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def describe_key(pos):
    finger = FINGER_OF[pos]
    return HAND_NAMES[finger[-1]], FINGER_NAMES[finger[1]]


def is_shift(label):
    return label.startswith('Shift')


def key_order(labels):
    """Порядок клавиш на графике: по рядам и колонкам, Shift — в конце."""
    return lambda pos: (is_shift(labels[pos]), pos)


# ============================================================================
# ТАБЛИЦЫ
# ============================================================================

def fmt_int(n):
    return f'{n:,}'.replace(',', ' ')


def print_penalty_table(name, presses, labels, missing, typed):
    total = sum(presses.values())
    total_penalty = sum(penalty_of(p) * n for p, n in presses.items())
    penalized = {p: n for p, n in presses.items() if penalty_of(p) > 0}

    print('=' * 84)
    print(f' {name}')
    print('=' * 84)
    print(f' Символов набрано (без пробелов): {fmt_int(typed)}')
    print(f' Нажатий клавиш всего (с Shift): {fmt_int(total)}')
    if missing:
        shown = ' '.join(f'{ch}×{n}' for ch, n in missing.most_common(12))
        print(f' Нет в раскладке (пропущено): {fmt_int(sum(missing.values()))} шт.: {shown}')
    if not penalized:
        print(' Штрафов нет.\n')
        return total_penalty, total

    print(f' Штрафы ЕСТЬ: {fmt_int(sum(penalized.values()))} нажатий со штрафом '
          f'({sum(penalized.values()) / total:.1%} от всех)\n')
    header = (f' {"Клавиша":<9}{"Поз.":>5}  {"Рука":<8}{"Палец":<14}'
              f'{"Штраф":>6}{"Нажатий":>10}{"Σ штраф":>10}')
    print(header)
    print(' ' + '-' * (len(header) - 1))
    rows = sorted(penalized.items(),
                  key=lambda kv: (-penalty_of(kv[0]) * kv[1], key_order(labels)(kv[0])))
    for pos, n in rows:
        hand, finger = describe_key(pos)
        print(f' {labels[pos]:<9}{pos[0]}.{pos[1]:<3}  {hand:<8}{finger:<14}'
              f'{penalty_of(pos):>6}{fmt_int(n):>10}{fmt_int(penalty_of(pos) * n):>10}')
    print(' ' + '-' * (len(header) - 1))
    print(f' {"ИТОГО":<9}{"":>5}  {"":<8}{"":<14}{"":>6}'
          f'{fmt_int(sum(penalized.values())):>10}{fmt_int(total_penalty):>10}')
    print(f' Штраф на 100 нажатий: {100 * total_penalty / total:.1f}\n')
    return total_penalty, total


def print_summary(results):
    print('=' * 84)
    print(' СВОДКА (по штрафу на 100 нажатий, меньше — лучше)')
    print('=' * 84)
    print(f' {"Раскладка":<13}{"Штраф/100":>10}{"Штраф":>12}{"Нажатий":>12}{"Пропущено":>12}')
    for name, r in sorted(results.items(), key=lambda kv: kv[1]['penalty'] / kv[1]['total']):
        print(f' {name:<13}{100 * r["penalty"] / r["total"]:>10.1f}{fmt_int(r["penalty"]):>12}'
              f'{fmt_int(r["total"]):>12}{fmt_int(r["missing"]):>12}')
    print(' «Пропущено» — символы текста, которых нет в раскладке; у раскладок с большим\n'
          ' числом пропусков сравнение по штрафу менее честное.')


# ============================================================================
# ГРАФИКИ
# ============================================================================

def style_axes(ax):
    ax.grid(axis='y', alpha=0.3)
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt_int(int(v))))


def plot_fingers(results, path):
    """Доля нажатий на каждый палец; цвет — раскладка."""
    fig, ax = plt.subplots(figsize=(17, 7))
    width = 0.84 / len(LAYOUT_ORDER)
    for i, name in enumerate(LAYOUT_ORDER):
        by_finger = Counter()
        for pos, n in results[name]['presses'].items():
            by_finger[FINGER_OF[pos]] += n
        shares = [100 * by_finger[f] / results[name]['total'] for f in FINGER_ORDER]
        xs = [x + (i - (len(LAYOUT_ORDER) - 1) / 2) * width for x in range(len(FINGER_ORDER))]
        bars = ax.bar(xs, shares, width, label=name, color=LAYOUT_COLORS[name],
                      edgecolor='#333', linewidth=0.5)
        ax.bar_label(bars, fmt='%.0f', fontsize=7, padding=2)
    ax.set_xticks(range(len(FINGER_ORDER)))
    ax.set_xticklabels([FINGER_TITLES[f] for f in FINGER_ORDER], fontsize=11)
    ax.set_ylabel('Доля нажатий, %')
    ax.set_title('Нагрузка на пальцы по раскладкам (пробелы не учитываются)',
                 fontsize=15, fontweight='bold')
    ax.set_ylim(0, ax.get_ylim()[1] * 1.12)
    ax.legend(frameon=False, ncol=len(LAYOUT_ORDER), loc='upper center', fontsize=11)
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    return fig


def plot_penalties(results, path):
    """Итоги штрафов: суммарный и на 100 нажатий."""
    names = sorted(results, key=lambda n: results[n]['penalty'] / results[n]['total'])
    colors = [LAYOUT_COLORS[n] for n in names]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(17, 6))
    bars = ax1.bar(names, [results[n]['penalty'] for n in names], color=colors, edgecolor='#333')
    ax1.bar_label(bars, labels=[fmt_int(results[n]['penalty']) for n in names],
                  fontsize=10, padding=3)
    ax1.set_ylabel('Суммарный штраф')
    ax1.set_title('Суммарный штраф', fontsize=13, fontweight='bold')
    per100 = [100 * results[n]['penalty'] / results[n]['total'] for n in names]
    bars = ax2.bar(names, per100, color=colors, edgecolor='#333')
    ax2.bar_label(bars, fmt='%.1f', fontsize=10, padding=3)
    ax2.set_ylabel('Штраф на 100 нажатий')
    ax2.set_title('Штраф на 100 нажатий (меньше — лучше)', fontsize=13, fontweight='bold')
    for ax in (ax1, ax2):
        style_axes(ax)
        ax.tick_params(axis='x', labelsize=11)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.08)
    mode = 'вес клавиши 0–4' if WEIGHTED else '1 за нажатие штрафной клавиши'
    fig.suptitle(f'Результат штрафов ({mode})', fontsize=15, fontweight='bold')
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=140)
    return fig


# ============================================================================
# ЗАПУСК
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('file', nargs='?', help='текстовый файл; по умолчанию — пример')
    parser.add_argument('--no-show', action='store_true', help='не открывать окна с графиками')
    parser.add_argument('--weighted', action='store_true',
                        help='штраф = вес клавиши (0..4) вместо 1')
    args = parser.parse_args()

    global WEIGHTED
    WEIGHTED = args.weighted
    text = read_text(args.file) if args.file else SAMPLE_TEXT

    results = {}
    for index, name in enumerate(LAYOUT_ORDER):
        plan, labels, notes = build_layout(index)
        presses, missing, typed = count_presses(text, plan)
        penalty, total = print_penalty_table(name, presses, labels, missing, typed)
        for note in notes:
            print(f' Примечание ({name}): {note}')
        if notes:
            print()
        results[name] = {'presses': presses, 'labels': labels, 'penalty': penalty,
                         'total': total, 'missing': sum(missing.values())}

    print_summary(results)
    plot_fingers(results, 'fingers_comparison.png')
    plot_penalties(results, 'penalty_results.png')
    print('\nКартинки сохранены: fingers_comparison.png, penalty_results.png')
    if not args.no_show:
        plt.show()


if __name__ == '__main__':
    main()
