import json
import unittest

from homelab_agents.github import GitHubError
from homelab_agents.review_steps import NO_REQUEST, answer_task, parse_task, review, review_prompt
from homelab_agents.reviews import Change

HEAD = "a" * 40
LESSON = "# Signs\n\n-2^2 = 4\n2 + 2 = 4\n"
REQUEST = "Write lessons/signs.md. Follow lessons/old.md."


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
        self.points = [{"point": "Write the lesson", "done": True, "path": "lessons/signs.md", "quote": "# Signs"}]
        self.findings = []
        self.real = {"real": True, "reason": "checked"}
        self.second_look = []
        self.questions = []

    async def ask(self, question, material):
        self.questions.append((question, material))
        if "second look" in question:
            answer = self.second_look
        elif "single points" in question:
            answer = self.points
        elif "disprove" in question:
            answer = self.real
        else:
            answer = self.findings
        return answer if isinstance(answer, str) else f"Here it is:\n```json\n{json.dumps(answer)}\n```"

    async def report(self, commit=""):
        return "".join([text async for text in review(self.reviews, self.ask, 7, commit, REQUEST)])

    async def test_reports_a_finding_with_its_line(self):
        self.findings = [{"quote": "-2^2 = 4", "problem": "It is -4."}]

        report = await self.report()

        self.assertIn("VERDICT: CHANGES NEEDED", report)
        self.assertIn('1. lessons/signs.md:3 "-2^2 = 4": It is -4.', report)

    async def test_says_when_nothing_is_wrong(self):
        report = await self.report()

        self.assertIn("VERDICT: NOTHING FOUND", report)
        self.assertIn("- done: Write the lesson (lessons/signs.md:1)", report)

    async def test_drops_a_finding_that_was_disproved(self):
        self.findings = [{"quote": "2 + 2 = 4", "problem": "It is 5."}]
        self.real = {"real": False, "reason": "2 + 2 is 4"}

        report = await self.report()

        self.assertIn("VERDICT: NOTHING FOUND", report)
        self.assertIn("FINDINGS:\nnone", report)
        self.assertIn('DROPPED, because a second look disagreed:\n- lessons/signs.md:4 "2 + 2 = 4": It is 5. '
                      'Second look: 2 + 2 is 4', report)

    async def test_drops_a_quote_that_is_made_up_or_not_part_of_the_change(self):
        self.findings = [{"quote": "3 + 3 = 5", "problem": "wrong"}, {"quote": "# Signs", "problem": "old line"}]

        self.assertIn("VERDICT: NOTHING FOUND", await self.report())
        self.assertFalse([question for question, _ in self.questions if "disprove" in question])

    async def test_reports_a_missing_point(self):
        self.points = [{"point": "Show a worked example", "done": False, "reason": "no example"}]

        report = await self.report()

        self.assertIn("VERDICT: CHANGES NEEDED", report)
        self.assertIn("- NOT DONE: Show a worked example: no example", report)

    async def test_says_when_no_line_shows_that_a_point_is_done(self):
        self.points = [{"point": "Write the lesson", "done": True, "path": "lessons/signs.md", "quote": "made up"}]

        report = await self.report()

        self.assertIn("- unclear: Write the lesson", report)
        self.assertIn("VERDICT: NOTHING FOUND, but 1 point is unclear", report)

    async def test_looks_again_at_points_that_are_not_done_or_not_shown(self):
        self.points.append({"point": "Explain signs", "done": False, "reason": "missing"})
        self.points.append({"point": "Open a pull request", "done": False, "reason": "cannot see it"})
        self.points.append({"point": "Show an example", "done": True, "path": "lessons/signs.md", "quote": "made up"})
        self.second_look = [
            {"number": 1, "done": True, "path": "lessons/signs.md", "quote": "2 + 2 = 4"},
            {"number": 2, "skip": True},
            {"number": 3, "done": False, "reason": "no example"},
        ]

        report = await self.report()

        self.assertIn("- done: Write the lesson (lessons/signs.md:1)", report)
        self.assertIn("- done: Explain signs (lessons/signs.md:4)", report)
        self.assertNotIn("pull request:", report)
        self.assertNotIn("Open a pull request", report)
        self.assertIn("- NOT DONE: Show an example: no example", report)

    async def test_finds_a_quote_with_other_spaces_or_more_lines(self):
        for quote in ("-2^2  =  4", "-2^2 = 4\n2 + 2 = 4", "`-2^2 = 4`", "-2^2 = 4 ..."):
            with self.subTest(quote):
                self.findings = [{"quote": quote, "problem": "It is -4."}]

                self.assertIn('1. lessons/signs.md:3 "-2^2 = 4": It is -4.', await self.report())

    async def test_finds_a_changed_line_that_also_exists_elsewhere(self):
        self.reviews.files["lessons/signs.md"] = "Notes: 2 + 2 = 4 is old\n2 + 2 = 4\n"
        self.findings = [{"quote": "2 + 2 = 4", "problem": "wrong"}]

        self.assertIn('1. lessons/signs.md:2 "2 + 2 = 4": wrong', await self.report())

    async def test_an_unusable_answer_is_never_a_good_result(self):
        for name in ("points", "findings"):
            with self.subTest(name):
                self.setUp()
                setattr(self, name, "I think it looks great!")

                report = await self.report()

                self.assertIn("VERDICT: INCOMPLETE", report)

    async def test_says_what_was_wrong_when_it_asks_again(self):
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
