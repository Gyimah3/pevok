import json

import pytest

from tests.integration.test_ai import pick
from tests.integration.test_employer_api import employer, visitor
from tests.local_server import reply_from, serve

BRIEF = {
    "mode": "run",
    "field": "Customer support",
    "description": "Help people understand duplicate payments and trace billing issues.",
    "priorities": "Explain the next step and protect customer information.",
    "tone": "friendly",
    "seniority": "junior",
}
AREAS = [
    {
        "area": name,
        "why": "Required for this role.",
        "question": question,
        "evidence": "What they do first\nWhat happens next",
    }
    for name, question in [
        ("Billing", "How would you check a duplicate charge?"),
        ("Communication", "How would you respond to the customer?"),
        ("Privacy", "How would you keep the account safe?"),
    ]
]

PROPOSED = [{**a, "evidence": a["evidence"].split("\n")} for a in AREAS]


async def test_only_an_employer_can_plan_and_only_approved_questions_reach_invitations(
    start_server, sessions, settings
):
    bodies = []

    def reply(request):
        body = json.loads(request.body)
        bodies.append(body)
        if len(bodies) == 3:
            return reply_from(
                "own",
                json.dumps({"points": [{"n": 1, "words": "", "ask": "How?"}]}),
                (100, 20),
            )
        if len(bodies) > 1:
            return reply_from(
                "own", json.dumps({"question": "Which charge would you check first?"}), (100, 20)
            )
        return reply_from(
            "own",
            json.dumps({"areas": PROPOSED}),
            (100, 50),
        )

    with serve(reply) as url:
        settings.own_ai_url = url + "/v1"
        await pick(sessions, model="own:planner")
        host = await start_server()
        async with employer(host, sessions) as boss:
            made = (await boss.post("/templates")).json()
            path = "/templates/" + made["id"]
            async with visitor(host) as guest:
                assert (
                    await guest.post(path + "/plan", version=1, model="own:planner")
                ).status_code == 403

            async def save(version, draft):
                response = await boss.http.put(
                    "/api/employer" + path, json={"version": version, "draft": draft}
                )
                assert response.is_success
                return response.json()

            draft = {
                **made["draft"],
                "company": "Private employer",
                "title": "Support specialist",
                "minutes": 15,
                "level": 0,
                "preparation": BRIEF,
            }
            current = await save(1, draft)
            assert (
                await boss.post(path + "/plan", version=1, model="own:planner")
            ).status_code == 409
            assert (
                await boss.post(path + "/plan", version=2, model="own:different")
            ).status_code == 409
            assert not bodies
            result = await boss.post(path + "/plan", version=2, model="own:planner")
            assert result.is_success, result.text
            assert result.json()["areas"] == AREAS
            assert len(bodies) == 1
            message = json.dumps(bodies[0]["messages"])
            assert BRIEF["priorities"] in message and "Private employer" not in message
            assert (await boss.get("/settings"))["used"]["tokens"] == 150
            assert not (await boss.get(path))["draft"]["questions"]
            draft["preparation"] = {**BRIEF, "areas": AREAS}
            current = await save(2, draft)
            guidance = "Make it shorter and focus on the first step."
            for invalid in (
                {"guidance": guidance},
                {"rewrite": 0, "guidance": " "},
                {"rewrite": 0, "guidance": "x" * 501},
            ):
                assert (
                    await boss.post(path + "/plan", version=3, model="own:planner", **invalid)
                ).status_code in (409, 422)
            assert len(bodies) == 1
            suggestion = await boss.post(
                path + "/plan", version=3, model="own:planner", rewrite=0, guidance=guidance
            )
            assert suggestion.is_success, suggestion.text
            assert suggestion.json()["areas"] == [
                {**AREAS[0], "question": "Which charge would you check first?"}
            ]
            sent = json.loads(bodies[-1]["messages"][-1]["content"])
            assert sent["guidance"] == guidance
            assert sent["original"]["question"] == AREAS[0]["question"]
            assert (await boss.get(path))["draft"]["preparation"]["areas"] == AREAS
            assert "review_plan" in current["missing"]
            refused = await boss.post(path + "/invite", name="Sam", email="sam@example.com")
            assert refused.status_code == 409
            approved = await boss.post(path + "/approve", version=3)
            assert approved.is_success, approved.text
            draft = approved.json()["draft"]
            assert draft["questions"][0]["looking_for"] == AREAS[0]["evidence"]
            assert draft["questions"][0]["follow_up_about"] == ""
            assert sum(q["seconds"] for q in draft["questions"]) <= 12 * 60
            assert not approved.json()["missing"]
            assert (await boss.post("/settings/ai-test", model="own:planner")).json()["ok"]
            await boss.invite(made["id"])
            assert len(bodies) == 3


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"question": "Are you married?"}, "private_question"),
        ({"question": "Tell me about your previous employer."}, "beginner_question"),
        (
            {"evidence": "Asking for a government ID or a recent bank statement."},
            "private_question",
        ),
        ({"evidence": ""}, "incomplete_area"),
        ({"question": AREAS[1]["question"]}, "duplicate_question"),
    ],
)
def test_review_rejects_unsafe_or_incomplete_questions(change, reason):
    from pevok.interviews.planning import Preparation, review
    from pevok.interviews.run import Refused

    plan = Preparation.model_validate({**BRIEF, "areas": [{**AREAS[0], **change}, *AREAS[1:]]})
    with pytest.raises(Refused) as error:
        review(plan, 0)
    assert error.value.code == reason


def test_a_plan_saved_before_the_list_still_opens():
    from pevok.interviews.planning import Area

    old = {**AREAS[0], "evidence": "Gives steps.", "probe": "If unclear, ask why."}
    assert Area.model_validate(old).evidence == "Gives steps."


def test_rewrite_must_change_the_opening_even_if_punctuation_differs():
    from pevok.interviews.planning import Area, Preparation, check_new
    from pevok.interviews.run import Refused

    brief = Preparation.model_validate({**BRIEF, "areas": AREAS})
    repeated = Area.model_validate({**AREAS[0], "question": AREAS[0]["question"].upper()[:-1]})
    with pytest.raises(Refused, match="same_question"):
        check_new(brief, [repeated])


async def test_invalid_plan_counts_toward_the_limit_without_trying_backup(sessions, settings):
    from pevok.ai.chosen import ChosenAI
    from pevok.interviews.run import Refused
    from pevok.interviews.templates import Draft

    calls = []

    def respond(request):
        calls.append(json.loads(request.body)["model"])
        return reply_from("own", '{"areas":[]}', (950, 100))

    with serve(respond) as url:
        settings.own_ai_url = url + "/v1"
        await pick(sessions, model="own:planner", backup="own:other", month_tokens=1000)
        ai = ChosenAI(sessions, settings)
        draft = Draft.model_validate({"title": "Support", "preparation": BRIEF})
        for reason in ("ai_format", "ai_limit"):
            with pytest.raises(Refused, match=reason):
                await ai.plan(draft, "own:planner", None)
        assert calls == ["planner"]
        assert not draft.questions and not draft.preparation.areas


def test_rewrite_keeps_skill_and_siblings_without_priming_the_old_answer():
    from pevok.ai.planning import PlanningTask
    from pevok.interviews.templates import Draft

    draft = Draft.model_validate({"title": "Support", "preparation": {**BRIEF, "areas": AREAS}})
    task = PlanningTask(draft, 0)
    facts = json.loads(task.prompt[1].text)
    assert facts["skill_to_keep"] == "Billing"
    assert facts["previous_openings"] == [a["question"] for a in AREAS[1:]]
