import unittest
import networkx as nx
import route_mileage as rm


class Parsing(unittest.TestCase):
    def test_formats(self):
        want = ["RIGHT on A Rd.", "LEFT at STOP onto B Hwy (quick!)"]
        for text in ("Start here\n1\nRIGHT on A Rd.\n2\nLEFT at STOP onto B Hwy (quick!)",
                     "1 RIGHT on A Rd.\n2 LEFT at STOP onto B Hwy (quick!)",
                     "0.0|RIGHT on A Rd.|\n|LEFT at STOP onto B Hwy (quick!)|"):
            steps = [s for s in rm.parse_route(text) if s.number]
            self.assertEqual([s.text for s in steps], want)
            self.assertEqual((steps[1].moves[0].side, steps[1].moves[0].landmark, steps[1].moves[0].road),
                             ("LEFT", "STOP", "B Hwy"))

    def test_several_moves_in_one_line(self):
        kinds = lambda text: [(m.kind, m.side, m.road or m.place)
                              for m in rm.parse_instruction(text).moves]
        self.assertEqual(kinds("Left out of Joe's parking lot to A St. and left to B Rd."),
                         [("EXIT", "LEFT", None), ("TURN", "LEFT", "A St")])
        self.assertEqual(kinds("Cross over the freeway and take a left onto C Dr. and then left "
                               "into the Big Store parking lot for a pit stop."),
                         [("TURN", "LEFT", "C Dr"), ("ENTER", "LEFT", "Big Store")])
        self.assertEqual(kinds("Cross B Rd. Stay on A St. to Hill School parking lot (right turn)."),
                         [("CROSS", "STRAIGHT", "B Rd"), ("ENTER", "RIGHT", "Hill School")])
        self.assertEqual(kinds("Continue on A St. to B Rd."), [])

    def test_split(self):
        self.assertEqual(rm.split_instruction(
            "N. Shingle to A Rd.  Left on A Rd.  Cross over the freeway and take a left onto "
            "B Dr. and then left into the Big Store parking lot for a stop."),
            ["N. Shingle to A Rd.  Left on A Rd.  Cross over the freeway",
             "Take a left onto B Dr.", "Left into the Big Store parking lot for a stop."])
        whole = "LEFT at STOP onto B Hwy (Next. Then right comes up quick!)"
        self.assertEqual(rm.split_instruction(whole), [whole])
        steps = rm.parse_route("Left out of the parking lot to A St. and left to B Rd.")
        self.assertEqual(steps[1].moves[0].road, "A St")

    def test_names(self):
        self.assertEqual(rm.normalize("White Rock Rd."), rm.normalize("White Rock Road"))
        self.assertEqual(rm.match_road({"name": "Jackson Road"}, "Jackson Hwy"), 1)
        self.assertEqual(rm.match_road({"name": "Jackson Road", "ref": "CA 16"}, "Hwy 16"), 2)
        self.assertEqual(rm.match_road({"name": "Post Court"}, "White Rock Rd"), 0)


class Walking(unittest.TestCase):
    def test_grid(self):
        """Lot, right on First, straight at a stop, left on Second."""
        g = nx.MultiDiGraph()
        k = 1 / 111195
        for n, x, y in [(0, -80, 0), (1, 0, 0), (2, 0, -500), (3, 0, -1000), (4, 500, -1000),
                        (5, 300, -500), (6, -300, -500), (7, 0, 300), (8, -500, -1000),
                        (9, 0, -480)]:
            g.add_node(n, x=x * k, y=y * k)
        g.nodes[9]["highway"] = "stop"
        for a, b, length, name in [(0, 1, 80, None), (1, 7, 300, "First Street"),
                                   (1, 9, 480, "First Street"), (9, 2, 20, "First Street"),
                                   (2, 3, 500, "First Street"), (2, 5, 300, "Cross Road"),
                                   (2, 6, 300, "Cross Road"), (3, 4, 500, "Second Road"),
                                   (3, 8, 500, "Second Road")]:
            tags = {"length": length, "highway": "residential" if name else "service"}
            if name:
                tags["name"] = name
            g.add_edge(a, b, **tags)
            g.add_edge(b, a, **tags)
        steps = rm.parse_route("RIGHT onto First St\nSTRAIGHT at STOP\nLEFT onto Second Rd")
        out = rm.walk_route(g, steps, (0, -80 * k))
        self.assertEqual([round(r.miles * rm.METERS_PER_MILE) for r in out.steps], [0, 500, 1000])
        self.assertEqual([r.flags for r in out.steps], [[], [], []])
        del g.nodes[9]["highway"]
        for crossroads, flags in ({2: "Cross Rd"}, 0), ({}, 1), ({2: "Elm St"}, 1):
            step = rm.walk_route(g, steps, (0, -80 * k), crossroads=crossroads).steps[1]
            self.assertEqual(len(step.flags), flags)
            self.assertEqual(step.miles is None, crossroads == {2: "Elm St"})


if __name__ == "__main__":
    unittest.main()
