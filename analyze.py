#!/usr/bin/env python3
"""Group 17 - Topic 4: turn the results into tables and graphs for the report.

  python3 analyze.py                      # summary of results/summary.csv
  python3 analyze.py timeline FILE...     # per-second plot of iperf3 logs

Outputs go to report/ (no sudo needed):
  report/summary_stats.csv   mean, standard deviation and n per scenario/class
  report/summary.md          the same as a table, with predicted vs measured
  report/throughput.png      throughput per class and scenario (+ predictions)
  report/loss.png            packet loss per class and scenario
  report/delay.png           EF ping delay per scenario
  report/timeline.png        (timeline mode) throughput second by second

A measured throughput "matches" the design prediction when it is within
+-15% or +-0.3 Mbps of it, whichever is larger (design document, Sec. 4.4).
"""
import csv
import os
import re
import statistics
import sys

import matplotlib
matplotlib.use('Agg')                      # draw to files, no window needed
import matplotlib.pyplot as plt
import matplotlib.ticker

HERE = os.path.dirname(os.path.abspath(__file__))
SUMMARY = os.path.join(HERE, 'results', 'summary.csv')
OUT = os.path.join(HERE, 'report')

# tag used with run_experiment.py: (label, predicted Mbps, predicted loss %)
# Values from Table 6 of the design document.
PREDICTED = {
    's1_baseline': ('Sc. 2: no QoS',
                    {'ef': 0.8, 'af': 1.5, 'be': 7.7}, {'ef': 62, 'af': 62, 'be': 62}),
    's2_qos':      ('Sc. 3: QoS',
                    {'ef': 2.0, 'af': 4.0, 'be': 4.0}, {'ef': 0, 'af': 0, 'be': 80}),
    's3_ratecap':  ('Sc. 4: q0 capped',
                    {'ef': 1.0, 'af': 4.0, 'be': 5.0}, {'ef': 50, 'af': 0, 'be': 75}),
    's4_remap':    ('Sc. 5: BE in q0',
                    {'ef': 0.55, 'af': 4.0, 'be': 5.45}, {'ef': 73, 'af': 0, 'be': 73}),
}
CLASSES = ['ef', 'af', 'be']
NAMES = {'ef': 'EF (h1, 2 Mbps)', 'af': 'AF21 (h2, 4 Mbps)', 'be': 'BE (h3, 20 Mbps)'}
COLOR = {'ef': '#257de0', 'af': '#f47230', 'be': '#00b894'}   # validated trio
INK, INK2, GRID = '#191919', '#666666', '#e6e6e6'


def style(ax, title, ylabel):
    ax.set_title(title, loc='left', fontsize=12, color=INK, pad=12)
    ax.set_ylabel(ylabel, color=INK2)
    ax.tick_params(colors=INK2, length=0)
    ax.grid(axis='y', color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ('top', 'right', 'left'):
        ax.spines[side].set_visible(False)
    ax.spines['bottom'].set_color('#bbbbbb')


def mean_sd(values):
    values = [v for v in values if v is not None]
    if not values:
        return None, None, 0
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return statistics.mean(values), sd, len(values)


def num(text):
    return None if text in ('', '-') else float(text)


def load():
    """{tag: {'queues':..., 'ef': {'mbps':[...], 'loss':[...], ...}, 'ping':[...]}}"""
    data = {}
    with open(SUMMARY) as f:
        for row in csv.DictReader(f):
            if row['tag'].startswith('trial'):
                continue
            d = data.setdefault(row['tag'], {'queues': row['queues'], 'ping': {}})
            c = d.setdefault(row['class'], {'mbps': [], 'loss': [], 'jitter': []})
            c['mbps'].append(num(row['throughput_mbps']))
            c['loss'].append(num(row['loss_pct']))
            c['jitter'].append(num(row['jitter_ms']))
            d['ping'][row['run']] = num(row['ping_avg_ms'])   # once per run
    order = [t for t in PREDICTED if t in data] + \
            sorted(t for t in data if t not in PREDICTED)
    return [(t, data[t]) for t in order]


def summary():
    if not os.path.exists(SUMMARY):
        sys.exit('No %s yet - run run_experiment.py first.' % SUMMARY)
    rows = load()
    os.makedirs(OUT, exist_ok=True)
    stats, md = [], []
    md.append('| Scenario | Class | Throughput (Mbps) | Predicted | Match | '
              'Loss (%) | Pred. loss | Jitter (ms) | EF ping (ms) | Runs |')
    md.append('|' + ' --- |' * 10)
    for tag, d in rows:
        label, pmbps, ploss = PREDICTED.get(tag, (tag, {}, {}))
        ping_m, ping_sd, _ = mean_sd(list(d['ping'].values()))
        for c in CLASSES:
            if c not in d:
                continue
            m, sd, n = mean_sd(d[c]['mbps'])
            lm, lsd, _ = mean_sd(d[c]['loss'])
            jm, _, _ = mean_sd(d[c]['jitter'])
            pred = pmbps.get(c)
            match = ''
            if pred is not None:
                match = 'yes' if abs(m - pred) <= max(0.15 * pred, 0.3) else 'NO'
            stats.append([tag, label, c, n, m, sd, pred, match, lm, lsd, jm,
                          ping_m if c == 'ef' else None])
            md.append('| %s | %s | %.2f ± %.2f | %s | %s | %.1f ± %.1f | %s | %s | %s | %d |' % (
                label, c.upper(), m, sd, '-' if pred is None else '%.2f' % pred,
                match or '-', lm, lsd, ploss.get(c, '-'),
                '-' if jm is None else '%.3f' % jm,
                ('%.2f ± %.2f' % (ping_m, ping_sd)) if (c == 'ef' and ping_m is not None) else '',
                n))

    with open(os.path.join(OUT, 'summary_stats.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['tag', 'scenario', 'class', 'runs', 'mbps_mean', 'mbps_sd',
                    'mbps_predicted', 'match', 'loss_mean', 'loss_sd',
                    'jitter_mean_ms', 'ef_ping_mean_ms'])
        w.writerows(stats)
    with open(os.path.join(OUT, 'summary.md'), 'w') as f:
        f.write('\n'.join(md) + '\n')
    print('\n'.join(md))

    labels = [PREDICTED.get(t, (t,))[0] for t, _ in rows]
    bars(rows, labels, 'mbps', 'Throughput per class (mean ± SD of runs)',
         'Received throughput (Mbps)', 'throughput.png', predicted=True)
    bars(rows, labels, 'loss', 'Packet loss per class (mean ± SD of runs)',
         'Packet loss (%)', 'loss.png')
    delay(rows, labels)
    print('\nSaved: report/summary_stats.csv, report/summary.md, '
          'report/throughput.png, report/loss.png, report/delay.png')


def bars(rows, labels, key, title, ylabel, filename, predicted=False):
    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=150)
    width = 0.26
    for i, c in enumerate(CLASSES):
        xs, means, sds = [], [], []
        for j, (tag, d) in enumerate(rows):
            if c in d:
                m, sd, _ = mean_sd(d[c][key])
                xs.append(j + (i - 1) * width)
                means.append(m)
                sds.append(sd)
        ax.bar(xs, means, width, yerr=sds, color=COLOR[c], label=NAMES[c],
               edgecolor='white', linewidth=2,
               error_kw={'ecolor': INK2, 'elinewidth': 1, 'capsize': 3})
        tops = list(zip(xs, means, sds))
        for j, (x, m, sd) in enumerate(tops):
            top = m + sd                    # label above the error bar ...
            tag = [t for t, d in rows if c in d][j]
            if predicted and tag in PREDICTED:
                top = max(top, PREDICTED[tag][1][c])   # ... and the prediction
            ax.annotate('%.1f' % m, (x, top), xytext=(0, 5),
                        textcoords='offset points', ha='center',
                        fontsize=8, color=INK)
        if predicted:
            px = [j + (i - 1) * width for j, (t, d) in enumerate(rows)
                  if t in PREDICTED and c in d]
            py = [PREDICTED[t][1][c] for t, d in rows if t in PREDICTED and c in d]
            ax.scatter(px, py, marker='_', s=420, linewidths=2.2, color=INK,
                       zorder=5, label='Predicted (design doc)' if i == 0 else None)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels(labels, color=INK)
    style(ax, title, ylabel)
    ax.legend(frameon=False, fontsize=9, ncol=4, loc='upper center',
              bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, filename))
    plt.close(fig)


def delay(rows, labels):
    vals = [mean_sd(list(d['ping'].values()))[0] for _, d in rows]
    keep = [(l, v) for l, v in zip(labels, vals) if v]
    if not keep:
        return
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=150)
    ax.bar([k[0] for k in keep], [k[1] for k in keep], 0.5, color=COLOR['ef'],
           edgecolor='white', linewidth=2)
    for i, (_, v) in enumerate(keep):
        ax.annotate('%.2f ms' % v if v < 10 else '%.0f ms' % v, (i, v),
                    xytext=(0, 4), textcoords='offset points', ha='center',
                    fontsize=9, color=INK)
    ax.set_yscale('log')
    ax.set_ylim(0.1, max(k[1] for k in keep) * 4)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: ('%g' % v)))
    style(ax, 'EF ping delay (mean of runs, log scale)', 'Round-trip time (ms)')
    ax.tick_params(axis='x', colors=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, 'delay.png'))
    plt.close(fig)


LINE = re.compile(r'\[\s*\d+\]\s+([\d.]+)-([\d.]+)\s+sec\s+[\d.]+\s+\w*Bytes\s+'
                  r'([\d.]+)\s+([KMG]?)bits/sec')
UNIT = {'': 1e-6, 'K': 1e-3, 'M': 1.0, 'G': 1e3}


def timeline(files):
    os.makedirs(OUT, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=150)
    palette = ['#257de0', '#00b894', '#f47230']
    for i, path in enumerate(files):
        xs, ys = [], []
        for m in LINE.finditer(open(path).read()):
            start, end = float(m.group(1)), float(m.group(2))
            if 0.9 <= end - start <= 1.1:              # skip summary/tail lines
                xs.append(end)
                ys.append(float(m.group(3)) * UNIT[m.group(4)])
        name = os.path.splitext(os.path.basename(path))[0].upper()
        ax.plot(xs, ys, color=palette[i % 3], linewidth=2, label=name)
        if xs:
            ax.annotate(name, (xs[-1], ys[-1]), xytext=(6, 0),
                        textcoords='offset points', va='center',
                        fontsize=9, color=INK)
    style(ax, 'Throughput second by second', 'Received throughput (Mbps)')
    ax.set_xlabel('Time (s)', color=INK2)
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, 'timeline.png'))
    plt.close(fig)
    print('Saved: report/timeline.png')


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'timeline':
        timeline(sys.argv[2:])
    else:
        summary()
