# Homelab agents

## Decisions
- Microsoft Agent Framework, not AutoGen: AutoGen is archived and unmaintained.
- The watcher reads Prometheus only, so it needs no Kubernetes permissions.
- Models come from FreeLLMAPI through the Chat Completions API.
- Alerts are not sent anywhere yet; the watcher answers on request.

## Progress
1. Homelab watcher
   - ✅ argocd PR 8: agent code, tests, image build
   - ✅ argocd PR 9: deployed at https://agents.192.168.0.201.sslip.io
   - To ship a code change: merge it, then update the image tag in a second PR
2. Math app (algebra 1 to calculus) in `EnocGuardado/mathprep`, written by the `math-coder` agent in DevUI, not by Claude
   - mathprep PR 2: first unit, by Claude, as the example to follow
   - ✅ argocd PR 10: `math-coder` agent code
   - ✅ mathprep test workflow, added by the user, so that the agent can see test results
   - ✅ argocd PR 11: deployment PR with the new image tag, `GITHUB_TOKEN` and the coder settings
   - ✅ mathprep PR 3: the agent's first task
   - ✅ argocd PR 12: show the agent the failed test instead of GitHub's cleanup log
   - ✅ argocd PR 13: image tag update that deploys PR 12
   - ✅ mathprep PR 4: first web page, by the agent
   - ✅ mathprep PR 5: container image, by Claude; the user added the `image` workflow
   - ✅ argocd PR 14: deployed at https://math.192.168.0.201.sslip.io
   - ✅ mathprep PR 6: saved progress, by the agent
   - ✅ mathprep PR 7: unit order in the README
   - ✅ argocd PR 15: `math-coder` may use 100 rounds per message
   - ✅ argocd PR 16: deployed both, with a volume for the progress database (no backup yet)
   - ✅ argocd PR 25: `math-coder` uses its own model chain, `auto:coder`
   - ✅ mathprep PR 10: `Unit` class and `UNITS` list, by the agent. `practice.py` still solves only linear equations
   - ✅ argocd PR 26: stop `math-coder` from looping on a failing call
   - ✅ argocd PR 27: image tag update that deploys PR 26
   - ✅ mathprep PR 11 to 13: inequalities, their grading and their lesson, by the agent
   - ✅ argocd PR 28: `math-coder` repeats a reply that broke off
   - ✅ argocd PR 29: image tag update that deploys PR 28
   - ✅ mathprep PR 14: unit menu, by the agent
   - ✅ argocd PR 30: image tag update that deploys the inequalities unit
   - Later: the AI tutor (needs a FreeLLMAPI key)
   - ✅ argocd PR 31: connector, an MCP server that lets Claude start, check and stop one `math-coder` task at a time, when the user asks
   - ✅ argocd PR 32: connector deployed at https://coder.192.168.0.201.sslip.io/mcp. Its password is in OpenBao: `freellmapi/coder-connector`, property `password`
   - ✅ Relay container `coder-relay` in the user's `start-agent.sh`: it adds the password, and Claude never sees it
   - ✅ mathprep PR 15: comma spacing in the unit menu, the first task sent through the connector
   - ✅ mathprep PR 16 to 18: systems of equations, their grading and their lesson, by the agent
   - ✅ argocd PR 33: clearer replies from the agent's tools
   - ✅ argocd PR 34: stop the agent after five failed versions, and tell it how to handle its own wrong tests
   - ✅ argocd PR 35: image tag update that deploys PR 33, PR 34 and the systems of equations unit
   - ✅ argocd PR 36: tell the agent when its tests seem to hang
   - ✅ mathprep PR 19 to 21: quadratics by factoring, their grading and their lesson, by the agent
   - ✅ argocd PR 40: files that the agent saves end with a newline
   - ✅ argocd PR 41: tell the agent when its last edit was not saved
   - ✅ argocd PR 44: image tag update that deploys PR 36, 40, 41 and the quadratics unit
   - ✅ mathprep PR 22: README, by the agent: roadmap, what works today, how the app is built
   - ✅ mathprep PR 23: fenced code blocks in lessons, by the agent
   - ✅ argocd PR 46: the agent can read chosen lines, keeps the file name of a shortened linter report, and may not change test values to make a check pass
   - ✅ argocd PR 47: image tag update that deploys argocd PR 46 and mathprep PR 24
   - ✅ argocd PR 48: the agent compares its finished work with the request and names what it did not do
   - ✅ argocd PR 49: the agent is told which tool argument is missing
   - ✅ argocd PR 50: image tag update that deploys PR 48 and 49
   - ✅ argocd PR 51: failure logs start at the step that failed, without GitHub's setup output
   - ✅ argocd PR 52: `check_tests` says when code changed but no test did
   - ✅ argocd PR 53: the agent can update the title and description of its open pull request
   - ✅ argocd PR 54: image tag update that deploys PR 51 to 53
   - ✅ mathprep PR 26 and 27: functions unit, level 1 (evaluate) and level 2 (compose), by the agent. They replace PR 25, which was closed
   - ✅ mathprep PR 28 to 30: level 3 (inverse) of the functions unit, its grading and its lesson, by the agent
   - ✅ argocd PR 55: image tag update that deploys the functions unit (mathprep PR 26 to 30)
   - 🔄 Unit "rational and radical equations": ✅ mathprep PR 31 to 33: level 1 (x in the denominator), level 2 (x under a square root), level 3 (a false solution to rule out). Paused until section 6, step 3. Then: grading, lesson and menu. Small leftover: `RadicalBothSides` still checks `len(roots) != 2`, which can never fail. Polynomial equations become their own unit, because they have several answers
   - ✅ argocd PR 56: the agent compares its work with every point of the request when the checks pass, and its pull request texts describe the whole branch. Reason: it reported skipped points as done on mathprep PR 29 and 31
   - ✅ argocd PR 57: image tag update that deploys PR 56
   - Decided by the user on 2026-12-30: the agent keeps testing through GitHub Actions. No place to run code in the cluster for now
   - Goal, from the user on 2026-12-30: `math-coder` does all of the work itself from simple prompts, and Claude is only the task master. Improve the agent when it repeats a mistake, instead of writing longer prompts
   - Units favour the topics of the ACCUPLACER Advanced Algebra and Functions test; the mathprep README says so
3. Pipeline, in the order agreed with the user on 2026-12-28
   - ✅ `main` is protected in both repositories. mathprep requires 1 approval too. The user bypasses it there, because the agent still uses the owner's account and GitHub forbids approving your own pull request. The GitHub App in section 6 fixes this
   - ✅ argocd PR 17 and mathprep PR 8: TruffleHog, zizmor and Trivy
   - ✅ argocd PR 18 and mathprep PR 9: previews per pull request on the HP nodes, instead of a staging cluster
   - ✅ argocd PR 19: logs and traces in Grafana (Loki, Tempo, OpenTelemetry collector), at the user's request
   - 🔄 Traces from the agents. The math app could follow
   - Not wanted: monitoring for the math app
   - Later: Kyverno in audit mode. Falco only if a need appears
4. Gaps found in the review of both repositories, approved by the user on 2026-12-30
   - ✅ argocd PR 38: script that validates all manifests. ✅ argocd PR 42: its workflow. A deliberate mistake made it fail, as it should
   - ✅ argocd PR 39: project `applications` limits the four apps; synced and healthy
   - ✅ argocd PR 43: daily OpenBao snapshots to `hp-worker-01` (chosen by the user "for now"). First snapshot and restore test passed on 2026-12-31
   - ✅ The first scheduled snapshot ran on 2027-01-01 at 09:20 UTC and passed its integrity check
   - ✅ mathprep PR 24: Ruff, with its findings fixed by the agent and the workflow added by the user. Only `ruff check`: the agent cannot run the formatter
   - Later: a project for the platform components; a copy of the snapshots outside the house
5. Local LLM (Ollama, Open WebUI RAG, QLoRA with Unsloth)
   - No node advertises a GPU to Kubernetes. Fine-tuning needs one, in the homelab or rented.
6. Agents that can work without Claude, approved by the user on 2027-01-01. `math-coder` gets no new tasks before step 3 is done
   - Fixed rules: only the user merges, and only the user approves changes to agent instructions. Roadmaps and decisions live in Git. Models always come through FreeLLMAPI's routing, never one pinned model
   - 🔄 Step 1: a GitHub App for `math-coder`, so that the user can approve its pull requests. Code: read the token from a file for every request. Manifests: External Secrets creates a new token every 30 minutes from the key in OpenBao. Then the old personal token is revoked
     - ✅ PR 58: the agent reads its token from a file. The App `math-coder-enocguardado` exists, and its key is in OpenBao
     - ✅ PR 59 and mathprep PR 34: the App opened the pull request, image and preview worked, and the user approved it without a bypass
     - ✅ The token renewed itself on 2027-01-02 at 00:06 UTC
     - Next: the user revokes the personal token and deletes `github_token` from OpenBao
   - 🔄 Step 2: `check_tests` waits for the result itself, each call logs the routed model, its tokens and its time, and an open pull request keeps its title. Once it is deployed, collect these numbers from a few tasks
     - ✅ PR 60 and 61. After each larger task, check the log for models that are slow or fail. GLM 5.3 Flash is off in `coder` since 2027-01-02: 35 seconds per call, two aborted after three minutes
   - 🔄 Step 3: a reviewer agent with read-only access, tested on the mistakes that Claude found in mathprep PR 29 to 33. Claude keeps reviewing until it catches enough
     - It must quote a real line for each finding. Its token comes from the same GitHub App, but can only read
     - Test cases, each at the commit before the fix. The reviewer gets the original request, never the known mistakes:

       | PR | Commit | Should find |
       |---|---|---|
       | 29 | `95c0eb0` | `solve()` does not use `Inverse.answer()` |
       | 30 | `3ee34a0` | The lesson states `f(-2) = -2^2 = -4` as true, and checks levels 1 and 2 by putting the answer back |
       | 31 | `e4362d4` | `Polynomial` is not used for the denominator; a step with an empty instruction |
       | 31 | `59a5606` | No test for the `ValueError` when b or c is 0 |
       | 33 | `02ab442` | `**0.5` in spite of "no floats"; a `try` and an "(undefined)" branch that never run |
       | 33 | `740a5a2` | `len(roots) != 2` is still there |
       | 34 | `fb477eb` | Only `roots[0] == roots[1]`, which can never be true. Everything else is correct, so this also shows whether it makes up findings |
     - First version (PR 62 and 63), one agent with reading tools: failed both tests on 2027-01-02, so the other five were not run
       - PR 30: "NOTHING FOUND" after 7 minutes. It only confirmed that each section of the lesson exists
       - PR 33: no verdict. It searched for the same words until it reached 60 model calls
     - Second version (PR 64 and 65): code controls the steps, one question per model call, and a second call tries to disprove each finding. Three tests on 2027-01-02:
       - PR 30, 12 minutes: found the wrong advice for checking answers and the incomplete `Problem` type. Missed `-2^2`. Four findings were wrong, because it judged each file without knowing about the others
       - PR 33, 12 minutes: found the floats and the quadratic that is built twice, four findings and all of them real. Missed the code that never runs, the hidden values and the comments
       - PR 34, 6 minutes: found a real leftover that Claude had missed. `roots[0] == roots[1]` can never be true, because 4b - 4d + 1 is odd. `math-coder` should remove it in its next task
       - 10 of 21 points in PR 33 were "not proven", because the quotes did not match exactly
       - Nemotron 3.5 Lightning spent 348 seconds on one unusable answer. Nemotron 3 Ultra needed 79 seconds for the same question
     - Third version (PR 66 and 67): a second look at open points, a more tolerant search for quotes, clearer questions, its own model chain. Nearly all points now have a real line, but it finds less. Only Nemotron 3 Ultra answered:
       - PR 30, 14 minutes: found only that `Problem` leaves out `Inequality`, plus seven remarks that tests could check more. It spent 9 seconds on the lesson and missed both mistakes there
       - PR 31 (`e4362d4`), 7 minutes: found nothing. It called "import Step and Polynomial" done although only `Step` is imported, and the second look rejected the branch that never runs
       - PR 34, 3 minutes: made nothing up, but overlooked `roots[0] == roots[1]`
     - Fourth version (PR 68 and 69): code lists each sentence of the request, each line of a text, and each branch and comment. The model must judge every one, and code asks again for those it leaves out. All seven tests on 2027-01-02, 94 minutes, only Nemotron 3 Ultra, one run each:

       | PR | Minutes | Found | Missed | Wrong or doubtful |
       |---|---|---|---|---|
       | 30 | 19 | `Problem` type | `-2^2`, advice for checking answers | 1 point |
       | 31 `e4362d4` | 10 | Branch for b = 0 | `Polynomial`, check that never fails | none |
       | 31 `59a5606` | 14 | Missing tests for `ValueError`, two needless comments | | Check for x + b = 0, use of `answer()` |
       | 33 `02ab442` | 19 | Floats (4), "(undefined)" branch, 2 comments | `try/except`, hidden values, quadratic built twice | none |
       | 33 `740a5a2` | 18 | `len(roots) != 2` | | `try`, `except`, check for whole numbers |
       | 29 | 7 | none | `solve()` does not use `answer()` | 1 remark about a test |
       | 34 | 8 | `roots[0] == roots[1]` | | none |

       - 12 of 18 findings were real. Six of seven tests found at least one known mistake
       - Weak: math in lessons, where it approved both wrong lines, and sentences that ask for two things with "and"
     - Code now also splits sentences that ask for several things, such as "write the lesson and add it to the menu"
     - Comparison of 75 models on 2027-01-02, run by the user: judge a lesson with two wrong lines, then code with two needless branches. One run each
       - 39 answered the lesson question, 15 found at least one wrong line, 4 found both. No model found both needless branches
       - 3 of 4 mistakes: Gemini Robotics ER 2 and `kilo-auto`, which picks a changing model. 2 of 4: Gemini 3.6 Flash, Nemotron 3.5 Super VL, Nemotron 3 Ultra, Aya Expanse 32B and the slow Nemotron 3.5 Lightning. Qwen 3.6 35B found both wrong lines, then hit its limit
       - One run proves little: Command A+ answered three times and found 2, 0 and 0 wrong lines. GPT-OSS 120B found none in two runs
       - Nothing is known about the models that failed. Mistral refused every request with 402 "Payment Required", and five Gemini models were cut off after 60 seconds (PR 70 raises that to 180)
     - Fifth version (PR 71 and 72), with split sentences, on 2027-01-02:
       - PR 29, 8 minutes: found that `solve()` does not use `answer()`, which the fourth version missed, and a test that does not check the text of the hint. Both real, nothing made up. The second one had the wrong line number, because the same line stands in several tests
       - PR 30, 19 minutes: found the `Problem` type again, plus two doubtful remarks about tests. Still approved both wrong lines of the lesson. It now judged "how to check an answer" separately, but only looked for such a section, not whether the advice is right
     - Next: repeat the comparison three times for the best models, then decide which models should judge lessons. Claude reviews every lesson until then
   - Step 4: a shared agent template and one folder per project, with the instructions outside the image. A small second project shows what is really shared
   - Step 5: planning and roadmaps by an agent
   - Postponed by the user on 2027-01-01: a sandbox in the cluster where agents run code. Build it only if the logs show that waiting for GitHub takes a large share of harder tasks, or if the reviewer keeps missing mistakes that running code would catch. In mathprep PR 34, the test job took about 10 seconds of a 4.3-minute task
     - Design: a small runner service under gVisor. No secrets, no Kubernetes access, no outgoing network, and limits on time, CPU, memory, processes and disk. Its results are only hints; GitHub Actions and the user still decide
     - Only on `hp-worker-02` or `03`, because `hp-worker-01` holds Prometheus, the agents and the OpenBao snapshots
     - gVisor is installed on the node by an Ansible playbook that the user runs. No privileged DaemonSet: whoever controls it controls the node

## Gotchas
- `math-coder` cannot run code, so every try costs a GitHub Actions run of one to two minutes. Regular expressions and refactoring take it the most tries.
- sslip.io uses the first address it finds in a name: `math-pr-9.192.168.0.201` resolves to 9.192.168.0. Never put a dash or dot before a number there.
- Install the tracer before DevUI starts. DevUI installs one without an exporter, and the first one wins.
- Claude's GitHub App cannot create or change `.github/workflows`; the user adds those files. That is on purpose: an agent should not change its own checks.
- When etcd fails on all three control-plane nodes at once, it is the known Proxmox storage stall. The API comes back by itself after about two minutes.
- Never name a test helper `fail`: it replaces `unittest.TestCase.fail`, and assertions such as `assertIn` then never fail.
- `math-coder` uses the FreeLLMAPI chain `coder`, edited in the dashboard. `auto:smart` always picked the smartest model and only switches after an error: GLM 5.3 Flash spent 17 minutes and 55,000 tokens on one reply.
- Free limits matter for agents: Groq refuses Qwen 3.8 27B requests above 1,000 output tokens a minute, and Gemini Flash Lite allows 20 requests a day.
- After a reply breaks off (`Mid-stream error`), FreeLLMAPI does not rest the model, and the chat still prefers it. A new `x-session-id` header makes it choose again.
- Give `math-coder` one small task per chat. Large ones make it plan without saving anything.
- Laguna XS answers in seconds but leaves out tool arguments. Say in the prompt that every call needs `branch`, with an example.
- "Function ... succeeded" in the agent log only means that the tool returned. The reply can still say `Failed:`.
- `ruff check --diff` shows only findings with a safe automatic fix. The others appear only as `file:line:col: code message`, so the agent has to look up the line.
- The agent makes many small commits. Set the squash message in GitHub to the pull request title and description, or `main` lists them all.
- When the agent keeps the structure of a bad first draft, start a new branch from `main` with a smaller task. One level per pull request worked; three at once did not.
- Passing tests and the agent's report do not prove that a step is right. Give exact expected outputs in the prompt, and read the tests in the review.
- GitHub only runs workflows from `.github/workflows`.
- DevUI needs `DEVUI_AUTH_TOKEN` when it listens beyond localhost, and is a sample app: LAN only.
- The first publish of a new GHCR package can fail with `denied` after pushing the layers; re-run the job.
- DevUI cancels a task when its client disconnects, so the connector keeps the stream open; restarting the connector stops the task.
- After every `homelab-agents` sync, reload DevUI: agent IDs change, and the old one gives "Entity not found".
- When the agent stops halfway, look for "Maximum iterations reached" in its log; "continue" starts a new count.
- A GitHub release may not be on PyPI; pip in the test workflow is the real check of a version.
- A new GHCR package may be private; the cluster then cannot pull it without a pull secret.
- Argo CD metrics are not scraped, so the watcher cannot see Application sync state.
