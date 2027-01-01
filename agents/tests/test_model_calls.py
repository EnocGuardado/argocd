import unittest
from types import SimpleNamespace

from homelab_agents.model_calls import ModelCall, note_response


class ModelCallTest(unittest.IsolatedAsyncioTestCase):
    async def log(self, headers=None, usage=None, error=None):
        times = iter([100.0, 112.34])
        with self.assertLogs("homelab_agents.model_calls", "INFO") as logs:
            call = ModelCall("ab12", clock=lambda: next(times))
            if headers is not None:
                await note_response(SimpleNamespace(headers=headers))
            call.usage = usage or {}
            call.end(error)
        return logs.output[0].split(":", 2)[2]

    async def test_logs_the_model_the_tokens_and_the_time(self):
        line = await self.log(
            {"x-routed-via": "groq/openai/gpt-oss-120b"}, {"input_token_count": 5200, "output_token_count": 340}
        )

        self.assertEqual(
            "model_call chat=ab12 result=ok model=groq/openai/gpt-oss-120b seconds=12.3 tokens_in=5200 tokens_out=340",
            line,
        )

    async def test_logs_which_models_failed_before(self):
        trail = "groq/llama key1=rate_limited; google/gemini key2=timeout"

        line = await self.log({"x-routed-via": "mistral/x", "x-fallback-attempts": "2", "x-fallback-trail": trail})

        self.assertTrue(line.endswith(f'failed_before=2 trail="{trail}"'), line)

    async def test_logs_a_call_without_an_answer(self):
        line = await self.log(error=TimeoutError("private text"))

        self.assertEqual(
            "model_call chat=ab12 result=TimeoutError model=unknown seconds=12.3 tokens_in=unknown tokens_out=unknown",
            line,
        )

    async def test_a_new_call_does_not_keep_the_model_of_the_last_one(self):
        await self.log({"x-routed-via": "groq/a"})

        self.assertIn("model=unknown", await self.log())


if __name__ == "__main__":
    unittest.main()
