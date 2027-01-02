import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homelab_agents.coder_task import CoderTask, DevUI, Progress
from homelab_agents.review_steps import review_prompt


def text(delta):
    return {"type": "response.output_text.delta", "delta": delta}


def call(call_id, name, arguments):
    """The events for one tool call. DevUI sends the arguments in pieces."""
    sent = json.dumps(arguments)
    return [
        {"type": "response.output_item.added", "item": {"type": "function_call", "id": call_id, "name": name}},
        {"type": "response.function_call_arguments.delta", "item_id": call_id, "delta": sent[:5]},
        {"type": "response.function_call_arguments.delta", "item_id": call_id, "delta": sent[5:]},
    ]


def result(call_id, output):
    return {"type": "response.function_result.complete", "call_id": call_id, "output": output}


COMPLETED = {"type": "response.completed", "response": {}}
FAILED = {"type": "response.failed", "response": {"error": {"message": "all models are busy"}}}


class ProgressTest(unittest.TestCase):
    def after(self, *events):
        progress = Progress()
        for event in events:
            progress.add(event)
        return progress

    def test_lists_each_call_with_its_arguments_and_result(self):
        progress = self.after(*call("1", "start_branch", {"branch": "agent/x"}), result("1", "Done"))
        self.assertEqual(["start_branch(branch=agent/x): Done"], progress.steps)

    def test_a_call_without_a_result_is_still_running(self):
        progress = self.after(*call("1", "check_tests", {"branch": "agent/x"}))
        self.assertEqual(["check_tests(branch=agent/x): running"], progress.steps)

    def test_shortens_file_contents(self):
        progress = self.after(*call("1", "save_file", {"content": "x" * 5000, "path": "a.py"}), result("1", "y" * 5000))
        self.assertLess(len(progress.steps[0]), 500)
        self.assertIn("path=a.py", progress.steps[0])

    def test_shows_arguments_that_are_not_valid_json(self):
        progress = self.after(
            {"type": "response.output_item.added", "item": {"type": "function_call", "id": "1", "name": "read_file"}},
            {"type": "response.function_call_arguments.delta", "item_id": "1", "delta": '{"path": "a'},
        )
        self.assertEqual(['read_file({"path": "a): running'], progress.steps)

    def test_the_reply_is_the_text_after_the_last_call(self):
        looked = [text("Let me look."), *call("1", "list_files", {}), result("1", "a")]
        progress = self.after(*looked, text("All "), text("done"))
        self.assertEqual("All done", progress.reply)

    def test_knows_how_the_task_ended(self):
        self.assertEqual((False, ""), self.outcome(text("Hi")))
        self.assertEqual((True, ""), self.outcome(text("Hi"), COMPLETED))
        self.assertEqual((False, "all models are busy"), self.outcome(FAILED))
        self.assertEqual((False, "it broke"), self.outcome({"object": "error", "error": {"message": "it broke"}}))

    def outcome(self, *events):
        progress = self.after(*events)
        return progress.completed, progress.error


class FakeDevUI(BaseHTTPRequestHandler):
    """Streams the server's events, then waits for a cancel request when `hold` is set."""

    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.answer({"entities": [{"id": "watcher_1", "name": "homelab-watcher"}, *self.server.coder]})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"] or 0))
        self.server.seen.append((self.path, self.headers["Authorization"], json.loads(body or b"null")))
        if self.path == "/v1/conversations":
            self.answer({"id": "conv_1"})
        elif self.path.endswith("/cancel"):
            if self.server.cancel_works:
                self.server.cancelled.set()
            self.answer({"status": "cancelled"})
        elif self.server.refuse:
            self.answer({"error": {"message": "no"}}, 500)
        else:
            self.stream()

    def stream(self):
        self.close_connection = True
        self.send_response(200)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("X-Response-ID", "resp_1")
        self.end_headers()
        for event in self.server.events:
            self.chunk(f"data: {json.dumps(event)}\n\n")
        if self.server.hold:
            self.server.cancelled.wait(20)
            return  # DevUI drops the connection of a cancelled task
        self.chunk("data: [DONE]\n\n")
        self.wfile.write(b"0\r\n\r\n")

    def chunk(self, data):
        self.wfile.write(f"{len(data.encode()):x}\r\n{data}\r\n".encode())
        self.wfile.flush()

    def answer(self, body, status=200):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class CoderTaskTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeDevUI)
        self.server.daemon_threads = True
        self.server.coder = [{"id": "coder_7", "name": "math-coder"}]
        self.server.seen, self.server.events = [], []
        self.server.hold = self.server.refuse = False
        self.server.cancel_works = True
        self.server.cancelled = threading.Event()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.cancelled.set)
        self.task = CoderTask(DevUI(f"http://127.0.0.1:{self.server.server_port}", "secret"))

    def test_sends_the_prompt_to_math_coder_in_a_new_chat(self):
        self.assertIn("Started", self.task.start("Add a unit"))
        self.task.check(10)
        chat, run = self.server.seen
        self.assertEqual(("/v1/conversations", "Bearer secret", {"metadata": {"agent_id": "coder_7"}}), chat)
        self.assertEqual("/v1/responses", run[0])
        self.assertEqual("Bearer secret", run[1])
        self.assertEqual("Add a unit", run[2]["input"])
        self.assertEqual("coder_7", run[2]["metadata"]["entity_id"])
        self.assertEqual("conv_1", run[2]["conversation"])

    def test_sends_a_review_to_the_reviewer(self):
        self.server.coder.append({"id": "reviewer_3", "name": "reviewer"})

        self.assertIn("Started reviewer", self.task.start(review_prompt(7, "Add a unit", "c" * 40), "reviewer"))

        self.task.check(10)
        run = self.server.seen[1][2]
        self.assertEqual("reviewer_3", run["metadata"]["entity_id"])
        self.assertIn(f"pull request 7 at commit {'c' * 40}", run["input"])
        self.assertTrue(run["input"].endswith("Add a unit"))

    def test_reviews_the_newest_commit_unless_told_otherwise(self):
        self.assertIn("pull request 7 at its newest commit", review_prompt(7, "Add a unit"))

    def test_refuses_a_review_without_the_request(self):
        self.assertEqual("", review_prompt(7, "  "))

    def test_reports_a_finished_task(self):
        self.server.events = [*call("1", "list_files", {"branch": "main"}), result("1", "a.py"), text("Bye"), COMPLETED]
        self.task.start("Add a unit")
        report = self.task.check(10)
        self.assertTrue(report.startswith("FINISHED"), report)
        self.assertIn("list_files(branch=main): a.py", report)
        self.assertIn("Bye", report)

    def test_reports_why_a_task_failed(self):
        self.server.events = [FAILED]
        self.task.start("Add a unit")
        report = self.task.check(10)
        self.assertTrue(report.startswith("FAILED"), report)
        self.assertIn("all models are busy", report)

    def test_a_lost_connection_is_a_failure(self):
        self.server.events = [text("half")]
        self.task.start("Add a unit")
        report = self.task.check(10)
        self.assertTrue(report.startswith("FAILED"), report)
        self.assertIn("ended early", report)

    def test_runs_one_task_at_a_time(self):
        self.server.hold = True
        self.task.start("first")
        self.assertIn("Not started", self.task.start("second"))
        self.assertTrue(self.task.check().startswith("RUNNING"))
        self.assertEqual(1, sum(path == "/v1/responses" for path, *_ in self.server.seen))

    def test_stops_a_task_and_can_then_start_another(self):
        self.server.hold = True
        self.task.start("first")
        self.assertTrue(self.task.stop().startswith("STOPPED"))
        self.assertIn("/v1/responses/resp_1/cancel", [path for path, *_ in self.server.seen])
        self.assertTrue(self.task.check().startswith("STOPPED"))
        self.assertIn("Started", self.task.start("second"))

    def test_disconnects_when_the_cancel_request_does_nothing(self):
        self.server.hold, self.server.cancel_works = True, False
        self.task.CANCEL_WAIT = 0.2
        self.task.start("first")
        self.assertTrue(self.task.stop().startswith("STOPPED"))

    def test_stopping_a_finished_task_keeps_its_result(self):
        self.server.events = [text("Bye"), COMPLETED]
        self.task.start("Add a unit")
        self.task.check(10)
        self.assertIn("No task is running", self.task.stop())
        self.assertTrue(self.task.check().startswith("FINISHED"))

    def test_says_so_before_the_first_task(self):
        self.assertIn("No task", self.task.check())
        self.assertIn("No task", self.task.stop())

    def test_refuses_an_empty_prompt(self):
        self.assertIn("Not started", self.task.start("  "))
        self.assertEqual([], self.server.seen)

    def test_explains_why_a_task_did_not_start(self):
        self.server.refuse = True
        self.assertIn("500", self.task.start("Add a unit"))
        self.server.coder = []
        self.assertIn("math-coder", self.task.start("Add a unit"))
        self.assertIn("No task", self.task.check())


if __name__ == "__main__":
    unittest.main()
