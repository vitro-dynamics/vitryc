"""Small adversarial controls; the full frozen panel has its own replay command."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

from tools.model_checks.planning_125 import Graph, corruptions, incumbent, score, snapshots


class Planning125(TestCase):
    def test_pending_root_survives_new_release(self) -> None:
        graph: Graph = {"a": set(), "b": set(), "c": {"a"}}
        self.assertEqual(
            snapshots(graph),
            {
                frozenset(): ("a", "b"),
                frozenset("a"): ("b", "c"),
                frozenset("b"): ("a",),
                frozenset("ab"): ("c",),
                frozenset("ac"): ("b",),
                frozenset("abc"): (),
            },
        )
        self.assertEqual(incumbent(graph, frozenset("a")), ("b", "c"))
        result = score(graph)
        self.assertEqual(result["counts"]["batch_errors"], 1)
        self.assertEqual(result["first_delay"]["actual"], ("b",))
        self.assertEqual(result["failures"], [])
        self.assertEqual(len(list(corruptions(graph))), 5)

    def test_join_requires_every_parent(self) -> None:
        states = snapshots({"a": set(), "b": set(), "c": {"a", "b"}})
        self.assertEqual(states[frozenset("a")], ("b",))
        self.assertEqual(states[frozenset("ab")], ("c",))
        self.assertNotIn(frozenset("ac"), states)
        with self.assertRaises(ValueError):
            snapshots({"a": {"b"}, "b": {"a"}, "free": set()})

    def test_large_graph_deduplicates_paths_not_priorities(self) -> None:
        graph: Graph = {key: set() for key in "abcdefghij"}
        graph["k"] = {"a"}
        states = snapshots(graph)
        self.assertIn(frozenset("a"), states)
        self.assertIn(frozenset("j"), states)
        self.assertNotIn(frozenset("b"), states)
        self.assertEqual(states[frozenset(graph)], ())

    @skipUnless(find_spec("yaml"), "optional PyYAML needed only for collector tests")
    def test_projection_before_set_conversion(self) -> None:
        from tools.model_checks.collect_125 import project

        self.assertEqual(
            project(b"jobs: {on: {}, b: {needs: on}, c: {needs: [on, b]}}"),
            {"on": [], "b": ["on"], "c": ["b", "on"]},
        )
        for jobs in (
            "a: {}, a: {}",
            "a: {}, A: {}",
            "a: {}, b: {needs: a, needs: []}",
            "a: {}, b: {needs: [a, a]}",
            "a: {needs: missing}",
            "a: {needs: b}, b: {needs: a}",
            "a: &base {}, b: *base",
            "a: {<<: {needs: b}}, b: {}",
            "a: {needs: {}}",
            "a: {needs: '${{ inputs.job }}'}",
        ):
            with self.subTest(jobs=jobs), self.assertRaises(ValueError):
                project(("jobs: {" + jobs + "}").encode())
