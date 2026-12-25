"""money: checking's four own boxes, one per BuckMe tier (15,000, 85,000, 400,000, 1,500,000), so a Black account
reaches the game's $2,000,000 on first rows only; extra rows under the fourth box are emptied by any bank edit, and the
experimental stacks stay under the 85,000 box."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import money as M

BOXES = [box for box, _, _ in M.CHECKING_BOXES]
SLOTS = {box: slot for box, slot, _ in M.CHECKING_BOXES}
STAT_ROWS = 3300                                    # any length: the cash stats are found by their owner


def save(tier, money):
    """tier: number of own boxes (1 standard .. 4 black); money: {box index: [amounts]} (rows under that box)."""
    rows = [(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1), (101, 0, M.joaat('bank_checking'), M.joaat('slotid_banks'), 1)]
    parents = [100, 101]
    guid = 200
    for i in range(tier):
        rows.append((102 + i, 1, BOXES[i], M.BOX_SLOT, 1))
    for i in range(tier):
        amounts = money.get(i, [])
        if amounts:
            parents.append(102 + i)
        for q in amounts:
            rows.append((guid, len(parents) - 1, M.MONEY_CAT, SLOTS[BOXES[i]], q))
            guid += 1

    def col(kind, vals):
        return {'$content': kind, '$data': vals}
    inv = {'$0x6e2ab3b8': -1073741822,
           M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
                      M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
                      M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
           M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: col('int64_array', parents)}
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': [inv]}}}, separators=(',', ':')).encode()
    total = sum(sum(v) for v in money.values())
    base, owner, vals = [0] * STAT_ROWS, [0] * STAT_ROWS, [0] * STAT_ROWS
    base[10], owner[10], vals[10] = M.STAT_CHECKING, 1, total
    base[11], owner[11], vals[11] = M.STAT_CASH_PLUS_CHECKING, 1, total + 500
    st = {'$0x92f37a48': col('int_array', base), '$0x4d20ff5b': col('int_array', [0] * STAT_ROWS),
          '$0x46be9d78': col('int_array', owner), '$0x450ce2f0': col('int64_array', vals)}
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': st}}}, separators=(',', ':')).encode()
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])


def bank(b):
    return next(x for x in M.scan(b)['items'] if x['kind'] == 'bank')


def box_rows(b):
    v = M._inventory(synth.sections(b)[M.SEC_INV], 0)
    return {BOXES.index(x['box']): [v['qty'][r] for r in x['rows']] for x in M._account(v, 'bank')}


def set_bank(b, value, **kw):
    x = bank(b)
    return M.patch(b, [dict({'inv': 0, 'idx': x['idx'], 'value': x['value'], 'newValue': value}, **kw)])[0]


class Tiers(unittest.TestCase):
    def test_limits_follow_the_tiers(self):
        for tier, name, limit in ((1, 'standard', 15000), (2, 'silver', 100000), (3, 'gold', 500000), (4, 'black', 2000000)):
            x = bank(save(tier, {0: [1000]}))
            self.assertEqual((x['tier'], x['max']), (name, limit), name)

    def test_black_fills_first_rows_to_two_million(self):
        out = set_bank(save(4, {0: [1000]}), 2000000)
        self.assertEqual(box_rows(out), {0: [15000], 1: [85000], 2: [400000], 3: [1500000]})
        v = M._inventory(synth.sections(out)[M.SEC_INV], 0)
        row = next(x for x in M._account(v, 'bank') if x['box'] == 0xdb44180c)['money_row']
        self.assertEqual(v['slot'][row], 0x33aff5cf)                     # the fourth box's money slot
        self.assertEqual(bank(out)['value'], 2000000)
        self.assertEqual(M.scan(out)['stats'][10], 2000000)              # stat 262 follows

    def test_more_than_the_limit_is_cut_to_it(self):
        self.assertEqual(bank(set_bank(save(4, {0: [1000]}), 999999999))['value'], 2000000)


class HigherTier(unittest.TestCase):
    """1.69.0 (GitHub #774, #499): a bank change with 'tier' adds the boxes missing up to that tier."""

    def test_the_tiers_above_the_saves_own_are_offered(self):
        self.assertEqual(bank(save(1, {0: [1000]}))['tiers'],
                         [{'tier': 'silver', 'max': 100000}, {'tier': 'gold', 'max': 500000}, {'tier': 'black', 'max': 2000000}])
        self.assertEqual(bank(save(3, {0: [1000]}))['tiers'], [{'tier': 'black', 'max': 2000000}])
        self.assertEqual(bank(save(4, {0: [1000]}))['tiers'], [])

    def test_boxes_are_added_empty_and_the_money_stays(self):
        b = save(2, {0: [15000], 1: [20000]})
        x = bank(b)
        out, log = M.patch(b, [{'inv': 0, 'idx': x['idx'], 'value': 35000, 'newValue': 35000, 'tier': 'black'}])
        self.assertEqual([(e['kind'], e['from'], e['to'], e['boxes']) for e in log], [('bank_tier', 100000, 2000000, 2)])
        self.assertEqual(box_rows(out), {0: [15000], 1: [20000], 2: [], 3: []})
        y = bank(out)
        self.assertEqual((y['tier'], y['max'], y['value'], y['tiers']), ('black', 2000000, 35000, []))
        old, new = (M._inventory(synth.sections(z)[M.SEC_INV], 0) for z in (b, out))
        n = len(old['guid'])
        for k in ('guid', 'parent', 'item', 'slot', 'qty'):
            self.assertEqual(new[k][:n], old[k], k)
        self.assertEqual(new['qty'][n:], [1, 1])
        self.assertEqual({new['parents'][p] for p in new['parent'][n:]}, {101})          # under the checking account
        self.assertEqual(new['items_n'], old['items_n'] + 2)
        self.assertEqual(synth.sections(out)[M.SEC_STAT], synth.sections(b)[M.SEC_STAT])

    def test_the_amount_can_go_up_to_the_new_limit(self):
        b = save(1, {0: [1000]})
        self.assertEqual(box_rows(set_bank(b, 1000000, tier='black')), {0: [15000], 1: [85000], 2: [400000], 3: [500000]})
        self.assertEqual(box_rows(set_bank(b, 5000000, tier='gold')), {0: [15000], 1: [85000], 2: [400000]})      # cut at Gold
        self.assertEqual(box_rows(set_bank(b, 5000000)), {0: [15000]})                                           # without it

    def test_a_tier_the_save_has_changes_nothing(self):
        b = save(3, {0: [1000]})
        self.assertEqual(set_bank(b, 1000, tier='silver'), b)
        self.assertEqual(set_bank(b, 1000, tier='gold'), b)
        once = set_bank(b, 1000, tier='black')
        self.assertEqual(set_bank(once, 1000, tier='black'), once)

    def test_bad_requests(self):
        b = save(1, {0: [1000]})
        for tier in ('premium', 3, True, ''):
            with self.subTest(tier=tier), self.assertRaises(M.SaveError) as e:
                set_bank(b, 1000, tier=tier)
            self.assertEqual(str(e.exception), 'bad_request')


class ExtraRows(unittest.TestCase):
    def setUp(self):
        # what the third-party saves hold: the fourth box's first row full and hundreds of rows after it
        self.b = save(4, {1: [60814], 2: [400000], 3: [1500000] * 5 + [999339] + [1] * 661})

    def test_read(self):
        x = bank(self.b)
        self.assertEqual((x['value'], x['max'], x['extraRows'], x['stacks']), (8960814, 2000000, 666, 0))

    def test_made_spendable(self):
        out = set_bank(self.b, 2000000)                                   # what "Make it spendable" sends
        rows = box_rows(out)
        self.assertEqual(rows[3][0], 1500000)
        self.assertEqual(set(rows[3][1:]), {0})                          # emptied in place, the rows kept
        self.assertEqual(len(rows[3]), 667)
        self.assertEqual(bank(out)['value'], 2000000)

    def test_big_stacks_under_the_fourth_box(self):
        # Garage Pro (money.py BIG STACKS): with stacks, the rest goes into rows of at most 1,500,000 under the fourth
        # box, the "100%" save's way, up to BLACK_CEILING; the 85,000 box gets no new stacks
        out = set_bank(self.b, 1000000000, stacks=True)
        rows = box_rows(out)
        x = bank(out)
        self.assertEqual(x['value'], M.BLACK_CEILING)
        self.assertEqual(sum(rows[3]), M.BLACK_CEILING - 500000)
        self.assertLessEqual(len([q for q in rows[3] if q]), M.BLACK_EXTRA + 1)
        self.assertTrue(all(q <= M.BLACK_MAX for q in rows[3]))
        self.assertLessEqual(x['stacks'], M.STACK_CAP)
        self.assertTrue(all(q <= M.STACK_MAX for q in rows[1]))
        back = set_bank(out, 2000000)                    # without stacks: back to the own boxes, the big rows emptied
        self.assertEqual(sum(box_rows(back)[3]), 1500000)
        self.assertEqual(bank(back)['value'], 2000000)

class PastTheCeiling(unittest.TestCase):
    """squated (Discord, 1.68.0): $4,002,082,972 in the bank, "insufficient funds" in the game, and every new amount
    refused as out of range, 0 included."""
    HUGE = 4002082972

    def check(self, b, value, own):
        x = bank(b)
        self.assertEqual(x['value'], value)
        self.assertEqual((x['max'], x['value'] > x['max']), (2000000, True))    # the page offers Make it spendable
        self.assertLess(x['maxStacks'], 2 ** 31)
        for target in (2000000, 1234567, 100, 0):
            y = bank(set_bank(b, target))
            self.assertEqual((y['value'], y['spendable'], y['max']), (target, target, 2000000), own)

    def test_a_huge_first_row_does_not_raise_the_limit(self):
        for i in range(4):
            self.check(save(4, {0: [1000], i: [self.HUGE]}), self.HUGE + (1000 if i else 0), i)

    def unknown(self, amount):
        """The same save with the fourth box, holding amount, under an id that isn't in the table."""
        return save(4, {0: [1000], 3: [amount]}).replace(b'%d' % BOXES[3], b'%d' % (BOXES[3] + 1))

    def other(self, b):
        v = M._inventory(synth.sections(b)[M.SEC_INV], 0)
        return sum(x['qty'] for x in M._account(v, 'bank') if x['cap'] is None)

    def test_a_huge_amount_in_an_unknown_box(self):
        b = self.unknown(self.HUGE)
        self.assertEqual((bank(b)['value'], bank(b)['max']), (self.HUGE + 1000, 500000))
        for target in (500000, 100, 0):
            out = set_bank(b, target)
            self.assertEqual((bank(out)['value'], bank(out)['max'], self.other(out)), (target, 500000, 0))

    def test_an_unknown_box_keeps_its_money_while_it_can(self):
        b = self.unknown(3000000)
        self.assertEqual(bank(b)['max'], 3500000)
        for target, stays in ((3200000, 3000000), (3000000, 3000000), (2900000, 2400000), (400000, 0)):
            out = set_bank(b, target)
            self.assertEqual((bank(out)['value'], self.other(out)), (target, stays))

    def test_a_box_that_holds_a_little_more_still_counts_as_that_much(self):
        self.assertEqual(bank(save(2, {1: [90000]}))['max'], 105000)


if __name__ == '__main__':
    unittest.main()
