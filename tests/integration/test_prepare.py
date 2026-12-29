"""One question kept ready for each thing that matters most. The AI proposes, a person decides."""

import json

import pytest

from pevok.interviews.run import Refused
from pevok.interviews.templates import Draft, missing, plan_of
from tests.integration.test_ai import pick
from tests.integration.test_employer_api import employer, visitor
from tests.local_server import reply_from, serve

QUESTIONS = [
    {"id": "a", "text": "Tell me about a slow page.", "looking_for": "the cause\nthe check"},
    {"id": "b", "text": "And a mistake?", "looking_for": "what they did first"},
]
DRAFT = {"title": "Engineer", "company": "Private employer", "questions": QUESTIONS}
ASKS = ["How did you know?", "What told you it held?", "Why did you start there?"]


async def test_the_ai_writes_one_for_each_of_the_most_important_things(
    start_server, sessions, settings
):
    bodies = []

    def respond(request):
        bodies.append(json.loads(request.body))
        rows = [{"n": n, "ask": ask} for n, ask in enumerate(ASKS, 1)]
        return reply_from("own", json.dumps({"questions": rows}), (100, 20))

    with serve(respond) as url:
        settings.own_ai_url = url + "/v1"
        await pick(sessions, model="own:planner")
        host = await start_server()
        async with employer(host, sessions) as boss:
            made = (await boss.post("/templates")).json()
            path = "/templates/" + made["id"]
            saved = await boss.http.put(
                "/api/employer" + path, json={"version": 1, "draft": {**made["draft"], **DRAFT}}
            )
            assert saved.is_success
            async with visitor(host) as guest:
                refused = await guest.post(path + "/deeper", version=2, model="own:planner")
                assert refused.status_code == 403
            for wrong in ({"version": 1}, {"model": "own:other"}):
                given = {"version": 2, "model": "own:planner"} | wrong
                assert (await boss.post(path + "/deeper", **given)).status_code == 409
            assert not bodies
            result = await boss.post(path + "/deeper", version=2, model="own:planner")
            assert result.is_success, result.text
            assert result.json() == {
                "questions": {
                    "a": {"the cause": ASKS[0], "the check": ASKS[1]},
                    "b": {"what they did first": ASKS[2]},
                }
            }
            assert (await boss.get("/settings"))["used"]["tokens"] == 120
            # Nothing is saved until the employer says so.
            assert not (await boss.get(path))["draft"]["questions"][0]["deeper"]
    assert "Private employer" not in json.dumps(bodies)


async def test_an_unfair_or_missing_one_is_left_out(sessions, settings):
    from pevok.ai.chosen import ChosenAI

    rows = [
        {"n": 1, "ask": "Are you married?"},
        {"n": 2, "ask": "What told you it held?"},
        {"n": 3, "ask": "What did they do first?"},
        {"n": 9, "ask": "Who?"},
    ]
    with serve(lambda _: reply_from("own", json.dumps({"questions": rows}), (10, 10))) as url:
        settings.own_ai_url = url + "/v1"
        await pick(sessions, model="own:planner")
        ai = ChosenAI(sessions, settings)
        found = await ai.prepare(Draft.model_validate(DRAFT), "own:planner")
        assert found.questions == {"a": {"the check": "What told you it held?"}}
        with pytest.raises(Refused, match="no_questions"):
            await ai.prepare(Draft(title="Engineer"), "own:planner")


def test_they_travel_with_the_invitation_and_old_drafts_still_open():
    assert plan_of(Draft.model_validate(DRAFT)).questions[0].deeper == {}
    ready = [{**QUESTIONS[0], "deeper": {"the check": "What told you it held?"}}, QUESTIONS[1]]
    made = plan_of(Draft.model_validate({**DRAFT, "questions": ready}))
    assert made.questions[0].deeper == {"the check": "What told you it held?"}


@pytest.mark.parametrize("words", ["What is your religion?", "What did you do, and why did you?"])
def test_an_unfair_one_is_named_before_anyone_is_invited(words):
    first = {**QUESTIONS[0], "deeper": {"the check": words, "gone": "Are you married?"}}
    draft = {**DRAFT, "questions": [first, QUESTIONS[1]]}
    assert missing(Draft.model_validate(draft)) == ["follow_up_1"]
    only_old = {**QUESTIONS[0], "deeper": {"gone": "Are you married?"}}
    assert missing(Draft.model_validate({**draft, "questions": [only_old, QUESTIONS[1]]})) == []
