"""Check the quest parser against a saved copy of Discord's Quests page.

The fixture is the accessibility tree of the quest list only, captured from
the real client. Play quests and Launch Quest activities must be found, video
quests skipped, and "X on Roblox" must map to Roblox.
"""

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dqc.catalog import get_catalog                                     # noqa: E402
from dqc.discordui import (                                               # noqa: E402
    ACTIVITY,
    CLIENT_ELECTRON,
    CLIENT_PHOENIX,
    PLAY,
    DetectedQuest,
    Node,
    _infer_year,
    client_kind,
    match_quests,
    parse_eligible_games,
    parse_quests,
)

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'quest_home.json'

root = Node.from_dict(json.loads(FIXTURE.read_text(encoding='utf-8')))
scan = parse_quests(root, today=dt.date(2026, 11, 19))

# (kind, game or title) -> (reward, orbs, ends)
expected = {
    (PLAY, 'Delta Force'): ('840 Orbs', 840, dt.date(2026, 11, 19)),
    (PLAY, 'Call of Duty: Modern Warfare 4'): ('Weapons Blueprint', None, dt.date(2026, 11, 20)),
    (ACTIVITY, "Audible's Exoplanet"): ('840 Orbs', 840, dt.date(2026, 11, 21)),
    (PLAY, 'Where Winds Meet'): ('840 Orbs', 840, dt.date(2026, 11, 22)),
    (PLAY, 'Arknights: Endfield'): ('840 Orbs', 840, dt.date(2026, 11, 24)),
    (PLAY, 'Illegal Soccer on Roblox'): ('840 Orbs', 840, dt.date(2026, 11, 25)),
    (ACTIVITY, 'Blade Runner 2099'): ('840 Orbs', 840, dt.date(2026, 11, 27)),
    (PLAY, 'Honkai: Star Rail'): ('V4.7 Quest Bundle', None, dt.date(2026, 12, 1)),
}

failures = []
if client_kind(root) != CLIENT_ELECTRON or scan.client != CLIENT_ELECTRON:
    failures.append(f'Electron fixture client mismatch: kind={client_kind(root)}, scan={scan.client}')
got = {(q.kind, q.game or q.title): (q.reward, q.orbs, q.ends) for q in scan.quests}
if not scan.ok:
    failures.append(f'scan not ok: {scan.reason}')
if got != expected:
    failures.append(f'mismatch:\n  got      {got}\n  expected {expected}')

# The fixture was captured before any quest was accepted.
by_game = {q.game: q for q in scan.quests if q.kind == PLAY}
if by_game['Delta Force'].accepted or by_game['Delta Force'].heading != 'NEW SEASON AURORA QUEST':
    failures.append('Delta Force should be unaccepted with its card heading kept')

# Matching against the real catalogue.
catalog = get_catalog()
entries, other = match_quests(scan.quests, catalog.exact)
runnable = {e['name'].lower(): e['title'] for e in entries}
if runnable.get('roblox') != 'Illegal Soccer on Roblox':
    failures.append(f'Illegal Soccer should run Roblox: {runnable}')
if len(entries) != 6:
    failures.append(f'expected 6 runnable quests, got {sorted(runnable)}')
if sorted(o['title'] for o in other) != ["Audible's Exoplanet", 'Blade Runner 2099']:
    failures.append(f'other quests: {[o["title"] for o in other]}')

# Progress comes from the ring on a started quest: "Quest progress: 52%".
started = Node.from_dict(json.loads(FIXTURE.read_text(encoding='utf-8')))
tile = next(n for n in started.walk() if n.name == 'NEW SEASON AURORA QUEST' and 'questTile_' in n.cls)
tile.children.append(Node('Quest progress: 52%', 'outer_x', 'ProgressBar'))
if next(q for q in parse_quests(started).quests if q.game == 'Delta Force').progress != 52:
    failures.append('progress ring not read')
if by_game['Delta Force'].progress is not None:
    failures.append('a quest that has not started should have no progress')

# An accepted card has a platform dropdown named after the current choice.
# Anything but Desktop means running the game on this PC will not count.
tile.children.append(Node('Xbox', 'container_x platformSelectorSecondary_x', 'Button'))
on_xbox = next(q for q in parse_quests(started).quests if q.game == 'Delta Force')
if on_xbox.platform != 'Xbox':
    failures.append(f'platform dropdown not read: {on_xbox.platform}')
entries_xbox, _ = match_quests([on_xbox], catalog.exact)
if entries_xbox[0].get('platform') != 'Xbox':
    failures.append('platform not passed on for saving')
if by_game['Delta Force'].platform is not None:
    failures.append('a card without a dropdown should have no platform')

# A page with no tiles must fail safe with a reason.
empty = parse_quests(Node('Quests - Discord', '', 'Window'))
if empty.ok or not empty.reason:
    failures.append('empty page should report a reason')

if _infer_year(1, 3, dt.date(2026, 12, 30)) != dt.date(2027, 1, 3):
    failures.append('Ends 1/3 seen on 12/30 should be next year')


# Phoenix client (GPUI / AccessKit)

def _phoenix_tile(heading: str, *children: Node) -> Node:
    return Node(heading, '', 'Group', children=list(children), role='article')


def _build_phoenix_tree(claimed_selected: bool = False) -> Node:
    return Node(
        'Quests - Discord', 'Zed::Window', 'Window',
        framework='AccessKit',
        children=[
            Node('All Quests', '', 'TabItem', role='tab', selected=not claimed_selected),
            Node('Claimed Quests', '', 'TabItem', role='tab', selected=claimed_selected),
            Node('Orbs balance: 980 orbs', '', 'Button', aria_props='haspopup=dialog'),
            # Accepted play quest with progress ring
            _phoenix_tile(
                'ESCAPE THE BACKROOMS QUEST',
                Node('Ends 12/30', '', 'Text'),
                Node('Quest progress: 18%', '', 'ProgressBar', role='progressbar'),
                Node('Claim', '', 'Text'),
                Node('840 Orbs', '', 'Text'),
                Node(
                    'Play Escape the Backrooms for 15 minutes and win 840 Orbs.',
                    '', 'Text',
                    children=[Node('Escape the Backrooms', '', 'Hyperlink')],
                ),
                Node('Quest Accepted', '', 'Button'),
            ),
            # Play quest on Roblox
            _phoenix_tile(
                'BUILD A BAKERY QUEST',
                Node('Ends 12/27', '', 'Text'),
                Node('Progress', '', 'Text'),
                Node('Quest progress: 0%', '', 'ProgressBar', role='progressbar'),
                Node('Claim', '', 'Text'),
                Node('840 Orbs', '', 'Text'),
                Node(
                    'Play Build a Bakery on Roblox for 15 minutes with your Discord client open and win 840 Orbs.',
                    '', 'Text',
                    children=[Node('Build a Bakery on Roblox', '', 'Hyperlink')],
                ),
                Node('Play Now', '', 'Button'),
            ),
            # Unaccepted play quest on Xbox
            _phoenix_tile(
                'EXODUS DEMO QUEST',
                Node('Ends 12/31', '', 'Text'),
                Node('Claim', '', 'Text'),
                Node('840 Orbs', '', 'Text'),
                Node(
                    'Play EXODUS for 15 minutes and win 840 Orbs.',
                    '', 'Text',
                    children=[Node('EXODUS', '', 'Hyperlink')],
                ),
                Node('Accept Quest', '', 'Button'),
                Node(
                    'Xbox', '', 'Button',
                    auto_id='quest-tile-platform-123456-trigger',
                    aria_props='haspopup=listbox',
                ),
            ),
            # Multi-game quest
            _phoenix_tile(
                'CAPCOM HOLIDAY QUEST',
                Node('Ends 1/4', '', 'Text'),
                Node('Claim', '', 'Text'),
                Node('840 Orbs', '', 'Text'),
                Node(
                    'Play any of these select games for 15 minutes and unlock 840 Orbs.',
                    '', 'Text',
                    children=[Node('these select games', '', 'Button')],
                ),
                Node('Quest Accepted', '', 'Button'),
                Node(
                    'Desktop', '', 'Button',
                    auto_id='quest-tile-platform-654321-trigger',
                    aria_props='haspopup=listbox',
                ),
            ),
            # Video quest
            _phoenix_tile(
                'STREAMING BUNDLE QUEST',
                Node('Ends 12/20', '', 'Text'),
                Node('Claim', '', 'Text'),
                Node('240 Orbs', '', 'Text'),
                Node('Watch the video to win 240 Orbs!', '', 'Text'),
                Node('Watch 29s', '', 'Button'),
            ),
            # Activity quest
            _phoenix_tile(
                'DUNE: PART THREE QUEST',
                Node('Ends 12/20', '', 'Text'),
                Node('Claim', '', 'Text'),
                Node('840 Orbs', '', 'Text'),
                Node('Successfully complete 3 mission runs to earn 700 Orbs.', '', 'Text'),
                Node('Launch Quest', '', 'Button'),
            ),
            # Claimed quest
            _phoenix_tile(
                'ALREADY CLAIMED QUEST',
                Node('Ends 12/25', '', 'Text'),
                Node('Claim', '', 'Text'),
                Node('840 Orbs', '', 'Text'),
                Node(
                    'Play Delta Force for 15 minutes and win 840 Orbs.',
                    '', 'Text',
                    children=[Node('Delta Force', '', 'Hyperlink')],
                ),
                Node('Claimed', '', 'Button'),
            ),
        ],
    )


phoenix_root = _build_phoenix_tree()
if client_kind(phoenix_root) != CLIENT_PHOENIX:
    failures.append(f'Phoenix client detection failed: {client_kind(phoenix_root)}')

phoenix_scan = parse_quests(phoenix_root, today=dt.date(2026, 12, 20))
if not phoenix_scan.ok or phoenix_scan.client != CLIENT_PHOENIX:
    failures.append(f'Phoenix scan failed: ok={phoenix_scan.ok}, client={phoenix_scan.client}, reason={phoenix_scan.reason}')
if phoenix_scan.balance != 980:
    failures.append(f'Phoenix orb balance mismatch: {phoenix_scan.balance}')

phoenix_expected = {
    (PLAY, 'Escape the Backrooms'): ('840 Orbs', 840, dt.date(2026, 12, 30)),
    (PLAY, 'Build a Bakery on Roblox'): ('840 Orbs', 840, dt.date(2026, 12, 27)),
    (PLAY, 'EXODUS'): ('840 Orbs', 840, dt.date(2026, 12, 31)),
    (PLAY, 'Capcom Holiday'): ('840 Orbs', 840, dt.date(2027, 1, 4)),
    (ACTIVITY, 'Dune: Part Three'): ('840 Orbs', 840, dt.date(2026, 12, 20)),
}
phoenix_got = {(q.kind, q.game or q.title): (q.reward, q.orbs, q.ends) for q in phoenix_scan.quests}
if phoenix_got != phoenix_expected:
    failures.append(f'Phoenix mismatch:\n  got      {phoenix_got}\n  expected {phoenix_expected}')

phoenix_by_game = {q.game: q for q in phoenix_scan.quests if q.kind == PLAY}
backrooms = phoenix_by_game.get('Escape the Backrooms')
if not backrooms or not backrooms.accepted or backrooms.progress != 18 or backrooms.minutes != 15 or backrooms.orbs != 840:
    failures.append(f'Phoenix Escape the Backrooms fields wrong: {backrooms}')

exodus = phoenix_by_game.get('EXODUS')
if not exodus or exodus.accepted or exodus.platform != 'Xbox':
    failures.append(f'Phoenix EXODUS unaccepted/platform wrong: {exodus}')

capcom = next((q for q in phoenix_scan.quests if q.title == 'Capcom Holiday'), None)
if not capcom or capcom.select_label != 'these select games' or capcom.platform != 'Desktop' or capcom.minutes != 15 or capcom.orbs != 840:
    failures.append(f'Phoenix Capcom multi-game fields wrong: {capcom}')

phoenix_entries, phoenix_other = match_quests(phoenix_scan.quests, catalog.exact)
phoenix_runnable = {e['name'].lower(): e['title'] for e in phoenix_entries}
if phoenix_runnable.get('roblox') != 'Build a Bakery on Roblox':
    failures.append(f'Phoenix Roblox mapping wrong: {phoenix_runnable}')
if sorted(o['title'] for o in phoenix_other) != ['Capcom Holiday', 'Dune: Part Three']:
    failures.append(f'Phoenix other quests wrong: {[o["title"] for o in phoenix_other]}')
capcom_other = next((o for o in phoenix_other if o['title'] == 'Capcom Holiday'), None)
if not capcom_other or 'Detect from Discord' not in capcom_other['reason']:
    failures.append(f'Uncached multi-game hint missing: {capcom_other}')

# Claimed Quests tab selected on Phoenix must fail safe.
claimed_root = _build_phoenix_tree(claimed_selected=True)
claimed_scan = parse_quests(claimed_root, today=dt.date(2026, 12, 20))
if claimed_scan.ok or 'Claimed Quests' not in claimed_scan.reason or claimed_scan.client != CLIENT_PHOENIX:
    failures.append(f'Phoenix claimed tab check wrong: {claimed_scan}')

# Round-trip serialization must preserve Phoenix fields.
roundtrip = Node.from_dict(phoenix_root.to_dict())
roundtrip_scan = parse_quests(roundtrip, today=dt.date(2026, 12, 20))
if roundtrip_scan != phoenix_scan:
    failures.append(f'Phoenix Node round-trip mismatch:\n  orig      {phoenix_scan}\n  roundtrip {roundtrip_scan}')

# Unset platform button after Accept Quest must still be read so it gets switched to Desktop.
unset_root = Node(
    'Quests - Discord', 'Zed::Window', 'Window', framework='AccessKit',
    children=[
        _phoenix_tile(
            'PATH OF EXILE 2 QUEST',
            Node('Ends 12/25', '', 'Text'),
            Node('Claim', '', 'Text'),
            Node('Avatar', '', 'Text'),
            Node(
                'Play Path of Exile 2 for 15 minutes and win an Avatar.',
                '', 'Text',
                children=[Node('Path of Exile 2', '', 'Hyperlink')],
            ),
            Node(
                'Select a platform to get started', '', 'Button',
                auto_id='quest-tile-platform-1572164075528388738-trigger',
                aria_props='haspopup=listbox',
            ),
        ),
    ],
)
unset_scan = parse_quests(unset_root, today=dt.date(2026, 12, 20))
if not unset_scan.ok or unset_scan.quests[0].platform != 'Select a platform to get started':
    failures.append(f'Phoenix unset platform dropdown not read: {unset_scan}')

# Eligible Games modal parsing on Phoenix (flat under Window).
capcom_list = [
    'Resident Evil Requiem',
    'PRAGMATA',
    'Onimusha: Way of the Sword',
    'Street Fighter 6',
]
phoenix_modal = Node(
    'Quests - Discord', 'Zed::Window', 'Window', framework='AccessKit',
    children=[
        Node('', '', 'Pane', children=[Node('CAPCOM HOLIDAY QUEST', '', 'Group', role='article')]),
        Node('Eligible Games', '', 'Text'),
        Node('Your reward awaits.', '', 'Text'),
        Node('Close', '', 'Button', role='button'),
        *[Node(name, '', 'Button', role='button') for name in capcom_list],
        Node('Minimize', '', 'Button', auto_id='win-minimize', role='button'),
        Node('Maximize', '', 'Button', auto_id='win-maximize', role='button'),
        Node('Close', '', 'Button', auto_id='win-close', role='button'),
    ],
)
if parse_eligible_games(phoenix_modal) != capcom_list:
    failures.append(f'Phoenix Eligible Games parse wrong: {parse_eligible_games(phoenix_modal)}')

# Eligible Games modal parsing on Electron (nested container).
electron_modal = Node(
    'Quests - Discord', 'Chrome_WidgetWin_1', 'Window', framework='Chrome',
    children=[
        Node('', 'questTile_abc', 'Group'),
        Node('', 'modal_xyz', 'Group', children=[
            Node('Eligible Games', '', 'Text'),
            Node('Close', '', 'Button'),
            Node('PRAGMATA', '', 'Button'),
            Node('Street Fighter 6', '', 'Hyperlink'),
        ]),
    ],
)
if parse_eligible_games(electron_modal) != ['PRAGMATA', 'Street Fighter 6']:
    failures.append(f'Electron Eligible Games parse wrong: {parse_eligible_games(electron_modal)}')

# Multi-game matching prefers detectable+verified games and skips ones already used.
multi_entries, multi_other = match_quests([
    DetectedQuest(title='Capcom Holiday', select_label='these select games', games=capcom_list),
    DetectedQuest(title='Old School Runescape', select_label='these select games'),
    DetectedQuest(title='Second Capcom', select_label='these select games', games=capcom_list),
], catalog.exact)
if len(multi_entries) != 3 or multi_other:
    failures.append(f'Multi-game matching wrong: entries={multi_entries}, other={multi_other}')
else:
    if multi_entries[0]['name'] != 'PRAGMATA' or multi_entries[0]['title'] != 'Capcom Holiday' or multi_entries[0].get('games') != capcom_list:
        failures.append(f'Capcom should pick verified PRAGMATA and keep games: {multi_entries[0]}')
    if multi_entries[1]['name'] != 'RuneScape' or multi_entries[1]['title'] != 'Old School Runescape':
        failures.append(f'OSRS title fallback wrong: {multi_entries[1]}')
    if multi_entries[2]['name'] == 'PRAGMATA' or multi_entries[2]['name'] != 'Resident Evil Requiem':
        failures.append(f'Second multi-game quest should skip PRAGMATA: {multi_entries[2]}')

print('Electron:')
for quest in scan.quests:
    print(f'  {quest.kind:8s} {(quest.game or quest.title):34s} orbs {quest.orbs!s:5s} ends {quest.ends}')
print(f'  runnable: {runnable}')
print('Phoenix:')
for quest in phoenix_scan.quests:
    print(f'  {quest.kind:8s} {(quest.game or quest.title):34s} orbs {quest.orbs!s:5s} ends {quest.ends} plat={quest.platform} prog={quest.progress}')
print(f'  runnable: {phoenix_runnable}')
print('\nFAIL\n' + '\n'.join(failures) if failures else '\nOK')
sys.exit(1 if failures else 0)
