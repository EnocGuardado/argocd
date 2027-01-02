import json
import re
import unittest

from homelab_agents.github import GitHubError
from homelab_agents.review_steps import NO_REQUEST, answer_task, parse_task, review, review_prompt, split_request
from homelab_agents.reviews import Change

HEAD = "a" * 40
LESSON = "# Signs\n\n-2^2 = 4\n2 + 2 = 4\n"
REQUEST = "Write lessons/signs.md. Follow lessons/old.md."
CODE = "def sign(x):\n    # Return the sign\n    if x < 0:\n        return -1\n    return 1\n"


class FakeReviews:
    def __init__(self):
        self.changed = [Change("lessons/signs.md", frozenset({"-2^2 = 4", "2 + 2 = 4"}))]
        self.files = {"lessons/signs.md": LESSON, "lessons/old.md": "# Old\n", "other.py": "secret = 1\n"}

    def newest(self, pull_request):
        return HEAD

    def changes(self, commit):
        return self.changed

    def list_files(self, commit):
        return list(self.files)

    def read_file(self, commit, path):
        return self.files[path]


class ReviewTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.reviews = FakeReviews()
        self.points = [
            {"number": 1, "done": True, "path": "lessons/signs.md", "quote": "# Signs"}, {"number": 2, "skip": True}]
        self.findings = []
        self.real = {"real": True, "reason": "checked"}
        self.second_look = []
        self.judged = {}  # line: problem
        self.skipped = set()  # lines that the model leaves out
        self.questions = []

    async def ask(self, question, material):
        self.questions.append((question, material))
        if "second look" in question:
            answer = self.second_look
        elif "single points" in question:
            answer = self.points
        elif "disprove" in question:
            answer = self.real
        elif "each of the LINES" in question:
            lines = [int(line) for line in re.findall(r"^(\d+): ", material.split("FILE ")[0], re.MULTILINE)]
            answer = [{"line": line, "check": "worked out", "ok": line not in self.judged,
                       "problem": self.judged.get(line, "")} for line in lines if line not in self.skipped]
        else:
            answer = self.findings
        return answer if isinstance(answer, str) else f"Here it is:\n```json\n{json.dumps(answer)}\n```"

    async def report(self, commit=""):
        return "".join([text async for text in review(self.reviews, self.ask, 7, commit, REQUEST)])

    def change(self, path, text):
        self.reviews.files[path] = text
        self.reviews.changed = [Change(path, frozenset(line.strip() for line in text.split("\n")))]

    async def test_reports_a_wrong_line_of_a_text(self):
        self.judged = {3: "It is -4."}

        report = await self.report()

        self.assertIn("VERDICT: CHANGES NEEDED", report)
        self.assertIn('1. lessons/signs.md:3 "-2^2 = 4": It is -4.', report)

    async def test_says_when_nothing_is_wrong(self):
        report = await self.report()

        self.assertIn("VERDICT: NOTHING FOUND", report)
        self.assertIn("- done: Write lessons/signs.md. (lessons/signs.md:1)", report)
        self.assertNotIn("Follow", report)

    async def test_judges_only_changed_lines_of_a_text(self):
        await self.report()

        [material] = [material for question, material in self.questions if "each of the LINES" in question]
        self.assertTrue(material.startswith("LINES:\n3: -2^2 = 4\n4: 2 + 2 = 4\n\n"), material)

    async def test_asks_again_for_lines_that_were_left_out(self):
        self.skipped = {4}

        report = await self.report()

        asked = [material for question, material in self.questions if "each of the LINES" in question]
        self.assertEqual(2, len(asked))
        self.assertTrue(asked[1].startswith("LINES:\n4: 2 + 2 = 4\n\n"), asked[1])
        self.assertIn("VERDICT: INCOMPLETE", report)
        self.assertIn("lessons/signs.md lines 4", report)

    async def test_judges_each_branch_and_comment_of_code(self):
        self.change("app.py", CODE)
        self.judged = {2: "repeats the code"}

        report = await self.report()

        [material] = [material for question, material in self.questions if "each of the LINES" in question]
        self.assertTrue(material.startswith("LINES:\n2:     # Return the sign\n3:     if x < 0:\n\n"), material)
        self.assertIn('1. app.py:2 "# Return the sign": repeats the code', report)

    async def test_also_looks_for_other_mistakes_in_code(self):
        self.change("app.py", CODE)
        self.findings = [{"quote": "return 1", "problem": "wrong for 0"}]

        self.assertIn('1. app.py:5 "return 1": wrong for 0', await self.report())

    async def test_reports_only_the_two_worst_problems_of_tests(self):
        self.change("tests/test_app.py", "one\ntwo\nthree\n")
        self.findings = [{"quote": quote, "problem": "weak"} for quote in ("one", "two", "three")]

        report = await self.report()

        self.assertIn('2. tests/test_app.py:2 "two": weak', report)
        self.assertNotIn('"three"', report)

    async def test_drops_a_finding_that_was_disproved(self):
        self.judged = {4: "It is 5."}
        self.real = {"real": False, "reason": "2 + 2 is 4"}

        report = await self.report()

        self.assertIn("VERDICT: NOTHING FOUND", report)
        self.assertIn("FINDINGS:\nnone", report)
        self.assertIn('DROPPED, because a second look disagreed:\n- lessons/signs.md:4 "2 + 2 = 4": It is 5. '
                      'Second look: 2 + 2 is 4', report)

    async def test_drops_a_quote_that_is_made_up_or_not_part_of_the_change(self):
        self.change("app.py", CODE)
        self.reviews.changed = [Change("app.py", frozenset({"return -1"}))]
        self.findings = [{"quote": "return 7", "problem": "wrong"}, {"quote": "return 1", "problem": "old line"}]

        self.assertIn("VERDICT: NOTHING FOUND", await self.report())
        self.assertFalse([question for question, _ in self.questions if "disprove" in question])

    async def test_reports_a_missing_point(self):
        self.points[0] = {"number": 1, "done": False, "reason": "no example"}

        report = await self.report()

        self.assertIn("VERDICT: CHANGES NEEDED", report)
        self.assertIn("- NOT DONE: Write lessons/signs.md.: no example", report)

    async def test_notices_a_point_that_the_model_left_out(self):
        self.points = self.points[1:]

        self.assertIn("- NOT DONE: Write lessons/signs.md.: the reviewer gave no answer", await self.report())

    async def test_says_when_no_line_shows_that_a_point_is_done(self):
        self.points[0]["quote"] = "made up"

        report = await self.report()

        self.assertIn("- unclear: Write lessons/signs.md.", report)
        self.assertIn("VERDICT: NOTHING FOUND, but 1 point is unclear", report)

    async def test_looks_again_at_points_that_are_not_done_or_not_shown(self):
        self.points = [{"number": 1, "done": False, "reason": "missing"},
                       {"number": 2, "done": True, "path": "lessons/signs.md", "quote": "made up"}]
        self.second_look = [{"number": 1, "done": True, "path": "lessons/signs.md", "quote": "2 + 2 = 4"},
                            {"number": 2, "done": False, "reason": "no example"}]

        report = await self.report()

        self.assertIn("- done: Write lessons/signs.md. (lessons/signs.md:4)", report)
        self.assertIn("- NOT DONE: Follow lessons/old.md.: no example", report)

    async def test_finds_a_quote_with_other_spaces_or_more_lines(self):
        self.change("app.py", CODE)
        for quote in ("if  x < 0:", "if x < 0:\n        return -1", "`if x < 0:`", "if x < 0: ..."):
            with self.subTest(quote):
                self.findings = [{"quote": quote, "problem": "wrong"}]

                self.assertIn('1. app.py:3 "if x < 0:": wrong', await self.report())

    async def test_finds_a_changed_line_that_also_exists_elsewhere(self):
        self.reviews.files["app.py"] = "x = 10\nx = 1\n"
        self.reviews.changed = [Change("app.py", frozenset({"x = 1"}))]
        self.findings = [{"quote": "x = 1", "problem": "wrong"}]

        self.assertIn('1. app.py:2 "x = 1": wrong', await self.report())

    async def test_finds_the_line_in_the_named_function(self):
        self.change("app.py", "def one():\n    return 1\n\n\nasync def one_more():\n    return 1\n")
        for name, line in {"one": 2, "one_more": 6, "one_more()": 6, "made_up": 2, None: 2}.items():
            with self.subTest(name):
                self.findings = [{"quote": "return 1", "in": name, "problem": "wrong"}]

                self.assertIn(f'1. app.py:{line} "return 1": wrong', await self.report())

    async def test_an_unusable_answer_is_never_a_good_result(self):
        for name in ("points", "findings"):
            with self.subTest(name):
                self.setUp()
                self.change("app.py", CODE)
                setattr(self, name, "I think it looks great!")

                report = await self.report()

                self.assertIn("VERDICT: INCOMPLETE", report)

    async def test_says_what_was_wrong_when_it_asks_again(self):
        self.change("tests/test_app.py", "one\n")
        self.findings = "I think it looks great!"

        await self.report()

        first, second = [question for question, _ in self.questions if "single points" not in question]
        self.assertNotEqual(first, second)  # the same text would go back to the same model
        self.assertIn("could not be used", second)

    async def answer(self, prompt):
        return "".join([text async for text in answer_task(self.reviews, self.ask, prompt)])

    async def test_answers_a_task(self):
        self.assertIn("VERDICT: NOTHING FOUND", await self.answer(review_prompt(7, REQUEST)))
        self.assertEqual(NO_REQUEST, await self.answer("Please review 7"))

    async def test_reports_a_github_error_without_a_verdict(self):
        def newest(pull_request):
            raise GitHubError("404: Not Found")
        self.reviews.newest = newest

        report = await self.answer(review_prompt(7, REQUEST))

        self.assertIn("404: Not Found", report)
        self.assertNotIn("VERDICT", report)

    async def test_shows_the_model_only_changed_files_and_those_that_the_request_names(self):
        await self.report()

        material = self.questions[0][1]
        self.assertIn("-2^2 = 4", material)
        self.assertIn("# Old", material)
        self.assertNotIn("secret", material)

    async def test_reviews_the_named_commit(self):
        self.assertIn(f"commit {'b' * 40}", await self.report("b" * 40))
        self.assertIn(f"commit {HEAD}", await self.report())


class PartsTest(unittest.TestCase):
    def test_splits_a_request_into_sentences(self):
        request = "Add level 3. Keep 1 and 2.\n\nSteps:\n- Square it. -> x = 4\n2. No floats, e.g. 0.5 or b."

        self.assertEqual(
            ["Add level 3.", "Keep 1 and 2.", "Steps:", "Square it. -> x = 4", "No floats, e.g. 0.5 or b."],
            split_request(request))

    def test_splits_sentences_that_ask_for_several_things(self):
        for sentence, points in {
            "Give Inverse an answer() method, as Evaluation has, and use it in solve() too.":
                ["Give Inverse an answer() method, as Evaluation has", "use it in solve() too."],
            "Write its lesson and add it to the menu.": ["Write its lesson", "add it to the menu."],
            "One example for each level, how to check an answer, and how to type one, such as 15 or x = 4.":
                ["One example for each level", "how to check an answer", "how to type one, such as 15 or x = 4."],
            "Compare all steps, test each ValueError, and check 200 problems.":
                ["Compare all steps", "test each ValueError", "check 200 problems."],
        }.items():
            with self.subTest(sentence):
                self.assertEqual(points, split_request(sentence))

    def test_keeps_sentences_that_ask_for_one_thing(self):
        for sentence in (
            "b is from -10 to 10 and not 0.",
            "The questions, the steps and the ValueErrors must stay the same.",
            "Following the quadratics, test that the page shows the unit, its lesson and a problem.",
            "If it can't, remove it and keep the behavior the same.",
            'Use the name "Rules and checks" and the slug "rules".',
        ):
            with self.subTest(sentence):
                self.assertEqual([sentence], split_request(sentence))


class TaskTest(unittest.TestCase):
    def test_reads_back_its_own_prompt(self):
        for commit in ("", HEAD):
            with self.subTest(commit):
                self.assertEqual((7, commit, "Add a unit.\n\nTest it."), parse_task(
                    review_prompt(7, " Add a unit.\n\nTest it. ", commit)))

    def test_refuses_a_task_without_a_request(self):
        self.assertEqual("", review_prompt(7, "  "))
        self.assertIsNone(parse_task("Please review 7"))
        self.assertIn("request", NO_REQUEST)


if __name__ == "__main__":
    unittest.main()
