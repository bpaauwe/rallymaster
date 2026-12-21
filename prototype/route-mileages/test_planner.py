import unittest
from planner import Names, Planner, parse, parse_acts, plan
from roadmap import RoadMap

K = 1 / 111195


def grid():
    """Lot at (0,0); A St runs north; B Rd crosses at 1000 m; C Rd ends it at 2000 m."""
    m = RoadMap()
    m.pos = {1: (0, 0), 2: (1000 * K, 0), 3: (2000 * K, 0), 4: (1000 * K, 900 * K), 5: (1000 * K, -900 * K),
             6: (2000 * K, 900 * K), 7: (2000 * K, -900 * K), 8: (-500 * K, 0)}
    road = lambda n: {"name": n, "highway": "residential"}
    m.add_way([8, 1, 2, 3], road("A Street"), 0)
    m.add_way([5, 2, 4], road("Bee Road"), 0)
    m.add_way([7, 3, 6], road("Carbondale Plymouth Road"), 0)
    return m


class Reading(unittest.TestCase):
    def check(self, text, *want):
        self.assertEqual([(a.kind, a.side, a.roads, a.landmark) for a in parse_acts(text)], list(want))

    def test_wording(self):
        self.check("RIGHT at STOP (Hwy. 49)", ("TURN", "RIGHT", ["Hwy. 49"], "STOP"))
        self.check("L at stop sign, White Rock Rd.", ("TURN", "LEFT", ["White Rock Rd"], "STOP"))
        self.check("Bell Rd., turn left", ("TURN", "LEFT", ["Bell Rd"], None))
        self.check("State Route 49, turn right", ("TURN", "RIGHT", ["State Route 49"], None))
        self.check("Leave parking lot, Right on Durock Rd.", ("EXIT", "RIGHT", ["Durock Rd"], None))
        self.check("Pass Lake Wildwood on right")


class Driving(unittest.TestCase):
    def drive(self, text):
        m = grid()
        res = plan(Planner(m, Names(m)), parse(text), (0, -30 * K))
        return [s and round(s.miles * 1609.344, -1) for s in (res.of(l) for l in res.lines)]

    def test_turns(self):
        self.assertEqual(self.drive("LEFT out of lot onto A St.\nSTRAIGHT at Bee Rd.\nRIGHT on Carbondale Rd."), [0, 1000, 2000])
        self.assertEqual(self.drive("LEFT out of lot onto A St.\nRIGHT at T"), [0, 2000])

    def test_map_is_not_changed(self):
        m = grid()
        before = repr(m.adj)
        plan(Planner(m, Names(m)), parse("LEFT out of lot onto A St.\nLEFT on Bee Rd."), (0, -30 * K))
        self.assertEqual(before, repr(m.adj))


if __name__ == "__main__":
    unittest.main()
