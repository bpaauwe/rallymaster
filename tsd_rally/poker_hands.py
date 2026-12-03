"""Poker hands: the best five of a team's cards, its rank and its name.

Cards are written rank then suit: "QH" (queen of hearts), "10S", "AD", "7C". With more than one
deck in the shoe a team can hold the same card twice, so five of a kind exists, and ranks above a
straight flush. With fewer than five cards the hand is what it is: a pair still beats a high card.
Suits never break a tie.
"""
from itertools import combinations

RANKS = {"2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14}
SUITS = {"S": "spades", "H": "hearts", "D": "diamonds", "C": "clubs"}
SYMBOL = {"S": "♠", "H": "♥", "D": "♦", "C": "♣"}
NAMES = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten",
         11: "jack", 12: "queen", 13: "king", 14: "ace"}
PLURAL = {6: "sixes"}

HIGH, PAIR, TWO_PAIR, THREE, STRAIGHT, FLUSH, FULL_HOUSE, FOUR, STRAIGHT_FLUSH, FIVE = range(10)


def deck():
    """The 52 cards of one deck."""
    return [r + s for s in "SHDC" for r in RANKS]


def parse(card):
    """(rank 2-14, suit letter). Raises ValueError for anything else."""
    card = (card or "").strip().upper()
    rank, suit = card[:-1], card[-1:]
    if rank not in RANKS or suit not in SUITS:
        raise ValueError(f"not a card: {card!r}")
    return RANKS[rank], suit


def card_name(card):
    """'queen of clubs'."""
    r, s = parse(card)
    return f"{NAMES[r]} of {SUITS[s]}"


def short(card):
    """'Q♣'."""
    r, s = parse(card)
    return f"{card[:-1].upper()}{SYMBOL[s]}"


def is_red(card):
    return parse(card)[1] in "HD"


def _plural(r):
    return PLURAL.get(r, NAMES[r] + "s")


def _score(cards):
    """(category, tie-break ranks) for up to five cards."""
    ranks = sorted((parse(c)[0] for c in cards), reverse=True)
    suits = [parse(c)[1] for c in cards]
    counts = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)   # by size, then rank
    order = [r for r, n in groups for _ in range(n)]
    shape = [n for _, n in groups]
    straight_high = None
    if len(cards) == 5 and shape == [1] * 5:
        if ranks[0] - ranks[4] == 4:
            straight_high = ranks[0]
        elif ranks == [14, 5, 4, 3, 2]:                  # the wheel: ace low
            straight_high = 5
    flush = len(cards) == 5 and len(set(suits)) == 1
    if shape[0] == 5:
        return FIVE, order
    if straight_high and flush:
        return STRAIGHT_FLUSH, [straight_high]
    if shape[0] == 4:
        return FOUR, order
    if shape[:2] == [3, 2]:
        return FULL_HOUSE, order
    if flush:
        return FLUSH, ranks
    if straight_high:
        return STRAIGHT, [straight_high]
    if shape[0] == 3:
        return THREE, order
    if shape[:2] == [2, 2]:
        return TWO_PAIR, order
    if shape[0] == 2:
        return PAIR, order
    return HIGH, ranks


def best(cards):
    """(score, the five cards or fewer that make it). Scores compare with < and ==; an empty hand
    scores lowest."""
    cards = [c.strip().upper() for c in cards]
    if not cards:
        return (-1, []), []
    if len(cards) <= 5:
        return _score(cards), cards
    return max(((_score(list(five)), list(five)) for five in combinations(cards, 5)), key=lambda x: x[0])


def name(score):
    """'Full house, queens over sevens' for a score from best()."""
    cat, r = score
    if cat < 0:
        return "No cards yet"
    if cat == FIVE:
        return f"Five {_plural(r[0])}"
    if cat == STRAIGHT_FLUSH:
        return "Royal flush" if r[0] == 14 else f"Straight flush, {NAMES[r[0]]} high"
    if cat == FOUR:
        return f"Four {_plural(r[0])}"
    if cat == FULL_HOUSE:
        return f"Full house, {_plural(r[0])} over {_plural(r[3])}"
    if cat == FLUSH:
        return f"Flush, {NAMES[r[0]]} high"
    if cat == STRAIGHT:
        return f"Straight, {NAMES[r[0]]} high"
    if cat == THREE:
        return f"Three {_plural(r[0])}"
    if cat == TWO_PAIR:
        return f"Two pair, {_plural(r[0])} and {_plural(r[2])}"
    if cat == PAIR:
        return f"Pair of {_plural(r[0])}"
    return f"{NAMES[r[0]].capitalize()} high"


def describe(cards):
    """The name of the best hand in these cards."""
    return name(best(cards)[0])
