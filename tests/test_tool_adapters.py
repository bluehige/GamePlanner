import unittest

from scripts.tool_adapters import (
    DEFAULT_AGENTS,
    guidance_block,
    load_tool_data,
    parse_agents,
    tool_ids,
)


class ParseAgentsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = load_tool_data()

    def test_default_is_codex_only(self) -> None:
        self.assertEqual(DEFAULT_AGENTS, "codex")
        self.assertEqual(parse_agents(None, self.data), ["codex"])

    def test_result_follows_the_declared_order_without_duplicates(self) -> None:
        order = tool_ids(self.data)
        chosen = parse_agents(" gemini, Claude ,codex,claude ", self.data)
        self.assertEqual(chosen, [tool for tool in order if tool in {"gemini", "claude", "codex"}])

    def test_every_declared_tool_is_accepted(self) -> None:
        order = tool_ids(self.data)
        self.assertEqual(parse_agents(",".join(reversed(order)), self.data), order)

    def test_unknown_or_empty_values_name_the_valid_ids(self) -> None:
        for value in ("cursor", "codex,cursor", "", " , "):
            with self.subTest(value=value):
                with self.assertRaises(ValueError) as caught:
                    parse_agents(value, self.data)
                for tool in tool_ids(self.data):
                    self.assertIn(tool, str(caught.exception))


class GuidanceBlockTests(unittest.TestCase):
    def test_only_tools_that_need_an_import_file_have_a_block(self) -> None:
        data = load_tool_data()
        self.assertIsNone(guidance_block(data, "codex"))
        self.assertIsNone(guidance_block(data, "antigravity"))
        self.assertEqual(guidance_block(data, "claude")["file"], "CLAUDE.md")
        self.assertEqual(guidance_block(data, "gemini")["file"], "GEMINI.md")


if __name__ == "__main__":
    unittest.main()
